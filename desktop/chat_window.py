"""
chat_window.py — 主聊天窗口
"""
from __future__ import annotations

import logging
import threading

from PyQt5.QtCore import Qt, pyqtSignal, QObject, QTimer
from PyQt5.QtGui import QBrush, QColor, QPainter, QRadialGradient
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QScrollArea, QLabel, QPushButton,
    QFrame, QGraphicsDropShadowEffect, QMessageBox, QSizePolicy,
)

from ai_client import (
    AIClientError,
    clear_history,
    discard_last_reply,
    get_history,
    reset_client,
    stream_ai_response,
)
from config import cfg
from settings_dialog import SettingsDialog
from tts_service import (
    SpeechSplitter,
    current_playback_gen,
    enqueue_playback,
    get_tts_audio,
    interrupt_playback,
    note_speech_generation,
    request_speech,
    restart_tts_service,
    set_playback_listener,
    start_tts_service,
)
from widgets import Composer, MessageBubble, TypingDots, WelcomeCard, avatar_text, display_name


class _Signals(QObject):
    ai_delta = pyqtSignal(int, int, str)
    sentence = pyqtSignal(int, int, str)
    ai_done = pyqtSignal(int, int, str)
    discard = pyqtSignal(int, int)
    tts_chunk = pyqtSignal(int, object, int)
    manual_ready = pyqtSignal(int, int, object)
    error = pyqtSignal(str)
    busy = pyqtSignal(bool)
    voice = pyqtSignal(str)
    playing = pyqtSignal(bool, int)


