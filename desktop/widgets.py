"""
widgets.py — 可复用 UI 组件（消息气泡、输入框、打字动画）
"""
from __future__ import annotations

from PyQt5.QtCore import Qt, QTimer, QPropertyAnimation, QEasingCurve, pyqtSignal, QAbstractAnimation, QSize
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
    QGraphicsDropShadowEffect, QPlainTextEdit, QWidget,
)

from config import cfg


def display_name(name: str | None = None) -> str:
    source = cfg.AI_NAME if name is None else name
    text = (source or "").strip()
    return text or "伴侣"


def avatar_text(name: str | None = None, is_user: bool = False) -> str:
    if is_user:
        return "我"
    text = display_name(name)
    return text[0]


def _avatar_style(is_user: bool) -> str:
    if is_user:
        gradient = "stop:0 #8B7CFF, stop:1 #E58AB4"
    else:
        gradient = "stop:0 #F0B7C8, stop:1 #8B7CFF"
    return (
        "QLabel {"
        f"  background: qlineargradient(x1:0,y1:0,x2:1,y2:1,{gradient});"
        "  border-radius: 18px; color: #1A1020;"
        "  font-weight: 700; font-size: 13px;"
        "}"
    )


class BubbleText(QLabel):
    """按宽度折行，并把高度交给布局，避免长句叠在一起。"""

    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setWordWrap(True)
        self.setTextFormat(Qt.PlainText)
        self._width = 320

    def set_wrap_width(self, width: int):
        self._width = max(160, int(width))
        self.setMaximumWidth(self._width)
        self.updateGeometry()

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        flags = int(Qt.TextWordWrap | Qt.AlignLeft)
        text_height = self.fontMetrics().boundingRect(
            0, 0, max(1, width - 32), 10000, flags, self.text() or " "
        ).height()
        return text_height + 32

    def sizeHint(self):
        return QSize(self._width, self.heightForWidth(self._width))

    def minimumSizeHint(self):
        return self.sizeHint()


class Composer(QPlainTextEdit):
    """Enter 发送，Shift+Enter 换行。"""

    submit = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setPlaceholderText("说点什么…")
        self.setFixedHeight(52)
        self.setTabChangesFocus(True)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.NoFrame)
        self.setStyleSheet(
            "QPlainTextEdit {"
            "  background: rgba(255, 255, 255, 0.05);"
            "  color: #F6F1EA;"
            "  border: 1px solid rgba(255, 255, 255, 0.08);"
            "  border-radius: 22px;"
            "  padding: 14px 18px; font-size: 15px;"
            "  selection-background-color: #7C6AD6;"
            "}"
            "QPlainTextEdit:focus {"
            "  border-color: rgba(196, 168, 255, 0.7);"
            "  background: rgba(255, 255, 255, 0.07);"
            "}"
        )
        self.textChanged.connect(self._fit_height)
        self.setToolTip("Enter 发送，Shift+Enter 换行")

    def text(self) -> str:
        return self.toPlainText()

    def keyPressEvent(self, event):
        enter = event.key() in (Qt.Key_Return, Qt.Key_Enter)
        if enter and event.modifiers() & Qt.ShiftModifier:
            super().keyPressEvent(event)
            return
        if enter and not (event.modifiers() & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)):
            event.accept()
            self.submit.emit()
            return
        super().keyPressEvent(event)

    def _fit_height(self):
        height = int(self.document().size().height()) + 20
        self.setFixedHeight(max(52, min(132, height)))


