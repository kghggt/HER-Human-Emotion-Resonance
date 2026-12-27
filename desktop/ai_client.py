"""
ai_client.py — OpenAI 兼容接口、流式回复与本地对话记录
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    OpenAI,
    RateLimitError,
)

from config import DEFAULTS, HISTORY_FILE, cfg, is_unconfigured_api_key
from memory import format_for_prompt, load_facts, parse_memory_payload, save_facts

_client: OpenAI | None = None
_client_key: tuple[str, str] | None = None
_history: list[dict] = []
_history_lock = threading.Lock()
_loaded = False


class AIClientError(Exception):
    def __init__(self, user_message: str):
        super().__init__(user_message)
        self.user_message = user_message


def trim_history(messages: list[dict], max_turns: int) -> list[dict]:
    """按对话轮数保留尾部。一轮是一条用户消息加一条回复。"""
    turns = max(1, int(max_turns))
    tail = list(messages)[-turns * 2 :]
    if tail and tail[0].get("role") != "user":
        tail = tail[1:]
    return tail


def reset_client() -> None:
    """API Key 或地址变更后丢掉旧客户端。"""
    global _client, _client_key
    _client = None
    _client_key = None


def _ensure_client() -> OpenAI:
    global _client, _client_key
    key = (cfg.DEEPSEEK_API_KEY, cfg.DEEPSEEK_BASE_URL)
    if _client is None or key != _client_key:
        _client = OpenAI(
            api_key=cfg.DEEPSEEK_API_KEY,
            base_url=cfg.DEEPSEEK_BASE_URL,
            timeout=90.0,
            max_retries=1,
        )
        _client_key = key
    return _client


def _friendly(exc: Exception) -> AIClientError:
    status = getattr(exc, "status_code", None)
    logging.error("AI request failed: %s status=%s", type(exc).__name__, status)
    if isinstance(exc, AuthenticationError) or status == 401:
        return AIClientError("API Key 无效或已过期，请在设置里检查。")
    if isinstance(exc, RateLimitError) or status == 429:
        return AIClientError("请求太频繁了，稍等一会儿再试。")
    if isinstance(exc, APITimeoutError):
        return AIClientError("回复超时了，请再试一次。")
    if isinstance(exc, APIConnectionError):
        return AIClientError("连不上模型服务，请检查网络和 API 地址。")
    if isinstance(exc, APIStatusError):
        if status in (400, 404):
            return AIClientError("请求没有被接受，请检查模型名称和 API 地址。")
        if status is not None and status >= 500:
            return AIClientError("模型服务暂时不可用，请稍后再试。")
        return AIClientError("模型服务返回了错误，请稍后再试。")
    return AIClientError("出错了，请再试一次。")


_KANA_RE = re.compile(r"[\u3040-\u30ff\uff66-\uff9d]")


def clean_japanese_translation(raw: str) -> str:
    """只留下一行可朗读的日语，去掉模型多写的说明和引号。"""
    text = (raw or "").strip()
    text = re.sub(r"^```(?:\w+)?", "", text)
    text = re.sub(r"```$", "", text).strip()
    text = re.sub(r"^(?:译文|翻译|日语|日本語)\s*[:：]\s*", "", text)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return ""
    if len(lines) > 1:
        lines.sort(key=lambda line: len(_KANA_RE.findall(line)), reverse=True)
    return lines[0].strip("「」『』\"'“”‘’ \t")


def japanese_speech_ok(text: str) -> bool:
    return bool(_KANA_RE.search(text or ""))


def _system_prompt() -> str:
    prompt = (cfg.SYSTEM_PROMPT or "").strip() or DEFAULTS["SYSTEM_PROMPT"]
    name = (cfg.AI_NAME or "").strip()
    if name and name not in prompt:
        prompt = f"{prompt}\n你的名字是{name}。"
    if cfg.TTS_SPEAK_JAPANESE:
        prompt += "\n和用户对话时只用简体中文，不要输出日语。"
    remembered = format_for_prompt(load_facts())
    if remembered:
        prompt += "\n\n" + remembered
    return prompt


def translate_for_speech(text: str) -> str:
    """把要朗读的中文译成口语日语。聊天记录仍保存中文。"""
    source = (text or "").strip()
    if not source:
        raise AIClientError("没有需要翻译的内容。")
    if is_unconfigured_api_key(cfg.DEEPSEEK_API_KEY):
        raise AIClientError("还没有填写 API Key，请先打开设置。")
    if not cfg.DEEPSEEK_BASE_URL.strip() or not cfg.DEEPSEEK_MODEL.strip():
        raise AIClientError("模型服务还没配置好，请先打开设置。")

    try:
        client = _ensure_client()
        response = client.chat.completions.create(
            model=cfg.DEEPSEEK_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "把用户给出的中文译成自然的口语日语，适合直接朗读。"
                        "使用假名和汉字混写，必须包含假名。"
                        "只输出一行译文，不要引号、解释、罗马音或中文。"
                    ),
                },
                {"role": "user", "content": source},
            ],
            temperature=0.3,
            max_tokens=min(800, max(80, len(source) * 4)),
            stream=False,
        )
    except AIClientError:
        raise
    except Exception as exc:
        raise _friendly(exc) from exc

    content = ""
    choices = getattr(response, "choices", None) or []
    if choices:
        content = getattr(choices[0].message, "content", None) or ""
    japanese = clean_japanese_translation(content)
    if not japanese_speech_ok(japanese):
        logging.error("Speech translation was not Japanese")
        raise AIClientError("没能把这句话译成日语。")
    logging.info("Speech translated to Japanese, len=%s", len(japanese))
    return japanese


def _quarantine_history() -> None:
    bad = HISTORY_FILE + ".bad"
    try:
        if os.path.exists(bad):
            os.remove(bad)
        os.replace(HISTORY_FILE, bad)
    except OSError:
        logging.error("Could not move aside broken chat history")


def _read_disk() -> list[dict]:
    if not os.path.exists(HISTORY_FILE):
        return []
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        logging.error("Chat history is unreadable, starting fresh")
        _quarantine_history()
        return []
    messages = data.get("messages") if isinstance(data, dict) else None
    if not isinstance(messages, list):
        return []
    cleaned: list[dict] = []
    for item in messages:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = item.get("content")
        if role in {"user", "assistant"} and isinstance(content, str) and content.strip():
            cleaned.append({"role": role, "content": content})
    return trim_history(cleaned, cfg.MAX_HISTORY)


def _write_history() -> None:
    directory = os.path.dirname(HISTORY_FILE)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp = HISTORY_FILE + ".tmp"
    try:
        payload = json.dumps({"messages": _history}, ensure_ascii=False, indent=2)
        with open(tmp, "w", encoding="utf-8") as handle:
            handle.write(payload)
        os.replace(tmp, HISTORY_FILE)
    except OSError:
        logging.error("Could not save chat history")


def load_history() -> list[dict]:
    global _history, _loaded
    with _history_lock:
        if not _loaded:
            _history = _read_disk()
            _loaded = True
        return [dict(item) for item in _history]


def get_history() -> list[dict]:
    return load_history()


def clear_history() -> None:
    global _history, _loaded
    with _history_lock:
        _history = []
        _loaded = True
        _write_history()


def discard_last_reply() -> str | None:
    """去掉最后一轮已保存的回复，返回要重新发送的用户原文。"""
    global _loaded
    with _history_lock:
        if not _loaded:
            _history[:] = _read_disk()
            _loaded = True
        if not _history or _history[-1]["role"] != "assistant":
            return None
        _history.pop()
        if not _history or _history[-1]["role"] != "user":
            _write_history()
            return None
        text = _history.pop()["content"]
        _write_history()
        return text


def _commit_turn(user_text: str, answer: str) -> None:
    global _loaded
    with _history_lock:
        if not _loaded:
            _history[:] = _read_disk()
            _loaded = True
        _history.append({"role": "user", "content": user_text})
        _history.append({"role": "assistant", "content": answer})
        _history[:] = trim_history(_history, cfg.MAX_HISTORY)
        _write_history()
    logging.info("AI replied, len=%s", len(answer))
    threading.Thread(
        target=_remember_safely,
        args=(user_text, answer),
        name="memory-update",
        daemon=True,
    ).start()


def _remember_safely(user_text: str, answer: str) -> None:
    try:
        _update_memory(user_text, answer)
    except Exception:
        logging.exception("Memory update failed")


def _update_memory(user_text: str, answer: str) -> None:
    """用刚结束的一轮刷新事实。失败或格式不对就保持原记忆。"""
    if is_unconfigured_api_key(cfg.DEEPSEEK_API_KEY):
        return
    if not cfg.DEEPSEEK_BASE_URL.strip() or not cfg.DEEPSEEK_MODEL.strip():
        return
    previous = load_facts()
    existing = "\n".join(f"- {item}" for item in previous) or "（空）"
    try:
        client = _ensure_client()
        response = client.chat.completions.create(
            model=cfg.DEEPSEEK_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "你在维护一份很短的陪伴记忆。"
                        "根据已有记忆和刚结束的这一轮，输出更新后的列表。"
                        "只保留以后还有用的事实：称呼、偏好、近况、情绪。"
                        "丢掉寒暄和已经过时的状态。"
                        "最多 12 条，每条不超过 40 个字。"
                        "这一轮没有值得记的新内容时，原样返回已有记忆。"
                        '只输出 JSON：{"facts":["..."]}'
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"已有记忆：\n{existing}\n\n"
                        f"用户：{user_text.strip()}\n"
                        f"回复：{answer.strip()}"
                    ),
                },
            ],
            temperature=0.2,
            max_tokens=400,
            stream=False,
        )
    except Exception as exc:
        logging.error("Memory request failed: %s", type(exc).__name__)
        return
    content = ""
    choices = getattr(response, "choices", None) or []
    if choices:
        content = getattr(choices[0].message, "content", None) or ""
    updated = parse_memory_payload(content)
    if updated is None:
        logging.error("Memory update was not valid JSON")
        return
    if not updated and previous:
        return
    save_facts(updated)
    logging.info("Memory saved, facts=%s", len(updated))


def stream_ai_response(user_input: str):
    """逐段产出回复。全部成功后才写入对话记录。"""
    if is_unconfigured_api_key(cfg.DEEPSEEK_API_KEY):
        raise AIClientError("还没有填写 API Key，请先打开设置。")
    if not cfg.DEEPSEEK_BASE_URL.strip():
        raise AIClientError("API 地址是空的，请在设置里填写。")
    if not cfg.DEEPSEEK_MODEL.strip():
        raise AIClientError("模型名称是空的，请在设置里填写。")

    with _history_lock:
        prior = [dict(item) for item in _history]
    messages = [
        {"role": "system", "content": _system_prompt()},
        *prior,
        {"role": "user", "content": user_input},
    ]

    parts: list[str] = []
    try:
        client = _ensure_client()
        stream = client.chat.completions.create(
            model=cfg.DEEPSEEK_MODEL,
            messages=messages,
            temperature=cfg.TEMPERATURE,
            max_tokens=cfg.MAX_TOKENS,
            stream=True,
        )
        try:
            for event in stream:
                choices = getattr(event, "choices", None) or []
                if not choices:
                    continue
                delta = getattr(choices[0].delta, "content", None) or ""
                if not delta:
                    continue
                parts.append(delta)
                yield delta
        finally:
            close = getattr(stream, "close", None)
            if callable(close):
                close()
    except AIClientError:
        raise
    except Exception as exc:
        raise _friendly(exc) from exc

    answer = "".join(parts).strip()
    if not answer:
        raise AIClientError("这次没有收到回复，再试一次吧。")
    _commit_turn(user_input, answer)
