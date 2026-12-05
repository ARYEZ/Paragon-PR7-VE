"""The COLOR page (Resolve's, as the approved mock-up): the shared viewer with a before / after split, scopes (waveform,
histogram, vectorscope), the timeline's clips as thumbnails, the primaries (lift, gamma, gain and offset wheels with
their master sliders; temperature, tint, contrast, saturation), curves (Y, R, G, B) and a LUT.

The grade is the current clip's: the clip under the playhead on the highest video track (a thumbnail click moves the
playhead to its clip). Every change is stored on the clip at once and the timeline is rebuilt REBUILD_MS after the last
one; until then the viewer shows a preview: the clip's frame without its grade (`before`) through the same 3D table
`grade.py` writes for the render (`grade.apply`), so a drag follows the pointer.

The page never touches MLT while the player plays (the player's thread owns the timeline then): the split and the
preview only work on a stopped viewer, as the window's edits do.
"""
from __future__ import annotations

import math
import os

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget)

from . import build, grade, settings, theme, widgets
from .player import to_image
from .project import GRADE, EditError
from .timeline_view import ORANGE, PEACH, font, timecode

REBUILD_MS = 250
THUMB_W, THUMB_H = 150, 84
RECENT_LUTS = 8


def heading(text: str) -> QLabel:
    lab = QLabel(text.upper())
    lab.setProperty("role", "heading")
    return lab


def panel(name: str) -> QFrame:
    f = QFrame()
    f.setObjectName(name)
    return f


def as_array(img: QImage) -> np.ndarray:
    """A QImage as (h, w, 4) RGBA bytes (a copy)."""
    img = img.convertToFormat(QImage.Format.Format_RGBA8888)
    w, h, bpl = img.width(), img.height(), img.bytesPerLine()
    a = np.frombuffer(img.constBits(), np.uint8, count=bpl * h).reshape(h, bpl)
    return a[:, : w * 4].reshape(h, w, 4).copy()


def as_image(a: np.ndarray) -> QImage:
    a = np.ascontiguousarray(a)
    h, w, ch = a.shape
    fmt = QImage.Format.Format_RGBA8888 if ch == 4 else QImage.Format.Format_RGB888
    return QImage(a.data, w, h, w * ch, fmt).copy()


def graded(img: QImage, table: np.ndarray) -> QImage:
    a = as_array(img)
    a[..., :3] = grade.apply(a[..., :3], table)
    return as_image(a)


def split_image(before: QImage, after: QImage, at: float) -> QImage:
    """Before on the left, after on the right of `at` (0..1)."""
    if before.isNull() or before.size() != after.size():
        return after
    a, b = as_array(after), as_array(before)
    x = int(round(a.shape[1] * at))
    a[:, :x] = b[:, :x]
    return as_image(a)


def clip_grade(clip) -> dict:
    return grade.of(clip)