class MessageBubble(QFrame):
    play_clicked = pyqtSignal(object)
    content_resized = pyqtSignal()

    def __init__(self, text: str, kind: str = "ai", animate: bool = True, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.full_text = text
        self.audio_chunks: list[bytes] = []
        self.text_final = kind != "ai"
        self.bid = -1
        self._continued = False

        self._slide_in = QPropertyAnimation(self, b"maximumHeight")
        self._slide_in.setDuration(280)
        self._slide_in.setStartValue(0)
        self._slide_in.setEndValue(180)
        self._slide_in.setEasingCurve(QEasingCurve.OutCubic)
        self._slide_in.finished.connect(self._on_slide_finished)
        if animate:
            self.setMaximumHeight(0)
        else:
            self.setMaximumHeight(16777215)

        self.setStyleSheet("MessageBubble { background: transparent; border: none; }")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 8, 18, 2)
        outer.setSpacing(6)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)

        is_user = kind == "user"
        self._avatar = QLabel(avatar_text(is_user=is_user))
        self._avatar.setFixedSize(36, 36)
        self._avatar.setAlignment(Qt.AlignCenter)
        self._avatar.setStyleSheet(_avatar_style(is_user))

        self._label = BubbleText(text)
        self._label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        font = self._label.font()
        font.setPixelSize(15)
        self._label.setFont(font)
        self._apply_bubble_style(kind)

        if is_user:
            row.addStretch()
            row.addWidget(self._label, alignment=Qt.AlignTop)
            row.addWidget(self._avatar, alignment=Qt.AlignTop)
        else:
            row.addWidget(self._avatar, alignment=Qt.AlignTop)
            row.addWidget(self._label, alignment=Qt.AlignTop)
            row.addStretch()

        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(18)
        shadow.setColor(QColor(0, 0, 0, 70))
        shadow.setOffset(0, 6)
        self._label.setGraphicsEffect(shadow)
        outer.addLayout(row)

        self._play_btn = None
        if kind == "ai":
            self._play_btn = QPushButton("播放")
            self._play_btn.setCursor(Qt.PointingHandCursor)
            self._play_btn.setEnabled(False)
            self._play_btn.setFixedHeight(28)
            self._play_btn.setMinimumWidth(72)
            self._apply_play_style(False)
            self._play_btn.clicked.connect(lambda: self.play_clicked.emit(self))
            btn_row = QHBoxLayout()
            btn_row.setContentsMargins(46, 0, 0, 0)
            btn_row.addWidget(self._play_btn)
            btn_row.addStretch()
            outer.addLayout(btn_row)

        if animate:
            QTimer.singleShot(10, self._slide_in.start)

    def _apply_play_style(self, active: bool):
        if self._play_btn is None:
            return
        if active:
            look = (
                "color: #1A1020; background: #F0B7C8; border: none;"
            )
        else:
            look = (
                "color: #E7D7EA; background: rgba(255,255,255,0.04);"
                "border: 1px solid rgba(255,255,255,0.08);"
            )
        self._play_btn.setStyleSheet(
            "QPushButton {"
            f"  {look}"
            "  border-radius: 14px; font-size: 12px; font-weight: 600;"
            "  padding: 2px 12px;"
            "}"
            "QPushButton:hover { background: rgba(240, 183, 200, 0.28); color: #FFF7FB; }"
            "QPushButton:disabled { color: #6E6578; background: transparent; }"
        )

    def _apply_bubble_style(self, kind: str):
        if kind == "user":
            self._label.setStyleSheet(
                "QLabel {"
                "  background: qlineargradient(x1:0,y1:0,x2:1,y2:1,"
                "    stop:0 #6E62E6, stop:1 #C45C92);"
                "  color: #FFFFFF; border-radius: 18px;"
                "  border-bottom-right-radius: 6px;"
                "  padding: 12px 16px; font-size: 15px;"
                "}"
            )
        elif kind == "error":
            self._label.setStyleSheet(
                "QLabel {"
                "  background: rgba(92, 48, 32, 0.72);"
                "  color: #F6D7A8;"
                "  border: 1px solid rgba(246, 196, 120, 0.28);"
                "  border-radius: 18px; border-bottom-left-radius: 6px;"
                "  padding: 12px 16px; font-size: 15px;"
                "}"
            )
        else:
            self._label.setStyleSheet(
                "QLabel {"
                "  background: rgba(255, 255, 255, 0.06);"
                "  color: #F4EFE8;"
                "  border: 1px solid rgba(255, 255, 255, 0.08);"
                "  border-radius: 18px; border-bottom-left-radius: 6px;"
                "  padding: 12px 16px; font-size: 15px;"
                "}"
            )

    def set_continued(self, continued: bool):
        """同一侧连续消息不再重复头像。"""
        self._continued = continued
        top = 2 if continued else 10
        self.layout().setContentsMargins(18, top, 18, 2)
        if continued:
            self._avatar.setText("")
            self._avatar.setStyleSheet("background: transparent; border: none;")
        else:
            self._avatar.setText(avatar_text(is_user=self.kind == "user"))
            self._avatar.setStyleSheet(_avatar_style(self.kind == "user"))

    def _on_slide_finished(self):
        self.setMaximumHeight(16777215)
        self.content_resized.emit()

    def _bump_animation(self):
        if self._slide_in.state() != QAbstractAnimation.Running:
            return
        hint = self.sizeHint().height() + 12
        if hint > self._slide_in.endValue():
            self._slide_in.setEndValue(hint)

    def set_text(self, text: str):
        self.full_text = text
        self._label.setText(text)
        self._label.updateGeometry()
        self.updateGeometry()
        self._bump_animation()
        self.content_resized.emit()

    def append_text(self, delta: str):
        self.set_text(self.full_text + delta)

    def mark_text_final(self):
        self.text_final = True

    def add_audio(self, wav: bytes):
        if wav:
            self.audio_chunks.append(wav)

    def set_avatar(self, name: str):
        if self.kind != "user" and not self._continued:
            self._avatar.setText(avatar_text(name))

    def set_bubble_width(self, width: int):
        self._label.set_wrap_width(width)
        self.updateGeometry()

    def show_play(self, enabled: bool):
        if self._play_btn is None:
            return
        self._play_btn.setText("播放")
        self._play_btn.setEnabled(enabled)
        self._apply_play_style(False)

    def show_stop(self):
        if self._play_btn is None:
            return
        self._play_btn.setText("停止")
        self._play_btn.setEnabled(True)
        self._apply_play_style(True)

    def show_busy(self):
        if self._play_btn is None:
            return
        self._play_btn.setText("合成中")
        self._play_btn.setEnabled(False)
        self._apply_play_style(False)