class ChatWindow(QWidget):
    def __init__(self):
        super().__init__()
        self._alive = True
        self._replying = False
        self._voice = "loading"
        self._speech_gen = 0
        self._current_bid = -1
        self._pending_synth = 0
        self._live_playback = False
        self._prefetch_full_audio = False
        self._listen_gen = 0
        self._expect_audio = False
        self._player_active = False
        self._stop_bubble_id = None
        self._manual_busy_id = None
        self._ui_seq = 0
        self._rows: list[tuple[str, MessageBubble]] = []
        self._bubble_by_id: dict[int, MessageBubble] = {}
        self._pet = None

        self._signals = _Signals(self)
        self._signals.ai_delta.connect(self._on_ai_delta)
        self._signals.sentence.connect(self._on_sentence)
        self._signals.ai_done.connect(self._on_ai_done)
        self._signals.discard.connect(self._on_discard)
        self._signals.tts_chunk.connect(self._on_tts_chunk)
        self._signals.manual_ready.connect(self._on_manual_ready)
        self._signals.error.connect(self._on_error)
        self._signals.busy.connect(self._set_busy)
        self._signals.voice.connect(self._on_voice)
        self._signals.playing.connect(self._on_playing)
        set_playback_listener(self._on_playback_event)

        self._scroll_timer = QTimer(self)
        self._scroll_timer.setSingleShot(True)
        self._scroll_timer.timeout.connect(self._scroll_bottom)

        self._build_ui()
        self._restore_history()
        self._sync_actions()

    def _build_ui(self):
        self.setWindowTitle(display_name())
        self.resize(460, 820)
        self.setMinimumSize(400, 640)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_header())
        root.addWidget(self._build_chat_area(), stretch=1)
        root.addWidget(self._build_input_area())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor("#100E16"))
        width = self.width()
        height = self.height()
        self._paint_glow(painter, width * 0.72, -10, 280, QColor(124, 106, 214, 70))
        self._paint_glow(painter, width * 0.08, height * 0.42, 240, QColor(214, 120, 156, 42))
        self._paint_glow(painter, width * 0.55, height - 20, 200, QColor(90, 70, 150, 36))
        painter.end()

    def _paint_glow(self, painter: QPainter, cx: float, cy: float, radius: float, color: QColor):
        gradient = QRadialGradient(cx, cy, radius)
        gradient.setColorAt(0.0, color)
        edge = QColor(color)
        edge.setAlpha(0)
        gradient.setColorAt(1.0, edge)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(gradient))
        painter.drawEllipse(int(cx - radius), int(cy - radius), int(radius * 2), int(radius * 2))

    def _icon_button(self, text: str, tip: str) -> QPushButton:
        button = QPushButton(text)
        button.setFixedSize(36, 36)
        button.setCursor(Qt.PointingHandCursor)
        button.setToolTip(tip)
        button.setStyleSheet(
            "QPushButton {"
            "  background: rgba(255,255,255,0.04); color: #D9D0E4;"
            "  font-size: 15px; font-weight: 600;"
            "  border: 1px solid rgba(255,255,255,0.06);"
            "  border-radius: 18px;"
            "}"
            "QPushButton:hover {"
            "  background: rgba(240, 183, 200, 0.16);"
            "  color: #FFF7FB; border-color: rgba(240, 183, 200, 0.28);"
            "}"
            "QPushButton:disabled { color: #4E4758; background: transparent; border-color: transparent; }"
        )
        return button

    def _build_header(self) -> QFrame:
        hdr = QFrame()
        hdr.setFixedHeight(78)
        hdr.setObjectName("header")
        hdr.setStyleSheet(
            "QFrame#header {"
            "  background: rgba(16, 14, 22, 0.72);"
            "  border: none;"
            "  border-bottom: 1px solid rgba(255,255,255,0.06);"
            "}"
        )

        lay = QHBoxLayout(hdr)
        lay.setContentsMargins(18, 0, 14, 0)
        lay.setSpacing(12)

        self._hdr_avatar = QLabel(avatar_text())
        self._hdr_avatar.setFixedSize(48, 48)
        self._hdr_avatar.setAlignment(Qt.AlignCenter)
        self._hdr_avatar.setStyleSheet(
            "QLabel {"
            "  background: qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            "    stop:0 #F0B7C8, stop:1 #8B7CFF);"
            "  border-radius: 24px; color: #1A1020;"
            "  font-weight: 800; font-size: 18px;"
            "}"
        )
        glow = QGraphicsDropShadowEffect()
        glow.setBlurRadius(28)
        glow.setColor(QColor(196, 150, 210, 120))
        glow.setOffset(0, 4)
        self._hdr_avatar.setGraphicsEffect(glow)

        info = QVBoxLayout()
        info.setSpacing(4)
        info.setContentsMargins(0, 14, 0, 14)
        self._hdr_name = QLabel(display_name())
        self._hdr_name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self._hdr_name.setStyleSheet(
            "color: #F7F3EE; font-size: 17px; font-weight: 700; background: transparent;"
        )
        status_row = QHBoxLayout()
        status_row.setContentsMargins(0, 0, 0, 0)
        self._status = QLabel("语音准备中")
        self._status.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        status_row.addWidget(self._status)
        status_row.addStretch()
        info.addWidget(self._hdr_name)
        info.addLayout(status_row)

        self._regen = self._icon_button("↺", "重新生成最后一条回复")
        self._regen.clicked.connect(self._regenerate)
        self._clear_btn = self._icon_button("✕", "清空这次对话")
        self._clear_btn.clicked.connect(self._clear_chat)
        settings_btn = self._icon_button("⚙", "设置")
        settings_btn.clicked.connect(self._open_settings)

        lay.addWidget(self._hdr_avatar)
        lay.addLayout(info, stretch=1)
        lay.addWidget(self._regen)
        lay.addWidget(self._clear_btn)
        lay.addWidget(settings_btn)
        return hdr

    def _build_chat_area(self) -> QScrollArea:
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet(
            "QScrollArea { border: none; background: transparent; }"
            "QScrollBar:vertical {"
            "  background: transparent; width: 8px; margin: 8px 2px;"
            "}"
            "QScrollBar::handle:vertical {"
            "  background: rgba(255,255,255,0.16); border-radius: 4px;"
            "  min-height: 36px;"
            "}"
            "QScrollBar::handle:vertical:hover { background: rgba(255,255,255,0.28); }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }"
            "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }"
        )

        self._chat_widget = QWidget()
        self._chat_widget.setStyleSheet("background: transparent;")
        self._chat_layout = QVBoxLayout(self._chat_widget)
        self._chat_layout.setContentsMargins(0, 12, 0, 8)
        self._chat_layout.setSpacing(2)
        self._chat_layout.addStretch(1)

        welcome_row = QWidget()
        welcome_row.setStyleSheet("background: transparent;")
        welcome_lay = QHBoxLayout(welcome_row)
        welcome_lay.setContentsMargins(24, 0, 24, 0)
        self._welcome = WelcomeCard()
        welcome_lay.addStretch(1)
        welcome_lay.addWidget(self._welcome)
        welcome_lay.addStretch(1)
        self._chat_layout.addWidget(welcome_row)
        self._bottom_pad = QWidget()
        self._bottom_pad.setStyleSheet("background: transparent;")
        self._bottom_pad.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        self._chat_layout.addWidget(self._bottom_pad, stretch=1)

        self._typing = TypingDots()
        self._typing.setVisible(False)
        self._chat_layout.addWidget(self._typing)
        self._scroll.setWidget(self._chat_widget)
        viewport = self._scroll.viewport()
        viewport.setObjectName("chatViewport")
        viewport.setAutoFillBackground(False)
        viewport.setStyleSheet("#chatViewport { background: transparent; }")
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._chat_widget.setAutoFillBackground(False)
        return self._scroll

    def _build_input_area(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("inputBar")
        bar.setStyleSheet(
            "QFrame#inputBar {"
            "  background: rgba(16, 14, 22, 0.88);"
            "  border: none;"
            "  border-top: 1px solid rgba(255,255,255,0.05);"
            "}"
        )

        outer = QVBoxLayout(bar)
        outer.setContentsMargins(16, 12, 16, 14)
        outer.setSpacing(8)

        row = QHBoxLayout()
        row.setSpacing(10)
        row.setAlignment(Qt.AlignBottom)

        self._composer = Composer()
        self._composer.submit.connect(self._send)

        self._btn = QPushButton("发送")
        self._btn.setFixedSize(72, 52)
        self._btn.setCursor(Qt.PointingHandCursor)
        self._btn.setStyleSheet(
            "QPushButton {"
            "  background: qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            "    stop:0 #7C6AD6, stop:1 #E08AAA);"
            "  color: #1A1020; font-weight: 700; font-size: 14px;"
            "  border-radius: 22px; border: none;"
            "}"
            "QPushButton:hover {"
            "  background: qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            "    stop:0 #8B7CFF, stop:1 #F0B7C8);"
            "}"
            "QPushButton:pressed { color: #1A1020; }"
            "QPushButton:disabled {"
            "  background: rgba(255, 255, 255, 0.06);"
            "  color: #6E6578;"
            "}"
        )
        self._btn.clicked.connect(self._send)

        row.addWidget(self._composer, stretch=1)
        row.addWidget(self._btn)

        self._hint = QLabel("Enter 发送   ·   Shift + Enter 换行")
        self._hint.setStyleSheet(
            "color: #8E869C; font-size: 11px; background: transparent; padding-left: 8px;"
        )

        outer.addLayout(row)
        outer.addWidget(self._hint)
        return bar

    def _restore_history(self):
        history = get_history()
        for item in history:
            kind = "user" if item["role"] == "user" else "ai"
            bubble = self._add_msg(item["content"], kind=kind, animate=False)
            if kind == "ai":
                bubble.mark_text_final()
        self._sync_welcome()
        self._refresh_play_buttons()
        self._schedule_scroll()

    def _sync_welcome(self):
        empty = not self._rows
        self._welcome.setVisible(empty)
        self._welcome.parentWidget().setVisible(empty)
        self._bottom_pad.setVisible(empty)
        if empty:
            self._welcome.refresh()

    def _bubble_width(self) -> int:
        viewport = self._scroll.viewport().width() if self._scroll.viewport() else self.width()
        base = viewport if viewport > 80 else self.width()
        return max(180, base - 140)

    def _add_msg(self, text: str, kind: str, animate: bool = True, bid: int | None = None) -> MessageBubble:
        bubble = MessageBubble(text, kind=kind, animate=animate)
        if bid is None:
            self._ui_seq -= 1
            bid = self._ui_seq
        bubble.bid = bid
        self._bubble_by_id[bid] = bubble
        bubble.set_bubble_width(self._bubble_width())
        bubble.content_resized.connect(self._schedule_scroll)
        bubble.play_clicked.connect(self._on_play_clicked)
        index = self._chat_layout.indexOf(self._typing)
        self._chat_layout.insertWidget(index, bubble)
        self._rows.append((kind, bubble))
        self._relayout_groups()
        self._sync_welcome()
        self._schedule_scroll()
        return bubble

    def _remove_bubble(self, bubble: MessageBubble):
        bubble.hide()
        self._chat_layout.removeWidget(bubble)
        self._rows = [(kind, item) for kind, item in self._rows if item is not bubble]
        self._bubble_by_id = {
            key: item for key, item in self._bubble_by_id.items() if item is not bubble
        }
        bubble.deleteLater()
        self._relayout_groups()
        self._sync_welcome()

    def _relayout_groups(self):
        previous = None
        for kind, bubble in self._rows:
            bubble.set_continued(previous == kind and kind != "error")
            previous = kind

    def _remove_trailing(self, kind: str):
        while self._rows and self._rows[-1][0] == kind:
            self._remove_bubble(self._rows[-1][1])

    def _last_content_row(self):
        for kind, bubble in reversed(self._rows):
            if kind != "error":
                return kind, bubble
        return None

    def resizeEvent(self, event):
        super().resizeEvent(event)
        width = self._bubble_width()
        for _, bubble in self._rows:
            bubble.set_bubble_width(width)

    def _schedule_scroll(self):
        self._scroll_timer.start(40)

    def _scroll_bottom(self):
        bar = self._scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _apply_status(self):
        if self._player_active:
            text, color = "正在说", "#F3B4D0"
        elif self._replying:
            text, color = "正在写", "#F0C27A"
        elif self._voice == "loading":
            text, color = "语音准备中", "#F0C27A"
        elif self._voice == "ready":
            text = "在线 · 日语" if cfg.TTS_SPEAK_JAPANESE else "在线"
            color = "#8EE0C2"
        else:
            text, color = "文字模式", "#C9C0D4"
        self._status.setText(text)
        self._status.setStyleSheet(
            f"color: {color}; font-size: 11px; font-weight: 600;"
            "background: rgba(255,255,255,0.06);"
            "border-radius: 9px; padding: 2px 8px;"
        )

    def _on_voice(self, state: str):
        previous = self._voice
        self._voice = state
        self._apply_status()
        if previous != "ready" and state == "ready":
            self._retry_current_speech()

    def _set_busy(self, busy: bool):
        self._replying = busy
        self._composer.setEnabled(not busy)
        self._btn.setEnabled(not busy)
        if busy:
            self._typing.start()
            self._hint.setText("正在写回复…")
            self._schedule_scroll()
        else:
            self._typing.stop()
            self._hint.setText("Enter 发送   ·   Shift + Enter 换行")
        self._apply_status()
        self._sync_actions()

    def _sync_actions(self):
        self._regen.setEnabled(self._can_regen())
        self._clear_btn.setEnabled(not self._replying)

    def _can_regen(self) -> bool:
        if self._replying:
            return False
        last = self._last_content_row()
        if last is None:
            return False
        kind, _bubble = last
        if kind == "user":
            return True
        if kind != "ai":
            return False
        history = get_history()
        return bool(history) and history[-1]["role"] == "assistant"

    def _open_settings(self):
        snapshot = (cfg.SOVITS_URL, cfg.SOVITS_WEIGHTS, cfg.GPT_WEIGHTS)
        dialog = SettingsDialog(self)
        if not dialog.exec_():
            return
        reset_client()
        self._refresh_ui()
        current = (cfg.SOVITS_URL, cfg.SOVITS_WEIGHTS, cfg.GPT_WEIGHTS)
        if current != snapshot:
            threading.Thread(target=self._reload_tts, daemon=True).start()

    def _refresh_ui(self):
        self.setWindowTitle(display_name())
        self._hdr_avatar.setText(avatar_text())
        self._hdr_name.setText(display_name())
        self._welcome.refresh()
        self._typing.set_avatar(cfg.AI_NAME)
        for kind, bubble in self._rows:
            if kind != "user":
                bubble.set_avatar(cfg.AI_NAME)
        self._refresh_play_buttons()
        self._apply_status()

    def init_tts(self):
        """后台拉起语音引擎，不阻塞窗口，也不改界面控件。"""
        self._signals.voice.emit("loading")
        ok = start_tts_service()
        self._signals.voice.emit("ready" if ok else "text_only")

    def _reload_tts(self):
        self._signals.voice.emit("loading")
        ok = restart_tts_service()
        self._signals.voice.emit("ready" if ok else "text_only")

    def _send(self):
        text = self._composer.text().strip()
        if not text or self._replying:
            return
        self._composer.clear()
        self._begin_turn(text, echo_user=True)

    def _begin_turn(self, text: str, echo_user: bool):
        self._replying = True
        self._set_busy(True)
        if echo_user:
            self._add_msg(text, kind="user", animate=True)
        self._speech_gen += 1
        gen = self._speech_gen
        self._pending_synth = 0
        self._manual_busy_id = None
        self._live_playback = bool(cfg.TTS_AUTOPLAY)
        self._prefetch_full_audio = not self._live_playback
        self._player_active = False
        self._stop_bubble_id = None
        self._listen_gen = interrupt_playback()
        self._expect_audio = self._live_playback
        note_speech_generation(gen)
        thread = threading.Thread(
            target=self._worker,
            args=(text, gen, self._live_playback),
            daemon=True,
        )
        thread.start()

    def _worker(self, text: str, gen: int, autoplay: bool):
        parts: list[str] = []
        splitter = SpeechSplitter()
        try:
            for delta in stream_ai_response(text):
                parts.append(delta)
                self._signals.ai_delta.emit(gen, gen, delta)
                if autoplay:
                    for sentence in splitter.push(delta):
                        self._signals.sentence.emit(gen, gen, sentence)
            if autoplay:
                for sentence in splitter.flush():
                    self._signals.sentence.emit(gen, gen, sentence)
            self._signals.ai_done.emit(gen, gen, "".join(parts).strip())
        except AIClientError as exc:
            self._signals.discard.emit(gen, gen)
            self._signals.error.emit(exc.user_message)
        except Exception:
            logging.exception("Unexpected worker failure")
            self._signals.discard.emit(gen, gen)
            self._signals.error.emit("出错了，请再试一次。")
        finally:
            self._signals.busy.emit(False)

    def _on_ai_delta(self, bid: int, gen: int, delta: str):
        if not self._alive or gen != self._speech_gen:
            return
        self._typing.stop()
        bubble = self._bubble_by_id.get(bid)
        if bubble is None:
            self._remove_trailing("error")
            bubble = self._add_msg(delta, kind="ai", animate=True, bid=bid)
            self._current_bid = bid
        else:
            bubble.append_text(delta)

    def _on_sentence(self, bid: int, gen: int, text: str):
        if not self._alive or gen != self._speech_gen:
            return

        def deliver(wav, g=gen, b=bid):
            self._signals.tts_chunk.emit(b, wav or b"", g)

        if request_speech(gen, text, deliver):
            self._pending_synth += 1
            self._refresh_play_buttons()

    def _on_ai_done(self, bid: int, gen: int, text: str):
        if not self._alive or gen != self._speech_gen:
            return
        bubble = self._bubble_by_id.get(bid)
        if bubble is None and text:
            bubble = self._add_msg(text, kind="ai", animate=True, bid=bid)
            self._current_bid = bid
        if bubble is not None:
            bubble.set_text(text)
            bubble.mark_text_final()
        if bubble is not None and self._prefetch_full_audio:

            def deliver(wav, g=gen, b=bid):
                self._signals.tts_chunk.emit(b, wav or b"", g)

            if request_speech(gen, text, deliver):
                self._pending_synth += 1
        self._refresh_play_buttons()

    def _on_discard(self, bid: int, gen: int):
        if not self._alive or gen != self._speech_gen:
            return
        bubble = self._bubble_by_id.get(bid)
        if bubble is not None:
            self._remove_bubble(bubble)

    def _on_error(self, text: str):
        if not self._alive:
            return
        self._add_msg(text, kind="error", animate=True)

    def _on_tts_chunk(self, bid: int, wav: object, gen: int):
        if not self._alive or gen != self._speech_gen:
            return
        self._pending_synth = max(0, self._pending_synth - 1)
        bubble = self._bubble_by_id.get(bid)
        if bubble is not None and wav:
            bubble.add_audio(wav)
            if self._live_playback and self._listen_gen == current_playback_gen():
                enqueue_playback(self._listen_gen, wav)
                self._stop_bubble_id = bid
        self._refresh_play_buttons()

    def _retry_current_speech(self):
        bubble = self._bubble_by_id.get(self._current_bid)
        if bubble is None or bubble.audio_chunks or not bubble.text_final:
            return
        if not self._live_playback or self._pending_synth > 0:
            return
        gen = self._speech_gen

        def deliver(wav, g=gen, b=bubble.bid):
            self._signals.tts_chunk.emit(b, wav or b"", g)

        if request_speech(gen, bubble.full_text, deliver):
            self._pending_synth += 1
            self._refresh_play_buttons()

    def _on_playback_event(self, playing: bool, gen: int):
        self._signals.playing.emit(playing, gen)

    def _on_playing(self, playing: bool, gen: int):
        if not self._alive or gen != self._listen_gen:
            return
        if playing:
            self._player_active = True
            self._expect_audio = False
        elif self._expect_audio:
            return
        else:
            self._player_active = False
            if self._pending_synth == 0 or not self._live_playback:
                self._stop_bubble_id = None
        self._apply_status()
        self._refresh_play_buttons()
        if self._pet is not None:
            self._pet.set_speaking(self._player_active)

    def _stop_speaking(self):
        self._live_playback = False
        self._expect_audio = False
        self._player_active = False
        self._stop_bubble_id = None
        self._listen_gen = interrupt_playback()
        self._apply_status()
        self._refresh_play_buttons()
        if self._pet is not None:
            self._pet.set_speaking(False)

    def _is_stop_target(self, bubble: MessageBubble) -> bool:
        if bubble.bid == self._stop_bubble_id and (
            self._player_active or self._expect_audio or self._pending_synth > 0
        ):
            return True
        return (
            bubble.bid == self._current_bid
            and self._live_playback
            and self._pending_synth > 0
        )

    def _refresh_play_buttons(self):
        for kind, bubble in self._rows:
            if kind != "ai":
                continue
            if self._is_stop_target(bubble):
                bubble.show_stop()
            elif bubble.bid == self._manual_busy_id or (
                bubble.bid == self._current_bid
                and self._pending_synth > 0
                and not bubble.audio_chunks
                and not self._live_playback
            ):
                bubble.show_busy()
            else:
                bubble.show_play(bool(bubble.audio_chunks or bubble.text_final))

    def _on_play_clicked(self, bubble: MessageBubble):
        if self._is_stop_target(bubble):
            self._stop_speaking()
            return
        if bubble.audio_chunks:
            self._replay(bubble)
            return
        if bubble.text_final:
            self._manual_synth(bubble)

    def _replay(self, bubble: MessageBubble):
        self._live_playback = False
        self._player_active = False
        self._expect_audio = True
        self._listen_gen = interrupt_playback()
        self._stop_bubble_id = bubble.bid
        for chunk in list(bubble.audio_chunks):
            enqueue_playback(self._listen_gen, chunk)
        self._refresh_play_buttons()

    def _manual_synth(self, bubble: MessageBubble):
        token = self._speech_gen
        self._manual_busy_id = bubble.bid
        self._refresh_play_buttons()
        text = bubble.full_text

        def work():
            wav = get_tts_audio(text)
            self._signals.manual_ready.emit(bubble.bid, token, wav or b"")

        threading.Thread(target=work, daemon=True).start()

    def _on_manual_ready(self, bid: int, token: int, wav: object):
        if not self._alive:
            return
        if self._manual_busy_id == bid:
            self._manual_busy_id = None
        bubble = self._bubble_by_id.get(bid)
        if bubble is not None and wav:
            bubble.add_audio(wav)
            if token == self._speech_gen:
                self._replay(bubble)
                return
        self._refresh_play_buttons()

    def _regenerate(self):
        if not self._can_regen():
            return
        last = self._last_content_row()
        if last is None:
            return
        kind, bubble = last
        if kind == "user":
            self._remove_trailing("error")
            self._begin_turn(bubble.full_text, echo_user=False)
            return
        history = get_history()
        saved = history[-1]["content"] if history and history[-1]["role"] == "assistant" else None
        if saved is not None and saved == bubble.full_text:
            text = discard_last_reply()
            if not text:
                return
            self._remove_bubble(bubble)
            self._begin_turn(text, echo_user=False)
            return
        self._remove_bubble(bubble)
        self._remove_trailing("error")
        previous = self._last_content_row()
        if previous and previous[0] == "user":
            self._begin_turn(previous[1].full_text, echo_user=False)

    def _clear_chat(self):
        if self._replying:
            return
        box = QMessageBox(self)
        box.setWindowTitle("清空对话")
        box.setText("清空后，这次聊天记录会从本机删除。已经记下的事会保留。")
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.button(QMessageBox.Yes).setText("清空")
        box.button(QMessageBox.No).setText("取消")
        box.setDefaultButton(QMessageBox.No)
        if box.exec_() != QMessageBox.Yes:
            return
        clear_history()
        note_speech_generation(-1)
        self._live_playback = False
        self._expect_audio = False
        self._player_active = False
        self._stop_bubble_id = None
        self._listen_gen = interrupt_playback()
        for _, bubble in list(self._rows):
            self._remove_bubble(bubble)
        self._bubble_by_id.clear()
        self._current_bid = -1
        self._pending_synth = 0
        self._sync_welcome()
        self._refresh_play_buttons()
        self._sync_actions()

    def bind_pet(self, pet) -> None:
        self._pet = pet

    def closeEvent(self, event):
        self._alive = False
        self._live_playback = False
        note_speech_generation(-1)
        self._listen_gen = interrupt_playback()
        if self._pet is not None:
            self._pet.close()
        super().closeEvent(event)
