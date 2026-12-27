"""
pet_window.py — 用分层图在桌面上显示会动的半身形象

网格和眼、头的动作在这里完成。Cubism 的 moc3 不是这个程序能写出的文件。
"""
from __future__ import annotations

import math
import os
import time

from PyQt5.QtCore import Qt, QPoint, QTimer
from PyQt5.QtGui import QColor, QCursor, QPainter, QPixmap
from PyQt5.QtWidgets import QWidget

from config import APP_DIR

SOURCE_W = 864
SOURCE_H = 1152
NECK = (432, 508)
BODY_PIVOT = (430, 860)
EYE_Y = 324
EYES = ((371, 324), (485, 323))
LOOK_LIMIT = (5.0, 3.0)
NECK_COLOR = QColor(255, 224, 208)
LAYERS = (
    "body",
    "mouth_inside",
    "face",
    "eye_white",
    "iris",
    "lash",
    "mouth",
    "hair_front",
)


def blink_scale(now: float, period: float = 3.8, duration: float = 0.16) -> float:
    """1 是睁眼，接近 0 是闭上。"""
    phase = now % period
    if phase >= duration:
        return 1.0
    half = duration / 2
    if phase < half:
        return max(0.08, 1.0 - phase / half)
    return max(0.08, (phase - half) / half)


def mouth_open_amount(speaking: bool, now: float) -> float:
    if not speaking:
        return 0.0
    return 0.25 + 0.75 * abs(math.sin(now * 14.0))


class CompanionPet(QWidget):
    def __init__(self):
        super().__init__()
        self._chat = None
        self._speaking = False
        self._drag: QPoint | None = None
        self._moved = False
        self._pix: dict[str, QPixmap] = {}
        self._started = time.monotonic()

        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_QuitOnClose, False)
        self.setFixedSize(300, int(300 * SOURCE_H / SOURCE_W))

        self._load()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.update)
        if self._pix:
            self._timer.start(33)
        else:
            self.hide()

    def _load(self) -> None:
        folder = os.path.join(APP_DIR, "live2d", "companion")
        for name in LAYERS:
            path = os.path.join(folder, name + ".png")
            if not os.path.isfile(path):
                continue
            pix = QPixmap(path)
            if not pix.isNull():
                self._pix[name] = pix

    def bind_chat(self, window) -> None:
        self._chat = window

    def set_speaking(self, speaking: bool) -> None:
        self._speaking = bool(speaking)

    def place_beside(self, window) -> None:
        screen = window.screen() or self.screen()
        if screen is None:
            return
        area = screen.availableGeometry()
        chat = window.frameGeometry()
        x = chat.right() + 16
        if x + self.width() > area.right():
            x = max(area.left(), chat.left() - self.width() - 16)
        y = area.bottom() - self.height() - 8
        self.move(x, y)

    def _now(self) -> float:
        return time.monotonic() - self._started

    def paintEvent(self, event):
        if not self._pix:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.scale(self.width() / SOURCE_W, self.height() / SOURCE_H)
        self._paint_model(painter)
        painter.end()

    def _paint_model(self, painter: QPainter) -> None:
        now = self._now()
        sway = math.sin(now * 1.15) * 1.4
        blink = blink_scale(now)
        look_x, look_y = self._look_offset()
        sway_deg = sway * 0.35
        head = max(-2.0, min(2.0, sway_deg + look_x * 0.12))

        self._draw_rotated(painter, "body", BODY_PIVOT, sway_deg)
        self._draw_head(painter, head, blink, look_x, look_y, sway)

    def _look_offset(self) -> tuple[float, float]:
        pos = self.mapFromGlobal(QCursor.pos())
        scale = self.width() / SOURCE_W if self.width() else 1
        cx = self.width() * 0.5
        cy = 360 * scale
        dx = (pos.x() - cx) / max(1, self.width() * 0.5)
        dy = (pos.y() - cy) / max(1, self.height() * 0.5)
        dx = max(-1.0, min(1.0, dx))
        dy = max(-1.0, min(1.0, dy))
        return dx * LOOK_LIMIT[0], dy * LOOK_LIMIT[1]

    def _draw_rotated(self, painter: QPainter, name: str, pivot: tuple[int, int], degrees: float) -> None:
        pix = self._pix.get(name)
        if pix is None:
            return
        painter.save()
        painter.translate(pivot[0], pivot[1])
        painter.rotate(degrees)
        painter.translate(-pivot[0], -pivot[1])
        painter.drawPixmap(0, 0, pix)
        painter.restore()

    def _draw_head(
        self,
        painter: QPainter,
        degrees: float,
        blink: float,
        look_x: float,
        look_y: float,
        sway: float,
    ) -> None:
        painter.save()
        painter.translate(NECK[0], NECK[1])
        painter.rotate(degrees)
        painter.translate(-NECK[0], -NECK[1])
        self._draw_neck(painter)
        face = self._pix.get("face")
        if face is not None:
            painter.drawPixmap(0, 0, face)
        self._draw_eyes(painter, blink, look_x, look_y)
        hair = self._pix.get("hair_front")
        if hair is not None:
            painter.save()
            painter.translate(NECK[0], NECK[1])
            painter.rotate(math.sin(self._now() * 1.7) * 1.5 + sway * 0.4)
            painter.translate(-NECK[0], -NECK[1])
            painter.drawPixmap(0, 0, hair)
            painter.restore()
        painter.restore()

    def _draw_neck(self, painter: QPainter) -> None:
        painter.save()
        painter.setPen(Qt.NoPen)
        painter.setBrush(NECK_COLOR)
        painter.drawRoundedRect(348, 448, 164, 150, 52, 52)
        painter.restore()

    def _draw_eyes(self, painter: QPainter, blink: float, look_x: float, look_y: float) -> None:
        painter.save()
        painter.translate(0, EYE_Y)
        painter.scale(1.0, blink)
        painter.translate(0, -EYE_Y)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 252, 250))
        for cx, cy in EYES:
            painter.drawEllipse(int(cx - 34), int(cy - 20), 68, 40)
        iris = self._pix.get("iris")
        if iris is not None:
            painter.drawPixmap(int(look_x), int(look_y), iris)
        lash = self._pix.get("lash")
        if lash is not None:
            painter.drawPixmap(0, 0, lash)
        painter.restore()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag = event.globalPos()
            self._moved = False
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag is not None and event.buttons() & Qt.LeftButton:
            delta = event.globalPos() - self._drag
            if delta.manhattanLength() > 6:
                self._moved = True
            self.move(self.pos() + delta)
            self._drag = event.globalPos()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            if not self._moved and self._chat is not None:
                self._chat.showNormal()
                self._chat.raise_()
                self._chat.activateWindow()
            self._drag = None
            event.accept()
            return
        super().mouseReleaseEvent(event)