# ------------------------------------------------------------------------------------------------------------ wheel
class Wheel(QWidget):
    """One of the four wheels: the name, the grey disc with the hue letters and the orange dot (drag it; double-click
    the disc to centre it), the values, and the master slider under it (drag; double-click resets)."""

    begin = Signal()
    change = Signal(str, tuple)

    def __init__(self, key: str):
        super().__init__()
        self.key = key
        self.neutral, _rim, (self.low, self.high) = grade.WHEELS[key]
        self.rgb = (self.neutral,) * 3
        self._drag = None
        self.setMinimumSize(170, 250)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def sizeHint(self):
        return QSize(220, 290)

    # geometry
    def disc(self) -> QRectF:
        d = min(self.width() - 20, self.height() - 92)
        return QRectF((self.width() - d) / 2, 26, d, d)

    def bar(self) -> QRectF:
        return QRectF(14, self.height() - 22, self.width() - 28, 4)

    def set_value(self, rgb):
        self.rgb = tuple(float(x) for x in rgb)
        self.update()

    def text(self) -> str:
        if self.key == "offset":                                     # Resolve shows offset as 25.00 at neutral
            return "  ".join(f"{c} {25 + v * 100:.1f}" for c, v in zip("RGB", self.rgb))
        shift = 1.0 if self.key == "gamma" else 0.0                   # gamma shows 0.00 at neutral, gain 1.00
        return "  ".join(f"{c} {v - shift:.2f}" for c, v in zip("RGB", self.rgb))

    # mouse
    def _dot_at(self, pos: QPointF):
        d = self.disc()
        x = (pos.x() - d.center().x()) / (d.width() / 2)
        y = -(pos.y() - d.center().y()) / (d.height() / 2)
        r = math.hypot(x, y)
        if r > 1:
            x, y = x / r, y / r
        master, _x, _y = grade.to_wheel(self.key, self.rgb)
        return grade.from_wheel(self.key, master, x, y)

    def _master_at(self, x: float):
        b = self.bar()
        f = max(0.0, min(1.0, (x - b.left()) / b.width()))
        m = self.low + f * (self.high - self.low)
        if abs(m - self.neutral) < (self.high - self.low) * 0.01:     # a soft stop at neutral
            m = self.neutral
        _m, x0, y0 = grade.to_wheel(self.key, self.rgb)
        return grade.from_wheel(self.key, m, x0, y0)

    def mousePressEvent(self, e):
        p = e.position()
        d = self.disc()
        if (p - d.center()).manhattanLength() < d.width() * 0.75 and p.y() < d.bottom() + 4:
            self._drag = "dot"
        elif p.y() > self.bar().top() - 14:
            self._drag = "bar"
        else:
            return
        self.begin.emit()
        self.mouseMoveEvent(e)

    def mouseMoveEvent(self, e):
        if not self._drag or not e.buttons():
            return
        rgb = self._dot_at(e.position()) if self._drag == "dot" else self._master_at(e.position().x())
        self.set_value(rgb)
        self.change.emit(self.key, self.rgb)

    def mouseReleaseEvent(self, _e):
        self._drag = None

    def mouseDoubleClickEvent(self, e):
        self.begin.emit()
        master, _x, _y = grade.to_wheel(self.key, self.rgb)
        if e.position().y() > self.bar().top() - 14:
            rgb = grade.from_wheel(self.key, self.neutral, *grade.to_wheel(self.key, self.rgb)[1:])
        else:
            rgb = grade.from_wheel(self.key, master, 0, 0)
        self.set_value(rgb)
        self.change.emit(self.key, self.rgb)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QColor(theme.TEXT))
        p.setFont(font(12, True))
        p.drawText(QRectF(0, 0, self.width(), 20), Qt.AlignmentFlag.AlignCenter, self.key.upper())
        d = self.disc()
        c = d.center()
        rad = d.width() / 2
        g = QRadialGradient(c, rad)                   # the grey wheels (the owner's choice: no hue ring)
        g.setColorAt(0.0, QColor("#2E2B31"))
        g.setColorAt(0.7, QColor("#17151A"))
        g.setColorAt(1.0, QColor("#0B0A0D"))
        p.setBrush(g)
        p.setPen(QPen(QColor("#5A5560"), 1.2))
        p.drawEllipse(d)
        p.setPen(QPen(QColor(255, 255, 255, 40), 1))
        for name in grade.HUES:
            hx, hy = grade.hue_point(name)
            p.drawLine(c, c + QPointF(hx * rad * 0.86, -hy * rad * 0.86))
        p.setFont(font(10, True))
        p.setPen(QColor("#B9B4BC"))
        for name in grade.HUES:
            hx, hy = grade.hue_point(name)
            at = c + QPointF(hx * rad * 0.8, -hy * rad * 0.8)
            p.drawText(QRectF(at.x() - 14, at.y() - 8, 28, 16), Qt.AlignmentFlag.AlignCenter, name)
        _m, x, y = grade.to_wheel(self.key, self.rgb)
        dot = c + QPointF(x * rad, -y * rad)
        if (dot - c).manhattanLength() > 1:
            p.setPen(QPen(QColor(ORANGE), 1.6))
            p.drawLine(c, dot)
        p.setPen(QPen(QColor("#FFFFFF"), 2))
        p.setBrush(QColor(ORANGE))
        p.drawEllipse(dot, 8, 8)
        p.setPen(QColor(theme.TEXT))
        p.setFont(font(11))
        p.drawText(QRectF(0, d.bottom() + 8, self.width(), 18), Qt.AlignmentFlag.AlignCenter, self.text())
        b = self.bar()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.WIDGET))
        p.drawRoundedRect(b, 2, 2)
        master = sum(self.rgb) / 3
        f = max(0.0, min(1.0, (master - self.low) / (self.high - self.low)))
        fill = QRectF(b.left(), b.top(), b.width() * f, b.height())
        if fill.width() > 0.5:
            p.setBrush(theme.family_gradient(fill.left(), 0, fill.right(), 0))
            p.drawRoundedRect(fill, 2, 2)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(fill.right(), b.center().y()), 6, 6)


