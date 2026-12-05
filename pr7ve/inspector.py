"""The inspector (Resolve's): the selected clip's Transform, Composite and Audio values as the mock-up's slim
sliders. Drag one (the picture follows as you drag), double-click it to put it back, or type a value after a
double-click on the number. A drag is one Undo step: `begin` is sent when it starts, `change` while it moves."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QInputDialog, QLabel, QVBoxLayout, QWidget

from . import theme
from .project import SOUND, TRANSFORM
from .timeline_view import font

ORANGE = "#FF7A1A"


def pan_text(v: float) -> str:
    if abs(v) < 0.005:
        return "C"
    return f"{'L' if v < 0 else 'R'} {abs(v) * 100:.0f}"


# key, label, low, high, how it's written
VIDEO = [("Transform", [("zoom", "Zoom", 0.1, 4.0, lambda v: f"{v:.3f}"),
                        ("x", "Position X", -1920.0, 1920.0, lambda v: f"{v:.1f}"),
                        ("y", "Position Y", -1080.0, 1080.0, lambda v: f"{v:.1f}"),
                        ("rotation", "Rotation", -180.0, 180.0, lambda v: f"{v:.1f}°")]),
         ("Composite", [("opacity", "Opacity", 0.0, 100.0, lambda v: f"{v:.1f}")])]
AUDIO = [("Audio", [("volume", "Volume", -40.0, 12.0, lambda v: f"{v:+.1f} dB" if v else "0.0 dB"),
                    ("pan", "Pan", -1.0, 1.0, pan_text)])]
DEFAULTS = {**TRANSFORM, **SOUND}


class Knob(QWidget):
    """A value row: label, a slim slider with the family gradient up to the value, the number."""

    begin = Signal()
    change = Signal(float)

    def __init__(self, label, low, high, default, fmt):
        super().__init__()
        self.label, self.low, self.high, self.default, self.fmt = label.upper(), low, high, default, fmt
        self.value = default
        self.setFixedHeight(24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def track(self) -> QRectF:
        return QRectF(96, self.height() / 2 - 2, max(20.0, self.width() - 96 - 80), 4)

    def frac(self) -> float:
        return (self.value - self.low) / (self.high - self.low)

    def set_value(self, v: float):
        self.value = max(self.low, min(self.high, v))
        self.update()

    def _at(self, x: float) -> float:
        t = self.track()
        f = max(0.0, min(1.0, (x - t.left()) / t.width()))
        v = self.low + f * (self.high - self.low)
        step = (self.high - self.low) / 1000
        return round(v / step) * step

    def mousePressEvent(self, e):
        if e.position().x() > self.track().right() + 4:
            return
        self.begin.emit()
        self.set_value(self._at(e.position().x()))
        self.change.emit(self.value)

    def mouseMoveEvent(self, e):
        if e.buttons() and e.position().x() <= self.track().right() + 40:
            self.set_value(self._at(e.position().x()))
            self.change.emit(self.value)

    def mouseDoubleClickEvent(self, e):
        self.begin.emit()
        if e.position().x() > self.track().right() + 4:
            v, ok = QInputDialog.getDouble(self, self.label, self.label, self.value, self.low, self.high, 3)
            if not ok:
                return
            self.set_value(v)
        else:
            self.set_value(self.default)
        self.change.emit(self.value)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setFont(font(10, True))
        p.setPen(QColor(theme.TEXT_DIM))
        p.drawText(QRectF(0, 0, 92, self.height()), Qt.AlignmentFlag.AlignVCenter, self.label)
        t = self.track()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.WIDGET))
        p.drawRoundedRect(t, 2, 2)
        fill = QRectF(t.left(), t.top(), t.width() * self.frac(), t.height())
        if fill.width() > 0.5:
            p.setBrush(theme.family_gradient(fill.left(), 0, fill.right(), 0))
            p.drawRoundedRect(fill, 2, 2)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(fill.right(), t.center().y()), 5, 5)
        p.setPen(QColor(ORANGE if self.value != self.default else theme.TEXT))
        p.setFont(font(11))
        p.drawText(QRectF(t.right() + 8, 0, 72, self.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, self.fmt(self.value))


class Inspector(QWidget):
    begin = Signal()
    change = Signal(str, str, float)          # "video" | "audio", key, value

    def __init__(self):
        super().__init__()
        self.knobs: dict[tuple[str, str], Knob] = {}
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        self.name = QLabel("")
        self.name.setProperty("role", "dim")
        self.empty = QLabel("Select a clip on the timeline.")
        self.empty.setProperty("role", "dim")
        self.empty.setWordWrap(True)
        v.addWidget(self.empty)
        self.groups = {}
        for kind, sections in (("video", VIDEO), ("audio", AUDIO)):
            box = QWidget()
            bl = QVBoxLayout(box)
            bl.setContentsMargins(0, 0, 0, 0)
            bl.setSpacing(10)
            for title, rows in sections:
                sec = QVBoxLayout()
                sec.setSpacing(2)
                h = QHBoxLayout()
                lab = QLabel(title.upper())
                lab.setProperty("role", "field")
                h.addWidget(lab)
                h.addStretch(1)
                sec.addLayout(h)
                for key, label, low, high, fmt in rows:
                    k = Knob(label, low, high, DEFAULTS[key], fmt)
                    k.begin.connect(self.begin)
                    k.change.connect(lambda val, kind=kind, key=key: self.change.emit(kind, key, val))
                    sec.addWidget(k)
                    self.knobs[(kind, key)] = k
                bl.addLayout(sec)
            v.addWidget(box)
            self.groups[kind] = box
        v.addStretch(1)
        self.show_clips(None, None)

    def show_clips(self, video, audio, width=1920, height=1080):
        """The selected video clip and audio clip (either may be None)."""
        self.empty.setVisible(video is None and audio is None)
        self.groups["video"].setVisible(video is not None)
        self.groups["audio"].setVisible(audio is not None)
        for kind, clip in (("video", video), ("audio", audio)):
            if clip is None:
                continue
            for (k, key), knob in self.knobs.items():
                if k == kind:
                    if key == "x":
                        knob.low, knob.high = -float(width), float(width)
                    if key == "y":
                        knob.low, knob.high = -float(height), float(height)
                    knob.set_value(float(clip.get(key)))
