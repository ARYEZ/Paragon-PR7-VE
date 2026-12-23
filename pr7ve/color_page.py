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

import base64
import copy
import math
import os

import numpy as np
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import (QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QMenu, QPushButton, QSizePolicy, QStackedWidget, QVBoxLayout,
                               QWidget)

from . import (albums, build, colormatch, gallery, grade, gradekeys, groups, lightbox, mlt, nodes, powergrades, remotegrade, settings, shared, splitscreen, theme,
               tracker, versions, widgets, wipes)
from .player import to_image
from .project import GRADE, EditError, Project
from .timeline_view import ORANGE, PEACH, font, timecode

REBUILD_MS = 250
# Resolve's Highlight modes: the chosen part in colour over grey, the matte in black and white, or what the grade changes
HIGHLIGHT_MODES = {"color": "Highlight", "bw": "Highlight B/W", "difference": "Highlight Difference"}
DIFF_GAIN = 4                    # Difference: how much a change is brightened so small ones show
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
MIXER_LABELS = {"": "PARALLEL", "split": "SPLIT"}    # the node strip's word under a group member (else LAYER)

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
        p.drawText(QRectF(0, 0, self.width(), 20), Qt.AlignmentFlag.AlignCenter,
                   self.key.removeprefix("log_").upper())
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
class WarperMesh(QWidget):
    """Resolve's Color Warper (Hue - Saturation): the colour wheel as a polar mesh of WARP_HUES spokes and WARP_RINGS
    rings. Drag a point to turn the colours around it (round the wheel) or change their saturation (in / out);
    double-click a point to put it back. Hues are named by letter (the family's colours only on the page)."""

    begin = Signal()
    change = Signal(str, tuple)
    HUE_NAMES = (("R", 0.0), ("YL", 1 / 6), ("G", 2 / 6), ("CY", 3 / 6), ("B", 4 / 6), ("MG", 5 / 6))
    GRAB = 9                       # px: how near a point the pointer must be

    def __init__(self):
        super().__init__()
        self.points: tuple = ()
        self.chosen: tuple | None = None        # (hue column, ring) being dragged / last touched
        self.setMinimumSize(120, 120)

    def set_points(self, points):
        self.points = grade.warp_points(points)
        self.update()

    def disc(self) -> QRectF:
        side = min(self.width(), self.height()) - 36
        return QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)

    def where(self, h: int, r: int, moved: bool = True) -> QPointF:
        """A mesh point's place on screen (R at the top, hues running clockwise, as Resolve draws it)."""
        d = self.disc()
        dh, ds = 0.0, 0.0
        if moved:
            for ph, pr, mh, ms in self.points:
                if (ph, pr) == (h, r):
                    dh, ds = mh, ms
        turn = h / grade.WARP_HUES + dh
        rad = max(0.0, min(1.0, r / grade.WARP_RINGS + ds)) * d.width() / 2
        a = 2 * math.pi * turn
        return QPointF(d.center().x() + rad * math.sin(a), d.center().y() - rad * math.cos(a))

    def at(self, pos: QPointF):
        best, near = None, self.GRAB
        for h in range(grade.WARP_HUES):
            for r in range(1, grade.WARP_RINGS + 1):
                p = self.where(h, r)
                dist = math.hypot(p.x() - pos.x(), p.y() - pos.y())
                if dist <= near:
                    best, near = (h, r), dist
        return best

    def moved_to(self, h: int, r: int, pos: QPointF) -> tuple:
        """The `warper` value with point (h, r) dragged to `pos`."""
        d = self.disc()
        x, y = pos.x() - d.center().x(), d.center().y() - pos.y()
        turn = math.atan2(x, y) / (2 * math.pi)
        dh = (turn - h / grade.WARP_HUES + 0.5) % 1.0 - 0.5
        ds = min(1.0, math.hypot(x, y) / (d.width() / 2)) - r / grade.WARP_RINGS
        rest = [p for p in self.points if (p[0], p[1]) != (h, r)]
        return grade.warp_points(rest + [(h, r, dh, ds)])

    def mousePressEvent(self, e):
        hit = self.at(e.position())
        self.chosen = hit
        if hit is not None:
            self.begin.emit()
        self.update()

    def mouseMoveEvent(self, e):
        if self.chosen is None or not e.buttons() & Qt.MouseButton.LeftButton:
            return
        self.points = self.moved_to(*self.chosen, e.position())
        self.change.emit("warper", self.points)
        self.update()

    def mouseReleaseEvent(self, _e):
        self.update()

    def mouseDoubleClickEvent(self, e):
        hit = self.at(e.position())
        if hit is None:
            return
        self.begin.emit()
        self.points = grade.warp_points([p for p in self.points if (p[0], p[1]) != hit])
        self.change.emit("warper", self.points)
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        d = self.disc()
        c = d.center()
        p.setPen(QPen(QColor(theme.PANEL_EDGE), 1))
        for r in range(1, grade.WARP_RINGS + 1):           # the rings and spokes where they started
            rad = r / grade.WARP_RINGS * d.width() / 2
            p.drawEllipse(c, rad, rad)
        for h in range(grade.WARP_HUES):
            p.drawLine(c, self.where(h, grade.WARP_RINGS, moved=False))
        p.setPen(QPen(QColor(theme.TEXT_DIM), 1))
        p.setFont(font(9, bold=True))
        for name, turn in self.HUE_NAMES:
            a = 2 * math.pi * turn
            rad = d.width() / 2 + 11
            q = QPointF(c.x() + rad * math.sin(a), c.y() - rad * math.cos(a))
            p.drawText(QRectF(q.x() - 12, q.y() - 7, 24, 14), Qt.AlignmentFlag.AlignCenter, name)
        moved = {(h, r) for h, r, _dh, _ds in self.points}
        p.setPen(QPen(QColor(ORANGE), 1.2))                  # the warped mesh: rings joined through moved points
        for r in range(1, grade.WARP_RINGS + 1):
            path = QPainterPath(self.where(0, r))
            for h in range(1, grade.WARP_HUES + 1):
                path.lineTo(self.where(h % grade.WARP_HUES, r))
            if any(pr == r for _ph, pr in moved):
                p.drawPath(path)
        order = [(h, r) for h in range(grade.WARP_HUES) for r in range(1, grade.WARP_RINGS + 1)]
        order.sort(key=lambda hr: (hr in moved, hr == self.chosen))     # moved points over the rest
        for h, r in order:
            q = self.where(h, r)
            on = (h, r) in moved
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.ACCENT if on else theme.TEXT_DIM))
            rad = 5.0 if (h, r) == self.chosen else (4.0 if on else 2.6)
            p.drawEllipse(q, rad, rad)
        p.end()