# ------------------------------------------------------------------------------------------------- scrubbed values
class Scrub(QWidget):
    """A label and an orange number you drag left / right (Resolve's scrubbed fields); double-click resets."""

    begin = Signal()
    change = Signal(str, float)

    def __init__(self, key: str, label: str, low: float, high: float, per_px: float, fmt, to_shown=None):
        super().__init__()
        self.key, self.label, self.low, self.high, self.per_px, self.fmt = key, label, low, high, per_px, fmt
        self.default = GRADE[key]
        self.value = self.default
        self._x = None
        self.setFixedHeight(28)
        self.setMinimumWidth(112)
        self.setCursor(Qt.CursorShape.SizeHorCursor)
        self.setToolTip(f"Drag left or right · double-click resets")

    def set_value(self, v: float):
        self.value = max(self.low, min(self.high, float(v)))
        self.update()

    def mousePressEvent(self, e):
        self._x = e.position().x()
        self.begin.emit()

    def mouseMoveEvent(self, e):
        if self._x is None or not e.buttons():
            return
        dx = e.position().x() - self._x
        self._x = e.position().x()
        fine = 0.2 if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1.0
        self.set_value(self.value + dx * self.per_px * fine)
        self.change.emit(self.key, self.value)

    def mouseReleaseEvent(self, _e):
        self._x = None

    def mouseDoubleClickEvent(self, _e):
        self.begin.emit()
        self.set_value(self.default)
        self.change.emit(self.key, self.value)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setFont(font(11, True))
        p.setPen(QColor(theme.TEXT_DIM))
        p.drawText(QRectF(0, 0, self.width(), self.height()), Qt.AlignmentFlag.AlignVCenter, self.label)
        p.setFont(font(14, True))
        p.setPen(QColor(ORANGE if abs(self.value - self.default) > 1e-9 else theme.TEXT))
        p.drawText(QRectF(0, 0, self.width(), self.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, self.fmt(self.value))


# ---------------------------------------------------------------------------------------------------------- curves
class Curves(QWidget):
    """Custom curves: Y (every channel) and R, G, B. Click to add a point, drag it, double-click or right-click a point
    to take it out. The ends stay at black and white."""

    begin = Signal()
    change = Signal(str, tuple)
    CHANNELS = ("Y", "R", "G", "B")

    def __init__(self):
        super().__init__()
        self.channel = "Y"
        self.points = {c: [] for c in self.CHANNELS}
        self._drag = None
        self.setMinimumSize(200, 200)

    def key(self) -> str:
        return "curve_" + self.channel.lower()

    def set_points(self, values: dict):
        for c in self.CHANNELS:
            self.points[c] = [tuple(p) for p in values.get("curve_" + c.lower(), ())]
        self.update()

    def area(self) -> QRectF:
        s = min(self.width() - 8, self.height() - 8)
        return QRectF(4, 4, self.width() - 8, s)

    def _to_px(self, x, y) -> QPointF:
        a = self.area()
        return QPointF(a.left() + x * a.width(), a.bottom() - y * a.height())

    def _from_px(self, pos: QPointF):
        a = self.area()
        return (max(0.0, min(1.0, (pos.x() - a.left()) / a.width())),
                max(0.0, min(1.0, (a.bottom() - pos.y()) / a.height())))

    def _near(self, pos: QPointF):
        pts = self.points[self.channel]
        for i, (x, y) in enumerate(pts):
            if (self._to_px(x, y) - pos).manhattanLength() < 14:
                return i
        return None

    def _emit(self):
        self.change.emit(self.key(), tuple(sorted(self.points[self.channel])))

    def mousePressEvent(self, e):
        if not self.area().contains(e.position()):
            return
        i = self._near(e.position())
        self.begin.emit()
        if e.button() == Qt.MouseButton.RightButton:
            if i is not None:
                del self.points[self.channel][i]
                self._emit()
                self.update()
            return
        if i is None:
            x, y = self._from_px(e.position())
            if not 0.01 < x < 0.99:
                return
            self.points[self.channel].append((round(x, 4), round(y, 4)))
            self.points[self.channel].sort()
            i = self.points[self.channel].index((round(x, 4), round(y, 4)))
            self._emit()
        self._drag = i
        self.update()

    def mouseMoveEvent(self, e):
        if self._drag is None or not e.buttons():
            return
        pts = self.points[self.channel]
        x, y = self._from_px(e.position())
        lo = pts[self._drag - 1][0] + 0.01 if self._drag > 0 else 0.01
        hi = pts[self._drag + 1][0] - 0.01 if self._drag + 1 < len(pts) else 0.99
        pts[self._drag] = (round(max(lo, min(hi, x)), 4), round(y, 4))
        self._emit()
        self.update()

    def mouseReleaseEvent(self, _e):
        self._drag = None

    def mouseDoubleClickEvent(self, e):
        i = self._near(e.position())
        if i is not None:
            self.begin.emit()
            del self.points[self.channel][i]
            self._emit()
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        a = self.area()
        p.fillRect(a, QColor("#0B090D"))
        p.setPen(QPen(QColor(255, 255, 255, 30), 1))
        for k in range(1, 4):
            p.drawLine(QPointF(a.left() + a.width() * k / 4, a.top()), QPointF(a.left() + a.width() * k / 4, a.bottom()))
            p.drawLine(QPointF(a.left(), a.top() + a.height() * k / 4), QPointF(a.right(), a.top() + a.height() * k / 4))
        p.setPen(QPen(QColor(255, 255, 255, 60), 1, Qt.PenStyle.DashLine))
        p.drawLine(a.bottomLeft(), a.topRight())
        table = grade.curve_table(self.points[self.channel], 256)
        path = QPainterPath(self._to_px(0, float(table[0])))
        for i in range(1, 256):
            path.lineTo(self._to_px(i / 255, float(table[i])))
        colour = "#FFFFFF" if self.channel == "Y" else {"R": theme.ACCENT, "G": PEACH, "B": ORANGE}[self.channel]
        p.setPen(QPen(QColor(colour), 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.setPen(QPen(QColor("#FFFFFF"), 1.5))
        p.setBrush(QColor(ORANGE))
        for x, y in self.points[self.channel]:
            p.drawEllipse(self._to_px(x, y), 6, 6)


# ---------------------------------------------------------------------------------------------------------- scopes
class Scopes(QWidget):
    """Waveform (luma per column, 0..1023 as Resolve's 10-bit scale), histogram (R, G and B rows) and the vectorscope
    (turned so its targets sit where the wheels' hues are), from the picture the viewer shows."""

    def __init__(self):
        super().__init__()
        self.mode = "waveform"
        self.rgb: np.ndarray | None = None
        self._cache: QImage | None = None
        self.setMinimumSize(260, 200)

    def set_mode(self, mode: str):
        self.mode = mode
        self._cache = None
        self.update()

    def set_image(self, img: QImage):
        if img.isNull():
            self.rgb = None
        else:
            self.rgb = grade.pixels(as_array(img))
        self._cache = None
        self.update()

    def plot(self) -> QRectF:
        return QRectF(36, 8, max(10, self.width() - 44), max(10, self.height() - 16))

    def _image(self, w: int, h: int) -> QImage:
        out = np.zeros((h, w, 4), np.uint8)
        if self.rgb is None:
            return as_image(out)
        tint = np.array(QColor(theme.ON_DARK).getRgb()[:3], np.float32)
        if self.mode == "waveform":
            counts = grade.waveform(self.rgb, h)[::-1]                        # white at the top
            cols = np.minimum((np.arange(w) * counts.shape[1] / w).astype(int), counts.shape[1] - 1)
            c = counts[:, cols].astype(np.float32)
            level = np.clip(np.log1p(c) / math.log1p(max(1.0, c.max())), 0, 1)
            out[..., :3] = tint
            out[..., 3] = (level * 255).astype(np.uint8)
        elif self.mode == "histogram":
            h3 = h // 3
            hist = grade.histogram(self.rgb, w).astype(np.float32)
            fill = [np.array(QColor(c).getRgb()[:3], np.float32) for c in (theme.ACCENT, PEACH, ORANGE)]
            for ch in range(3):
                vals = hist[ch] / max(1.0, hist[ch].max())
                top = h3 * (ch + 1) - 2
                heights = (vals * (h3 - 6)).astype(int)
                for x in range(w):
                    if heights[x]:
                        out[top - heights[x]:top, x, :3] = fill[ch]
                        out[top - heights[x]:top, x, 3] = 220
        else:
            size = min(w, h)
            xy = grade.vector_xy(self.rgb) * 0.9                             # the rim 10 % past full red
            px = ((xy[:, 0] + 1) / 2 * (size - 1)).astype(int).clip(0, size - 1) + (w - size) // 2
            py = ((1 - (xy[:, 1] + 1) / 2) * (size - 1)).astype(int).clip(0, size - 1) + (h - size) // 2
            counts = np.zeros((h, w), np.float32)
            np.add.at(counts, (py, px), 1)
            level = np.clip(np.log1p(counts) / math.log1p(max(1.0, counts.max())), 0, 1)
            out[..., :3] = tint
            out[..., 3] = (level * 255).astype(np.uint8)
        return as_image(out)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#0B090D"))
        r = self.plot()
        p.setFont(font(9))
        if self.mode == "waveform":
            for v in (0, 256, 512, 768, 1023):
                y = r.bottom() - r.height() * v / 1023
                p.setPen(QPen(QColor(255, 255, 255, 34), 1))
                p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
                p.setPen(QColor("#8A8A92"))
                p.drawText(QRectF(0, y - 8, 30, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, str(v))
        elif self.mode == "histogram":
            p.setPen(QColor("#8A8A92"))
            for i, c in enumerate("RGB"):
                p.drawText(QRectF(0, r.top() + r.height() * i / 3, 30, r.height() / 3),
                           Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, c)
        else:
            size = min(r.width(), r.height())
            c = r.center()
            rad = size / 2 * 0.9
            p.setPen(QPen(QColor(255, 255, 255, 40), 1))
            p.drawEllipse(c, size / 2, size / 2)
            p.drawLine(QPointF(c.x() - size / 2, c.y()), QPointF(c.x() + size / 2, c.y()))
            p.drawLine(QPointF(c.x(), c.y() - size / 2), QPointF(c.x(), c.y() + size / 2))
            for name in grade.HUES:
                hx, hy = grade.hue_point(name)
                at = c + QPointF(hx * rad * 0.75, -hy * rad * 0.75)     # 75 % saturated targets
                p.setPen(QPen(QColor(255, 255, 255, 90), 1))
                p.drawRect(QRectF(at.x() - 5, at.y() - 5, 10, 10))
                p.setPen(QColor("#8A8A92"))
                p.drawText(QRectF(at.x() + 6, at.y() - 16, 28, 14), Qt.AlignmentFlag.AlignLeft, name)
        w, h = int(r.width()), int(r.height())
        if self._cache is None or self._cache.size() != QSize(w, h):
            self._cache = self._image(w, h)
        p.drawImage(r.topLeft(), self._cache)


# ------------------------------------------------------------------------------------------------------ clip strip
class ClipStrip(QWidget):
    """The timeline's video clips in order as thumbnails (graded), numbered, with their start, name and GRADED."""

    chosen = Signal(str)

    def __init__(self):
        super().__init__()
        self.items: list[tuple] = []        # (clip, start, name, graded, thumb QImage)
        self.current: str | None = None
        self.first = 0
        self.setFixedHeight(THUMB_H + 46)

    def set_items(self, items, current):
        self.items, self.current = items, current
        self._keep_visible()
        self.update()

    def _keep_visible(self):
        for i, it in enumerate(self.items):
            if it[0].id == self.current:
                per = max(1, self.width() // (THUMB_W + 14))
                if i < self.first:
                    self.first = i
                elif i >= self.first + per:
                    self.first = i - per + 1
        self.first = max(0, min(self.first, max(0, len(self.items) - 1)))

    def wheelEvent(self, e):
        self.first = max(0, min(len(self.items) - 1, self.first + (1 if e.angleDelta().y() < 0 else -1)))
        self.update()

    def mousePressEvent(self, e):
        i = self.first + int(e.position().x() // (THUMB_W + 14))
        if 0 <= i < len(self.items):
            self.chosen.emit(self.items[i][0].id)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        x = 4.0
        for n, (clip, start, name, done, thumb) in enumerate(self.items[self.first:], self.first + 1):
            if x > self.width():
                break
            r = QRectF(x, 4, THUMB_W, THUMB_H)
            if thumb is not None and not thumb.isNull():
                p.drawImage(r, thumb)
            else:
                p.fillRect(r, QColor("#1A171C"))
            if clip.id == self.current:
                p.setPen(QPen(theme.family_gradient(r.left(), 0, r.right(), 0), 3))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(r.adjusted(-1.5, -1.5, 1.5, 1.5), 3, 3)
            p.setPen(QColor(theme.TEXT))
            p.setFont(font(11, True))
            p.drawText(QRectF(x, r.bottom() + 6, THUMB_W, 16), Qt.AlignmentFlag.AlignLeft, f"{n:02d}  {start}")
            p.setPen(QColor(theme.TEXT_DIM))
            p.setFont(font(10))
            label = name + ("  ·  GRADED" if done else "")
            p.drawText(QRectF(x, r.bottom() + 22, THUMB_W, 16), Qt.AlignmentFlag.AlignLeft,
                       p.fontMetrics().elidedText(label, Qt.TextElideMode.ElideMiddle, THUMB_W))
            x += THUMB_W + 14


# ------------------------------------------------------------------------------------------------------------ page
class ColorPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.clip_id: str | None = None          # the current clip
        self.clipboard: dict | None = None       # Copy Grade
        self.preview: QImage | None = None       # the drag's preview (until the rebuild)
        self._before: build.Timeline | None = None
        self._before_for = None
        self._thumbs: dict = {}
        self._frames = 0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.viewer_slot = QVBoxLayout()
        top.addLayout(self.viewer_slot, 5)
        top.addWidget(self._scopes_panel(), 3)
        lay.addLayout(top, 10)
        strip = panel("strip")
        sv = QVBoxLayout(strip)
        sv.setContentsMargins(12, 8, 12, 6)
        self.strip = ClipStrip()
        self.strip.chosen.connect(self.choose)
        sv.addWidget(self.strip)
        lay.addWidget(strip)
        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        bottom.addWidget(self._primaries_panel(), 3)
        bottom.addWidget(self._curves_panel(), 1)
        lay.addLayout(bottom, 9)
        self.split_key = QPushButton("SPLIT · BEFORE / AFTER")
        self.split_key.setObjectName("split")
        self.split_key.setCheckable(True)
        self.split_key.setToolTip("Show the clip without its grade on the left (Shift+W)")
        self.split_key.toggled.connect(lambda _on: self.win.player.show_current() if not self.win.player.playing
                                       else None)
        self.controls_enabled(False)

    # ------------------------------------------------------------------ panels
    def _scopes_panel(self):
        f = panel("scopes")
        v = QVBoxLayout(f)
        v.setContentsMargins(12, 10, 12, 10)
        row = QHBoxLayout()
        row.addWidget(heading("Scopes"))
        row.addStretch(1)
        self.scope_keys = {}
        for mode, text in (("waveform", "WAVEFORM"), ("histogram", "HISTOGRAM"), ("vector", "VECTOR")):
            b = QPushButton(text)
            b.setObjectName("tab")
            b.setCheckable(True)
            b.setChecked(mode == "waveform")
            b.clicked.connect(lambda _c, m=mode: self.set_scope(m))
            self.scope_keys[mode] = b
            row.addWidget(b)
        v.addLayout(row)
        self.scopes = Scopes()
        v.addWidget(self.scopes, 1)
        mode = settings.get("scope", "waveform")
        if mode in self.scope_keys:
            self.set_scope(mode)
        return f

    def _primaries_panel(self):
        f = panel("primaries")
        v = QVBoxLayout(f)
        v.setContentsMargins(14, 10, 14, 10)
        row = QHBoxLayout()
        row.addWidget(heading("Primaries · wheels"))
        row.addStretch(1)
        self.scrubs = {
            "temperature": Scrub("temperature", "TEMP", -4000, 4000, 10, lambda x: f"{x:+.0f}"),
            "tint": Scrub("tint", "TINT", -100, 100, 0.25, lambda x: f"{x:+.0f}"),
            "contrast": Scrub("contrast", "CONTRAST", 0, 2, 0.002, lambda x: f"{x:.3f}"),
            "pivot": Scrub("pivot", "PIVOT", 0, 1, 0.001, lambda x: f"{x:.3f}"),
            "saturation": Scrub("saturation", "SAT", 0, 2, 0.002, lambda x: f"{x * 50:.1f}"),   # Resolve's 50 = 1.0
        }
        for s in self.scrubs.values():
            s.begin.connect(self.win._knob_begin)
            s.change.connect(self.set_value)
            row.addSpacing(10)
            row.addWidget(s)
        row.addSpacing(10)
        self.reset_key = widgets.SmallKey("refresh", "Reset this clip's grade (Shift+Home)")
        self.reset_key.clicked.connect(self.reset)
        row.addWidget(self.reset_key)
        v.addLayout(row)
        wheels = QHBoxLayout()
        self.wheels = {}
        for key in grade.WHEELS:
            w = Wheel(key)
            w.begin.connect(self.win._knob_begin)
            w.change.connect(self.set_value)
            self.wheels[key] = w
            wheels.addWidget(w, 1)
        v.addLayout(wheels, 1)
        return f

    def _curves_panel(self):
        f = panel("curves")
        v = QVBoxLayout(f)
        v.setContentsMargins(14, 10, 14, 10)
        row = QHBoxLayout()
        row.addWidget(heading("Curves"))
        row.addStretch(1)
        self.curve_keys = {}
        for c in Curves.CHANNELS:
            b = QPushButton("LUMA" if c == "Y" else c)
            b.setObjectName("tab")
            b.setCheckable(True)
            b.setChecked(c == "Y")
            b.clicked.connect(lambda _c, ch=c: self.set_channel(ch))
            self.curve_keys[c] = b
            row.addWidget(b)
        v.addLayout(row)
        self.curves = Curves()
        self.curves.begin.connect(self.win._knob_begin)
        self.curves.change.connect(self.set_value)
        v.addWidget(self.curves, 1)
        row = QHBoxLayout()
        lab = QLabel("LUT")
        lab.setProperty("role", "dim")
        row.addWidget(lab)
        self.lut_combo = QComboBox()
        self.lut_combo.activated.connect(self._lut_chosen)
        row.addWidget(self.lut_combo, 1)
        v.addLayout(row)
        return f

    def set_scope(self, mode: str):
        for m, b in self.scope_keys.items():
            b.setChecked(m == mode)
        self.scopes.set_mode(mode)
        settings.set("scope", mode)

    def set_channel(self, ch: str):
        for c, b in self.curve_keys.items():
            b.setChecked(c == ch)
        self.curves.channel = ch
        self.curves.update()

    # ------------------------------------------------------------------ the current clip
    def video_clips(self) -> list:
        """The timeline's video clips in Resolve's thumbnail order: by start, the higher track first."""
        p = self.win.project
        tracks = [t for t in p.tracks if t.kind == "video"]
        out = [(c.start, -tracks.index(t), c) for t in tracks for c in t.clips]
        return [c for *_k, c in sorted(out, key=lambda x: (x[0], x[1]))]

    def clip_at(self, frame: int):
        for t in reversed([t for t in self.win.project.tracks if t.kind == "video"]):
            if t.hidden:
                continue
            c = t.at(frame)
            if c is not None:
                return c
        return None

    def current(self):
        p = self.win.project
        if self.clip_id:
            try:
                _t, c = p.find(self.clip_id)
                if c.start <= self.win.player.position < c.end:
                    return c
            except (KeyError, EditError, ValueError):
                pass
        c = self.clip_at(self.win.player.position)
        self.clip_id = c.id if c else None
        return c

    def choose(self, clip_id: str):
        """A thumbnail clicked: the playhead goes to the clip (its first frame, or where it was if inside it)."""
        _t, c = self.win.project.find(clip_id)
        self.clip_id = clip_id
        if not c.start <= self.win.player.position < c.end:
            self.win.seek(c.start)
        else:
            self.win.player.show_current()
        self.fill()

    def controls_enabled(self, on: bool):
        for w in (*self.wheels.values(), *self.scrubs.values(), self.curves, self.lut_combo, self.reset_key):
            w.setEnabled(on)

    def fill(self):
        """The strip, the controls and the LUT list from the project and the current clip."""
        clip = self.current()
        items = []
        for c in self.video_clips():
            g = clip_grade(c)
            done = not grade.neutral(g)
            items.append((c, timecode(c.start, self.win.project.rate), self.win.project.media[c.media].name, done,
                          self._thumb(c, g)))
        self.strip.set_items(items, clip.id if clip else None)
        self.controls_enabled(clip is not None)
        g = clip_grade(clip) if clip else grade.normal({})
        for k, w in self.wheels.items():
            w.set_value(g[k])
        for k, s in self.scrubs.items():
            s.set_value(g[k])
        self.curves.set_points(g)
        self._fill_luts(g["lut"])

    def _thumb(self, clip, g):
        base = self.win.analyser.thumbs.get(clip.media)
        if base is None or base.isNull():
            return None
        if grade.neutral(g):
            return base
        k = (clip.media, grade.key(g))
        if k not in self._thumbs:
            try:
                self._thumbs[k] = graded(base, grade.table(g))
            except grade.CubeError:
                self._thumbs[k] = base
        return self._thumbs[k]

    def _fill_luts(self, current: str):
        recent = [x for x in settings.get_list("luts") if x]
        if current and current not in recent:
            recent.insert(0, current)
        self.lut_combo.blockSignals(True)
        self.lut_combo.clear()
        self.lut_combo.addItem("No LUT", "")
        for path in recent:
            self.lut_combo.addItem(os.path.basename(path), path)
        self.lut_combo.addItem("Choose a .cube file…", "?")
        self.lut_combo.setCurrentIndex(max(0, self.lut_combo.findData(current)))
        self.lut_combo.blockSignals(False)

    def _lut_chosen(self, index: int):
        path = self.lut_combo.itemData(index)
        if path == "?":
            path = self.win._ask("lut_file")
            if not path:
                self.fill()
                return
            try:
                grade.read_cube(path)
            except grade.CubeError as e:
                self.win._say("warning", f"That LUT can't be used: {e}")
                self.fill()
                return
            recent = [path] + [x for x in settings.get_list("luts") if x and x != path]
            settings.set("luts", recent[:RECENT_LUTS])
        clip = self.current()
        if clip is not None:
            self.win.edit(lambda p: p.set_props([clip.id], lut=path or ""), "LUT")

    # ------------------------------------------------------------------ changing the grade
    def set_value(self, key: str, value):
        """A control moved: store it on the clip, preview it now, rebuild REBUILD_MS after the last move."""
        clip = self.current()
        if clip is None:
            return
        try:
            self.win.project.set_props([clip.id], **{key: value})
        except EditError as e:
            self.win._say("warning", str(e))
            return
        self.show_preview(clip)
        self.win._grade_timer.start()

    def show_preview(self, clip):
        before = self.before_image()
        if before is None or before.isNull():
            return
        try:
            tbl = grade.table(clip_grade(clip))
        except grade.CubeError:
            tbl = grade.table({**clip_grade(clip), "lut": ""})
        self.preview = graded(before, tbl)
        self.win.viewer.set_image(self.compose(self.preview, before))
        self.scopes.set_image(self.preview)

    def before_image(self) -> QImage | None:
        """The playhead's frame without the current clip's grade, at the viewer's size (player stopped only)."""
        clip = self.current()
        if clip is None or self.win.player.playing:
            return None
        key = (clip.id, id(self.win.timeline))
        if self._before_for != key:
            self.drop_before()
            self._before = build.Timeline(self.win.engine, self.win.project, self.win.sources, ungraded={clip.id})
            self._before_for = key
        pic, _ = self._before.producer.frame(self.win.player.position, *self.win.player.size, sound=False)
        return to_image(pic)

    def drop_before(self):
        if self._before is not None:
            self._before.close()
        self._before, self._before_for = None, None

    def compose(self, after: QImage, before: QImage | None = None) -> QImage:
        if not self.split_key.isChecked():
            self.win.viewer.split = None
            return after
        if before is None:
            before = self.before_image()
        if before is None:
            self.win.viewer.split = None
            return after
        self.win.viewer.split = 0.5
        return split_image(before, after, 0.5)

    def rebuilt(self):
        """The window rebuilt the timeline: the real (MLT) frame replaces the preview."""
        self.preview = None
        self.drop_before()
        self._thumbs.clear() if len(self._thumbs) > 200 else None
        if self.win.page == "COLOR":
            self.fill()

    def shown(self, img: QImage, position: int) -> QImage:
        """The window's frame on its way to the viewer while this page is open: split, scopes, strip."""
        if self.win.player.playing:
            self.win.viewer.split = None
            self._frames += 1
            if self._frames % 3 == 0:
                self.scopes.set_image(img)
            if self.clip_id is None or self.current() is None or self.current().id != self.strip.current:
                self.fill()
                self.win._sync()                      # the status line names the clip
            return img
        before_id = self.strip.current
        self.preview = None
        if self.current() is None or (self.current().id if self.current() else None) != before_id:
            self.fill()
            self.win._sync()
        self.scopes.set_image(img)
        return self.compose(img)

    # ------------------------------------------------------------------ copy, paste, reset
    def copy_grade(self):
        clip = self.current()
        if clip is not None:
            self.clipboard = {k: clip.get(k) for k in GRADE}

    def paste_grade(self, clip_ids=None):
        clip = self.current()
        if self.clipboard is None or clip is None:
            return
        ids = clip_ids or [clip.id]
        data = dict(self.clipboard)
        self.win.edit(lambda p: p.set_props(ids, **data), "Paste grade")

    def grade_from_previous(self):
        """Resolve's "=": the grade of the clip before this one in the strip."""
        clip = self.current()
        clips = self.video_clips()
        if clip is None or clip not in clips or clips.index(clip) == 0:
            return
        prev = clips[clips.index(clip) - 1]
        data = {k: prev.get(k) for k in GRADE}
        self.win.edit(lambda p: p.set_props([clip.id], **data), "Grade from previous clip")

    def reset(self):
        clip = self.current()
        if clip is not None:
            self.win.edit(lambda p: p.set_props([clip.id], **dict(GRADE)), "Reset grade")

    def status(self) -> str:
        clips = self.video_clips()
        clip = self.current()
        done = sum(1 for c in clips if not grade.neutral(clip_grade(c)))
        if clip is None:
            return f"NO CLIP UNDER THE PLAYHEAD · {done} GRADED"
        return f"CLIP {clips.index(clip) + 1:02d} OF {len(clips):02d} · {done} GRADED"
