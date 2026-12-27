"""
config.py — 从 .env 加载配置，支持运行时更新和写回
"""
from __future__ import annotations

import os
import sys

from dotenv import load_dotenv, set_key

# PyInstaller 打包后 __file__ 指向临时目录，需要改用 exe 所在目录
if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(sys.executable)
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))

ENV_FILE = os.path.join(APP_DIR, ".env")
LOG_FILE = os.path.join(APP_DIR, "assistant.log")
HISTORY_FILE = os.path.join(APP_DIR, "chat_history.json")
VERSION = "2.6.0"

# 这些值出现在 API Key 字段里时，视为还没配置
_KEY_PLACEHOLDERS = {
    "在此填写你的 API Key",
    "sk-xxxxxxxx",
    "your_api_key",
    "your-api-key",
}

# 默认值（恢复默认 / 首次创建 .env 时使用）
DEFAULTS = {
    "DEEPSEEK_API_KEY": "",
    "DEEPSEEK_BASE_URL": "https://api.siliconflow.cn/v1",
    "DEEPSEEK_MODEL": "deepseek-ai/DeepSeek-V3",
    "TEMPERATURE": "0.8",
    "MAX_TOKENS": "300",
    "SOVITS_URL": "http://127.0.0.1:9880",
    "SOVITS_WEIGHTS": "SoVITS_weights_v2ProPlus/Yuigahamav2PP_e8_s6560.pth",
    "GPT_WEIGHTS": "GPT_weights_v2ProPlus/Yuigahamav2PP-e15.ckpt",
    "TTS_AUTOPLAY": "1",
    "REFER_WAV_PATH": "refer/yuigahama_calm.wav",
    "PROMPT_TEXT": "ううん。私もユキノンももうちょっとコマチちゃんと話したいなーと思ってたし。",
    "PROMPT_LANGUAGE": "ja",
    "TEXT_LANGUAGE": "zh",
    "TTS_SPEAK_JAPANESE": "1",
    "AI_NAME": "小雪",
    "SYSTEM_PROMPT": "你是用户亲密的AI伴侣，回答温柔简短。",
    "MAX_HISTORY": "20",
}


def is_unconfigured_api_key(value: str | None) -> bool:
    text = (value or "").strip()
    if not text:
        return True
    if text in _KEY_PLACEHOLDERS:
        return True
    return text.startswith("在此填写")


def parse_float(value: str | None, default: float, low: float, high: float) -> float:
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError):
        return default
    return min(high, max(low, number))


def parse_int(value: str | None, default: int, low: int, high: int) -> int:
    try:
        number = int(float(str(value).strip()))
    except (TypeError, ValueError):
        return default
    return min(high, max(low, number))


def parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None or str(value).strip() == "":
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def relative_to_tts_dir(path: str) -> str:
    """能放进 GPT-SoVITS 目录的路径改成相对路径，否则保持原样。"""
    text = (path or "").strip()
    if not text:
        return ""
    base = os.path.join(APP_DIR, "GPT-SoVITS")
    try:
        rel = os.path.relpath(os.path.abspath(text), os.path.abspath(base))
    except ValueError:
        return text
    if rel.startswith("..") or os.path.isabs(rel):
        return text
    return rel.replace("\\", "/")


class Config:
    def __init__(self):
        self.reload()

    def reload(self):
        load_dotenv(ENV_FILE, override=True)

        def _get(key: str) -> str | None:
            return os.getenv(key, DEFAULTS.get(key, ""))

        self.DEEPSEEK_API_KEY = (_get("DEEPSEEK_API_KEY") or "").strip()
        self.DEEPSEEK_BASE_URL = (_get("DEEPSEEK_BASE_URL") or "").strip()
        self.DEEPSEEK_MODEL = (_get("DEEPSEEK_MODEL") or "").strip()
        self.TEMPERATURE = parse_float(_get("TEMPERATURE"), float(DEFAULTS["TEMPERATURE"]), 0.0, 2.0)
        self.MAX_TOKENS = parse_int(_get("MAX_TOKENS"), int(DEFAULTS["MAX_TOKENS"]), 50, 2000)
        self.SOVITS_URL = (_get("SOVITS_URL") or "").strip() or DEFAULTS["SOVITS_URL"]
        self.SOVITS_WEIGHTS = (_get("SOVITS_WEIGHTS") or "").strip()
        self.GPT_WEIGHTS = (_get("GPT_WEIGHTS") or "").strip()
        self.TTS_AUTOPLAY = parse_bool(_get("TTS_AUTOPLAY"), True)
        self.REFER_WAV_PATH = (_get("REFER_WAV_PATH") or "").strip()
        self.PROMPT_TEXT = _get("PROMPT_TEXT") or ""
        self.PROMPT_LANGUAGE = (_get("PROMPT_LANGUAGE") or "zh").strip()
        self.TEXT_LANGUAGE = (_get("TEXT_LANGUAGE") or "zh").strip()
        self.TTS_SPEAK_JAPANESE = parse_bool(_get("TTS_SPEAK_JAPANESE"), True)
        self.AI_NAME = (_get("AI_NAME") or "").strip()
        self.SYSTEM_PROMPT = _get("SYSTEM_PROMPT") or ""
        self.MAX_HISTORY = parse_int(_get("MAX_HISTORY"), int(DEFAULTS["MAX_HISTORY"]), 1, 100)

    def save_to_env(self, updates: dict) -> None:
        """将 updates 中的 key=value 写回 .env 文件"""
        if not os.path.exists(ENV_FILE):
            self.create_default_env()
        for key, value in updates.items():
            if key in DEFAULTS:
                set_key(ENV_FILE, key, str(value))
        self.reload()

    @staticmethod
    def create_default_env() -> str:
        """首次运行时生成 .env 模板文件，返回文件路径"""
        if os.path.exists(ENV_FILE):
            return ENV_FILE
        with open(ENV_FILE, "w", encoding="utf-8") as handle:
            handle.write("# HER 配置文件\n")
            handle.write("# 也可以在应用的设置窗口里修改，保存后会写回这里。\n\n")
            for key, value in DEFAULTS.items():
                if key == "DEEPSEEK_API_KEY":
                    handle.write(f"{key}=\n")
                else:
                    handle.write(f"{key}={value}\n")
        return ENV_FILE


cfg = Config()
