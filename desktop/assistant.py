"""
assistant.py — HER 入口
"""
from __future__ import annotations

import logging
import sys
import threading
from logging.handlers import RotatingFileHandler

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QFont, QFontDatabase, QPalette
from PyQt5.QtWidgets import QApplication

from config import LOG_FILE, VERSION, cfg, is_unconfigured_api_key
from chat_window import ChatWindow
from pet_window import CompanionPet
from tts_service import interrupt_playback, stop_tts_service
from settings_dialog import SettingsDialog


def setup_logging() -> None:
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.handlers.clear()
    try:
        file_handler = RotatingFileHandler(
            LOG_FILE, maxBytes=1_000_000, backupCount=2, encoding="utf-8"
        )
    except OSError:
        file_handler = logging.StreamHandler()
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)
    logging.getLogger("openai").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def apply_palette(app: QApplication) -> None:
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor("#100E16"))
    palette.setColor(QPalette.WindowText, QColor("#F6F1EA"))
    palette.setColor(QPalette.Base, QColor("#1A1722"))
    palette.setColor(QPalette.AlternateBase, QColor("#14121A"))
    palette.setColor(QPalette.Text, QColor("#F6F1EA"))
    palette.setColor(QPalette.Button, QColor("#221E2A"))
    palette.setColor(QPalette.ButtonText, QColor("#F6F1EA"))
    palette.setColor(QPalette.Highlight, QColor("#7C6AD6"))
    palette.setColor(QPalette.HighlightedText, QColor("#FFFFFF"))
    palette.setColor(QPalette.ToolTipBase, QColor("#1C1824"))
    palette.setColor(QPalette.ToolTipText, QColor("#F6F1EA"))
    app.setPalette(palette)


def ensure_api_key() -> None:
    if not is_unconfigured_api_key(cfg.DEEPSEEK_API_KEY):
        return
    cfg.create_default_env()
    dialog = SettingsDialog()
    if not dialog.exec_():
        raise SystemExit(0)
    if is_unconfigured_api_key(cfg.DEEPSEEK_API_KEY):
        raise SystemExit(0)


if __name__ == "__main__":
    setup_logging()
    logging.info("HER %s started", VERSION)

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    if hasattr(Qt, "HighDpiScaleFactorRoundingPolicy"):
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    apply_palette(app)

    preferred = ["Microsoft YaHei UI", "Segoe UI", "PingFang SC"]
    families = QFontDatabase().families()
    chosen = next((family for family in preferred if family in families), "")
    if chosen:
        app.setFont(QFont(chosen, 10))

    ensure_api_key()

    window = ChatWindow()
    pet = CompanionPet()
    pet.bind_chat(window)
    window.bind_pet(pet)
    window.show()
    if pet._pix:
        pet.place_beside(window)
        pet.show()
    threading.Thread(target=window.init_tts, daemon=True).start()

    code = app.exec_()
    interrupt_playback()
    stop_tts_service()
    logging.info("HER stopped")
    sys.exit(code)