class Scrub(QWidget):
    """A label and an orange number you drag left / right (Resolve's scrubbed fields); double-click resets."""

    begin = Signal()
    change = Signal(str, float)

    def __init__(self, key: str, label: str, low: float, high: float, per_px: float, fmt, to_shown=None,
                 default=None):
        super().__init__()
        self.key, self.label, self.low, self.high, self.per_px, self.fmt = key, label, low, high, per_px, fmt
        self.default = GRADE[key] if default is None else default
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
    # Resolve's Curves palette modes: (label, channel); "custom" shows the Y / R / G / B keys
    MODES = (("CUSTOM", "custom"), ("HUE VS HUE", "HH"), ("HUE VS SAT", "HS"), ("HUE VS LUM", "HL"),
             ("LUM VS SAT", "LS"), ("SAT VS SAT", "SS"), ("SAT VS LUM", "SL"))
    FLAT = {"HH": "curve_hue_hue", "HS": "curve_hue_sat", "HL": "curve_hue_lum", "LS": "curve_lum_sat",
            "SS": "curve_sat_sat", "SL": "curve_sat_lum"}
    HUE_NAMES = ("R", "YL", "G", "CY", "B", "MG", "R")

    def __init__(self):
        super().__init__()
        self.channel = "Y"
        self.points = {c: [] for c in (*self.CHANNELS, *self.FLAT)}
        self._drag = None
        self.setMinimumSize(200, 200)

    def flat(self) -> bool:
        return self.channel in self.FLAT

    def periodic(self) -> bool:
        return self.FLAT.get(self.channel) in grade.PERIODIC

    def key(self) -> str:
        return self.FLAT.get(self.channel) or "curve_" + self.channel.lower()

    def set_points(self, values: dict):
        for c in self.CHANNELS:
            self.points[c] = [tuple(p) for p in values.get("curve_" + c.lower(), ())]
        for c, k in self.FLAT.items():
            self.points[c] = [tuple(p) for p in values.get(k, ())]
        self.update()

    def table(self, n: int):
        if self.flat():
            return grade.flat_table(self.points[self.channel], self.periodic(), n)
        return grade.curve_table(self.points[self.channel], n)

    def area(self) -> QRectF:
        foot = 16 if self.flat() else 0                               # room for the axis names
        s = min(self.width() - 8, self.height() - 8 - foot)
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
            if self.flat():                                            # a flat curve's point starts on the curve
                y = float(self.table(1001)[int(round(x * 1000))])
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
        if self.flat():
            p.drawLine(QPointF(a.left(), a.center().y()), QPointF(a.right(), a.center().y()))
            p.setPen(QColor(theme.TEXT_DIM))                            # below the plot: the panel's own colour
            p.setFont(font(7, True))
            names = self.HUE_NAMES if self.periodic() else \
                (("BLACK", "", "", "", "WHITE") if self.channel == "LS" else ("GREY", "", "", "", "FULL"))
            for k, name in enumerate(names):
                x = a.left() + a.width() * k / (len(names) - 1)
                r = QRectF(x - 24, a.bottom() + 2, 48, 14)
                if k == 0:
                    r.moveLeft(a.left())
                elif k == len(names) - 1:
                    r.moveRight(a.right())
                align = Qt.AlignmentFlag.AlignLeft if k == 0 else (
                    Qt.AlignmentFlag.AlignRight if k == len(names) - 1 else Qt.AlignmentFlag.AlignHCenter)
                p.drawText(r, align | Qt.AlignmentFlag.AlignVCenter, name)
        else:
            p.drawLine(a.bottomLeft(), a.topRight())
        table = self.table(256)
        path = QPainterPath(self._to_px(0, float(table[0])))
        for i in range(1, 256):
            path.lineTo(self._to_px(i / 255, float(table[i])))
        colour = "#FFFFFF" if self.channel == "Y" else {"R": theme.ACCENT, "G": PEACH, "B": ORANGE}.get(self.channel,
                                                                                                       ORANGE)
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
        self.vector_zoom = settings.get("vector_zoom", "1") == "2"     # Resolve's vectorscope 2x Zoom
        self.skin_line = settings.get("vector_skin", "0") == "1"       # and Show Skin Tone Indicator
        self.setMinimumSize(260, 200)

    def set_vector_zoom(self, on: bool):
        self.vector_zoom = bool(on)
        settings.set("vector_zoom", "2" if on else "1")
        self._cache = None
        self.update()

    def set_skin_line(self, on: bool):
        self.skin_line = bool(on)
        settings.set("vector_skin", "1" if on else "0")
        self.update()

    def vector_menu(self):
        """The vectorscope's right-click choices: [(label, checked, setter)]."""
        return [("2X ZOOM", self.vector_zoom, self.set_vector_zoom),
                ("SKIN TONE LINE", self.skin_line, self.set_skin_line)]

    def contextMenuEvent(self, e):
        if self.mode != "vector":
            return
        menu = QMenu(self)
        for label, checked, setter in self.vector_menu():
            a = menu.addAction(label)
            a.setCheckable(True)
            a.setChecked(checked)
            a.triggered.connect(lambda on, f=setter: f(on))
        menu.exec(e.globalPos())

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
        elif self.mode == "parade":
            counts = grade.parade(self.rgb, h)[:, ::-1]                       # white at the top
            fill = [np.array(QColor(c).getRgb()[:3], np.float32) for c in (theme.ACCENT, PEACH, ORANGE)]
            third = w // 3
            for ch in range(3):
                x0, x1 = ch * third + (2 if ch else 0), (ch + 1) * third - 2
                n = max(1, x1 - x0)
                cols = np.minimum((np.arange(n) * counts.shape[2] / n).astype(int), counts.shape[2] - 1)
                c = counts[ch][:, cols].astype(np.float32)
                level = np.clip(np.log1p(c) / math.log1p(max(1.0, c.max())), 0, 1)
                out[:, x0:x0 + n, :3] = fill[ch]
                out[:, x0:x0 + n, 3] = (level * 255).astype(np.uint8)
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
        elif self.mode == "cie":
            xy = grade.cie_xy(self.rgb)
            px, py = self.cie_px(xy[:, 0], xy[:, 1], w, h)
            counts = np.zeros((h, w), np.float32)
            np.add.at(counts, (py, px), 1)
            level = np.clip(np.log1p(counts) / math.log1p(max(1.0, counts.max())), 0, 1)
            out[..., :3] = tint
            out[..., 3] = (level * 255).astype(np.uint8)
        else:
            size = min(w, h)
            xy = grade.vector_xy(self.rgb) * 0.9 * (2 if self.vector_zoom else 1)     # the rim 10 % past full red
            if self.vector_zoom:                                             # zoomed: what falls outside is left out
                xy = xy[np.hypot(xy[:, 0], xy[:, 1]) <= 1.0]
            px = ((xy[:, 0] + 1) / 2 * (size - 1)).astype(int).clip(0, size - 1) + (w - size) // 2
            py = ((1 - (xy[:, 1] + 1) / 2) * (size - 1)).astype(int).clip(0, size - 1) + (h - size) // 2
            counts = np.zeros((h, w), np.float32)
            np.add.at(counts, (py, px), 1)
            level = np.clip(np.log1p(counts) / math.log1p(max(1.0, counts.max())), 0, 1)
            out[..., :3] = tint
            out[..., 3] = (level * 255).astype(np.uint8)
        return as_image(out)

    @staticmethod
    def cie_px(x, y, w: int, h: int):
        """CIE x / y -> pixel columns / rows in a w x h plot (x 0..CIE_RANGE[0] across, y 0..CIE_RANGE[1] up)."""
        px = (np.asarray(x) / grade.CIE_RANGE[0] * (w - 1)).astype(int).clip(0, w - 1)
        py = ((1 - np.asarray(y) / grade.CIE_RANGE[1]) * (h - 1)).astype(int).clip(0, h - 1)
        return px, py

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#0B090D"))
        r = self.plot()
        p.setFont(font(9))
        if self.mode in ("waveform", "parade"):
            for v in (0, 256, 512, 768, 1023):
                y = r.bottom() - r.height() * v / 1023
                p.setPen(QPen(QColor(255, 255, 255, 34), 1))
                p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
                p.setPen(QColor("#8A8A92"))
                p.drawText(QRectF(0, y - 8, 30, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, str(v))
            if self.mode == "parade":                                           # the three panes' borders
                p.setPen(QPen(QColor(255, 255, 255, 60), 1))
                for k in (1, 2):
                    x = r.left() + int(r.width()) // 3 * k
                    p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
        elif self.mode == "cie":
            def at(x, y):
                return QPointF(r.left() + x / grade.CIE_RANGE[0] * r.width(),
                               r.bottom() - y / grade.CIE_RANGE[1] * r.height())
            p.setPen(QColor("#8A8A92"))
            for v in (0.2, 0.4, 0.6):
                q = at(v, 0)
                p.drawText(QRectF(q.x() - 15, r.bottom() - 14, 30, 14), Qt.AlignmentFlag.AlignCenter, f"{v:.1f}")
                q = at(0, v)
                p.drawText(QRectF(0, q.y() - 8, 30, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                           f"{v:.1f}")
            for tri, colour, name in ((grade.CIE_2020, QColor(255, 255, 255, 50), "2020"),
                                      (grade.CIE_709, QColor(255, 255, 255, 110), "709")):
                p.setPen(QPen(colour, 1))
                pts = [at(*xy) for xy in tri]
                for i in range(3):
                    p.drawLine(pts[i], pts[(i + 1) % 3])
                p.drawText(QRectF(pts[1].x() + 4, pts[1].y() - 2, 40, 14), Qt.AlignmentFlag.AlignLeft, name)
            p.setPen(QPen(QColor(255, 255, 255, 140), 1))
            w65 = at(*grade.CIE_D65)
            p.drawLine(w65 + QPointF(-4, 0), w65 + QPointF(4, 0))
            p.drawLine(w65 + QPointF(0, -4), w65 + QPointF(0, 4))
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
            zoom = 2 if self.vector_zoom else 1
            for name in grade.HUES:
                hx, hy = grade.hue_point(name)
                if zoom * 0.75 > 1.0:                                   # 2x: the 75 % targets are off the disc
                    break
                at = c + QPointF(hx * rad * 0.75, -hy * rad * 0.75)     # 75 % saturated targets
                p.setPen(QPen(QColor(255, 255, 255, 90), 1))
                p.drawRect(QRectF(at.x() - 5, at.y() - 5, 10, 10))
                p.setPen(QColor("#8A8A92"))
                p.drawText(QRectF(at.x() + 6, at.y() - 16, 28, 14), Qt.AlignmentFlag.AlignLeft, name)
            if self.skin_line:
                sx, sy = grade.skin_direction()
                p.setPen(QPen(QColor(ORANGE), 1, Qt.PenStyle.DashLine))
                p.drawLine(c, c + QPointF(sx * size / 2, -sy * size / 2))
            if zoom == 2:
                p.setPen(QColor("#8A8A92"))
                p.drawText(QRectF(r.left() + 4, r.top() + 2, 40, 14), Qt.AlignmentFlag.AlignLeft, "2X")
        w, h = int(r.width()), int(r.height())
        if self._cache is None or self._cache.size() != QSize(w, h):
            self._cache = self._image(w, h)
        p.drawImage(r.topLeft(), self._cache)


# ------------------------------------------------------------------------------------------------------ clip strip
class NodeStrip(QWidget):
    """Resolve's node graph, serial only: boxes 01, 02 ... joined left to right (wrapping onto more rows), the current
    one outlined in the family gradient; a node that's off is dim, a graded one has an orange dot, one with a window
    a ring. Click = choose, right-click = the node's menu."""

    chosen = Signal(int)
    menu = Signal(int)

    BOX_W, BOX_H, GAP = 58, 40, 18

    def __init__(self):
        super().__init__()
        self.items: list[tuple] = []        # (on, graded, has window)
        self.current = 0
        self.setMinimumHeight(self.BOX_H + 12)

    def set_items(self, items, current):
        self.items, self.current = list(items), current
        self.setMinimumHeight(self._rows() * (self.BOX_H + 14) + 2)
        self.update()

    def _per_row(self) -> int:
        return max(1, int((self.width() - 8 + self.GAP) // (self.BOX_W + self.GAP)))

    def _rows(self) -> int:
        return max(1, -(-len(self.items) // self._per_row()))

    def box(self, i: int) -> QRectF:
        per = self._per_row()
        return QRectF(4 + (i % per) * (self.BOX_W + self.GAP), 6 + (i // per) * (self.BOX_H + 14),
                      self.BOX_W, self.BOX_H)

    def index_at(self, pos) -> int | None:
        for i in range(len(self.items)):
            if self.box(i).contains(pos):
                return i
        return None

    def resizeEvent(self, e):
        self.setMinimumHeight(self._rows() * (self.BOX_H + 14) + 2)
        super().resizeEvent(e)

    def mousePressEvent(self, e):
        i = self.index_at(e.position())
        if i is None:
            return
        self.chosen.emit(i)
        if e.button() == Qt.MouseButton.RightButton:
            self.menu.emit(i)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for i, (on, done, windowed, *rest) in enumerate(self.items):
            r = self.box(i)
            if i + 1 < len(self.items):            # the link to the next node (dashed into a parallel one)
                n = self.box(i + 1)
                beside = len(self.items[i + 1]) > 3 and self.items[i + 1][3]
                p.setPen(QPen(QColor(theme.TEXT_DIM), 1.5, Qt.PenStyle.DashLine if beside else Qt.PenStyle.SolidLine))
                if abs(n.top() - r.top()) < 1:
                    p.drawLine(QPointF(r.right(), r.center().y()), QPointF(n.left(), n.center().y()))
            p.setOpacity(1.0 if on else 0.35)
            p.setPen(QPen(QColor("#3A3236"), 1))
            p.setBrush(QColor("#1A1214"))
            p.drawRoundedRect(r, 5, 5)
            p.setPen(QColor("#FFFFFF"))
            p.setFont(font(13, True))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, f"{i + 1:02d}")
            if done:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(ORANGE))
                p.drawEllipse(QPointF(r.right() - 8, r.top() + 8), 3.5, 3.5)
            if rest and rest[0]:                   # a parallel / layer node: its mixer at the bottom
                p.setPen(QColor(PEACH))
                p.setFont(font(9, True))
                p.drawText(r.adjusted(0, 0, 0, -2), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom,
                           rest[0] if isinstance(rest[0], str) else "PARALLEL")
            if len(rest) > 1 and rest[1]:          # a shared node: SHARED along the top
                p.setPen(QColor(ORANGE))
                p.setFont(font(9, True))
                p.drawText(r.adjusted(0, 2, 0, 0), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, "SHARED")
            if len(rest) > 2 and rest[2]:          # an outside node: OUTSIDE at the bottom
                p.setPen(QColor(PEACH))
                p.setFont(font(9, True))
                p.drawText(r.adjusted(0, 0, 0, -2), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom,
                           "OUTSIDE")
            if len(rest) > 3 and rest[3]:          # its label (Resolve's Node Label) under the box
                p.setPen(QColor(theme.TEXT_DIM))
                p.setFont(font(8.5, True))
                under = QRectF(r.left() - self.GAP / 2 + 1, r.bottom() + 1, r.width() + self.GAP - 2, 12)
                p.drawText(under, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                           p.fontMetrics().elidedText(rest[3].upper(), Qt.TextElideMode.ElideRight,
                                                      int(under.width())))
            if windowed:
                p.setPen(QPen(QColor(PEACH), 1.4))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QPointF(r.left() + 9, r.top() + 9), 4.5, 4.5)
            p.setOpacity(1.0)
            if i == self.current:
                p.setPen(QPen(theme.family_gradient(r.left(), 0, r.right(), 0), 2.5))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(r.adjusted(-1.5, -1.5, 1.5, 1.5), 6, 6)


class MiniTimeline(QWidget):
    """Resolve's COLOR mini timeline: every visible video track's clips drawn to scale (top track first), graded clips
    orange, the clip under the playhead outlined, the playhead a red line. A click or drag moves the playhead."""

    seek = Signal(int)
    ROW_H, GAP, MAX_ROWS = 7, 2, 6

    def __init__(self):
        super().__init__()
        self.lanes: list[list[tuple]] = []   # per track, top first: (start, end, graded, clip id)
        self.length = 1
        self.position = 0
        self.current: str | None = None
        self._fit()

    def _fit(self):
        rows = max(1, min(self.MAX_ROWS, len(self.lanes)))
        self.setFixedHeight(8 + rows * (self.ROW_H + self.GAP))

    def set_data(self, lanes, length: int, position: int, current):
        self.lanes, self.length, self.position, self.current = lanes, max(1, length), position, current
        self._fit()
        self.update()

    def set_position(self, position: int):
        if position != self.position:
            self.position = position
            self.update()

    def x_of(self, frame: float) -> float:
        return 4 + (self.width() - 8) * frame / self.length

    def frame_at(self, x: float) -> int:
        w = max(1, self.width() - 8)
        return int(max(0, min(self.length - 1, round((x - 4) / w * self.length))))

    def mousePressEvent(self, e):
        self.seek.emit(self.frame_at(e.position().x()))

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.MouseButton.LeftButton:
            self.seek.emit(self.frame_at(e.position().x()))

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#141216"))
        for row, lane in enumerate(self.lanes[:self.MAX_ROWS]):
            y = 4 + row * (self.ROW_H + self.GAP)
            for start, end, graded, cid in lane:
                r = QRectF(self.x_of(start), y, max(1.0, self.x_of(end) - self.x_of(start) - 1), self.ROW_H)
                p.fillRect(r, QColor(theme.LED_ORANGE) if graded else QColor("#4A454E"))
                if cid == self.current:
                    p.setPen(QPen(QColor(theme.TEXT), 1.5))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawRect(r.adjusted(-1, -1, 1, 1))
        x = self.x_of(self.position)
        p.setPen(QPen(QColor(theme.ACCENT), 2))
        p.drawLine(QPointF(x, 0), QPointF(x, self.height()))
        p.end()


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


class GalleryStrip(QWidget):
    """Resolve's Gallery: the stills as pictures with their labels. Click chooses one (the wipe's reference),
    double-click applies its grade to the current clip, right-click opens its menu."""

    chosen = Signal(str)
    applied = Signal(str)
    menu = Signal(str)

    def __init__(self):
        super().__init__()
        self.items: list[tuple] = []        # (still id, label, QImage)
        self.current: str | None = None
        self.first = 0
        self.setFixedHeight(THUMB_H + 46)

    def set_items(self, items, current):
        self.items, self.current = items, current
        self.first = max(0, min(self.first, max(0, len(self.items) - 1)))
        self.update()

    def index_at(self, x: float) -> int | None:
        i = self.first + int(x // (THUMB_W + 14))
        return i if 0 <= i < len(self.items) and (x % (THUMB_W + 14)) < THUMB_W + 4 else None

    def wheelEvent(self, e):
        self.first = max(0, min(len(self.items) - 1, self.first + (1 if e.angleDelta().y() < 0 else -1)))
        self.update()

    def mousePressEvent(self, e):
        i = self.index_at(e.position().x())
        if i is None:
            return
        self.chosen.emit(self.items[i][0])
        if e.button() == Qt.MouseButton.RightButton:
            self.menu.emit(self.items[i][0])
        elif e.button() == Qt.MouseButton.MiddleButton:          # Resolve: middle-click applies the grade
            self.applied.emit(self.items[i][0])

    def mouseDoubleClickEvent(self, e):
        i = self.index_at(e.position().x())
        if i is not None and e.button() == Qt.MouseButton.LeftButton:
            self.applied.emit(self.items[i][0])

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.items:
            p.setPen(QColor(theme.TEXT_DIM))
            p.setFont(font(11, True))
            p.drawText(self.rect().adjusted(4, 0, 0, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       "NO STILLS YET · GRAB STILL (CTRL+ALT+G) KEEPS THE FRAME AND ITS GRADE")
            return
        x = 4.0
        for sid, label, img in self.items[self.first:]:
            if x > self.width():
                break
            r = QRectF(x, 4, THUMB_W, THUMB_H)
            if img is not None and not img.isNull():
                p.drawImage(r, img)
            else:
                p.fillRect(r, QColor("#1A171C"))
            if sid == self.current:
                p.setPen(QPen(theme.family_gradient(r.left(), 0, r.right(), 0), 3))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(r.adjusted(-1.5, -1.5, 1.5, 1.5), 3, 3)
            p.setPen(QColor(theme.TEXT))
            p.setFont(font(11, True))
            p.drawText(QRectF(x, r.bottom() + 6, THUMB_W, 16), Qt.AlignmentFlag.AlignLeft,
                       p.fontMetrics().elidedText(label, Qt.TextElideMode.ElideRight, THUMB_W))
            x += THUMB_W + 14


def jpeg_bytes(img: QImage, width: int = gallery.KEEP_WIDTH) -> bytes:
    """The still's picture as JPEG (quality 92), at most `width` wide."""
    if img.width() > width:
        img = img.scaledToWidth(width, Qt.TransformationMode.SmoothTransformation)
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.convertToFormat(QImage.Format.Format_RGB888).save(buf, "JPEG", 92)
    buf.close()
    return bytes(data.data())


# ------------------------------------------------------------------------------------------------------------ page
class ColorPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.clip_id: str | None = None          # the current clip
        self.node = 0                            # the current node (0 = node 01, the clip's own grade props)
        self._tables: dict = {}                  # grade.table cache for the nodes' preview
        self._window_at_press = None             # the window when a viewer drag started
        self.clipboard: dict | None = None       # Copy Grade
        self.preview: QImage | None = None       # the drag's preview (until the rebuild)
        self._before: build.Timeline | None = None
        self._before_for = None
        self._thumbs: dict = {}
        self._frames = 0
        self.box: lightbox.Lightbox | None = None   # the Lightbox, made the first time it's opened
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.viewer_slot = QVBoxLayout()
        top.addLayout(self.viewer_slot, 5)
        top.addWidget(self._scopes_panel(), 3)
        top.addWidget(self._nodes_panel(), 2)
        lay.addLayout(top, 10)
        strip = panel("strip")
        sv = QVBoxLayout(strip)
        sv.setContentsMargins(12, 6, 12, 6)
        sv.setSpacing(4)
        row = QHBoxLayout()
        self.strip_keys = {}
        for name in ("clips", "gallery", "powergrade"):
            b = QPushButton(name.upper())
            b.setObjectName("tab")
            b.setCheckable(True)
            b.setChecked(name == "clips")
            b.clicked.connect(lambda _c, n=name: self.show_strip(n))
            if name == "powergrade":
                b.setToolTip("Stills kept outside the project: their grades are there in every project")
            self.strip_keys[name] = b
            row.addWidget(b)
        self.album_box = QComboBox()             # Resolve's gallery albums (albums.py): the project's stills only
        self.album_box.setObjectName("album")
        self.album_box.setToolTip("The gallery album shown (Color > Gallery Albums)")
        self.album_box.activated.connect(lambda i: self.set_still_album(self.album_box.itemData(i)))
        self.album_box.hide()
        row.addWidget(self.album_box)
        row.addStretch(1)
        self.grab_key = QPushButton("GRAB STILL")
        self.grab_key.setObjectName("tab")
        self.grab_key.setToolTip("Keep this frame and its grade in the gallery (Ctrl+Alt+G)")
        self.grab_key.clicked.connect(self.grab_still)
        self.wipe_key = QPushButton("WIPE")
        self.wipe_key.setObjectName("tab")
        self.wipe_key.setCheckable(True)
        self.wipe_key.setToolTip("Show the chosen still on the left of the viewer (Ctrl+W)")
        self.wipe_key.toggled.connect(lambda _on: self.refresh_view())
        self.splitscreen_key = QPushButton("SPLIT SCREEN")
        self.splitscreen_key.setObjectName("tab")
        self.splitscreen_key.setCheckable(True)
        self.splitscreen_key.setToolTip("Tile the chosen clips, or this clip's versions, in the viewer (Ctrl+Alt+W)")
        self.splitscreen_key.toggled.connect(lambda on: self.set_split_screen(self.split_mode if on else None))
        self.lightbox_key = QPushButton("LIGHTBOX")
        self.lightbox_key.setObjectName("tab")
        self.lightbox_key.setToolTip("Every clip's graded picture in one grid (Color > Lightbox)")
        self.lightbox_key.clicked.connect(lambda: self.toggle_lightbox(True))
        row.addWidget(self.grab_key)
        row.addWidget(self.wipe_key)
        row.addWidget(self.splitscreen_key)
        row.addWidget(self.lightbox_key)
        sv.addLayout(row)
        self.strips = QStackedWidget()
        self.strip = ClipStrip()
        self.strip.chosen.connect(self.choose)
        self.gallery = GalleryStrip()
        self.gallery.chosen.connect(self.choose_still)
        self.gallery.applied.connect(self.apply_still)
        self.gallery.menu.connect(self.still_menu)
        self.strips.addWidget(self.strip)
        self.strips.addWidget(self.gallery)
        self.strips.setFixedHeight(THUMB_H + 46)
        self.mini = MiniTimeline()
        self.mini.seek.connect(self.mini_seek)
        self.mini.setVisible(settings.get("color_mini_timeline", "0") == "1")
        sv.addWidget(self.mini)
        sv.addWidget(self.strips)
        self.still: str | None = None           # the chosen still (the wipe's reference)
        self.wipe_style = wipes.normal(settings.get("wipe_style", "horizontal"))   # Resolve's wipe styles (wipes.py)
        self.wipe_pos = 0.5                     # where the wipe is (0..1; Mix: how much of the live frame)
        self.wipe_invert = False                # Invert Wipe (Alt+W): the sides swapped
        self.album = "gallery"                  # the stills shown: "gallery" (the project's) or "powergrade"
        self.still_album = albums.FIRST         # the project's album on show (albums.py)
        self.powergrades = powergrades.Store()
        self._still_images: dict = {}           # still id -> QImage
        self.last_after: QImage | None = None   # the graded frame last shown (what Grab Still keeps)
        self.split_mode = "clips"               # Split Screen's mode (splitscreen.MODES); `split_on` = it's showing
        self.split_on = False
        self.tiled: list[tuple[str, str]] = []  # what the last split screen showed: (id, label) per tile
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
        for mode, text in (("waveform", "WAVEFORM"), ("parade", "PARADE"), ("histogram", "HISTOGRAM"),
                           ("vector", "VECTOR"), ("cie", "CIE")):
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

    def _nodes_panel(self):
        """Resolve's node editor (serial nodes) with the Window palette under it."""
        f = panel("nodes")
        v = QVBoxLayout(f)
        v.setContentsMargins(12, 10, 12, 10)
        row = QHBoxLayout()
        row.addWidget(heading("Nodes"))
        row.addStretch(1)
        # Resolve's node editor menu: Clip (the clip's own nodes) or Timeline (one grade over the whole timeline)
        self.level_keys = {}
        for level, text, tip in (("pre", "PRE-CLIP", "The clip's colour group's grade, before the clip's own"),
                                 ("clip", "CLIP", "The current clip's nodes"),
                                 ("post", "POST-CLIP", "The clip's colour group's grade, after the clip's own"),
                                 ("timeline", "TIMELINE", "One grade over the whole timeline, after every clip's")):
            k = QPushButton(text)
            k.setObjectName("tab")
            k.setCheckable(True)
            k.setToolTip(tip)
            k.clicked.connect(lambda _=False, lv=level: self.set_level(lv))
            self.level_keys[level] = k
            row.addWidget(k)
        self.level_keys["clip"].setChecked(True)
        self.version_key = QPushButton("VERSION 1")      # Resolve's Local Versions: click for the list
        self.version_key.setObjectName("tab")
        self.version_key.setToolTip("Local grade versions of this clip")
        self.version_key.clicked.connect(self.version_menu)
        row.addWidget(self.version_key)
        self.key_label = QLabel("")                       # grade keyframes: which key the controls edit
        self.key_label.setProperty("role", "dim")
        self.key_label.setToolTip("Grade keyframes: the controls change the key in force at the playhead")
        self.key_label.hide()
        row.addWidget(self.key_label)
        self.add_node_key = QPushButton("+ SERIAL")
        self.add_node_key.setObjectName("tab")
        self.add_node_key.setToolTip("Add a serial node after the current one (Alt+S)")
        self.add_node_key.clicked.connect(self.add_node)
        row.addWidget(self.add_node_key)
        v.addLayout(row)
        self.node_strip = NodeStrip()
        self.node_strip.chosen.connect(self.choose_node)
        self.node_strip.menu.connect(self.node_menu)
        v.addWidget(self.node_strip)
        v.addSpacing(4)
        row = QHBoxLayout()
        row.addWidget(heading("Window"))
        row.addStretch(1)
        self.invert_key = QPushButton("INVERT")
        self.invert_key.setObjectName("tab")
        self.invert_key.setCheckable(True)
        self.invert_key.setToolTip("Correct outside the window instead of inside")
        self.invert_key.clicked.connect(lambda on: self.set_window_value("invert", bool(on)))
        row.addWidget(self.invert_key)
        v.addLayout(row)
        row = QHBoxLayout()
        row.setSpacing(4)
        self.shape_keys = {}
        for shape, text in (("", "NONE"), *((k, n.upper()) for k, n in nodes.SHAPES.items())):
            b = QPushButton(text)
            b.setObjectName("tab")
            b.setCheckable(True)
            b.clicked.connect(lambda _c, s=shape: self.set_shape(s))
            self.shape_keys[shape] = b
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        row = QHBoxLayout()
        row.setSpacing(4)
        self.track_keys = {}
        for what, text, tip in (("back", "◀ TRACK", "Track the window backward from the playhead"),
                                ("forward", "TRACK ▶", "Track the window forward from the playhead"),
                                ("clear", "CLEAR TRACK", "Forget the window's tracking")):
            b = QPushButton(text)
            b.setObjectName("tab")
            b.setToolTip(tip)
            b.clicked.connect(lambda _c, w=what: self.clear_track() if w == "clear"
                              else self.track_window(1 if w == "forward" else -1))
            self.track_keys[what] = b
            row.addWidget(b)
        self.track_label = QLabel("")
        self.track_label.setObjectName("dim")
        row.addWidget(self.track_label)
        row.addStretch(1)
        v.addLayout(row)
        W = nodes.WINDOW
        self.window_scrubs = {
            "x": Scrub("x", "PAN", -0.5, 1.5, 0.002, lambda x: f"{x * 100:.1f}", default=W["x"]),
            "y": Scrub("y", "TILT", -0.5, 1.5, 0.002, lambda x: f"{x * 100:.1f}", default=W["y"]),
            "w": Scrub("w", "WIDTH", 0.005, 3, 0.002, lambda x: f"{x * 100:.1f}", default=W["w"]),
            "h": Scrub("h", "HEIGHT", 0.005, 3, 0.002, lambda x: f"{x * 100:.1f}", default=W["h"]),
            "angle": Scrub("angle", "ROTATE", -180, 180, 0.5, lambda x: f"{x:+.1f}°", default=W["angle"]),
            "soft": Scrub("soft", "SOFT", 0, 1, 0.001, lambda x: f"{x * 100:.1f}", default=W["soft"]),
        }
        grid = QHBoxLayout()
        cols = [QVBoxLayout(), QVBoxLayout()]
        for i, s in enumerate(self.window_scrubs.values()):
            s.setMinimumWidth(96)
            s.begin.connect(self.win._knob_begin)
            s.change.connect(self.set_window_value)
            cols[i % 2].addWidget(s)
        for c in cols:
            grid.addLayout(c, 1)
            grid.addSpacing(8)
        v.addLayout(grid)
        v.addSpacing(4)
        row = QHBoxLayout()
        row.addWidget(heading("Qualifier"))
        self.swatch = QLabel()
        self.swatch.setFixedSize(18, 18)
        row.addWidget(self.swatch)
        row.addStretch(1)
        self.qual_keys = {}
        for key, text, tip in (("pick", "PICK", "Click the viewer to choose the colour this node changes"),
                               ("invert", "INVERT", "Change everything but the chosen colour"),
                               ("highlight", "HIGHLIGHT", "Show what the qualifier chose, the rest grey (Shift+H)"),
                               ("off", "OFF", "Take the qualifier away")):
            b = QPushButton(text)
            b.setObjectName("tab")
            b.setCheckable(key != "off")
            b.setToolTip(tip)
            self.qual_keys[key] = b
            row.addWidget(b)
        self.qual_keys["pick"].toggled.connect(self._picking)
        self.qual_keys["invert"].clicked.connect(lambda on: self.set_qualifier_value("invert", bool(on)))
        self.qual_keys["highlight"].toggled.connect(lambda _on: self.refresh_view())
        self.qual_keys["off"].clicked.connect(self.remove_qualifier)
        v.addLayout(row)
        modes = QHBoxLayout()                      # Resolve's qualifier modes
        self.mode_keys = {}
        for mode, text in nodes.QUALIFIER_MODES.items():
            b = QPushButton(text)
            b.setObjectName("tab")
            b.setCheckable(True)
            b.setToolTip({"hsl": "Choose by hue, saturation and brightness",
                          "rgb": "Choose by red, green and blue, each within its range",
                          "lum": "Choose by brightness alone"}[mode])
            b.clicked.connect(lambda _on, m=mode: self.set_qualifier_value("mode", m))
            self.mode_keys[mode] = b
            modes.addWidget(b)
        modes.addStretch(1)
        v.addLayout(modes)
        Q = nodes.QUALIFIER
        self.qual_scrubs = {
            "hue": Scrub("hue", "HUE", 0, 0.5, 0.0005, lambda x: f"{x * 360:.0f}°", default=Q["hue"]),
            "sat": Scrub("sat", "SAT", 0, 1, 0.001, lambda x: f"{x * 100:.1f}", default=Q["sat"]),
            "lum": Scrub("lum", "LUM", 0, 1, 0.001, lambda x: f"{x * 100:.1f}", default=Q["lum"]),
            "soft": Scrub("soft", "SOFT", 0, 1, 0.001, lambda x: f"{x * 100:.1f}", default=Q["soft"]),
            # RGB mode's ranges
            "red": Scrub("red", "RED", 0, 1, 0.001, lambda x: f"{x * 100:.1f}", default=Q["red"]),
            "green": Scrub("green", "GREEN", 0, 1, 0.001, lambda x: f"{x * 100:.1f}", default=Q["green"]),
            "blue": Scrub("blue", "BLUE", 0, 1, 0.001, lambda x: f"{x * 100:.1f}", default=Q["blue"]),
            # Matte Finesse
            "clean_black": Scrub("clean_black", "CLEAN BLACK", 0, 0.9, 0.001, lambda x: f"{x * 100:.1f}",
                                 default=Q["clean_black"]),
            "clean_white": Scrub("clean_white", "CLEAN WHITE", 0, 0.9, 0.001, lambda x: f"{x * 100:.1f}",
                                 default=Q["clean_white"]),
            "blur": Scrub("blur", "BLUR RADIUS", 0, 1, 0.001, lambda x: f"{x * 100:.1f}", default=Q["blur"]),
            # Key palette: Key Output
            "key_gain": Scrub("key_gain", "KEY GAIN", 0, 2, 0.001, lambda x: f"{x:.3f}", default=Q["key_gain"]),
            "key_offset": Scrub("key_offset", "KEY OFFSET", -1, 1, 0.001, lambda x: f"{x * 100:+.1f}",
                                default=Q["key_offset"]),
        }
        grid = QHBoxLayout()
        cols = [QVBoxLayout() for _ in range(4)]       # four across: Matte Finesse's three add no row
        for i, s in enumerate(self.qual_scrubs.values()):
            s.setMinimumWidth(72)
            s.begin.connect(self.win._knob_begin)
            s.change.connect(self.set_qualifier_value)
            cols[i % 4].addWidget(s)
        for c in cols:
            grid.addLayout(c, 1)
            grid.addSpacing(8)
        v.addLayout(grid)
        v.addStretch(1)
        return f

    def _primaries_panel(self):
        f = panel("primaries")
        v = QVBoxLayout(f)
        v.setContentsMargins(14, 10, 14, 10)
        row = QHBoxLayout()
        self.wheel_heading = heading("Primaries · wheels")
        # The heading may shorten (the tabs say the same): with seven tabs its full width would widen the window.
        self.wheel_heading.setMinimumWidth(0)
        self.wheel_heading.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        row.addWidget(self.wheel_heading)
        self.wheel_tabs = {}
        for name in ("primaries", "log", "hdr", "mixer", "slice", "warper", "blur"):   # Resolve's Primaries / Log /
            #                                                                HDR, RGB Mixer, Color Slice, Warper, Blur
            b = QPushButton("RGB MIXER" if name == "mixer" else name.upper())
            b.setObjectName("tab")
            b.setCheckable(True)
            b.setChecked(name == "primaries")
            b.clicked.connect(lambda _c, n=name: self.show_wheels(n))
            self.wheel_tabs[name] = b
            row.addWidget(b)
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
        self.wheel_pages = QStackedWidget()
        self.wheels = {}
        for keys in (grade.PRIMARY_WHEELS, grade.LOG_WHEELS):
            page = QWidget()
            box = QVBoxLayout(page)
            box.setContentsMargins(0, 0, 0, 0)
            wheels = QHBoxLayout()
            for key in keys:
                w = Wheel(key)
                w.begin.connect(self.win._knob_begin)
                w.change.connect(self.set_value)
                self.wheels[key] = w
                wheels.addWidget(w, 1)
            box.addLayout(wheels, 1)
            if keys == grade.PRIMARY_WHEELS:        # Resolve's second primaries bar (shown as -100..100, Hue 50)
                bar = QHBoxLayout()
                bar.addStretch(1)
                for key, label, fmt, lo, hi in (
                        ("color_boost", "COLOR BOOST", lambda x: f"{x * 100:+.1f}", -1, 1),
                        ("shadows", "SHADOWS", lambda x: f"{x * 100:+.1f}", -1, 1),
                        ("highlights", "HIGHLIGHTS", lambda x: f"{x * 100:+.1f}", -1, 1),
                        ("hue", "HUE", lambda x: f"{50 + x * 100:.1f}", -0.5, 0.5),
                        ("midtone_detail", "MID DETAIL", lambda x: f"{x * 100:+.1f}", -1, 1),
                        ("lum_mix", "LUM MIX", lambda x: f"{x * 100:.1f}", 0, 1)):
                    s = Scrub(key, label, lo, hi, 0.002, fmt)
                    s.setMinimumWidth(150 if key == "color_boost" else 124)   # the label and number never touch
                    s.begin.connect(self.win._knob_begin)
                    s.change.connect(self.set_value)
                    self.scrubs[key] = s
                    bar.addWidget(s)
                    bar.addSpacing(10)
                bar.addStretch(1)
                box.addLayout(bar)
            if keys == grade.LOG_WHEELS:
                ranges = QHBoxLayout()
                ranges.addStretch(1)
                for key, label in (("log_low", "LOW RANGE"), ("log_high", "HIGH RANGE")):
                    s = Scrub(key, label, 0, 1, 0.001, lambda x: f"{x * 100:.1f}")   # Resolve shows 33.3 / 55.0
                    s.begin.connect(self.win._knob_begin)
                    s.change.connect(self.set_value)
                    self.scrubs[key] = s
                    ranges.addWidget(s)
                    ranges.addSpacing(10)
                ranges.addStretch(1)
                box.addLayout(ranges)
            self.wheel_pages.addWidget(page)
        self.wheel_pages.addWidget(self._mixer_page())
        self.wheel_pages.addWidget(self._blur_page())
        self.wheel_pages.addWidget(self._slice_page())
        self.wheel_pages.addWidget(self._hdr_page())
        self.wheel_pages.addWidget(self._warper_page())
        v.addWidget(self.wheel_pages, 1)
        return f

    def _mixer_page(self):
        """Resolve's RGB Mixer: RED / GREEN / BLUE OUTPUT, each with R / G / B gains (-2..2), MONOCHROME and
        PRESERVE LUMINANCE."""
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 6, 0, 0)
        cols = QHBoxLayout()
        for out, row in zip(("RED", "GREEN", "BLUE"), grade.MIX_KEYS):
            col = QVBoxLayout()
            col.addWidget(heading(f"{out} output"))
            for key, src in zip(row, "RGB"):
                s = Scrub(key, src, -2, 2, 0.002, lambda x: f"{x:.2f}")
                s.begin.connect(self.win._knob_begin)
                s.change.connect(self.set_value)
                self.scrubs[key] = s
                col.addWidget(s)
            col.addStretch(1)
            cols.addLayout(col, 1)
            cols.addSpacing(18)
        box.addLayout(cols, 1)
        keys = QHBoxLayout()
        self.mix_keys = {}
        for key, label, tip in (("mix_mono", "MONOCHROME", "Every channel takes the red output's mix (black and white)"),
                                ("mix_preserve", "PRESERVE LUMINANCE",
                                 "Keep each pixel's brightness while colour moves between channels")):
            b = QPushButton(label)
            b.setObjectName("tab")
            b.setCheckable(True)
            b.setToolTip(tip)
            b.clicked.connect(lambda on, k=key: self.set_mix_option(k, on))
            self.mix_keys[key] = b
            keys.addWidget(b)
        keys.addStretch(1)
        box.addLayout(keys)
        return page

    def _slice_page(self):
        """Resolve's Color Slice: one colour range at a time (RED, SKIN, YELLOW ...; a key shows which ranges are
        changed) with its HUE, SAT and DENSITY. It goes into the node's LUT, like the curves."""
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 6, 0, 0)
        keys = QHBoxLayout()
        keys.setSpacing(4)
        self.slice_keys = {}
        self.slice_pages = QStackedWidget()
        for i, (name, _centre) in enumerate(grade.SLICES):
            b = QPushButton(name.upper())
            b.setObjectName("tab")
            b.setCheckable(True)
            b.setChecked(i == 0)
            b.setToolTip(f"The {name} colours (a dot: this range is changed)")
            b.clicked.connect(lambda _c, k=i: self.show_slice(k))
            self.slice_keys[name] = b
            keys.addWidget(b)
            sub_page = QWidget()
            row = QHBoxLayout(sub_page)
            row.setContentsMargins(0, 8, 0, 0)
            for part, label in (("hue", "HUE"), ("sat", "SAT"), ("den", "DENSITY")):
                key = f"slice_{name}_{part}"
                s = Scrub(key, label, -1, 1, 0.002, lambda x: f"{x * 100:+.0f}")
                s.begin.connect(self.win._knob_begin)
                s.change.connect(self.set_value)
                self.scrubs[key] = s
                row.addWidget(s)
                row.addSpacing(12)
            row.addStretch(1)
            self.slice_pages.addWidget(sub_page)
        keys.addStretch(1)
        box.addLayout(keys)
        box.addWidget(self.slice_pages)
        box.addStretch(1)
        return page

    HDR_NAMES = ("global",) + tuple(n for n, _c in grade.HDR_ZONES)

    def _hdr_page(self):
        """Resolve's HDR palette: GLOBAL and six brightness zones (BLACK ... SPECULAR), each with EXPOSURE in stops
        and SAT; a key shows which zones are changed. It goes into the node's LUT, like Color Slice."""
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 6, 0, 0)
        keys = QHBoxLayout()
        keys.setSpacing(4)
        self.hdr_keys = {}
        self.hdr_pages = QStackedWidget()
        for i, name in enumerate(self.HDR_NAMES):
            b = QPushButton(name.upper())
            b.setObjectName("tab")
            b.setCheckable(True)
            b.setChecked(i == 0)
            b.setToolTip("Every brightness" if name == "global" else f"The {name} zone (a dot: this zone is changed)")
            b.clicked.connect(lambda _c, k=i: self.show_hdr(k))
            self.hdr_keys[name] = b
            keys.addWidget(b)
            sub_page = QWidget()
            row = QHBoxLayout(sub_page)
            row.setContentsMargins(0, 8, 0, 0)
            for part, label, lo, hi, text in (("exp", "EXPOSURE", -grade.HDR_STOPS, grade.HDR_STOPS,
                                               lambda x: f"{x:+.2f}"),
                                              ("sat", "SAT", -1, 1, lambda x: f"{(1 + x):.2f}")):
                key = f"hdr_{name}_{part}"
                s = Scrub(key, label, lo, hi, 0.005 if part == "exp" else 0.002, text)
                s.begin.connect(self.win._knob_begin)
                s.change.connect(self.set_value)
                self.scrubs[key] = s
                row.addWidget(s)
                row.addSpacing(12)
            row.addStretch(1)
            self.hdr_pages.addWidget(sub_page)
        keys.addStretch(1)
        box.addLayout(keys)
        box.addWidget(self.hdr_pages)
        box.addStretch(1)
        return page

    def _warper_page(self):
        """Resolve's Color Warper (Hue - Saturation): the mesh, RESET, and what a drag does. It goes into the node's
        LUT, like Color Slice."""
        page = QWidget()
        box = QHBoxLayout(page)
        box.setContentsMargins(0, 6, 0, 0)
        self.warper = WarperMesh()
        self.warper.begin.connect(self.win._knob_begin)
        self.warper.change.connect(self.set_value)
        box.addWidget(self.warper, 1)
        side = QVBoxLayout()
        self.warper_reset = QPushButton("RESET")
        self.warper_reset.setToolTip("Put every point back")
        self.warper_reset.clicked.connect(self.reset_warper)
        side.addWidget(self.warper_reset)
        note = QLabel("DRAG A POINT ROUND THE WHEEL TO TURN ITS COLOURS, IN OR OUT TO CHANGE THEIR SATURATION. "
                      "DOUBLE-CLICK PUTS IT BACK.")
        note.setWordWrap(True)
        note.setMaximumWidth(170)
        note.setStyleSheet(f"color: {theme.TEXT_DIM}; font-size: 11px;")
        side.addWidget(note)
        side.addStretch(1)
        box.addLayout(side)
        return page

    def reset_warper(self):
        clip = self.current()
        if clip is None or not nodes.node_grade(clip, self.node).get("warper"):
            return
        self.win._knob_begin("Reset warper")
        self.set_value("warper", ())

    def show_hdr(self, index: int):
        for k, name in enumerate(self.HDR_NAMES):
            self.hdr_keys[name].setChecked(k == index)
        self.hdr_pages.setCurrentIndex(index)

    def _mark_hdr(self, g: dict):
        for name in self.HDR_NAMES:
            on = any(abs(float(g.get(f"hdr_{name}_{p}", 0.0))) > 1e-6 for p in grade.HDR_PARTS)
            self.hdr_keys[name].setText(name.upper() + (" •" if on else ""))

    def show_slice(self, index: int):
        for k, (name, _c) in enumerate(grade.SLICES):
            self.slice_keys[name].setChecked(k == index)
        self.slice_pages.setCurrentIndex(index)

    def _mark_slices(self, g: dict):
        """A dot on the keys of the ranges this node changes."""
        for name, _c in grade.SLICES:
            on = any(abs(float(g.get(f"slice_{name}_{p}", 0.0))) > 1e-6 for p in grade.SLICE_PARTS)
            self.slice_keys[name].setText(name.upper() + (" •" if on else ""))

    def _blur_page(self):
        """Resolve's Blur palette: RADIUS 0.50 leaves the picture alone, higher blurs it, lower sharpens it. It
        acts inside the node's window and qualifier, so a circle can soften a face or sharpen eyes."""
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 10, 0, 0)
        row = QHBoxLayout()
        s = Scrub("blur_radius", "RADIUS", 0, 1, 0.001, lambda x: f"{x:.2f}")
        s.setMinimumWidth(180)
        s.begin.connect(self.win._knob_begin)
        s.change.connect(self.set_value)
        self.scrubs["blur_radius"] = s
        row.addWidget(s)
        row.addStretch(1)
        box.addLayout(row)
        note = QLabel("0.50 LEAVES THE PICTURE AS IT IS · HIGHER BLURS · LOWER SHARPENS · INSIDE THE NODE'S WINDOW")
        note.setStyleSheet(f"color: {theme.TEXT_DIM}; font-size: 11px;")
        box.addWidget(note)
        box.addStretch(1)
        return page

    def set_mix_option(self, key: str, on: bool):
        """MONOCHROME / PRESERVE LUMINANCE: one Undo step on the current node."""
        if self.current() is None:
            return
        index = self.node
        label = "Monochrome" if key == "mix_mono" else "Preserve luminance"
        self._clip_edit(lambda c: nodes.node_props(c, index, **{key: 1.0 if on else 0.0}), label)

    def show_wheels(self, name: str):
        """PRIMARIES (lift / gamma / gain / offset) or LOG (shadow / midtone / highlight with their ranges)."""
        for n, b in self.wheel_tabs.items():
            b.setChecked(n == name)
        self.wheel_pages.setCurrentIndex({"primaries": 0, "log": 1, "mixer": 2, "blur": 3, "slice": 4, "hdr": 5,
                                          "warper": 6}[name])
        self.wheel_heading.setText({"primaries": "PRIMARIES · WHEELS", "log": "LOG · WHEELS",
                                    "mixer": "RGB MIXER", "blur": "BLUR", "slice": "COLOR SLICE",
                                    "hdr": "HDR · ZONES", "warper": "COLOR WARPER · HUE - SAT"}[name])

    def _curves_panel(self):
        f = panel("curves")
        v = QVBoxLayout(f)
        v.setContentsMargins(14, 10, 14, 10)
        row = QHBoxLayout()
        row.addWidget(heading("Curves"))
        self.curve_mode = QComboBox()
        for label, mode in Curves.MODES:
            self.curve_mode.addItem(label, mode)
        self.curve_mode.activated.connect(lambda i: self.set_curve_mode(self.curve_mode.itemData(i)))
        row.addWidget(self.curve_mode)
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
        self.soft_row = QWidget()                        # Resolve's Custom Curves SOFT CLIP, shown with CUSTOM
        soft = QGridLayout(self.soft_row)               # two rows of two: the panel keeps its width
        soft.setContentsMargins(0, 0, 0, 0)
        lab = QLabel("SOFT CLIP")
        lab.setProperty("role", "dim")
        soft.addWidget(lab, 0, 0)
        for i, (key, label) in enumerate((("soft_low", "LOW"), ("soft_low_soft", "L.SOFT"), ("soft_high", "HIGH"),
                                          ("soft_high_soft", "H.SOFT"))):
            s = Scrub(key, label, 0.0, 1.0 if key in ("soft_low", "soft_high") else 0.5, 0.002,
                      lambda x: f"{x * 100:.1f}")
            s.setMinimumWidth(96)
            s.begin.connect(self.win._knob_begin)
            s.change.connect(self.set_value)
            self.scrubs[key] = s
            soft.addWidget(s, i // 2, 1 + i % 2)
        v.addWidget(self.soft_row)
        row = QHBoxLayout()
        lab = QLabel("LUT")
        lab.setProperty("role", "dim")
        row.addWidget(lab)
        self.lut_combo = QComboBox()
        self.lut_combo.activated.connect(self._lut_chosen)
        row.addWidget(self.lut_combo, 1)
        v.addLayout(row)
        row = QHBoxLayout()                              # Resolve's Color Space Transform, on the node
        lab = QLabel("INPUT")
        lab.setProperty("role", "dim")
        lab.setToolTip("Color Space Transform: the camera's log and gamut, turned into Rec.709 / Gamma 2.4")
        row.addWidget(lab)
        self.cst_combo = QComboBox()
        self.cst_combo.addItem("No transform", "")
        for key, name in grade.CST_INPUTS.items():
            self.cst_combo.addItem(name, key)
        self.cst_combo.activated.connect(lambda i: self.set_cst("cst_in", self.cst_combo.itemData(i)))
        row.addWidget(self.cst_combo, 1)
        lab = QLabel("TONE")
        lab.setProperty("role", "dim")
        row.addWidget(lab)
        self.tone_combo = QComboBox()
        for key, name in grade.CST_TONES.items():
            self.tone_combo.addItem(name.upper(), key)
        self.tone_combo.activated.connect(lambda i: self.set_cst("cst_tone", self.tone_combo.itemData(i)))
        row.addWidget(self.tone_combo)
        v.addLayout(row)
        return f

    def set_cst(self, key: str, value: str):
        """The node's Color Space Transform input ("" = none) or tone mapping, as one Undo step."""
        clip = self.current()
        if clip is None:
            return
        index = self.node
        self._clip_edit(lambda c: nodes.node_props(c, index, **{key: value}), "Color space transform")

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

    def set_curve_mode(self, mode: str):
        """CUSTOM (the Y / R / G / B keys) or one of the flat curves, as Resolve's Curves palette menu."""
        i = self.curve_mode.findData(mode)
        if i >= 0:
            self.curve_mode.setCurrentIndex(i)
        custom = mode == "custom"
        for b in self.curve_keys.values():
            b.setVisible(custom)
        self.soft_row.setVisible(custom)
        if custom:
            ch = next((c for c, b in self.curve_keys.items() if b.isChecked()), "Y")
            self.curves.channel = ch
        else:
            self.curves.channel = mode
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

    level = "clip"           # "pre" | "clip" | "post" | "timeline": which grade the controls change (Resolve's node
                             # editor: Pre-Clip / Clip / Post-Clip group grades, Timeline)

    def set_level(self, level: str):
        self.level = level
        for lv, k in self.level_keys.items():
            k.setChecked(lv == level)
        self.node = 0
        self.preview = None
        self.drop_before()
        if "timelinegrade" in self.win.acts:
            self.win.acts["timelinegrade"].setChecked(level == "timeline")
        self.fill()
        self.win.player.show_current()
        self.win._sync()

    def current(self):
        """What the controls change: the clip under the playhead, its colour group's Pre- / Post-Clip grade (None
        when it isn't in a group), or the timeline grade."""
        p = self.win.project
        if self.level == "timeline":
            return p.timeline_clip()
        c = self.clip_here()
        if self.level in ("pre", "post"):
            gid = groups.of(p, c)
            return p.group_clip(gid, self.level) if gid else None
        return c

    def clip_here(self):
        """The clip under the playhead (the one the strip marks)."""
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
        for w in (*self.wheels.values(), *self.scrubs.values(), self.curves, self.curve_mode, self.lut_combo,
                  self.cst_combo, self.tone_combo, self.reset_key, *self.mix_keys.values(), self.warper,
                  self.warper_reset,
                  self.add_node_key, self.node_strip, self.invert_key, *self.shape_keys.values(),
                  *self.window_scrubs.values(), *self.qual_keys.values(), *self.qual_scrubs.values(),
                  *self.mode_keys.values()):
            w.setEnabled(on)

    def mini_lanes(self) -> list[list[tuple]]:
        """The mini timeline's rows: visible video tracks, top track first, each clip (start, end, graded, id)."""
        p = self.win.project
        out = []
        for t in reversed(p.video_tracks()):
            if t.hidden:
                continue
            out.append([(c.start, c.end, not nodes.neutral(c), c.id) for c in t.clips if not p.is_adjustment(c)])
        return out

    def set_mini_timeline(self, on: bool):
        """Color > Mini Timeline: shows or hides it (remembered)."""
        settings.set("color_mini_timeline", "1" if on else "0")
        self.mini.setVisible(on)
        act = self.win.acts.get("minitimeline")
        if act is not None and act.isChecked() != on:
            act.setChecked(on)
        if on:
            self.fill()

    def mini_seek(self, frame: int):
        self.win._timeline_seek(frame)

    def fill(self):
        """The strip, the controls and the LUT list from the project and the current clip."""
        clip = self.current()
        here = self.clip_here()
        p = self.win.project
        if self.mini.isVisibleTo(self):
            self.mini.set_data(self.mini_lanes(), p.length, self.win._tl_frame(), here.id if here else None)
        items = []
        for c in self.filtered_clips(here):
            gid = groups.of(p, c)
            name = p.media[c.media].name + (f" · {p.groups[gid]['name'].upper()}" if gid else "")
            items.append((c, timecode(c.start + p.start_tc, p.rate), name, not nodes.neutral(c), self._thumb(c)))
        self.strip.set_items(items, here.id if here else None)
        if self.lightbox_open():
            self.box.set_items(self._lightbox_items(), here.id if here else None)
        grouped = groups.of(p, here) is not None
        for lv in ("pre", "post"):
            self.level_keys[lv].setEnabled(grouped or self.level == lv)
        self.controls_enabled(clip is not None)
        chain = nodes.chain(clip) if clip else [{"grade": grade.normal({}), "window": None, "on": True, "label": ""}]
        if (clip.id if clip else None) != getattr(self, "_node_for", None):
            self.node, self._node_for = 0, clip.id if clip else None
        self.node = max(0, min(self.node, len(chain) - 1))
        if clip is not None:
            vs = versions.names(clip)
            self.version_key.setText(f"{vs[versions.current(clip)].upper()} · {versions.current(clip) + 1}/{len(vs)}")
        else:
            self.version_key.setText("VERSION 1")
        at = self.clip_frame() if clip is not None else None
        text = gradekeys.describe(clip, at) if clip is not None and at is not None and self.level == "clip" else ""
        self.key_label.setText(text)
        self.key_label.setVisible(bool(text))
        self.node_strip.set_items([(n["on"], not grade.neutral(n["grade"]), n["window"] is not None,
                                    (MIXER_LABELS.get(nodes.mixer(clip, i), "LAYER") if n.get("parallel")
                                     else False), bool(n.get("shared")), bool(n.get("outside")), n["label"])
                                   for i, n in enumerate(chain)],
                                  self.node)
        g = chain[self.node]["grade"]
        self._fill_window(chain[self.node]["window"])
        self._fill_qualifier(chain[self.node].get("qualifier"), clip is not None)
        for k, w in self.wheels.items():
            w.set_value(g[k])
        for k, s in self.scrubs.items():
            s.set_value(g[k])
        self._mark_slices(g)
        self._mark_hdr(g)
        self.warper.set_points(g["warper"])
        self.wheel_tabs["warper"].setText("WARPER" + (" •" if g["warper"] else ""))
        for k, b in self.mix_keys.items():
            b.setChecked(bool(g[k]))
        self.curves.set_points(g)
        self._fill_luts(g["lut"])
        self.cst_combo.setCurrentIndex(max(0, self.cst_combo.findData(g.get("cst_in") or "")))
        self.tone_combo.setCurrentIndex(max(0, self.tone_combo.findData(g.get("cst_tone") or "simple")))
        self.tone_combo.setEnabled(self.cst_combo.isEnabled() and bool(g.get("cst_in")))

    def _thumb(self, clip):
        base = self.win.analyser.thumbs.get(clip.media)
        if base is None or base.isNull():
            return None
        if nodes.neutral(clip):
            return base
        k = (clip.media, repr(nodes.grade_props(clip)))
        if k not in self._thumbs:
            self._thumbs[k] = self.through_nodes(base, clip)
        return self._thumbs[k]

    def through_nodes(self, img: QImage, clip, at: int | None = None) -> QImage:
        """A picture through the clip's nodes (the render's result, worked out in numpy for the preview); `at` = the
        frame in the clip (where a tracked window is)."""
        a = as_array(img)
        a[..., :3] = nodes.preview(a[..., :3].copy(), clip, self._tables, at=at)
        return as_image(a)

    # ------------------------------------------------------------------ nodes
    def step_node(self, d: int):
        clip = self.current()
        if clip is not None:
            self.choose_node(max(0, min(len(nodes.chain(clip)) - 1, self.node + d)))

    def choose_node(self, index: int):
        self.node = index
        self.fill()
        self.win._sync()

    def _clip_edit(self, fn, label: str):
        """An edit of the current clip's nodes as one Undo step (fn(clip) -> props)."""
        clip = self.current()
        if clip is None:
            return False
        try:
            props = fn(clip)
        except EditError as e:
            self.win._say("warning", str(e))
            return False
        self.win.edit(lambda p: p.set_props([clip.id], **props), label)
        return True

    # ------------------------------------------------------------------ Grade keyframes
    def _key_frame(self):
        clip, at = self.current(), self.clip_frame()
        if clip is None or at is None or not 0 <= at < clip.frames:
            self.win._say("info", "Put the playhead on the clip to key its grade.")
            return None, None
        return clip, at

    def add_grade_key(self, dynamic: bool = False):
        """Resolve's Add Static Keyframe (Ctrl+[) / Add Dynamic Keyframe (Ctrl+]) at the playhead."""
        clip, at = self._key_frame()
        if clip is None:
            return False
        return self._clip_edit(lambda c: gradekeys.add(c, at, dynamic),
                               "Add dynamic keyframe" if dynamic else "Add static keyframe")

    def delete_grade_key(self):
        clip, at = self._key_frame()
        if clip is None:
            return False
        return self._clip_edit(lambda c: gradekeys.remove(c, at), "Delete keyframe")

    def clear_grade_keys(self):
        return self._clip_edit(gradekeys.clear, "Delete all keyframes")

    def jump_grade_key(self, way: int):
        """The playhead to the clip's next (1) / previous (-1) grade keyframe."""
        clip, at = self.current(), self.clip_frame()
        if clip is None or at is None:
            return False
        frames = [f for f in gradekeys.frames(clip) if 0 <= f < clip.frames]
        target = (min((f for f in frames if f > at), default=None) if way > 0
                  else max((f for f in frames if f < at), default=None))
        if target is None:
            return False
        self.win._timeline_seek(clip.start + target)
        return True

    def follow_grade_key(self) -> bool:
        """The key in force at the playhead goes into the controls (no Undo step: what plays doesn't change)."""
        clip, at = self.current(), self.clip_frame()
        if clip is None or at is None or self.level != "clip":
            return False
        props = gradekeys.follow(clip, at)
        if props is None:
            return False
        clip.props.update(props)
        self.fill()
        return True

    # ------------------------------------------------------------------ Local versions
    def new_version(self, copy_grade: bool = True):
        self.node = 0
        return self._clip_edit(lambda c: versions.create(c, copy_grade), "New version")

    def show_version(self, index: int):
        self.node = 0
        return self._clip_edit(lambda c: versions.switch(c, index), "Load version")

    def step_version(self, by: int):
        self.node = 0
        return self._clip_edit(lambda c: versions.step(c, by), "Load version")

    def rename_version(self):
        clip = self.current()
        if clip is None:
            return False
        i = versions.current(clip)
        name = self.win._ask("version_name", versions.names(clip)[i])
        if not name:
            return False
        return self._clip_edit(lambda c: versions.rename(c, i, name), "Rename version")

    def delete_version(self):
        clip = self.current()
        if clip is None:
            return False
        i = versions.current(clip)
        self.node = 0
        return self._clip_edit(lambda c: versions.delete(c, i), "Delete version")

    def version_menu(self):
        clip = self.current()
        if clip is None:
            return
        what = self.win._ask("version_menu", (versions.names(clip), versions.current(clip)))
        if isinstance(what, int):
            self.show_version(what)
        elif what == "new":
            self.new_version(True)
        elif what == "clean":
            self.new_version(False)
        elif what == "rename":
            self.rename_version()
        elif what == "delete":
            self.delete_version()

    def add_node(self):
        """Alt+S: a serial node after the current one, which becomes current."""
        made = {}

        def fn(clip):
            props, made["index"] = nodes.add_node(clip, self.node)
            return props
        if self._clip_edit(fn, "Add serial node"):
            self.node = made["index"]
            self.fill()
            self.win._sync()

    def add_parallel(self, index: int | None = None):
        """Alt+P: a node beside the current one, fed the same picture; their changes add up (Resolve's Parallel
        Mixer)."""
        made = {}
        at = self.node if index is None else index

        def fn(clip):
            props, made["index"] = nodes.add_parallel(clip, at)
            return props
        if self._clip_edit(fn, "Add parallel node"):
            self.node = made["index"]
            self.fill()
            self.win._sync()

    def add_layer(self, index: int | None = None):
        """Resolve's Add Layer Node: a node beside the current one, fed the same picture, laid over the others by the
        group's Layer Mixer mode (Normal: it wins)."""
        made = {}
        at = self.node if index is None else index

        def fn(clip):
            props, made["index"] = nodes.add_layer(clip, at)
            return props
        if self._clip_edit(fn, "Add layer node"):
            self.node = made["index"]
            self.fill()
            self.win._sync()

    def add_splitter(self, index: int | None = None):
        """Resolve's Add Splitter / Combiner Nodes: this node grades red, two new ones green and blue."""
        made = {}
        at = self.node if index is None else index

        def fn(clip):
            props, made["index"] = nodes.add_splitter(clip, at)
            return props
        if self._clip_edit(fn, "Add splitter / combiner"):
            self.node = made["index"]
            self.fill()
            self.win._sync()

    def set_mixer(self, mode: str | None = None, index: int | None = None) -> bool:
        """The current node's group as a Layer Mixer with `mode` ("" = a Parallel Mixer again); None asks."""
        index = self.node if index is None else index
        clip = self.current()
        if clip is None:
            return False
        if mode is None:
            mode = self.win._ask("layer_mode", nodes.mixer(clip, index))
            if mode is None:
                return False
        if mode == nodes.mixer(clip, index):
            return False
        ok = self._clip_edit(lambda c: nodes.set_mixer(c, index, mode), "Layer mixer mode")
        if ok:
            self.fill()
        return bool(ok)

    def add_outside(self, index: int | None = None):
        """Alt+O: a node grading everything outside the current node's window or qualifier (Resolve's Add Outside
        Node); it follows that node's key."""
        made = {}
        at = self.node if index is None else index

        def fn(clip):
            props, made["index"] = nodes.add_outside(clip, at)
            return props
        if self._clip_edit(fn, "Add outside node"):
            self.node = made["index"]
            self.fill()
            self.win._sync()

    def make_serial(self, index: int | None = None):
        index = self.node if index is None else index
        if self._clip_edit(lambda c: nodes.make_serial(c, index), "Make node serial"):
            self.fill()

    def delete_node(self, index: int | None = None):
        index = self.node if index is None else index
        if self._clip_edit(lambda c: nodes.delete_node(c, index), "Delete node"):
            self.node = max(0, index - 1)
            self.fill()
            self.win._sync()

    def toggle_node(self, index: int | None = None):
        """Ctrl+D: the current node off (passes the picture through) or on again."""
        index = self.node if index is None else index
        self._clip_edit(lambda c: nodes.toggle_node(c, index), "Enable / disable node")

    def node_menu(self, index: int):
        what = self.win._ask("node_menu", index)
        if what == "delete":
            self.delete_node(index)
        elif what == "toggle":
            self.toggle_node(index)
        elif what == "reset":
            self.reset_node(index)
        elif what == "label":
            self.label_node(index)
        elif what == "add":
            self.add_node()
        elif what == "outside":
            self.add_outside(index)
        elif what == "keyinput":
            self.key_input(index)
        elif what == "parallel":
            self.add_parallel(index)
        elif what == "layer":
            self.add_layer(index)
        elif what == "splitter":
            self.add_splitter(index)
        elif what == "layermode":
            self.set_mixer(None, index)
        elif what == "serial":
            self.make_serial(index)
        elif what == "share":
            self.share_node(index)
        elif what == "unshare":
            self.unshare_node(index)

    # ------------------------------------------------------------------ Shared nodes (shared.py)
    def share_node(self, index: int | None = None):
        """Save as Shared Node: the node can then be added to other clips, and they all follow its changes."""
        index = self.node if index is None else index
        if self.level != "clip":
            return self.win._say("info", "Shared nodes belong to clips: switch the node graph to CLIP first.")
        self._clip_edit(lambda c: shared.make(self.win.project, c, index), "Save as shared node")

    def unshare_node(self, index: int | None = None):
        index = self.node if index is None else index
        self._clip_edit(lambda c: shared.unshare(c, index), "Unlock shared node")

    def add_shared_node(self, sid: str | None = None):
        """Add Shared Node: one of the project's shared nodes after the current node."""
        if self.level != "clip" or self.current() is None:
            return self.win._say("info", "Choose a clip on the COLOR page first.")
        have = shared.listing(self.win.project)
        if not have:
            return self.win._say("info", "There are no shared nodes yet: right-click a node and choose "
                                         "SAVE AS SHARED NODE.")
        if sid is None:
            sid = self.win._ask("shared_node", [(s, str(n.get("label") or s)) for s, n in have.items()])
            if not sid:
                return
        made = {}

        def fn(clip):
            props, made["index"] = shared.add(self.win.project, clip, sid, self.node, nodes.MAX_NODES)
            return props
        if self._clip_edit(fn, "Add shared node"):
            self.node = made["index"]
            self.fill()
            self.win._sync()

    # ------------------------------------------------------------------ the current node's window
    def clip_frame(self) -> int | None:
        """The playhead's frame in the current clip (tracked windows move with it), None on group / timeline grades."""
        clip = self.current()
        if clip is None or self.level != "clip":
            return None
        return self.win._tl_frame() - clip.start

    def track_window(self, way: int):
        """Resolve's window tracker (pan): follows what's in the current node's window from the playhead to the
        clip's end (way 1) or start (-1) on the ungraded picture, on a thread; the result is one Undo step."""
        clip, w = self.current(), self.window()
        if clip is None or w is None or self.level != "clip":
            return self.win._say("info", "Give the clip's node a window first, then track it.")
        at = self.clip_frame()
        end = clip.frames - 1 if way > 0 else 0
        if not 0 <= at < clip.frames or at == end:
            return self.win._say("info", "Move the playhead into the clip, before its end (or after its start).")
        index, cid, start = self.node, clip.id, clip.start
        snap = self.win.project.to_dict()
        pw, ph = self.win.project.width, self.win.project.height
        tw = tracker.WIDTH
        th = max(2, int(round(tw * ph / pw / 2)) * 2)
        fps = self.win.project.fps

        def work(eng, progress, stop):
            e2 = mlt.Engine(tw, th, fps)
            tl = None
            try:
                tl = build.Timeline(e2, Project.from_dict(snap), ungraded=build.ALL)

                def read(f):
                    pic = tl.producer.picture(start + f, tw, th)
                    return tracker.grey(pic.rgba, pic.width, pic.height)
                return {"points": tracker.track(read, w, at, end, nodes.track_offset(w, at), stop, progress)}
            finally:
                if tl is not None:
                    tl.close()
                e2.close()

        def done(result):
            if result is None:
                return
            if "error" in result:
                return self.win._say("warning", "Tracking stopped: " + result["error"])
            pts = result["points"]
            if len(pts) < 2:
                return self.win._say("info", "The tracker lost the window straight away: make it cover something "
                                             "with detail, away from the picture's edge.")
            span = (min(pts), max(pts))
            try:
                self.win.edit(lambda p: p.set_props([cid], **nodes.set_track(p.find(cid)[1], index, pts, span)),
                              "Track window")
            except EditError as e:
                self.win._say("warning", str(e))
                return
            if span[1] - span[0] < abs(end - at):
                self.win._say("info", f"The tracker lost the window at frame {span[1] if way > 0 else span[0]} of "
                                      "the clip; it stays where tracking stopped.")
        if not self.win.run_job("Tracking window", work, done):
            self.win._say("info", "Another job is still running.")

    def clear_track(self):
        index = self.node
        self._clip_edit(lambda c: nodes.clear_track(c, index), "Clear tracking")

    def window(self):
        clip = self.current()
        return nodes.chain(clip)[self.node]["window"] if clip is not None else None

    def _fill_window(self, w):
        for s, b in self.shape_keys.items():
            b.setChecked(s == (w["shape"] if w else ""))
        self.invert_key.setChecked(bool(w and w["invert"]))
        self.invert_key.setEnabled(w is not None and self.current() is not None)
        shown = w or nodes.WINDOW
        can = w is not None and self.level == "clip" and self.current() is not None
        for k, b in self.track_keys.items():
            b.setEnabled(can and (k != "clear" or bool(w["track"])))
        self.track_label.setText(f"TRACKED · {len(w['track'])} FRAMES" if w and w["track"] else "")
        for k, s in self.window_scrubs.items():
            s.set_value(shown[k])
            s.setEnabled(w is not None and self.current() is not None
                         and not (w["shape"] in nodes.POINTED and k in ("w", "h", "angle"))
                         and not (w["shape"] == "gradient" and k in ("w", "h")))
        self.show_outline()

    def set_shape(self, shape: str):
        """A Window palette key: the node's window takes this shape (NONE takes it away); its place is kept."""
        clip = self.current()
        if clip is None:
            return
        old = self.window()
        if not shape:
            new = None
        elif old is None:
            new = {**nodes.WINDOW, "shape": shape}
        else:
            new = {**old, "shape": shape}
            if shape in nodes.POINTED and old["shape"] not in nodes.POINTED:
                cx, cy, hw, hh = old["x"], old["y"], old["w"] / 2, old["h"] / 2
                new["points"] = ((cx - hw, cy - hh), (cx + hw, cy - hh), (cx + hw, cy + hh), (cx - hw, cy + hh))
        if new is not None and shape in nodes.POINTED and old is None:
            new["points"] = nodes.POLYGON
        index = self.node
        self._clip_edit(lambda c: nodes.set_window(c, index, new), "Window")

    def _put_window(self, new):
        """A drag's change: stored now (one Undo step from its begin), previewed, rebuilt later."""
        clip = self.current()
        if clip is None:
            return
        try:
            self.win.project.set_props([clip.id], **nodes.set_window(clip, self.node, new))
        except EditError as e:
            self.win._say("warning", str(e))
            return
        self._fill_window(nodes.window_of(new))
        self.show_preview(clip)
        self.win._grade_timer.start()

    def set_window_value(self, key: str, value):
        w = self.window()
        if w is None:
            return
        if key == "invert":
            index = self.node
            self._clip_edit(lambda c: nodes.set_window(c, index, {**w, "invert": value}), "Invert window")
            return
        new = dict(w)
        if w["shape"] in nodes.POINTED and key in ("x", "y"):   # the polygon's / curve's centre moves its points
            d = value - w[key]
            k = 0 if key == "x" else 1
            new["points"] = tuple(tuple(c + d if j == k else c for j, c in enumerate(pt)) for pt in w["points"])
        new[key] = value
        self._put_window(new)

    # ------------------------------------------------------------------ the current node's qualifier
    def qualifier(self):
        clip = self.current()
        return nodes.chain(clip)[self.node].get("qualifier") if clip is not None else None

    def _fill_qualifier(self, q, on: bool):
        self.qual_keys["invert"].setChecked(bool(q and q["invert"]))
        for k in ("invert", "off"):
            self.qual_keys[k].setEnabled(on and q is not None)
        shown = q or nodes.QUALIFIER
        mode = shown.get("mode", "hsl")
        hidden = {"hsl": set(nodes.RGB_RANGES), "rgb": {"hue", "sat", "lum"},
                  "lum": {"hue", "sat"} | set(nodes.RGB_RANGES)}[mode]
        for k, s in self.qual_scrubs.items():
            s.set_value(shown[k])
            s.setEnabled(on and q is not None)
            s.setVisible(k not in hidden)
        for m, b in self.mode_keys.items():
            b.setChecked(m == mode)
            b.setEnabled(on and q is not None)
        if q is None:
            self.swatch.setStyleSheet(f"border: 1px dashed {theme.TEXT_DIM}; border-radius: 3px;")
        else:
            self.swatch.setStyleSheet("background: #%02x%02x%02x; border-radius: 3px;" % q["key"])

    def _picking(self, on: bool):
        if on:
            self.cancel_color_match()
        self.win.viewer.picking = bool(on) and self.win.page == "COLOR"
        self.win.viewer.setCursor(Qt.CursorShape.CrossCursor) if on else self.win.viewer.unsetCursor()

    def node_input(self) -> np.ndarray | None:
        """The picture the current node gets (the frame through the nodes before it), RGB bytes."""
        clip, before = self.current(), self.before_image()
        if clip is None or before is None or before.isNull():
            return None
        return nodes.preview(as_array(before)[..., :3].copy(), clip, self._tables, upto=self.node,
                             at=self.clip_frame())

    matching = None          # Color Match: the patch middles clicked so far ([] = waiting for the first), else None

    def start_color_match(self):
        """Resolve's Color Match (colormatch.py): the next two clicks on the viewer are the chart's first patch (dark
        skin) and last (black); then the current node is set so the chart reads as its reference."""
        if self.current() is None:
            self.win._say("warning", "There's no clip under the playhead to match.")
            return
        self.qual_keys["pick"].setChecked(False)
        self.matching = []
        self.win.viewer.picking = True
        self.win.status_left.setText("COLOR MATCH · CLICK THE MIDDLE OF THE CHART'S DARK SKIN PATCH (TOP LEFT)")

    neutral_picking = False  # Pick Neutral: the next click on the viewer is a colour that should be grey
    neutral_wheel = "gamma"  # which wheel balances it (grade.neutral_wheel)

    def start_neutral_pick(self, wheel: str = "gamma"):
        """Resolve's neutral pickers: the next click on the viewer is something that should be grey; the current
        node's Lift, Gamma or Gain is balanced so it is (grade.neutral_wheel)."""
        if self.current() is None:
            self.win._say("warning", "There's no clip under the playhead to balance.")
            return
        self.cancel_color_match()
        self.qual_keys["pick"].setChecked(False)
        self.neutral_picking = True
        self.neutral_wheel = wheel
        self.win.viewer.picking = True
        where = {"lift": "A SHADOW", "gain": "A HIGHLIGHT"}.get(wheel, "SOMETHING")
        self.win.status_left.setText(f"PICK NEUTRAL ({wheel.upper()}) · CLICK {where} THAT SHOULD BE GREY")

    def _neutral_click(self, fx: float, fy: float):
        self.neutral_picking = False
        self.win.viewer.picking = False
        clip, rgb = self.current(), self.node_input()
        if clip is None or rgb is None:
            self.win._say("warning", "Stop playback to pick a neutral.")
            return
        h, w = rgb.shape[:2]
        x, y = min(w - 1, max(0, int(fx * w))), min(h - 1, max(0, int(fy * h)))
        patch = rgb[max(0, y - 1):y + 2, max(0, x - 1):x + 2].reshape(-1, 3)     # a 3 x 3 average, as the qualifier
        index = self.node
        try:
            change = grade.neutral_wheel(nodes.node_grade(clip, index), patch, self.neutral_wheel)
        except ValueError as e:
            self.win._say("warning", str(e))
            return
        self._clip_edit(lambda c: nodes.node_props(c, index, **change), "Pick neutral")
        self.win.status_left.setText("PICK NEUTRAL · DONE")

    def cancel_color_match(self):
        if self.matching is not None:
            self.matching = None
            self.win.viewer.picking = False

    def _color_match_click(self, fx: float, fy: float):
        self.matching.append((fx, fy))
        if len(self.matching) < 2:
            self.win.status_left.setText("COLOR MATCH · NOW THE MIDDLE OF THE BLACK PATCH (BOTTOM RIGHT)")
            return
        first, last = self.matching
        self.cancel_color_match()
        clip, rgb = self.current(), self.node_input()
        if clip is None or rgb is None:
            self.win._say("warning", "Stop playback to match the chart.")
            return
        index = self.node
        try:
            change = colormatch.match(nodes.node_grade(clip, index), rgb, first, last)
        except ValueError as e:
            self.win._say("warning", str(e))
            return
        self._clip_edit(lambda c: nodes.node_props(c, index, **change), "Color match")
        self.win.status_left.setText("COLOR MATCH · DONE")

    def pick_at(self, fx: float, fy: float):
        """The picker's click: the colour there (in what this node gets) becomes the qualifier's key (or, during a
        Color Match, a patch middle)."""
        if self.matching is not None:
            self._color_match_click(fx, fy)
            return
        if self.neutral_picking:
            self._neutral_click(fx, fy)
            return
        self.qual_keys["pick"].setChecked(False)
        rgb = self.node_input()
        if rgb is None:
            return
        h, w = rgb.shape[:2]
        x, y = min(w - 1, max(0, int(fx * w))), min(h - 1, max(0, int(fy * h)))
        patch = rgb[max(0, y - 1):y + 2, max(0, x - 1):x + 2].reshape(-1, 3)     # a 3 x 3 average, as Resolve's
        key = tuple(int(round(v)) for v in patch.mean(axis=0))
        q = self.qualifier() or dict(nodes.QUALIFIER)
        index = self.node
        self._clip_edit(lambda c: nodes.set_qualifier(c, index, {**q, "key": key}), "Qualifier")

    def set_qualifier_value(self, key: str, value):
        q = self.qualifier()
        clip = self.current()
        if q is None or clip is None:
            return
        if key == "invert":
            index = self.node
            self._clip_edit(lambda c: nodes.set_qualifier(c, index, {**q, "invert": value}), "Invert qualifier")
            return
        if key == "mode":
            index = self.node
            if value != q["mode"]:
                self._clip_edit(lambda c: nodes.set_qualifier(c, index, {**q, "mode": value}), "Qualifier mode")
            else:
                self._fill_qualifier(q, True)        # a click on the mode it's in: the key stays lit
            return
        try:
            self.win.project.set_props([clip.id], **nodes.set_qualifier(clip, self.node, {**q, key: value}))
        except EditError as e:
            self.win._say("warning", str(e))
            return
        self.show_preview(clip)
        self.win._grade_timer.start()

    def remove_qualifier(self):
        index = self.node
        self._clip_edit(lambda c: nodes.set_qualifier(c, index, None), "Remove qualifier")

    def toggle_highlight(self):
        self.qual_keys["highlight"].toggle()

    def refresh_view(self):
        if not self.win.player.playing:
            self.win.player.show_current()

    def highlight_mode(self) -> str:
        mode = str(settings.get("highlight_mode", "color"))
        return mode if mode in HIGHLIGHT_MODES else "color"

    def set_highlight_mode(self, mode: str):
        """Color > Highlight Mode: remembered, and the viewer shows it at once (Highlight is switched on)."""
        if mode not in HIGHLIGHT_MODES:
            return
        settings.set("highlight_mode", mode)
        if not self.qual_keys["highlight"].isChecked():
            self.qual_keys["highlight"].setChecked(True)          # refreshes the view
        else:
            self.refresh_view()
        self.win._sync()

    def highlighted(self, img: QImage, before: QImage | None = None) -> QImage:
        """Resolve's Highlight (Shift+H) in its three modes: the current node's selection as it shows with the rest mid
        grey, that selection as a black and white matte, or Difference: what the clip's grade changes, brightened
        DIFF_GAIN times on black (no window or qualifier needed)."""
        clip = self.current()
        if not self.qual_keys["highlight"].isChecked() or clip is None:
            return img
        mode = self.highlight_mode()
        if mode == "difference":
            if before is None and not self.win.player.playing:
                before = self.before_image()
            if before is None or before.isNull() or before.size() != img.size():
                return img
            a, b = as_array(img), as_array(before)
            d = np.abs(a[..., :3].astype(np.int16) - b[..., :3].astype(np.int16)) * DIFF_GAIN
            a[..., :3] = np.clip(d, 0, 255).astype(np.uint8)
            return as_image(a)
        n = nodes.chain(clip)[self.node]
        rgb = self.node_input()
        if rgb is None or (n["window"] is None and n.get("qualifier") is None):
            return img
        if n["window"] is not None:
            n = dict(n, window=nodes.at_frame(n["window"], self.clip_frame()))
        m = nodes.node_matte(rgb, n)
        a = as_array(img)
        if a.shape[:2] != rgb.shape[:2]:
            return img
        m = m[..., None]
        if mode == "bw":
            a[..., :3] = np.clip(255 * m + 0.5, 0, 255).astype(np.uint8)
        else:
            a[..., :3] = np.clip(a[..., :3] * m + 128 * (1 - m) + 0.5, 0, 255).astype(np.uint8)
        return as_image(a)

    def show_outline(self):
        """The current node's window drawn over the viewer (COLOR page only)."""
        v = self.win.viewer
        w = self.window() if self.win.page == "COLOR" else None
        if w is None:
            v.set_window(None)
            return
        pw, ph = self.win.project.width, self.win.project.height
        w = nodes.at_frame(w, self.clip_frame())          # where the tracker has it on this frame
        pts = nodes.outline(w, pw, ph)
        v.set_window(pts, closed=w["shape"] != "gradient",
                     handles=list(w["points"]) if w["shape"] in nodes.POINTED else [], centre=(w["x"], w["y"]))

    def window_begin(self):
        self.win._knob_begin()
        self._window_at_press = self.window()

    def window_drag(self, index: int, dx: float, dy: float):
        """A drag on the viewer, in frame fractions since the press: index -1 moves the window, n a polygon point."""
        w = self._window_at_press
        if w is None:
            return
        new = dict(w)
        if index < 0:
            new["x"], new["y"] = w["x"] + dx, w["y"] + dy
            new["points"] = tuple((x + dx, y + dy) for x, y in w["points"])
        else:
            pts = list(w["points"])
            x, y = pts[index]
            pts[index] = (x + dx, y + dy)
            new["points"] = tuple(pts)
        self._put_window(new)

    def _fill_luts(self, current: str):
        recent = [x for x in settings.get_list("luts") if x]
        if current and current not in recent:
            recent.insert(0, current)
        self.lut_combo.blockSignals(True)
        self.lut_combo.clear()
        self.lut_combo.addItem("No LUT", "")
        for path in recent:
            self.lut_combo.addItem(os.path.basename(path), path)
        self.lut_combo.addItem("Choose a .cube or .dctl file…", "?")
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
                grade.check_lut(path)
            except grade.CubeError as e:
                self.win._say("warning", f"That LUT can't be used: {e}")
                self.fill()
                return
            recent = [path] + [x for x in settings.get_list("luts") if x and x != path]
            settings.set("luts", recent[:RECENT_LUTS])
        clip = self.current()
        if clip is not None:
            index = self.node
            self._clip_edit(lambda c: nodes.node_props(c, index, lut=path or ""), "LUT")

    # ------------------------------------------------------------------ changing the grade
    def set_value(self, key: str, value):
        """A control moved: store it on the clip, preview it now, rebuild REBUILD_MS after the last move."""
        clip = self.current()
        if clip is None:
            return
        try:
            self.win.project.set_props([clip.id], **nodes.node_props(clip, self.node, **{key: value}))
        except EditError as e:
            self.win._say("warning", str(e))
            return
        self.show_preview(clip)
        self.win._grade_timer.start()

    def show_preview(self, clip):
        before = self.before_image()
        if before is None or before.isNull():
            return
        # Bypass Color Grades: the viewer stays ungraded while the controls change the grade
        self.preview = before if getattr(self.win, "bypass_grades", False) else \
            self.through_nodes(before, clip, self.clip_frame())
        self.last_after = self.preview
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

    # ---------------------------------------------------------------- Split Screen (Resolve: View > Split Screen)
    def set_split_screen(self, mode: str | None):
        """Split Screen on in a mode ("clips" | "versions"), or off (None)."""
        if mode is not None:
            self.split_mode = mode
        self.split_on = mode is not None
        self.splitscreen_key.blockSignals(True)
        self.splitscreen_key.setChecked(self.split_on)
        self.splitscreen_key.blockSignals(False)
        self.win._sync_split_screen()
        self.refresh_view()

    def split_tiles(self) -> list[tuple[str, str, QImage]]:
        """(id, label, picture) per tile at the viewer's size: the chosen clips graded as they play, or the current
        clip's versions (its ungraded frame through each version's nodes)."""
        p, w = self.win.project, self.win
        size = w.player.size
        if self.split_mode == "versions":
            clip = self.current()
            before = self.before_image() if clip is not None and self.level == "clip" else None
            if before is None or before.isNull():
                return []
            out = []
            shown = versions.current(clip)
            for i, v in enumerate(versions.listing(clip)):
                stand = type(clip)(clip.id, clip.media, clip.start, clip.src_in, clip.src_out,
                                   props=dict(v.get("grade") or {}))
                img = before if i == shown and getattr(w, "bypass_grades", False) else self.through_nodes(before, stand)
                out.append((str(i), v["name"].upper(), img))
            return out
        here = self.clip_here()
        ids = splitscreen.clip_ids(p, w._chosen_clips(), here.id if here is not None else None)
        out = []
        for n, cid in enumerate(ids, 1):
            c = p.find(cid)[1]
            pic, _ = w.timeline.producer.frame(splitscreen.frame_for(c, w.player.position), *size, sound=False)
            out.append((cid, f"{n}  {p.media[c.media].name}", to_image(pic)))
        return out

    def split_screen_image(self, size: QSize) -> QImage | None:
        tiles = self.split_tiles()
        if not tiles:
            self.tiled = []
            return None
        self.tiled = [(i, label) for i, label, _img in tiles]
        here = self.clip_here()
        lit = str(versions.current(here)) if self.split_mode == "versions" and here is not None else \
            (here.id if here is not None else None)
        out = QImage(size, QImage.Format.Format_RGB32)
        out.fill(QColor("#000000"))
        qp = QPainter(out)
        qp.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        qp.setFont(font(max(8, size.height() // 40), True))
        for (tid, label, img), (x, y, tw, th) in zip(tiles, splitscreen.cells(len(tiles), size.width(),
                                                                            size.height())):
            qp.drawImage(QRectF(x, y, tw, th), img)
            band = max(14, th // 9)
            qp.fillRect(QRectF(x, y + th - band, tw, band), QColor(0, 0, 0, 170))
            qp.setPen(QColor(theme.ON_DARK))
            qp.drawText(QRectF(x + 6, y + th - band, tw - 12, band),
                        Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, label)
            if tid == lit:
                qp.setPen(QPen(QColor(theme.ACCENT), 2))
                qp.setBrush(Qt.BrushStyle.NoBrush)
                qp.drawRect(QRectF(x + 1, y + 1, tw - 2, th - 2))
        qp.end()
        return out

    def compose(self, after: QImage, before: QImage | None = None) -> QImage:
        if self.split_on and not self.win.player.playing:
            tiled = self.split_screen_image(after.size())
            if tiled is not None:
                self.win.viewer.split = None
                self.win.viewer.split_label = ""
                return tiled
        after = self.highlighted(after, before)
        ref = self.wipe_image(after.size())
        if ref is not None:                                  # Resolve's reference wipe, in the chosen style
            self.win.viewer.split = wipes.line(self.wipe_style, self.wipe_pos)
            self.win.viewer.split_label = "STILL " + self._still(self.still)["label"].upper()
            if self.wipe_invert:
                self.win.viewer.split_label = "LIVE"
            if ref.size() != after.size():
                return after
            return as_image(wipes.compose(as_array(ref), as_array(after), self.wipe_style, self.wipe_pos,
                                          self.wipe_invert))
        self.win.viewer.split_label = ""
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
            self.fill_gallery()

    def shown(self, img: QImage, position: int) -> QImage:
        """The window's frame on its way to the viewer while this page is open: split, scopes, strip."""
        if self.win.player.playing:
            self.win.viewer.split = None
            self._frames += 1
            if self._frames % 3 == 0:
                self.scopes.set_image(img)
            here = self.clip_here()
            if self.level != "timeline" and (self.clip_id is None or here is None or here.id != self.strip.current):
                self.fill()
                self.win._sync()                      # the status line names the clip
            return img
        self.mini.set_position(position)
        before_id = self.strip.current
        self.preview = None
        here = self.clip_here()
        if self.level != "timeline" and (here is None or here.id != before_id):
            self.fill()
            self.win._sync()
            self.follow_grade_key()
        elif self.follow_grade_key():
            pass
        else:
            w = self.window()
            if w is not None and w["track"]:
                self.show_outline()                  # a tracked window's outline follows the playhead
        self.scopes.set_image(img)
        self.last_after = img
        return self.compose(img)

    # ------------------------------------------------------------------ gallery
    # ---------------------------------------------------------------- Lightbox (Resolve: View > Lightbox)
    def _lightbox_items(self):
        p = self.win.project
        return [(c, timecode(c.start + p.start_tc, p.rate), p.media[c.media].name, not nodes.neutral(c), self._thumb(c),
                 versions.names(c)[versions.current(c)] if len(versions.names(c)) > 1 else "")
                for c in self.filtered_clips(self.clip_here())]

    def step_clip(self, direction: int):
        """Up / Down on COLOR: the clip before / after the current one in the strip's order (the clip filter's clips),
        its first frame under the playhead. With no clip under the playhead: the next one after / before it."""
        here = self.clip_here()
        clips = self.filtered_clips(here)
        if not clips:
            return
        if here is not None and any(c.id == here.id for c in clips):
            i = next(n for n, c in enumerate(clips) if c.id == here.id) + direction
        else:
            at = self.win.player.position
            later = [n for n, c in enumerate(clips) if c.start > at]
            i = later[0] if direction > 0 and later else (later[0] - 1 if later else len(clips) - 1)
        if 0 <= i < len(clips):
            self.clip_id = clips[i].id
            self.win.seek(clips[i].start)
            self.fill()

    def filtered_clips(self, here=None) -> list:
        """The clips the strip and the Lightbox show under the clip filter (the current clip always stays)."""
        from . import clipfilter
        return clipfilter.shown(self.win.project, self.video_clips(), self.clip_filter, here)

    @property
    def clip_filter(self) -> str:
        from . import clipfilter
        mode = settings.get("color_clip_filter", "all")
        return mode if mode in clipfilter.FILTERS else "all"

    def set_clip_filter(self, mode: str):
        """Resolve's thumbnail timeline filter (setting `color_clip_filter`)."""
        from . import clipfilter
        if mode not in clipfilter.FILTERS:
            return
        settings.set("color_clip_filter", mode)
        for key in clipfilter.FILTERS:
            a = self.win.acts.get("clipfilter_" + key)
            if a is not None:
                a.setChecked(key == mode)
        self.fill()

    def lightbox_open(self) -> bool:
        return self.box is not None and self.box.isVisible()

    def toggle_lightbox(self, on: bool | None = None):
        """Every clip's graded picture over the whole page; a click picks the clip, Esc / CLOSE goes back."""
        on = not self.lightbox_open() if on is None else on
        if on and self.box is None:
            self.box = lightbox.Lightbox(self)
            self.box.chosen.connect(self._lightbox_chosen)
            self.box.closed.connect(lambda: self.toggle_lightbox(False))
        if self.box is None:
            return
        if on:
            self.box.setGeometry(self.rect())
            clip = self.clip_here()
            self.box.set_items(self._lightbox_items(), clip.id if clip else None)
            self.box.show()
            self.box.raise_()
            self.box.grid.setFocus()
        else:
            self.box.hide()
        if "lightbox" in self.win.acts:
            self.win.acts["lightbox"].setChecked(on)

    def _lightbox_chosen(self, clip_id: str):
        self.choose(clip_id)

    def resizeEvent(self, e):
        if self.box is not None:
            self.box.setGeometry(self.rect())
        super().resizeEvent(e)

    def show_strip(self, name: str):
        """CLIPS or GALLERY under the viewer (Resolve's Clips and Gallery buttons)."""
        for n, b in self.strip_keys.items():
            b.setChecked(n == name)
        self.strips.setCurrentWidget(self.strip if name == "clips" else self.gallery)
        self.album_box.setVisible(name == "gallery")
        if name != "clips":
            self.album = name
            self.still = None
            self.fill_gallery()

    def _still(self, sid: str) -> dict:
        """A still by id: a PowerGrade's from the album's file, else the project's. EditError when it's gone."""
        if powergrades.is_power(sid):
            return self.powergrades.find(sid)
        return gallery.find(self.win.project, sid)

    def album_stills(self) -> list[dict]:
        if self.album == "powergrade":
            return self.powergrades.load()
        p = self.win.project
        if not albums.exists(p, self.still_album):
            self.still_album = albums.listing(p)[0]["id"]
        return albums.stills_in(p, self.still_album)

    def _fill_albums(self):
        p = self.win.project
        self.album_box.blockSignals(True)
        self.album_box.clear()
        for a in albums.listing(p):
            self.album_box.addItem(a["name"].upper(), a["id"])
        i = self.album_box.findData(self.still_album)
        self.album_box.setCurrentIndex(max(0, i))
        self.album_box.blockSignals(False)
        self.album_box.setVisible(self.album == "gallery" and self.strips.currentWidget() is self.gallery)

    def set_still_album(self, aid: str):
        """Shows another of the project's albums in the gallery."""
        if aid and albums.exists(self.win.project, aid):
            self.still_album = aid
            self.still = None
        self.fill_gallery()

    def new_album(self, name: str | None = None) -> str | None:
        """Resolve's Add Album: a new, empty album, shown."""
        made = []
        if self.win.edit(lambda p: made.append(albums.add(p, name)), "New album") and made:
            self.show_strip("gallery")
            self.set_still_album(made[0])
            return made[0]
        return None

    def rename_album(self, aid: str | None = None, name: str | None = None) -> bool:
        aid = aid or self.still_album
        if name is None:
            name = self.win._ask("album_name", albums.name_of(self.win.project, aid))
            if not name:
                return False
        ok = self.win.edit(lambda p: albums.rename(p, aid, name), "Rename album")
        self.fill_gallery()
        return bool(ok)

    def delete_album(self, aid: str | None = None) -> bool:
        """Resolve's Delete Album: the album and its stills (one Undo step); the last album stays."""
        p = self.win.project
        aid = aid or self.still_album
        if len(albums.listing(p)) < 2:
            self.win._say("info", "The gallery keeps at least one album.")
            return False
        n = len(albums.stills_in(p, aid))
        if n and not self.win._ask("delete_album", (albums.name_of(p, aid), n)):
            return False
        ok = self.win.edit(lambda q: albums.delete(q, aid), "Delete album")
        self.fill_gallery()
        return bool(ok)

    def move_still(self, sid: str | None = None, aid: str | None = None) -> bool:
        """Moves a still into another of the project's albums (Resolve's drag onto an album)."""
        sid = sid or self.still
        if sid is None or powergrades.is_power(sid):
            return False
        p = self.win.project
        if aid is None:
            others = [(a["id"], a["name"]) for a in albums.listing(p) if a["id"] != albums.of(p, gallery.find(p, sid))]
            if not others:
                self.win._say("info", "Add another album first (Color > Gallery Albums > New Album).")
                return False
            aid = self.win._ask("album_choice", others)
            if not aid:
                return False
        ok = self.win.edit(lambda q: albums.put(q, [sid], aid), "Move still")
        self.fill_gallery()
        return bool(ok)

    def still_image(self, sid: str) -> QImage | None:
        if sid not in self._still_images:
            try:
                s = self._still(sid)
            except EditError:
                return None
            img = QImage.fromData(gallery.picture(s), "JPEG")
            self._still_images[sid] = None if img.isNull() else img
        return self._still_images[sid]

    def fill_gallery(self):
        stills = self.album_stills()
        ids = {s["id"] for s in stills}
        if self.still not in ids:
            self.still = stills[-1]["id"] if stills else None
        for sid in [k for k in self._still_images if k not in ids and powergrades.is_power(k) ==
                    (self.album == "powergrade")]:
            del self._still_images[sid]
        self.gallery.set_items([(s["id"], s["label"], self.still_image(s["id"])) for s in stills], self.still)
        self.wipe_key.setEnabled(self.still is not None)
        if self.still is None and self.wipe_key.isChecked():
            self.wipe_key.setChecked(False)
        self._fill_albums()

    def choose_still(self, sid: str):
        self.still = sid
        self.fill_gallery()
        self.refresh_view()

    def wipe_image(self, size) -> QImage | None:
        if not self.wipe_key.isChecked() or self.still is None:
            return None
        img = self.still_image(self.still)
        if img is None:
            return None
        return img.scaled(size, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)

    def set_wipe_style(self, style: str):
        """Color > Wipe Style: one of wipes.STYLES (remembered); shows the wipe if a still is chosen."""
        self.wipe_style = wipes.normal(style)
        settings.set("wipe_style", self.wipe_style)
        self.win._sync_wipe()
        if self.still is not None and not self.wipe_key.isChecked():
            self.wipe_key.setChecked(True)
        self.refresh_view()

    def invert_wipe(self):
        self.wipe_invert = not self.wipe_invert
        self.win._sync_wipe()
        self.refresh_view()

    def move_wipe(self, delta: float):
        """Move the wipe line (box size, mix amount) by `delta` (0..1 kept); `None` puts it back in the middle."""
        self.wipe_pos = 0.5 if delta is None else max(0.0, min(1.0, round(self.wipe_pos + delta, 4)))
        self.refresh_view()

    def toggle_wipe(self):
        if self.still is None:
            self.fill_gallery()
        if self.still is None:
            self.win._say("info", "Grab a still first (Ctrl+Alt+G): the wipe compares the viewer with it.")
            return
        self.wipe_key.toggle()

    def grab_still(self):
        """Resolve's Grab Still: the graded frame under the playhead and the clip's whole grade, into the gallery."""
        clip = self.current()
        img = self.preview if self.preview is not None else self.last_after
        if img is None or img.isNull():
            img = self.win.viewer.image
        if clip is None or img is None or img.isNull():
            self.win._say("warning", "There's no clip under the playhead to grab a still from.")
            return
        jpeg = jpeg_bytes(img)                  # (preview / last_after are taken before Highlight's grey)
        frame = self.win.player.position
        name = self.win.project.media[self.win.project.timeline].name \
            if self.win.project.timeline in self.win.project.media else ""
        made = []
        cid = clip.id
        aid = self.still_album
        if self.win.edit(lambda p: made.append(albums.keep(p, gallery.grab(p, p.find(cid)[1], frame, jpeg, name), aid)), "Grab still"):
            self.still = made[0]["id"] if made else self.still
            self.show_strip("gallery")

    def grab_all_stills(self, where: str = "middle"):
        """Resolve's Grab All Stills: a still of every video clip on the timeline, from its first or middle frame,
        graded as it plays, each keeping its clip's grade; one Undo step. The playhead stays where it is."""
        w = self.win
        clips = self.video_clips()
        if not clips:
            return w._say("info", "There are no video clips on the timeline to grab stills from.")
        w.player.stop()
        size = (w.project.width, w.project.height)
        shots = []
        for c in clips:
            frame = gallery.grab_frame(c, where)
            pic, _ = w.timeline.producer.frame(frame, *size, sound=False)
            shots.append((c.id, frame, jpeg_bytes(to_image(pic))))
        name = w.project.media[w.project.timeline].name if w.project.timeline in w.project.media else ""
        aid = self.still_album
        made = []

        def grab(p):
            for cid, frame, jpeg in shots:
                made.append(albums.keep(p, gallery.grab(p, p.find(cid)[1], frame, jpeg, name), aid))
        if w.edit(grab, "Grab all stills"):
            self.still = made[-1]["id"] if made else self.still
            self.show_strip("gallery")

    def save_memory(self, letter: str):
        """Resolve's Save Memory (Alt+1..8): the current clip's whole grade kept under the letter."""
        from . import memories
        clip = self.current()
        if clip is None:
            return self.win._say("info", "Put the playhead over a graded clip to save its grade as a memory.")
        cid = clip.id
        self.win.edit(lambda p: memories.save(p, letter, p.find(cid)[1]), f"Save memory {letter}")

    def load_memory(self, letter: str):
        """Resolve's Load Memory (Ctrl+1..8): the memory's grade on the current clip, or on the chosen clips."""
        from . import memories
        clip = self.current()
        video = {c.id for c in self.video_clips()}
        chosen = [cid for cid in self.win._chosen_clips() if cid in video]
        ids = chosen if len(chosen) > 1 else ([clip.id] if clip else [])
        if not ids:
            return self.win._say("info", "Choose a video clip to load the memory onto.")
        if letter not in self.win.project.memories:
            return self.win._say("info", f"Memory {letter} is empty: save a grade there first "
                                 f"(Alt+{memories.LETTERS.index(letter) + 1} on the COLOR page).")
        self.node = 0
        self.win.edit(lambda p: memories.load(p, letter, ids), f"Load memory {letter}")

    def apply_still(self, sid: str | None = None, append: bool = False):
        """Apply Grade (double- / middle-click): the still's every node, window and qualifier on the current clip, or
        on the clips chosen on the timeline when there are several. `append`: Append Node Graph (the clip's own
        nodes stay, the still's follow them)."""
        sid = sid or self.still
        clip = self.current()
        if sid is None:
            return
        video = {c.id for c in self.video_clips()}
        chosen = [cid for cid in self.win._chosen_clips() if cid in video]
        ids = chosen if len(chosen) > 1 else ([clip.id] if clip else [])
        if not ids:
            self.win._say("warning", "Choose a video clip to apply the still's grade to.")
            return
        self.node = 0
        try:
            grade_now = copy.deepcopy(self._still(sid)["grade"])
        except EditError as e:
            return self.win._say("warning", str(e))
        if append:
            self.win.edit(lambda p: gallery.append_grade(p, grade_now, ids), "Append node graph")
            return
        self.win.edit(lambda p: gallery.apply_grade(p, grade_now, ids), "Apply grade from still")

    def rename_still(self, sid: str | None = None):
        sid = sid or self.still
        if sid is None:
            return
        label = self.win._ask("still_label", self._still(sid)["label"])
        if label is None:
            return
        if powergrades.is_power(sid):                 # outside the project: no Undo step (as Power Bins)
            try:
                self.powergrades.rename(sid, label)
            except EditError as e:
                self.win._say("warning", str(e))
            return self.fill_gallery()
        self.win.edit(lambda p: gallery.rename(p, sid, label), "Rename still")
        self.fill_gallery()

    def delete_still(self, sid: str | None = None):
        sid = sid or self.still
        if sid is None:
            return
        if powergrades.is_power(sid):
            self.powergrades.delete(sid)
            self._still_images.pop(sid, None)
            self.fill_gallery()
            return self.refresh_view()
        self.win.edit(lambda p: gallery.delete(p, [sid]), "Delete still")
        self.fill_gallery()
        self.refresh_view()

    def still_menu(self, sid: str):
        what = self.win._ask("still_menu", sid)
        if what == "apply":
            self.apply_still(sid)
        elif what == "append":
            self.apply_still(sid, append=True)
        elif what == "wipe":
            self.choose_still(sid)
            if not self.wipe_key.isChecked():
                self.wipe_key.toggle()
        elif what == "rename":
            self.rename_still(sid)
        elif what == "delete":
            self.delete_still(sid)
        elif what == "powergrade":
            self.copy_to_powergrade(sid)
        elif what == "move":
            self.move_still(sid)
        elif what == "export":
            self.export_still(sid)
        elif what == "import":
            self.import_stills()

    def export_still(self, sid: str | None = None, path: str | None = None) -> bool:
        """Resolve's gallery Export: the still's picture (JPEG, PNG, TIFF or BMP, by the name's ending) and its grade
        beside it (<name>.pr7grade, as Resolve writes <name>.drx), for another project or another PR7-VE."""
        sid = sid or self.still
        if sid is None:
            self.win._say("info", "Choose a still in the gallery first.")
            return False
        still = self._still(sid)
        if path is None:
            path = self.win._ask("still_export", still["label"].replace("/", "_") + ".jpg")
            if not path:
                return False
        img = self.still_image(sid)
        part = path + ".part" + os.path.splitext(path)[1]
        try:
            if img is None or not img.save(part):
                raise OSError("the picture couldn't be written")
            os.replace(part, path)
            gallery.write_grade(still, gallery.grade_path(path))
        except OSError as e:
            if os.path.exists(part):
                os.remove(part)
            self.win._say("warning", f"The still wasn't exported: {e}")
            return False
        return True

    def import_stills(self, paths=None) -> int:
        """Resolve's gallery Import: .pr7grade files (with the picture saved beside them when there is one) into the
        album on show (the project's gallery as one Undo step, or the PowerGrade album)."""
        if paths is None:
            paths = self.win._ask("still_import", None)
            if not paths:
                return 0
        got, problems = [], []
        for path in paths:
            if not str(path).lower().endswith(gallery.GRADE_SUFFIX):
                path = gallery.grade_path(path)               # a picture chosen: its grade file beside it
            try:
                label, g = gallery.read_grade(path)
            except EditError as e:
                problems.append(str(e))
                continue
            pic = gallery.picture_beside(path)
            img = QImage(pic) if pic else QImage()
            if img.isNull():                                   # no picture: a plain tile, the grade is what counts
                img = QImage(320, 180, QImage.Format.Format_RGB32)
                img.fill(QColor(theme.PANEL))
            got.append((label, g, jpeg_bytes(img)))
        if got and self.album == "powergrade":
            for label, g, jpeg in got:
                self.powergrades.add({"label": label, "grade": g,
                                      "image": base64.b64encode(jpeg).decode("ascii")})
        elif got:
            self.win.edit(lambda p: [albums.keep(p, gallery.add_imported(p, *x), self.still_album) for x in got], "Import stills")
        if problems:
            self.win._say("warning", " ".join(problems))
        self.fill_gallery()
        return len(got)

    def copy_to_powergrade(self, sid: str | None = None) -> str | None:
        """Resolve's drag of a still into the PowerGrade album: a copy kept outside the project."""
        sid = sid or self.still
        if sid is None or powergrades.is_power(sid):
            return None
        try:
            new = self.powergrades.add(gallery.find(self.win.project, sid))
        except (EditError, OSError) as e:
            self.win._say("warning", f"The still wasn't copied: {e}")
            return None
        self.win._say("info", "Copied to the PowerGrade album: its grade is there in every project.")
        return new

    # ------------------------------------------------------------------ copy, paste, reset
    def copy_grade(self):
        clip = self.current()
        if clip is not None:
            self.clipboard = nodes.grade_props(clip)

    def paste_grade(self, clip_ids=None):
        clip = self.current()
        if self.clipboard is None or clip is None:
            return
        ids = clip_ids or [clip.id]
        data = dict(self.clipboard)
        self.win.edit(lambda p: p.set_props(ids, **data), "Paste grade")

    def grade_from_previous(self, back: int = 1):
        """Resolve's "=" (one clip prior) and "-" (two clips prior): the grade of that clip in the strip."""
        clip = self.current()
        clips = self.video_clips()
        if clip is None or clip not in clips or clips.index(clip) < back:
            self.win._say("info", "There's no clip that far before this one." if clip is not None else
                          "There's no clip under the playhead.")
            return
        prev = clips[clips.index(clip) - back]
        data = nodes.grade_props(prev)
        label = "Grade from previous clip" if back == 1 else "Grade from two clips prior"
        self.win.edit(lambda p: p.set_props([clip.id], **data), label)

    def _reset_targets(self) -> list[str]:
        """The clips a reset acts on: every chosen video clip when more than one is chosen (Resolve resets each clip
        chosen in its clip strip), else the current one (on the timeline / group levels, their grade)."""
        clip = self.current()
        if self.level == "clip":
            video = {c.id for c in self.video_clips()}
            chosen = [cid for cid in self.win._chosen_clips() if cid in video]
            if len(chosen) > 1:
                return chosen
        return [clip.id] if clip is not None else []

    def reset_keep_nodes(self):
        """Resolve's Reset Grades and Keep Nodes (every chosen clip; one Undo step)."""
        ids = self._reset_targets()
        if ids:
            def reset(p):
                for cid in ids:
                    p.set_props([cid], **nodes.reset_keep_nodes(p.find(cid)[1]))
            self.win.edit(reset, "Reset grades, keep nodes")

    def use_remote_grade(self, on: bool | None = None):
        """Resolve's Use Remote Grades / Use Local Grades for the current clip (or every chosen video clip): None
        switches (remote unless all already are). One Undo step; the status line says what happened."""
        ids = self._reset_targets() if self.level == "clip" else []
        if not ids:
            self.win._say("info", "Choose a clip on the COLOR page's clip level first.")
            return False
        if on is None:
            on = not all(remotegrade.is_remote(self.win.project.find(i)[1]) for i in ids)
        try:
            remotegrade.set_remote(Project.from_dict(self.win.project.to_dict()), ids, on)
        except EditError as e:
            self.win._say("info", str(e))
            return False
        self.win.edit(lambda p: remotegrade.set_remote(p, ids, on), "Use remote grade" if on else "Use local grade")
        self.fill()
        return True

    def ripple_node(self):
        """Resolve's Ripple Node Changes to Selected Clips: the current node of the clip under the playhead copied
        onto the same node of every other chosen video clip (one Undo step)."""
        from . import ripplenode
        clip = self.current()
        if clip is None or self.level != "clip":
            return self.win._say("info", "Put the playhead over the clip whose node you want to ripple.")
        ids = self.win._chosen_clips()
        index, cid, out = self.node, clip.id, {}

        def work(p):
            out["n"] = ripplenode.ripple(p, cid, index, ids)

        if self.win.edit(work, "Ripple node changes") is False or "n" not in out:
            return
        changed, skipped = out["n"]
        note = f"Node {index + 1:02d} copied to {changed} clip{'s' if changed != 1 else ''}."
        if skipped:
            note += f" {skipped} clip{'s' if skipped != 1 else ''} had fewer nodes and kept {'their' if skipped != 1 else 'its'} grade."
        self.win._say("info", note)

    def label_node(self, index: int | None = None, text: str | None = None) -> bool:
        """Resolve's Node Label: a name shown under the node (asked for unless given); empty clears it."""
        clip = self.current()
        index = self.node if index is None else index
        if clip is None or not 0 <= index < len(nodes.chain(clip)):
            return False
        if text is None:
            text = self.win._ask("node_label", nodes.chain(clip)[index]["label"])
            if text is None:
                return False
        if " ".join(str(text).split()) == nodes.chain(clip)[index]["label"]:
            return False
        return bool(self._clip_edit(lambda c: nodes.set_label(c, index, text), "Node label"))

    def key_input(self, index: int | None = None, answer=None) -> bool:
        """Resolve's key connection: node `index` takes an earlier node's window and qualifier as its key (asked
        for unless `answer` = (source, invert) | "off"); it follows that node's key from then on."""
        clip = self.current()
        index = self.node if index is None else index
        if clip is None or not 0 < index < len(nodes.chain(clip)):
            self.win._say("info", "Key Input needs a node after node 01.")
            return False
        if answer is None:
            sources = nodes.key_sources(clip, index)
            if not sources:
                self.win._say("info", "No node before this one has a window or a qualifier to take a key from.")
                return False
            n = nodes.chain(clip)[index]
            answer = self.win._ask("key_input", (index, sources, n.get("key_from"), n.get("key_invert", False)))
            if answer is None:
                return False
        if answer == "off":
            return bool(self._clip_edit(lambda c: nodes.set_key_input(c, index, None), "Key input off"))
        source, invert = answer
        return bool(self._clip_edit(lambda c: nodes.set_key_input(c, index, source, invert), "Key input"))

    def reset_node(self, index: int | None = None):
        """Resolve's Reset Selected Node Grade: the node shown in the node strip (or `index`, from the node's
        right-click menu); its colour goes back to neutral, its window and qualifier stay."""
        clip = self.current()
        if clip is not None:
            index = self.node if index is None else index
            self.win.edit(lambda p: p.set_props([clip.id], **nodes.reset_node(p.find(clip.id)[1], index)),
                          "Reset node grade")

    def auto_color(self):
        """Alt+Shift+C (Resolve's Auto Color): the current node's lift and gain balanced from the frame it gets."""
        clip = self.current()
        if clip is None:
            self.win._say("warning", "There's no clip under the playhead to balance.")
            return
        rgb = self.node_input()
        if rgb is None:
            self.win._say("warning", "Stop playback to balance the clip.")
            return
        index = self.node
        try:
            change = grade.auto_color(nodes.node_grade(clip, index), rgb)
        except ValueError as e:
            self.win._say("warning", str(e))
            return
        self._clip_edit(lambda c: nodes.node_props(c, index, **change), "Auto color")

    def printer_light(self, channel: str, points: int):
        """Resolve's Printer Lights: the current node's Offset moved `points` printer points on one channel (red /
        green / blue) or all three (master); each press is one Undo step."""
        clip = self.current()
        if clip is None:
            self.win._say("warning", "There's no clip under the playhead to grade.")
            return False
        index = self.node
        offset = grade.printer_light(nodes.node_grade(clip, index)["offset"], channel, points)
        name = "Printer light " + channel + (" +" if points > 0 else " -")
        return self._clip_edit(lambda c: nodes.node_props(c, index, offset=offset), name)

    MATCH_WIDTH = 384        # Shot Match compares pictures this wide (black / white points don't need more)

    def shot_match(self):
        """Resolve's Shot Match to This Clip: the clip under the playhead is the reference; every other video clip
        chosen on the timeline gets node 01's lift and gain set so its black and white points (at its middle frame,
        ungraded) land on the reference's graded frame. One Undo step."""
        ref = self.current()
        if self.level != "clip":
            self.win._say("warning", "Shot Match works on clips: switch the node editor back to CLIP.")
            return
        if ref is None:
            self.win._say("warning", "Put the playhead on the clip to match to.")
            return
        video = {c.id: c for c in self.video_clips()}
        ids = [cid for cid in self.win._chosen_clips() if cid in video and cid != ref.id]
        if not ids:
            self.win._say("warning", "Choose the clips to match on the timeline first (Ctrl+click), then put the "
                                     "playhead on the clip to match them to.")
            return
        p = self.win.project
        w = self.MATCH_WIDTH
        h = max(2, round(w * p.height / p.width / 2) * 2)
        self.win.player.stop()
        target = np.frombuffer(self.win.timeline.producer.picture(self.win.player.position, w, h).rgba,
                               np.uint8).reshape(h, w, 4)
        plain = build.Timeline(self.win.engine, p, self.win.sources, ungraded=set(ids))
        changes, flat = {}, []
        try:
            for cid in ids:
                c = video[cid]
                mid = c.start + (c.end - c.start) // 2
                rgb = np.frombuffer(plain.producer.picture(mid, w, h).rgba, np.uint8).reshape(h, w, 4)
                try:
                    changes[cid] = nodes.node_props(c, 0, **grade.shot_match(nodes.node_grade(c, 0), rgb, target))
                except ValueError:
                    flat.append(cid)
        finally:
            plain.close()
        if changes:
            self.win.edit(lambda pr: [pr.set_props([cid], **props) for cid, props in changes.items()], "Shot match")
        if flat:
            self.win._say("warning", f"{len(flat)} of the clips {'is' if len(flat) == 1 else 'are'} one flat colour "
                                     "and can't be matched.")

    def reset(self):
        """Resolve's Reset All Grades and Nodes (every chosen clip; one Undo step)."""
        ids = self._reset_targets()
        if ids:
            self.node = 0
            self.win.edit(lambda p: p.set_props(ids, **nodes.reset_props()), "Reset grade")

    def status(self) -> str:
        clips = self.video_clips()
        clip = self.current()
        done = sum(1 for c in clips if not nodes.neutral(c))
        if self.level == "timeline":
            return (f"TIMELINE GRADE · NODE {self.node + 1:02d} OF {len(nodes.chain(clip)):02d} · "
                    f"{'GRADED' if not nodes.neutral(clip) else 'NOT GRADED'}")
        if self.level in ("pre", "post"):
            part = "PRE-CLIP" if self.level == "pre" else "POST-CLIP"
            if clip is None:
                return f"{part} · THE CLIP UNDER THE PLAYHEAD ISN'T IN A GROUP"
            gid = groups.of(self.win.project, self.clip_here())
            return (f"GROUP {self.win.project.groups[gid]['name'].upper()} · {part} · NODE {self.node + 1:02d} OF "
                    f"{len(nodes.chain(clip)):02d} · {'GRADED' if not nodes.neutral(clip) else 'NOT GRADED'}")
        if clip is None:
            return f"NO CLIP UNDER THE PLAYHEAD · {done} GRADED"
        count = len(nodes.chain(clip))
        return (f"CLIP {clips.index(clip) + 1:02d} OF {len(clips):02d} · NODE {self.node + 1:02d} OF {count:02d} · "
                f"{done} GRADED")
