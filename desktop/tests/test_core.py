"""纯函数测试：配置解析、历史截断、朗读文本。"""
from __future__ import annotations

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from config import (  # noqa: E402
    APP_DIR,
    is_unconfigured_api_key,
    parse_bool,
    parse_float,
    parse_int,
    relative_to_tts_dir,
)
from ai_client import clean_japanese_translation, japanese_speech_ok, trim_history  # noqa: E402
from memory import format_for_prompt, normalize_facts, parse_memory_payload  # noqa: E402
from pet_window import blink_scale, mouth_open_amount  # noqa: E402
from tts_service import SpeechSplitter, parse_tts_endpoint, to_speakable_text, tts_synthesize_url  # noqa: E402


class ConfigParseTests(unittest.TestCase):
    def test_placeholder_key_is_empty(self):
        self.assertTrue(is_unconfigured_api_key(""))
        self.assertTrue(is_unconfigured_api_key("在此填写你的 API Key"))
        self.assertTrue(is_unconfigured_api_key("  在此填写别的说明"))
        self.assertFalse(is_unconfigured_api_key("sk-real-key"))

    def test_float_falls_back_and_clamps(self):
        self.assertEqual(parse_float("nope", 0.8, 0.0, 2.0), 0.8)
        self.assertEqual(parse_float("9", 0.8, 0.0, 2.0), 2.0)
        self.assertEqual(parse_float("-1", 0.8, 0.0, 2.0), 0.0)

    def test_int_accepts_numeric_string(self):
        self.assertEqual(parse_int("20.0", 10, 1, 100), 20)
        self.assertEqual(parse_int("0", 10, 1, 100), 1)
        self.assertEqual(parse_int(None, 10, 1, 100), 10)

    def test_bool(self):
        self.assertTrue(parse_bool("1", False))
        self.assertFalse(parse_bool("0", True))
        self.assertTrue(parse_bool(None, True))

    def test_relative_weight_path(self):
        inside = os.path.join(APP_DIR, "GPT-SoVITS", "SoVITS_weights", "a.pth")
        self.assertEqual(relative_to_tts_dir(inside), "SoVITS_weights/a.pth")
        outside = os.path.abspath(os.path.join(APP_DIR, "..", "other.pth"))
        self.assertEqual(relative_to_tts_dir(outside), outside)


class HistoryTests(unittest.TestCase):
    def test_keeps_complete_turns(self):
        messages = [
            {"role": "user", "content": "1"},
            {"role": "assistant", "content": "2"},
            {"role": "user", "content": "3"},
            {"role": "assistant", "content": "4"},
        ]
        self.assertEqual(trim_history(messages, 2), messages)
        self.assertEqual(trim_history(messages, 1), messages[-2:])

    def test_drops_leading_orphan_reply(self):
        messages = [
            {"role": "user", "content": "1"},
            {"role": "assistant", "content": "2"},
            {"role": "user", "content": "3"},
            {"role": "assistant", "content": "4"},
            {"role": "user", "content": "5"},
        ]
        trimmed = trim_history(messages, 2)
        self.assertEqual([item["content"] for item in trimmed], ["3", "4", "5"])
        self.assertEqual(trimmed[0]["role"], "user")


class MemoryTests(unittest.TestCase):
    def test_normalize_drops_dupes_and_caps_length(self):
        raw = ["  用户喜欢晚上聊  ", "", "用户喜欢晚上聊", "字" * 50, 3]
        facts = normalize_facts(raw)
        self.assertEqual(facts[0], "用户喜欢晚上聊")
        self.assertEqual(len(facts[1]), 40)
        self.assertEqual(len(facts), 2)

    def test_parse_fenced_json_and_reject_garbage(self):
        raw = '```json\n{"facts": ["用户最近有点累", "用户最近有点累"]}\n```'
        self.assertEqual(parse_memory_payload(raw), ["用户最近有点累"])
        self.assertIsNone(parse_memory_payload("不是 JSON"))

    def test_empty_prompt_when_nothing_is_remembered(self):
        self.assertEqual(format_for_prompt([]), "")
        text = format_for_prompt(["用户喜欢晚上聊"])
        self.assertIn("用户喜欢晚上聊", text)
        self.assertNotIn("记忆本身", text.split("：", 1)[-1])


class PetMotionTests(unittest.TestCase):
    def test_blink_closes_and_reopens(self):
        self.assertEqual(blink_scale(1.0), 1.0)
        self.assertLess(blink_scale(0.08), 0.2)
        self.assertGreater(blink_scale(0.15), 0.5)

    def test_mouth_stays_shut_until_speaking(self):
        self.assertEqual(mouth_open_amount(False, 1.2), 0.0)
        self.assertGreater(mouth_open_amount(True, 0.2), 0.2)


class SpeechTests(unittest.TestCase):
    def test_strips_stage_directions_and_emoji(self):
        spoken = to_speakable_text("（害羞地低头）嗯…你说的对啦～")
        self.assertEqual(spoken, "嗯。你说的对啦。")
        self.assertEqual(to_speakable_text("*摸摸头* 别担心"), "别担心")
        self.assertEqual(to_speakable_text("你好😊呀"), "你好呀")
        self.assertNotIn("?", to_speakable_text("好耶😊"))
        self.assertEqual(to_speakable_text("うん、ここにいるよ。"), "うん、ここにいるよ。")

    def test_splitter_merges_short_pieces_and_flushes(self):
        splitter = SpeechSplitter()
        self.assertEqual(splitter.push("嗯。"), [])
        self.assertEqual(splitter.push("我在这里。"), ["嗯。我在这里。"])

        short = SpeechSplitter()
        short.push("嗯。")
        self.assertEqual(short.flush(), ["嗯。"])

    def test_splitter_keeps_direction_with_the_sentence(self):
        splitter = SpeechSplitter()
        ready = splitter.push("（笑了。）后面的话还没说完。")
        self.assertEqual(len(ready), 1)
        self.assertIn("后面的话", to_speakable_text(ready[0]))
        self.assertNotIn("笑了", to_speakable_text(ready[0]))

    def test_endpoint_uses_configured_port(self):
        host, port, url = parse_tts_endpoint("http://127.0.0.1:9001")
        self.assertEqual((host, port), ("127.0.0.1", 9001))
        self.assertTrue(url.endswith(":9001"))
        host, port, _ = parse_tts_endpoint("localhost:9880")
        self.assertEqual((host, port), ("localhost", 9880))
        host, port, _ = parse_tts_endpoint("")
        self.assertEqual((host, port), ("127.0.0.1", 9880))

    def test_japanese_translation_keeps_one_spoken_line(self):
        raw = "译文：\n这是说明\n「うん、私もここにいるよ。」"
        cleaned = clean_japanese_translation(raw)
        self.assertEqual(cleaned, "うん、私もここにいるよ。")
        self.assertTrue(japanese_speech_ok(cleaned))
        self.assertFalse(japanese_speech_ok("我在这里。"))

    def test_v2_url_appends_tts_path(self):
        self.assertEqual(
            tts_synthesize_url("http://127.0.0.1:9880"),
            "http://127.0.0.1:9880/tts",
        )
        self.assertEqual(
            tts_synthesize_url("http://127.0.0.1:9880/tts"),
            "http://127.0.0.1:9880/tts",
        )


if __name__ == "__main__":
    unittest.main()
