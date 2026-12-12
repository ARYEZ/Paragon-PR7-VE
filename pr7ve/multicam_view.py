"""The multicam viewer (Resolve's): every angle of the multicam clip under the playhead in a grid beside the viewer.
Click an angle to cut to it at the playhead (picture and sound); Alt+click cuts the picture only, Shift+click the sound
only. The angle the picture shows has the family gradient round it, the sound's angle an orange underline."""
from __future__ import annotations

import math

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import QWidget

from . import theme
from .timeline_view import font


def grid_size(n: int) -> tuple[int, int]:
    """Columns and rows for n angles (Resolve's 2 x 2, 3 x 3, 4 x 4)."""
    cols = max(1, math.ceil(math.sqrt(max(1, n))))
    return cols, max(1, math.ceil(n / cols))


class AngleGrid(QWidget):
    chosen = Signal(int, str)            # angle, "both" / "video" / "audio"

    def __init__(self):
        super().__init__()
        self.names: list[str] = []
        self.images: list[QImage] = []
        self.video = -1                  # the angle the picture shows
        self.audio = -1                  # the angle the sound comes from
        self.note = "NO MULTICAM CLIP UNDER THE PLAYHEAD"
        self.aspect = 16 / 9
        self.setMinimumWidth(240)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def show_angles(self, names, images, video: int, audio: int):
        self.names, self.images, self.video, self.audio, self.note = list(names), list(images), video, audio, ""
        self.update()

    def clear(self, note: str = "NO MULTICAM CLIP UNDER THE PLAYHEAD"):
        self.names, self.images, self.video, self.audio, self.note = [], [], -1, -1, note
        self.update()

    def tile(self, i: int) -> QRectF:
        cols, rows = grid_size(len(self.names))
        cw, ch = self.width() / cols, self.height() / rows
        w = min(cw - 8, (ch - 26) * self.aspect)
        h = w / self.aspect
        x0 = (self.width() - cols * (w + 8)) / 2
        y0 = (self.height() - rows * (h + 26)) / 2
        c, r = i % cols, i // cols
        return QRectF(x0 + c * (w + 8) + 4, y0 + r * (h + 26) + 4, w, h)

    def angle_at(self, pos) -> int | None:
        for i in range(len(self.names)):
            if self.tile(i).adjusted(-4, -4, 4, 22).contains(pos):
                return i
        return None

    def mousePressEvent(self, e):
        i = self.angle_at(e.position())
        if i is None or e.button() != Qt.MouseButton.LeftButton:
            return
        mods = e.modifiers()
        which = ("video" if mods & Qt.KeyboardModifier.AltModifier else
                 "audio" if mods & Qt.KeyboardModifier.ShiftModifier else "both")
        self.chosen.emit(i, which)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#060407"))       # beside the viewer: dark in both finishes, as the viewer
        if not self.names:
            p.setPen(QColor(theme.TEXT_DIM))
            p.setFont(font(11, True))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.note)
            return
        for i, name in enumerate(self.names):
            r = self.tile(i)
            img = self.images[i] if i < len(self.images) else None
            if img is not None and not img.isNull():
                p.drawImage(r, img)
            else:
                p.fillRect(r, QColor("#000000"))
            if i == self.video:
                p.setPen(QPen(theme.family_gradient(r.left(), 0, r.right(), 0), 3))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRect(r.adjusted(-1.5, -1.5, 1.5, 1.5))
            p.setFont(font(10, True))
            p.setPen(QColor(theme.TEXT))
            label = QRectF(r.left(), r.bottom() + 3, r.width(), 16)
            p.drawText(label, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       p.fontMetrics().elidedText(f"{i + 1}  {name.upper()}", Qt.TextElideMode.ElideRight,
                                                  int(r.width())))
            if i == self.audio:
                p.fillRect(QRectF(r.left(), r.bottom() + 19, r.width(), 2), QColor("#FF7A1A"))
