"""
tts_service.py — GPT-SoVITS 进程、语音合成与播放
"""
from __future__ import annotations

import io
import logging
import os
import queue
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import wave
from collections.abc import Callable
from urllib.parse import urlparse

import requests

from config import APP_DIR, cfg

if sys.platform == "win32":
    import winsound

# 括号 / 星号里的动作描述，聊天里保留，朗读前去掉
_STAGE_DIR_RE = re.compile(
    r"[（(\【\[].*?[）)\]】]"
    r"|\*[^*]+\*"
)
_SPEAK_TABLE = str.maketrans({
    "…": "。",
    "—": "，",
    "–": "，",
    "~": "。",
    "～": "。",
    "“": "",
    "”": "",
    "‘": "",
    "’": "",
    '"': "",
    "'": "",
    "*": "",
    "#": "",
})

_tts_proc: subprocess.Popen | None = None
_tts_log = None
_state_lock = threading.Lock()
_play_gen = 0
_keep_gen = 0
_listener: Callable[[bool, int], None] | None = None
_listener_lock = threading.Lock()
_play_start_lock = threading.Lock()
_workers_started = False
_worker_lock = threading.Lock()
_synth_q: queue.Queue = queue.Queue()
_play_q: queue.Queue = queue.Queue()


def strip_stage_directions(text: str) -> str:
    cleaned = _STAGE_DIR_RE.sub("", text or "")
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def _keep_spoken_char(char: str) -> bool:
    """丢掉表情符号，保留中文和日语假名。"""
    code = ord(char)
    if 0x3040 <= code <= 0x30FF or 0x31F0 <= code <= 0x31FF:
        return True
    if 0xFF66 <= code <= 0xFF9D:
        return True
    try:
        char.encode("gbk")
    except UnicodeEncodeError:
        return False
    return True


def to_speakable_text(text: str) -> str:
    """去掉动作描写和读不出来的字符，避免语音把问号念出来。"""
    cleaned = strip_stage_directions(text).translate(_SPEAK_TABLE)
    kept: list[str] = []
    for char in cleaned:
        if char.isspace():
            kept.append(" ")
            continue
        if not _keep_spoken_char(char):
            continue
        kept.append(char)
    return re.sub(r"\s{2,}", " ", "".join(kept)).strip()


_OPEN_STAGE = {"（": "）", "(": ")", "【": "】", "[": "]"}
_CLOSE_STAGE = {closer: opener for opener, closer in _OPEN_STAGE.items()}


def _sentence_end(buf: str) -> int | None:
    """返回句末后一个位置。括号和星号里的标点不算断句。"""
    depth = 0
    starred = False
    for index, char in enumerate(buf):
        if char == "*" and depth == 0:
            starred = not starred
            continue
        if starred:
            continue
        if char in _OPEN_STAGE:
            depth += 1
            continue
        if char in _CLOSE_STAGE and depth:
            depth -= 1
            continue
        if depth == 0 and char in "。！？!?\n":
            return index + 1
    return None


class SpeechSplitter:
    """把流式文本切成适合朗读的句子，太短的先并到下一句。"""

    def __init__(self, min_chars: int = 4):
        self._min_chars = min_chars
        self._buf = ""
        self._hold = ""

    def push(self, delta: str) -> list[str]:
        self._buf += delta or ""
        ready: list[str] = []
        while True:
            end = _sentence_end(self._buf)
            if end is None:
                break
            piece = self._buf[:end]
            self._buf = self._buf[end:]
            self._hold += piece
            spoken = to_speakable_text(self._hold)
            if spoken and len(spoken) >= self._min_chars:
                ready.append(self._hold.strip())
                self._hold = ""
        return ready

    def flush(self) -> list[str]:
        self._hold += self._buf
        self._buf = ""
        text = self._hold.strip()
        self._hold = ""
        if to_speakable_text(text):
            return [text]
        return []


def parse_tts_endpoint(url: str | None) -> tuple[str, int, str]:
    raw = (url or "").strip() or "http://127.0.0.1:9880"
    if "://" not in raw:
        raw = "http://" + raw
    try:
        parsed = urlparse(raw)
    except ValueError:
        raw = "http://127.0.0.1:9880"
        parsed = urlparse(raw)
    host = parsed.hostname or "127.0.0.1"
    if host in {"0.0.0.0", "::"}:
        host = "127.0.0.1"
    if parsed.port is not None:
        port = parsed.port
    else:
        port = 443 if parsed.scheme == "https" else 80
    return host, port, raw


def tts_synthesize_url(url: str | None = None) -> str:
    _, _, base = parse_tts_endpoint(url if url is not None else cfg.SOVITS_URL)
    trimmed = base.rstrip("/")
    if trimmed.endswith("/tts"):
        return trimmed
    return trimmed + "/tts"


def _weight_file(tts_dir: str, path: str) -> str | None:
    text = (path or "").strip()
    if not text:
        return None
    full = text if os.path.isabs(text) else os.path.join(tts_dir, text)
    if not os.path.isfile(full):
        return None
    return full.replace("\\", "/")


