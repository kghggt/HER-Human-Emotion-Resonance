"""
memory.py — 跨过对话轮数仍然保留的少量事实

聊天记录会按轮数裁掉。这里只留以后还有用的短句，并写进系统提示。
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading

from config import APP_DIR

MEMORY_FILE = os.path.join(APP_DIR, "memory.json")
MAX_FACTS = 12
MAX_FACT_CHARS = 40

_lock = threading.Lock()
_FENCE_RE = re.compile(r"^```(?:\w+)?\s*|\s*```$", re.MULTILINE)


def normalize_facts(items) -> list[str]:
    """整理成去重、限长、限条数的事实列表。顺序保持输入顺序。"""
    if not isinstance(items, list):
        return []
    seen: set[str] = set()
    facts: list[str] = []
    for item in items:
        if not isinstance(item, str):
            continue
        text = re.sub(r"\s+", " ", item).strip(" -\t")
        if not text:
            continue
        if len(text) > MAX_FACT_CHARS:
            text = text[:MAX_FACT_CHARS].rstrip()
        if not text or text in seen:
            continue
        seen.add(text)
        facts.append(text)
        if len(facts) >= MAX_FACTS:
            break
    return facts


def parse_memory_payload(raw: str) -> list[str] | None:
    """解析模型返回的记忆。格式不对时返回 None，表示保持原样。"""
    text = _FENCE_RE.sub("", (raw or "").strip()).strip()
    if not text:
        return None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    if isinstance(data, dict):
        data = data.get("facts")
    if not isinstance(data, list):
        return None
    return normalize_facts(data)


def format_for_prompt(facts: list[str]) -> str:
    cleaned = normalize_facts(facts)
    if not cleaned:
        return ""
    lines = "\n".join(f"- {item}" for item in cleaned)
    return "你记得这些关于用户的事。对话里自然用上，不要逐条复述，也不要提及记忆本身：\n" + lines


def load_facts() -> list[str]:
    with _lock:
        return _read()


def save_facts(facts: list[str]) -> None:
    with _lock:
        _write(normalize_facts(facts))


def clear_facts() -> None:
    save_facts([])


def _read() -> list[str]:
    if not os.path.exists(MEMORY_FILE):
        return []
    try:
        with open(MEMORY_FILE, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        logging.error("Memory file is unreadable")
        return []
    items = data.get("facts") if isinstance(data, dict) else None
    return normalize_facts(items)


def _write(facts: list[str]) -> None:
    directory = os.path.dirname(MEMORY_FILE)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp = MEMORY_FILE + ".tmp"
    try:
        payload = json.dumps({"facts": facts}, ensure_ascii=False, indent=2)
        with open(tmp, "w", encoding="utf-8") as handle:
            handle.write(payload)
        os.replace(tmp, MEMORY_FILE)
    except OSError:
        logging.error("Could not save memory")
