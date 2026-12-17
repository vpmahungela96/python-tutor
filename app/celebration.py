"""A short confetti celebration drawn over the window (click or wait to close)."""

import math
import random

from PySide6.QtCore import QElapsedTimer, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

from .theme import theme

COLORS = ["#e74c3c", "#f1c40f", "#2ecc71", "#3498db", "#9b59b6", "#e67e22", "#1abc9c"]
DURATION_MS = 4200
FPS = 40


class Celebration(QWidget):
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        self.hide()
        self.title = ""
        self.message = ""
        self.pieces: list[dict] = []
        self.clock = QElapsedTimer()
        self.timer = QTimer(self)
        self.timer.setInterval(1000 // FPS)
        self.timer.timeout.connect(self._tick)

    def celebrate(self, title: str, message: str = "", pieces: int = 140) -> None:
        self.title, self.message = title, message
        parent = self.parentWidget()
        self.setGeometry(parent.rect())
        w = max(1, self.width())
        rng = random.Random()
        self.pieces = [{
            "x": rng.uniform(0, w), "y": rng.uniform(-self.height(), 0),
            "vy": rng.uniform(90, 220), "vx": rng.uniform(-40, 40),
            "size": rng.uniform(6, 12), "spin": rng.uniform(-6, 6), "angle": rng.uniform(0, 6.3),
            "color": QColor(rng.choice(COLORS)), "wobble": rng.uniform(0, 6.3),
        } for _ in range(pieces)]
        self.clock.start()
        self._last = 0
        self.raise_()
        self.show()
        self.timer.start()

    def _tick(self) -> None:
        now = self.clock.elapsed()
        dt = (now - self._last) / 1000
        self._last = now
        for p in self.pieces:
            p["y"] += p["vy"] * dt
            p["x"] += (p["vx"] + 30 * math.sin(p["wobble"] + now / 300)) * dt
            p["angle"] += p["spin"] * dt
        if now > DURATION_MS:
            self.finish()
        self.update()

    def finish(self) -> None:
        self.timer.stop()
        self.hide()

    def mousePressEvent(self, event) -> None:
        self.finish()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        elapsed = self.clock.elapsed()
        fade = 1.0 if elapsed < DURATION_MS - 600 else max(0.0, (DURATION_MS - elapsed) / 600)
        painter.setOpacity(fade)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 90))     # dim the window behind

        for p in self.pieces:
            painter.save()
            painter.translate(p["x"], p["y"])
            painter.rotate(math.degrees(p["angle"]))
            painter.fillRect(QRectF(-p["size"] / 2, -p["size"] / 4, p["size"], p["size"] / 2), p["color"])
            painter.restore()

        # The message card in the middle.
        card_w, card_h = min(520, self.width() - 40), 150 if self.message else 100
        card = QRectF((self.width() - card_w) / 2, (self.height() - card_h) / 2 - 40, card_w, card_h)
        path = QPainterPath()
        path.addRoundedRect(card, 14, 14)
        painter.fillPath(path, theme.color("editor_bg"))
        painter.setPen(theme.color("accent"))
        painter.drawPath(path)

        painter.setPen(theme.color("editor_fg"))
        painter.setFont(QFont("Segoe UI", 20, QFont.Bold))
        title_rect = QRectF(card.left() + 16, card.top() + 16, card.width() - 32, 50)
        painter.drawText(title_rect, Qt.AlignCenter | Qt.TextWordWrap, self.title)
        if self.message:
            painter.setFont(QFont("Segoe UI", 11))
            msg_rect = QRectF(card.left() + 20, card.top() + 66, card.width() - 40, card_h - 76)
            painter.drawText(msg_rect, Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, self.message)