def _use_half_precision() -> bool:
    try:
        output = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            text=True,
            timeout=5,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    name = output.splitlines()[0].strip() if output.strip() else ""
    upper = name.upper()
    if any(token in upper for token in ("P40", "P10")):
        return False
    if any(token in name for token in ("1060", "1070", "1080")):
        return False
    if "16" in name and "V100" not in upper:
        return False
    return True


def _write_v2_config(tts_dir: str, sovits_path: str, gpt_path: str) -> str:
    half = _use_half_precision()
    device = "cuda" if half or _nvidia_present() else "cpu"
    body = "\n".join([
        "version: v2",
        "custom:",
        "  bert_base_path: GPT_SoVITS/pretrained_models/chinese-roberta-wwm-ext-large",
        "  cnhuhbert_base_path: GPT_SoVITS/pretrained_models/chinese-hubert-base",
        f"  device: {device}",
        f"  is_half: {'true' if half else 'false'}",
        f"  t2s_weights_path: \"{gpt_path}\"",
        "  version: v2",
        f"  vits_weights_path: \"{sovits_path}\"",
        "",
    ])
    folder = os.path.join(tts_dir, "GPT_SoVITS", "configs")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "tts_infer.her.yaml")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(body)
    return path


def _nvidia_present() -> bool:
    try:
        subprocess.check_output(
            ["nvidia-smi", "-L"],
            timeout=5,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return True


def _v2_api_ready() -> bool:
    _, _, base = parse_tts_endpoint(cfg.SOVITS_URL)
    try:
        response = requests.get(base.rstrip("/") + "/openapi.json", timeout=1)
    except requests.RequestException:
        return False
    return response.status_code == 200 and "/tts" in response.text


def tts_port_open() -> bool:
    host, port, _ = parse_tts_endpoint(cfg.SOVITS_URL)
    try:
        with socket.create_connection((host, port), timeout=1):
            return True
    except OSError:
        return False


def _wait_until_ready(seconds: float) -> bool:
    deadline = time.time() + seconds
    while time.time() < deadline:
        if _v2_api_ready():
            return True
        if _tts_proc is not None and _tts_proc.poll() is not None:
            logging.error("TTS process exited with code %s", _tts_proc.returncode)
            return False
        time.sleep(1)
    logging.warning("TTS startup timed out")
    return _v2_api_ready()


def start_tts_service() -> bool:
    global _tts_proc, _tts_log
    if tts_port_open():
        if _v2_api_ready():
            logging.info("TTS v2 already running")
            return True
        logging.error("Port is open, but it is not the GPT-SoVITS v2 API")
        return False

    tts_dir = os.path.join(APP_DIR, "GPT-SoVITS")
    if not os.path.isdir(tts_dir):
        logging.warning("GPT-SoVITS not found — text-only mode")
        return False

    python_exe = os.path.join(tts_dir, "runtime", "python.exe")
    api_script = os.path.join(tts_dir, "api_v2.py")
    if not os.path.exists(python_exe) or not os.path.exists(api_script):
        logging.warning("TTS v2 runtime missing — text-only mode")
        return False

    sovits_path = _weight_file(tts_dir, cfg.SOVITS_WEIGHTS)
    gpt_path = _weight_file(tts_dir, cfg.GPT_WEIGHTS)
    if sovits_path is None or gpt_path is None:
        logging.error(
            "v2 weights missing. SoVITS=%s GPT=%s",
            cfg.SOVITS_WEIGHTS,
            cfg.GPT_WEIGHTS,
        )
        return False

    host, port, _ = parse_tts_endpoint(cfg.SOVITS_URL)
    config_path = _write_v2_config(tts_dir, sovits_path, gpt_path)
    try:
        _tts_log = open(os.path.join(APP_DIR, "tts.log"), "a", encoding="utf-8")
        kwargs = {}
        if sys.platform == "win32":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        _tts_proc = subprocess.Popen(
            [python_exe, api_script, "-a", host, "-p", str(port), "-c", config_path],
            cwd=tts_dir,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            stdout=_tts_log,
            stderr=subprocess.STDOUT,
            **kwargs,
        )
    except Exception as exc:
        logging.error("Failed to start TTS: %s", type(exc).__name__)
        if _tts_log is not None:
            _tts_log.close()
            _tts_log = None
        _tts_proc = None
        return False

    ready = _wait_until_ready(180)
    if ready:
        logging.info("TTS v2 ready")
    return ready


def stop_tts_service() -> None:
    global _tts_proc, _tts_log
    proc = _tts_proc
    _tts_proc = None
    if proc is not None:
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
        logging.info("TTS service stopped")
    if _tts_log is not None:
        try:
            _tts_log.close()
        except OSError:
            pass
        _tts_log = None


def restart_tts_service() -> bool:
    if _tts_proc is None and tts_port_open():
        logging.warning("TTS port is used by another process; weights stay unchanged")
        return True
    stop_tts_service()
    return start_tts_service()


def get_tts_audio(text: str) -> bytes | None:
    spoken = to_speakable_text(text)
    if not spoken:
        return None
    text_lang = (cfg.TEXT_LANGUAGE or "zh").strip()
    if cfg.TTS_SPEAK_JAPANESE:
        from ai_client import AIClientError, translate_for_speech

        try:
            spoken = to_speakable_text(translate_for_speech(spoken))
        except AIClientError:
            logging.error("Could not translate the line into Japanese")
            return None
        if not spoken:
            return None
        text_lang = "ja"
    ref_audio = (cfg.REFER_WAV_PATH or "").strip().replace("\\", "/")
    payload = {
        "text": spoken,
        "text_lang": text_lang,
        "ref_audio_path": ref_audio,
        "prompt_text": cfg.PROMPT_TEXT,
        "prompt_lang": (cfg.PROMPT_LANGUAGE or "zh").strip(),
        "text_split_method": "cut0",
        "media_type": "wav",
        "streaming_mode": False,
    }
    try:
        response = requests.post(tts_synthesize_url(), json=payload, timeout=(5, 180))
    except requests.RequestException as exc:
        logging.error("TTS error: %s", type(exc).__name__)
        return None
    content_type = response.headers.get("content-type", "")
    if response.status_code == 200 and (
        content_type.startswith("audio") or response.content[:4] == b"RIFF"
    ):
        logging.info("TTS OK, bytes=%s", len(response.content))
        return response.content
    detail = response.content[:300].decode("utf-8", errors="replace")
    logging.error("TTS failed: status=%s body=%s", response.status_code, detail)
    return None


def note_speech_generation(gen: int) -> None:
    """新的一轮回复开始时丢掉还没合成的旧句子。"""
    global _keep_gen
    with _state_lock:
        _keep_gen = gen
    _drain(_synth_q)


def _speech_gen_ok(gen: int) -> bool:
    with _state_lock:
        return gen == _keep_gen


def current_playback_gen() -> int:
    with _state_lock:
        return _play_gen


def set_playback_listener(fn: Callable[[bool, int], None] | None) -> None:
    global _listener
    with _listener_lock:
        _listener = fn


def _notify(playing: bool) -> None:
    gen = current_playback_gen()
    with _listener_lock:
        fn = _listener
    if fn is None:
        return
    try:
        fn(playing, gen)
    except Exception:
        logging.exception("Playback listener failed")


def _drain(target: queue.Queue) -> None:
    try:
        while True:
            target.get_nowait()
    except queue.Empty:
        return


def _ensure_workers() -> None:
    global _workers_started
    with _worker_lock:
        if _workers_started:
            return
        _workers_started = True
        threading.Thread(target=_synth_loop, name="tts-synth", daemon=True).start()
        threading.Thread(target=_play_loop, name="tts-play", daemon=True).start()


def request_speech(gen: int, text: str, callback: Callable[[bytes | None], None]) -> bool:
    if not to_speakable_text(text):
        return False
    _ensure_workers()
    _synth_q.put((gen, text, callback))
    return True


def _synth_loop() -> None:
    while True:
        gen, text, callback = _synth_q.get()
        wav = None
        try:
            if _speech_gen_ok(gen):
                wav = get_tts_audio(text)
                if not _speech_gen_ok(gen):
                    wav = None
        except Exception:
            logging.exception("TTS synth crashed")
            wav = None
        try:
            callback(wav)
        except Exception:
            logging.exception("TTS callback failed")


def interrupt_playback() -> int:
    global _play_gen
    with _play_start_lock:
        with _state_lock:
            _play_gen += 1
            gen = _play_gen
        if sys.platform == "win32":
            winsound.PlaySound(None, winsound.SND_PURGE)
    _drain(_play_q)
    _notify(False)
    return gen


def enqueue_playback(gen: int, wav: bytes) -> None:
    if not wav or gen != current_playback_gen():
        return
    _ensure_workers()
    _play_q.put((gen, wav))


def wav_duration_seconds(data: bytes) -> float:
    try:
        with wave.open(io.BytesIO(data), "rb") as handle:
            rate = handle.getframerate()
            frames = handle.getnframes()
        if rate <= 0:
            return 1.0
        return frames / float(rate)
    except (wave.Error, EOFError):
        return 1.0


def _remove_file(path: str) -> None:
    for _ in range(3):
        try:
            os.remove(path)
            return
        except OSError:
            time.sleep(0.05)


def _play_wav_bytes(wav: bytes, gen: int) -> None:
    if sys.platform != "win32" or gen != current_playback_gen():
        return
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as handle:
        handle.write(wav)
        path = handle.name
    try:
        with _play_start_lock:
            if gen != current_playback_gen():
                return
            winsound.PlaySound(
                path,
                winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
            )
        deadline = time.time() + wav_duration_seconds(wav) + 0.08
        while time.time() < deadline:
            if gen != current_playback_gen():
                return
            time.sleep(0.05)
    finally:
        _remove_file(path)


def _play_loop() -> None:
    while True:
        gen, wav = _play_q.get()
        if gen != current_playback_gen():
            continue
        _notify(True)
        try:
            _play_wav_bytes(wav, gen)
        except Exception:
            logging.exception("Playback failed")
        if gen == current_playback_gen() and _play_q.empty():
            _notify(False)