class TypingDots(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("TypingDots { background: transparent; border: none; }")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 8, 18, 6)
        layout.setSpacing(10)

        self._avatar = QLabel(avatar_text())
        self._avatar.setFixedSize(36, 36)
        self._avatar.setAlignment(Qt.AlignCenter)
        self._avatar.setStyleSheet(_avatar_style(False))

        self._dot_container = QFrame()
        self._dot_container.setStyleSheet(
            "QFrame {"
            "  background: rgba(255,255,255,0.06);"
            "  border: 1px solid rgba(255,255,255,0.08);"
            "  border-radius: 18px; border-bottom-left-radius: 6px;"
            "}"
        )
        dot_lay = QHBoxLayout(self._dot_container)
        dot_lay.setContentsMargins(16, 10, 16, 10)
        dot_lay.setSpacing(6)

        self._dots = []
        for _ in range(3):
            dot = QLabel("●")
            dot.setFixedSize(12, 18)
            dot.setAlignment(Qt.AlignCenter)
            dot.setStyleSheet("color: #6E6578; font-size: 9px; background: transparent; border: none;")
            dot_lay.addWidget(dot)
            self._dots.append(dot)

        layout.addWidget(self._avatar, alignment=Qt.AlignTop)
        layout.addWidget(self._dot_container, alignment=Qt.AlignVCenter)
        layout.addStretch()

        self._step = 0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    def set_avatar(self, name: str):
        self._avatar.setText(avatar_text(name))

    def _tick(self):
        active_color = "#F0B7C8"
        dim_color = "#6E6578"
        for index, dot in enumerate(self._dots):
            color = active_color if index == self._step else dim_color
            dot.setStyleSheet(
                f"color: {color}; font-size: 9px; background: transparent; border: none;"
            )
        self._step = (self._step + 1) % 3

    def start(self):
        self._step = 0
        self._timer.start(320)
        self.setVisible(True)

    def stop(self):
        self._timer.stop()
        self.setVisible(False)


class WelcomeCard(QWidget):
    """没有对话时的开场，代替一条假的问候气泡。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(280)
        self.setStyleSheet("background: transparent;")
        column = QVBoxLayout(self)
        column.setContentsMargins(12, 24, 12, 12)
        column.setSpacing(8)
        column.setAlignment(Qt.AlignHCenter)

        self._avatar = QLabel(avatar_text())
        self._avatar.setFixedSize(72, 72)
        self._avatar.setAlignment(Qt.AlignCenter)
        self._avatar.setStyleSheet(
            "QLabel {"
            "  background: qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            "    stop:0 #F0B7C8, stop:0.55 #C4B5FD, stop:1 #7C6AD6);"
            "  border-radius: 36px; color: #1A1020;"
            "  font-weight: 800; font-size: 26px;"
            "}"
        )
        glow = QGraphicsDropShadowEffect()
        glow.setBlurRadius(36)
        glow.setColor(QColor(196, 150, 210, 140))
        glow.setOffset(0, 8)
        self._avatar.setGraphicsEffect(glow)

        self._name = QLabel(display_name())
        self._name.setAlignment(Qt.AlignCenter)
        self._name.setStyleSheet(
            "color: #F7F3EE; font-size: 22px; font-weight: 700; background: transparent;"
        )

        self._line = QLabel("今天想聊点什么")
        self._line.setAlignment(Qt.AlignCenter)
        self._line.setStyleSheet(
            "color: #C9C0D4; font-size: 14px; background: transparent;"
        )

        self._sub = QLabel("")
        self._sub.setAlignment(Qt.AlignCenter)
        self._sub.setWordWrap(True)
        self._sub.setStyleSheet(
            "color: #8E869C; font-size: 12px; background: transparent;"
        )

        avatar_row = QHBoxLayout()
        avatar_row.addStretch()
        avatar_row.addWidget(self._avatar)
        avatar_row.addStretch()
        column.addLayout(avatar_row)
        column.addWidget(self._name)
        column.addWidget(self._line)
        column.addWidget(self._sub)
        self.refresh()

    def refresh(self):
        self._avatar.setText(avatar_text())
        self._name.setText(display_name())
        if cfg.TTS_SPEAK_JAPANESE:
            self._sub.setText("文字用中文，说出来是日语")
        else:
            self._sub.setText("写在下面，我在听")
