"""The AUDIO page (Resolve's Fairlight, as the approved mock-up): the shared viewer, the chosen track's EQ (a curve with a
puck per band) and DYNAMICS (compressor; MAIN's limiter), the loudness meter, the audio timeline (tall lanes: each
clip's waveform, volume line, volume points and fade handles; track heads with M / S and meters) and the mixer (a strip
per track plus MAIN).

What you hear is what renders: every control here only changes the project (`project.MIX` / `MAIN` / a clip's sound),
and audio.py / build.py turn that into MLT filters. A drag changes the project at once (one Undo step per drag) and
the window rebuilds the timeline REBUILD_MS after the last move, carrying on playing, so a fader moved during playback
is heard a moment later. Meters come from the player (its `metered` signal: the frame's peaks and the loudness).
"""
from __future__ import annotations

import math
import threading
import time
from collections import deque

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea,
                               QStackedWidget, QVBoxLayout, QWidget)

from . import audio, automation, gangs, phase, spectrum, theme
from .project import MAIN, MIX, EditError
from .timeline_view import ORANGE, PEACH, PINK, RULER, TimelineView, font, timecode, wave_foot, wave_top

LO, HI = -60.0, 10.0                       # the fader and meter scale (dB)
DB_MARKS = (10, 6, 0, -6, -12, -18, -24, -36, -48)
WELL = "#050405"                            # meters and graphs stay dark in both finishes, as keys do
HOLD_S = 1.5                                # how long a meter's peak mark stays
FALL_DB_S = 24.0                            # how fast a meter falls (dB a second)
LINE_TOP, LINE_BOTTOM = 12.0, -48.0          # a clip's volume line: its lane from +12 dB to -48 dB
TARGET_NAMES = {"YOUTUBE": "YouTube", "PODCAST": "Podcast"}
REFERENCES = (None, -12.0, -14.0, -18.0, -20.0, -23.0)   # Fairlight's meter alignment: the reference mark (dBFS)
REFERENCE = None                            # the one every meter shows (the window's set_meter_reference)


def db_y(db: float, top: float, bottom: float) -> float:
    """A fader / meter scale: dB to a height, stretched near 0 dB as Fairlight's are."""
    t = ((max(LO, min(HI, db)) - LO) / (HI - LO)) ** 1.6
    return bottom - (bottom - top) * t


def y_db(y: float, top: float, bottom: float) -> float:
    t = max(0.0, min(1.0, (bottom - y) / max(1.0, bottom - top)))
    return LO + (HI - LO) * t ** (1 / 1.6)


def heading(text: str) -> QLabel:
    lab = QLabel(text.upper())
    lab.setProperty("role", "heading")
    return lab


def dim(text: str = "") -> QLabel:
    lab = QLabel(text)
    lab.setProperty("role", "dim")
    return lab


def panel(name: str) -> QFrame:
    f = QFrame()
    f.setObjectName(name)
    return f


def db_text(v: float) -> str:
    return "0.0" if abs(v) < 0.05 else f"{v:+.1f}"


def hz_text(f: float) -> str:
    return f"{f / 1000:.3g} kHz" if f >= 1000 else f"{f:.0f} Hz"


def meter_bar(p: QPainter, r: QRectF, level_db: float, hold_db: float):
    """One channel's meter: a dark well, peach to orange to red up to the level, a white peak mark."""
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(WELL))
    p.drawRoundedRect(r, 2, 2)
    if level_db > LO:
        y = db_y(level_db, r.top(), r.bottom())
        g = QLinearGradient(0, r.bottom(), 0, r.top())
        g.setColorAt(0.0, QColor(PEACH))
        g.setColorAt(0.55, QColor(ORANGE))
        g.setColorAt(0.85, QColor("#D42E2A"))
        g.setColorAt(1.0, QColor("#DE0639"))
        p.setBrush(g)
        p.drawRoundedRect(QRectF(r.left(), y, r.width(), r.bottom() - y), 1.5, 1.5)
    if REFERENCE is not None:
        ry = db_y(REFERENCE, r.top(), r.bottom())
        p.fillRect(QRectF(r.left() - 1, ry - 0.5, r.width() + 2, 1), QColor(PINK))
    if hold_db > LO:
        hy = db_y(hold_db, r.top(), r.bottom())
        p.fillRect(QRectF(r.left(), hy - 1, r.width(), 2), QColor("#FFFFFF"))


class Meters:
    """What every meter shows: the latest peaks (falling at FALL_DB_S when nothing louder comes) and a peak mark
    held HOLD_S. Keys are track ids and "main"."""

    def __init__(self):
        self.level: dict = {}
        self.hold: dict = {}
        self.at = time.monotonic()

    def update(self, levels: dict | None, now: float | None = None):
        now = time.monotonic() if now is None else now
        fall = (now - self.at) * FALL_DB_S
        self.at = now
        if levels is None:                     # stopped: everything drops at once
            self.level.clear()
            self.hold.clear()
            return
        for key in set(self.level) | set(levels):
            new = levels.get(key, (-math.inf, -math.inf))
            old = self.level.get(key, (-math.inf, -math.inf))
            self.level[key] = tuple(max(n, o - fall) for n, o in zip(new, old))
            holds = list(self.hold.get(key, ((-math.inf, 0.0), (-math.inf, 0.0))))
            for ch in (0, 1):
                if new[ch] >= holds[ch][0] or now - holds[ch][1] > HOLD_S:
                    holds[ch] = (new[ch], now)
            self.hold[key] = tuple(holds)

    def get(self, key) -> list[tuple[float, float]]:
        lv = self.level.get(key, (-math.inf, -math.inf))
        hd = self.hold.get(key, ((-math.inf, 0), (-math.inf, 0)))
        return [(lv[0], hd[0][0]), (lv[1], hd[1][0])]


# ---------------------------------------------------------------------------------------------------- small fields
class Field(QWidget):
    """A value you drag left / right (Resolve's scrubbed fields): Shift for fine steps, double-click resets."""

    begin = Signal()
    change = Signal(str, float)

    def __init__(self, key: str, fmt, low: float, high: float, per_px: float, default: float, log=False):
        super().__init__()
        self.key, self.fmt, self.low, self.high, self.per_px, self.default, self.log = (key, fmt, low, high, per_px,
                                                                                       default, log)
        self.value = default
        self._x = None
        self.setFixedHeight(20)
        self.setMinimumWidth(52)
        self.setCursor(Qt.CursorShape.SizeHorCursor)
        self.setToolTip("Drag left or right · Shift for fine steps · double-click resets")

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
        step = dx * self.per_px * fine
        self.set_value(max(self.low, self.value) * 2 ** step if self.log else self.value + step)
        self.change.emit(self.key, round(self.value, 2))

    def mouseReleaseEvent(self, _e):
        self._x = None

    def mouseDoubleClickEvent(self, _e):
        self.begin.emit()
        self.set_value(self.default)
        self.change.emit(self.key, self.value)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setFont(font(11.5, True))
        p.setPen(QColor(ORANGE if abs(self.value - self.default) > 1e-9 else theme.TEXT))
        p.drawText(QRectF(self.rect()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                   self.fmt(self.value))


# ---------------------------------------------------------------------------------------------------- the EQ
class EQGraph(QWidget):
    """The chosen track's EQ: its response (audio.eq_response: the sound's own) over 20 Hz - 20 kHz, a puck per band.
    Drag a puck (frequency across, gain up and down; the high-pass across only, to the left edge = off), the wheel over
    a puck changes its Q, double-click flattens it."""

    begin = Signal()
    change = Signal(dict)
    RANGE = 18.0

    TOP_DB, BOTTOM_DB = 0.0, -72.0       # the analyser's range, top to bottom of the graph

    def __init__(self):
        super().__init__()
        self.track = None
        self._drag = None
        self.bars = spectrum.Bars()          # Fairlight's analyser: the main output in third octaves (spectrum.py)
        self.setMinimumHeight(150)

    def set_track(self, track):
        self.track = track
        self.update()

    def set_spectrum(self, reading):
        """A played frame's bands (None: silence or stopped, the bars fall away)."""
        self.bars.update(reading)
        self.update()

    def clear_spectrum(self):
        self.bars.clear()
        self.update()

    def _analyser(self, p: QPainter, r: QRectF):
        levels = self.bars.levels
        if not levels:
            return
        p.save()
        p.setOpacity(0.45)
        grad = theme.family_gradient(0, r.bottom(), 0, r.top(), brightness=theme.DIM)
        for c, db in zip(spectrum.CENTRES, levels):
            lo, hi = spectrum.edges(c)
            x0, x1 = self.x_of(max(20.0, lo)), self.x_of(min(20000.0, hi))
            share = (max(self.BOTTOM_DB, min(self.TOP_DB, db)) - self.BOTTOM_DB) / (self.TOP_DB - self.BOTTOM_DB)
            if share <= 0:
                continue
            p.fillRect(QRectF(x0 + 1, r.bottom() - r.height() * share, max(1.0, x1 - x0 - 2), r.height() * share),
                       grad)
        p.restore()

    def area(self) -> QRectF:
        return QRectF(self.rect()).adjusted(26, 6, -6, -18)

    def x_of(self, f: float) -> float:
        r = self.area()
        return r.left() + r.width() * (math.log10(max(20.0, f)) - math.log10(20)) / 3

    def f_at(self, x: float) -> float:
        r = self.area()
        return 20 * 10 ** (3 * max(0.0, min(1.0, (x - r.left()) / max(1.0, r.width()))))

    def y_of(self, db: float) -> float:
        r = self.area()
        return r.center().y() - max(-self.RANGE, min(self.RANGE, db)) / self.RANGE * r.height() / 2

    def db_at(self, y: float) -> float:
        r = self.area()
        return max(-self.RANGE, min(self.RANGE, (r.center().y() - y) / (r.height() / 2) * self.RANGE))

    def pucks(self) -> list[tuple[str, QPointF]]:
        t = self.track
        if t is None:
            return []
        hp = float(t.get("eq_hp"))
        out = [("HP", QPointF(self.x_of(hp if hp > 0 else 20),
                              self.y_of(audio.eq_response(t, [hp])[0] if hp > 0 else 0)))]
        for b in audio.BANDS:
            out.append((str(b), QPointF(self.x_of(float(t.get(f"eq{b}_freq"))),
                                        self.y_of(float(t.get(f"eq{b}_gain"))))))
        return out

    def _puck_at(self, pos: QPointF):
        best = min(self.pucks(), key=lambda it: (it[1] - pos).manhattanLength(), default=None)
        return best[0] if best and (best[1] - pos).manhattanLength() <= 16 else None

    def mousePressEvent(self, e):
        name = self._puck_at(e.position())
        if name is not None:
            self._drag = name
            self.begin.emit()

    def mouseMoveEvent(self, e):
        if self._drag is None:
            self.setCursor(Qt.CursorShape.PointingHandCursor if self._puck_at(e.position()) else
                           Qt.CursorShape.ArrowCursor)
            return
        f = round(self.f_at(e.position().x()), 1)
        if self._drag == "HP":
            self.change.emit({"eq_hp": 0.0 if f < 21 else min(f, 1000.0)})
        else:
            b = self._drag
            self.change.emit({f"eq{b}_freq": f, f"eq{b}_gain": round(self.db_at(e.position().y()), 1)})

    def mouseReleaseEvent(self, _e):
        self._drag = None

    def mouseDoubleClickEvent(self, e):
        name = self._puck_at(e.position())
        if name is None:
            return
        self.begin.emit()
        self.change.emit({"eq_hp": 0.0} if name == "HP" else {f"eq{name}_gain": 0.0})

    def wheelEvent(self, e):
        name = self._puck_at(e.position())
        if name in (None, "HP") or self.track is None:
            return
        key = f"eq{name}_q"
        q = float(self.track.get(key)) * 1.15 ** (e.angleDelta().y() / 120)
        self.begin.emit()
        self.change.emit({key: round(max(0.1, min(10.0, q)), 2)})

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.area()
        p.fillRect(r, QColor(WELL))
        self._analyser(p, r)
        p.setFont(font(8.5))
        for f, lab in ((50, "50"), (100, "100"), (200, "200"), (500, "500"), (1000, "1K"), (2000, "2K"),
                       (5000, "5K"), (10000, "10K")):
            x = self.x_of(f)
            p.setPen(QPen(QColor(theme.PANEL_EDGE), 1))
            p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
            p.setPen(QColor(theme.TEXT_DIM))
            p.drawText(QRectF(x - 20, r.bottom() + 2, 40, 14), Qt.AlignmentFlag.AlignCenter, lab)
        for db in (12, 6, 0, -6, -12):
            y = self.y_of(db)
            p.setPen(QPen(QColor(theme.PANEL_EDGE if db else theme.BUTTON_HOVER), 1))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            p.setPen(QColor(theme.TEXT_DIM))
            p.drawText(QRectF(0, y - 6, 22, 12), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       f"{db:+d}" if db else "0")
        t = self.track
        if t is None:
            return
        on = bool(t.get("eq_on"))
        freqs = [20 * 1000 ** (i / 240) for i in range(241)]
        resp = audio.eq_response(t, freqs) if on else [0.0] * len(freqs)
        curve = QPainterPath()
        for i, (f, g) in enumerate(zip(freqs, resp)):
            (curve.moveTo if i == 0 else curve.lineTo)(self.x_of(f), self.y_of(g))
        under = QPainterPath(curve)
        under.lineTo(r.right(), self.y_of(0))
        under.lineTo(r.left(), self.y_of(0))
        under.closeSubpath()
        p.save()
        p.setClipRect(r)
        p.setOpacity(0.35 if on else 0.12)
        p.fillPath(under, theme.family_gradient(r.left(), 0, r.right(), 0, brightness=theme.DIM))
        p.setOpacity(1 if on else 0.5)
        p.setPen(QPen(theme.family_gradient(r.left(), 0, r.right(), 0), 2.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(curve)
        p.restore()
        hp_on = float(t.get("eq_hp")) > 0
        for name, c in self.pucks():
            lit = (hp_on if name == "HP" else True) and on
            p.setPen(QPen(QColor("#FFFFFF"), 1.5))
            p.setBrush(QColor("#8A8A92" if name == "HP" else ORANGE) if lit else QColor(theme.BUTTON))
            p.drawEllipse(c, 9, 9)
            p.setPen(QColor("#FFFFFF"))
            p.setFont(font(8.5, True))
            p.drawText(QRectF(c.x() - 9, c.y() - 9, 18, 18), Qt.AlignmentFlag.AlignCenter, name)


# ---------------------------------------------------------------------------------------------------- dynamics
class Transfer(QWidget):
    """The compressor's (or limiter's) curve, input across, output up (-60..0 dB), and its gain reduction now."""

    def __init__(self):
        super().__init__()
        self.track = None            # a Track, or None for MAIN's limiter
        self.ceiling = None
        self.reduction = 0.0
        self.setMinimumSize(140, 120)

    def plot(self) -> QRectF:
        r = QRectF(self.rect()).adjusted(0, 4, -30, -4)
        side = min(r.width(), r.height())
        return QRectF(r.left(), r.top(), side, side)

    def out_db(self, x: float) -> float:
        if self.ceiling is not None:
            return min(x, self.ceiling)
        if self.track is None or not self.track.get("comp_on"):
            return x
        return x - audio.gain_reduction(self.track, x) + float(self.track.get("comp_makeup"))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.plot()
        p.fillRect(r, QColor(WELL))
        p.setPen(QPen(QColor(theme.PANEL_EDGE), 1))
        for i in range(1, 4):
            p.drawLine(QPointF(r.left() + r.width() * i / 4, r.top()), QPointF(r.left() + r.width() * i / 4, r.bottom()))
            p.drawLine(QPointF(r.left(), r.top() + r.height() * i / 4), QPointF(r.right(), r.top() + r.height() * i / 4))
        p.setPen(QPen(QColor(theme.TEXT_DIM), 1, Qt.PenStyle.DashLine))
        p.drawLine(r.bottomLeft(), r.topRight())

        def pt(x_db, y_db_):
            return QPointF(r.left() + r.width() * (x_db + 60) / 60,
                           r.bottom() - r.height() * (max(-60.0, min(0.0, y_db_)) + 60) / 60)

        path = QPainterPath(pt(-60, self.out_db(-60)))
        for i in range(1, 121):
            x = -60 + i / 2
            path.lineTo(pt(x, self.out_db(x)))
        p.save()
        p.setClipRect(r)
        p.setPen(QPen(theme.family_gradient(r.left(), 0, r.right(), 0), 2))
        p.drawPath(path)
        p.restore()
        gr = QRectF(r.right() + 12, r.top(), 8, r.height())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(WELL))
        p.drawRoundedRect(gr, 2, 2)
        if self.reduction > 0.05:
            p.setBrush(QColor(ORANGE))
            p.drawRoundedRect(QRectF(gr.left(), gr.top(), gr.width(), gr.height() * min(1.0, self.reduction / 24)), 2, 2)
        p.setPen(QColor(theme.TEXT_DIM))
        p.setFont(font(8.5, True))
        p.drawText(QRectF(gr.left() - 6, r.bottom() - 2, 22, 12), Qt.AlignmentFlag.AlignCenter, "GR")


# ---------------------------------------------------------------------------------------------------- loudness
class LoudnessView(QWidget):
    """Integrated / short-term / momentary LUFS, true peak and range, with the short-term history against the target."""

    SPAN = 600                       # history points (a minute at 10 a second)

    def __init__(self):
        super().__init__()
        self.values: dict = {}
        self.history: deque = deque(maxlen=self.SPAN)
        self.target = MAIN["target"]
        self.setMinimumHeight(170)

    def set_values(self, values: dict):
        self.values = values
        st = values.get("shortterm")
        if st is not None:
            self.history.append(st)
        self.update()

    def clear(self):
        self.values = {}
        self.history.clear()
        self.update()

    def y_of(self, h: QRectF, lufs: float) -> float:
        return h.bottom() - h.height() * (max(-40.0, min(0.0, lufs)) + 40) / 40

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        h = QRectF(r.left(), r.top(), r.width(), max(40.0, r.height() - 104))
        p.fillRect(h, QColor(WELL))
        if self.history:
            path = QPainterPath(QPointF(h.right() - h.width() * (len(self.history) - 1) / (self.SPAN - 1), h.bottom()))
            for i, v in enumerate(self.history):
                x = h.right() - h.width() * (len(self.history) - 1 - i) / (self.SPAN - 1)
                path.lineTo(x, self.y_of(h, v))
            path.lineTo(h.right(), h.bottom())
            path.closeSubpath()
            p.setOpacity(0.55)
            p.fillPath(path, theme.family_gradient(0, h.bottom(), 0, h.top(), brightness=theme.DIM))
            p.setOpacity(1)
        ty = self.y_of(h, self.target)
        p.setPen(QPen(QColor("#FFFFFF"), 1, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(h.left(), ty), QPointF(h.right(), ty))
        p.setPen(QColor(theme.TEXT_DIM))
        p.setFont(font(8.5, True))
        p.drawText(QRectF(h.right() - 90, ty - 15, 86, 12), Qt.AlignmentFlag.AlignRight, f"TARGET {self.target:g}")

        def val(key, digits=1):
            v = self.values.get(key)
            return "—" if v is None else f"{v:.{digits}f}"

        y = h.bottom() + 14
        p.setPen(QColor(theme.TEXT_DIM))
        p.setFont(font(9.5, True))
        p.drawText(QRectF(r.left(), y, 140, 14), Qt.AlignmentFlag.AlignLeft, "INTEGRATED")
        p.setPen(QColor(ORANGE))
        p.setFont(font(30, True))
        p.drawText(QRectF(r.left(), y + 14, 110, 38), Qt.AlignmentFlag.AlignLeft, val("program"))
        p.setPen(QColor(theme.TEXT_DIM))
        p.setFont(font(10, True))
        p.drawText(QRectF(r.left() + 100, y + 30, 50, 16), Qt.AlignmentFlag.AlignLeft, "LUFS")
        rows = [("SHORT TERM", val("shortterm"), "LUFS"), ("MOMENTARY", val("momentary"), "LUFS"),
                ("TRUE PEAK", val("max_true_peak"), "dBTP"), ("RANGE", val("range"), "LU")]
        cw = (r.width() - 150) / 2
        for i, (lab, v, unit) in enumerate(rows):
            rr = QRectF(r.left() + 150 + (i % 2) * cw, y + (i // 2) * 28, cw, 26)
            p.setPen(QColor(theme.TEXT_DIM))
            p.setFont(font(8.5, True))
            p.drawText(rr, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, lab)
            p.setPen(QColor(theme.TEXT))
            p.setFont(font(13, True))
            p.drawText(rr.adjusted(0, 10, 0, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, v)
            p.setPen(QColor(theme.TEXT_DIM))
            p.setFont(font(9))
            p.drawText(rr.adjusted(46, 10, 0, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, unit)


class PhaseView(QWidget):
    """Fairlight's phase meter: the main output's left / right correlation as a needle on -1 .. +1 (phase.py)."""

    def __init__(self):
        super().__init__()
        self.needle = phase.Needle()
        self.setFixedHeight(40)
        self.setToolTip("Phase: +1 = both sides alike (mono), 0 = unrelated, -1 = one side upside down "
                        "(the sound cancels in mono)")

    def update_reading(self, reading, seconds: float = 1 / 25):
        self.needle.update(reading, seconds)
        self.update()

    def clear(self):
        self.needle.reset()
        self.update()

    def x_of(self, bar: QRectF, value: float) -> float:
        return bar.left() + bar.width() * (max(-1.0, min(1.0, value)) + 1) / 2

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(QColor(theme.TEXT_DIM))
        p.setFont(font(8.5, True))
        p.drawText(QRectF(r.left(), r.top(), 60, 14), Qt.AlignmentFlag.AlignLeft, "PHASE")
        v = self.needle.value
        p.drawText(QRectF(r.right() - 60, r.top(), 60, 14), Qt.AlignmentFlag.AlignRight,
                   f"{v:+.2f}" if self.needle.live else "—")
        bar = QRectF(r.left(), r.top() + 17, r.width(), r.height() - 22)
        p.fillRect(bar, QColor(WELL))
        mid = self.x_of(bar, 0)
        if self.needle.live:
            fill = QRectF(min(mid, self.x_of(bar, v)), bar.top() + 3, abs(self.x_of(bar, v) - mid), bar.height() - 6)
            p.fillRect(fill, QColor(PINK if v < 0 else ORANGE))     # left of the middle = trouble
        p.setPen(QPen(QColor(theme.TEXT_DIM), 1))
        for t in (-1, -0.5, 0, 0.5, 1):
            x = self.x_of(bar, t)
            p.drawLine(QPointF(x, bar.bottom() - (6 if t else bar.height())), QPointF(x, bar.bottom()))
        p.setPen(QPen(QColor("#FFFFFF"), 2))
        x = self.x_of(bar, v)
        p.drawLine(QPointF(x, bar.top()), QPointF(x, bar.bottom()))


# ---------------------------------------------------------------------------------------------------- the mixer
class Strip(QWidget):
    """A mixer channel strip (a track's, or MAIN's): EQ and DYNAMICS thumbnails (click: show them above), pan (drag
    up / down), the fader beside its meters (drag the cap; double-click: 0 dB), M / S, the name (click: choose)."""

    def __init__(self, page: "AudioPage", target: str):
        super().__init__()
        self.page, self.target = page, target
        self._drag = None
        self.setFixedWidth(112)
        self.setMinimumHeight(330)

    @property
    def main(self) -> bool:
        return self.target == "main"

    def get(self, key):
        return self.page.get(self.target, key)

    def parts(self) -> dict:
        r = QRectF(self.rect()).adjusted(3, 0, -3, 0)
        x0, w = r.left() + 8, r.width() - 16
        eq = QRectF(x0, r.top() + 8, w, 34)
        dyn = QRectF(x0, r.top() + 48, w, 34)
        pan = QPointF(r.center().x(), r.top() + 106)
        top, bottom = pan.y() + 36 + 6, r.bottom() - 84
        slot = QRectF(x0 + 36, top, 4, bottom - top)
        third = (w - 4) / 3
        m = QRectF(x0, r.bottom() - 54, third, 22)
        s = QRectF(x0 + third + 2, r.bottom() - 54, third, 22)
        inv = QRectF(x0 + 2 * third + 4, r.bottom() - 54, third, 22)
        name = QRectF(r.left() + 4, r.bottom() - 26, r.width() - 8, 22)
        return {"r": r, "x0": x0, "w": w, "eq": eq, "dyn": dyn, "pan": pan, "slot": slot, "m": m, "s": s, "inv": inv,
                "name": name, "meters": QRectF(x0 + 58, top, 16, bottom - top)}

    def fader_hit(self, pos: QPointF) -> bool:
        k = self.parts()
        s = k["slot"]
        return s.left() - 16 <= pos.x() <= s.right() + 16 and s.top() - 10 <= pos.y() <= s.bottom() + 10

    def pan_hit(self, pos: QPointF) -> bool:
        return not self.main and (pos - self.parts()["pan"]).manhattanLength() <= 24

    def mousePressEvent(self, e):
        pos, k = e.position(), self.parts()
        if e.button() != Qt.MouseButton.LeftButton:
            return
        if k["eq"].contains(pos) and not self.main:
            self.page.choose(self.target, "EQ")
        elif k["dyn"].contains(pos):
            self.page.choose(self.target, "DYNAMICS")
        elif not self.main and k["m"].contains(pos):
            self.page.toggle(self.target, "mute")
        elif not self.main and k["s"].contains(pos):
            self.page.toggle(self.target, "solo")
        elif not self.main and k["inv"].contains(pos):
            self.page.toggle(self.target, "invert")
        elif self.fader_hit(pos):
            if self.page.fader_begin(self.target):
                self._drag = ("fader", pos.y(), float(self.get("fader")))
        elif self.pan_hit(pos):
            if self.page.fader_begin(self.target, param="pan"):
                self._drag = ("pan", pos.y(), float(self.get("pan")))
        else:
            self.page.choose(self.target)

    def mouseMoveEvent(self, e):
        if self._drag is None or not e.buttons():
            return
        kind, y0, v0 = self._drag
        dy = e.position().y() - y0
        fine = 0.2 if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1.0
        if kind == "fader":
            s = self.parts()["slot"]
            v = y_db(db_y(v0, s.top(), s.bottom()) + dy * fine, s.top(), s.bottom())
            self.page.set_value(self.target, "fader", round(v, 1))
        else:
            self.page.set_value(self.target, "pan", round(max(-1.0, min(1.0, v0 - dy * fine / 100)), 2))

    def mouseReleaseEvent(self, _e):
        if self._drag is not None:
            self.page.fader_end(self.target)
        self._drag = None

    def mouseDoubleClickEvent(self, e):
        pos = e.position()
        if self.fader_hit(pos):
            if self.page.fader_begin(self.target):
                self.page.set_value(self.target, "fader", 0.0)
                self.page.fader_end(self.target)
        elif self.pan_hit(pos):
            if self.page.fader_begin(self.target, param="pan"):
                self.page.set_value(self.target, "pan", 0.0)
                self.page.fader_end(self.target)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        k = self.parts()
        r, x0, w = k["r"], k["x0"], k["w"]
        p.setPen(QPen(QColor(theme.PANEL_EDGE), 1))
        p.setBrush(QColor(theme.WIDGET))
        p.drawRoundedRect(r, 6, 6)
        if self.page.chosen == self.target:
            p.setPen(QPen(theme.family_gradient(r.left(), 0, r.right(), 0), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 6, 6)
        track = None if self.main else self.page.win.project.track(self.target)
        eq_on = track is not None and track.get("eq_on") and bool(audio.eq_filters(track))
        dyn_on = (self.page.win.project.main_get("limiter") if self.main else
                  track is not None and bool(track.get("comp_on")))
        for label, on, box, kind in (("EQ", eq_on, k["eq"], "eq"), ("DYNAMICS", dyn_on, k["dyn"], "dyn")):
            if self.main and kind == "eq":
                label, on = "EQ", False
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(WELL))
            p.drawRoundedRect(box, 4, 4)
            p.setPen(QColor(theme.TEXT if on else theme.TEXT_DIM))
            p.setFont(font(8.5, True))
            p.drawText(box.adjusted(5, 2, 0, 0), Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft,
                       "LIMITER" if self.main and kind == "dyn" else label)
            path = QPainterPath()
            n = 24
            for i in range(n + 1):
                t = i / n
                xx = box.left() + 4 + (box.width() - 8) * t
                if kind == "eq":
                    g = audio.eq_response(track, [20 * 1000 ** t])[0] if eq_on else 0.0
                    yy = box.center().y() + 6 - max(-12.0, min(12.0, g)) / 12 * 9
                else:
                    x_db = -60 + 60 * t
                    if self.main:
                        y_out = min(x_db, float(self.page.win.project.main_get("ceiling"))) if on else x_db
                    else:
                        y_out = x_db - audio.gain_reduction(track, x_db) if on else x_db
                    yy = box.bottom() - 4 - (box.height() - 16) * (max(-60.0, y_out) + 60) / 60
                (path.moveTo if i == 0 else path.lineTo)(xx, yy)
            p.setPen(QPen(QColor(ORANGE if on else theme.TEXT_DIM), 1.4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
        c = k["pan"]
        pan = float(self.get("pan")) if not self.main else 0.0
        p.setPen(QPen(QColor(theme.BUTTON_HOVER), 3))
        p.drawArc(QRectF(c.x() - 15, c.y() - 15, 30, 30), -45 * 16, 270 * 16)
        if not self.main:
            p.setPen(QPen(theme.family_gradient(c.x() - 15, 0, c.x() + 15, 0), 3))
            p.drawArc(QRectF(c.x() - 15, c.y() - 15, 30, 30), 90 * 16, int(-135 * pan * 16))
            a = math.radians(90 - 135 * pan)
            p.setPen(QPen(QColor("#FFFFFF"), 2))
            p.drawLine(c, c + QPointF(11 * math.cos(a), -11 * math.sin(a)))
        p.setPen(QColor(theme.TEXT_DIM))
        p.setFont(font(9, True))
        pan_txt = "STEREO" if self.main else ("C" if abs(pan) < 0.01 else
                                               f"{'L' if pan < 0 else 'R'}{abs(pan) * 100:.0f}")
        p.drawText(QRectF(r.left(), c.y() + 16, r.width(), 14), Qt.AlignmentFlag.AlignCenter, "PAN  " + pan_txt)
        slot = k["slot"]
        p.setFont(font(8))
        for db in DB_MARKS:
            yy = db_y(db, slot.top(), slot.bottom())
            p.setPen(QColor(theme.TEXT_DIM))
            p.drawText(QRectF(x0 - 2, yy - 6, 20, 12), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       f"{db:+d}" if db > 0 else str(db))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(WELL))
        p.drawRoundedRect(slot, 2, 2)
        fader = float(self.get("fader"))
        fy = db_y(fader, slot.top(), slot.bottom())
        cap = QRectF(slot.center().x() - 11, fy - 8, 22, 16)
        g = QLinearGradient(0, cap.top(), 0, cap.bottom())
        g.setColorAt(0, QColor("#4A4A50"))
        g.setColorAt(1, QColor("#222226"))
        p.setBrush(g)
        p.setPen(QPen(QColor("#5A5A60"), 1))
        p.drawRoundedRect(cap, 3, 3)
        p.setPen(QPen(theme.family_gradient(cap.left(), 0, cap.right(), 0), 2))
        p.drawLine(QPointF(cap.left() + 3, fy), QPointF(cap.right() - 3, fy))
        m = k["meters"]
        for i, (lvl, hold) in enumerate(self.page.meters.get(self.target)):
            meter_bar(p, QRectF(m.left() + i * 9, m.top(), 7, m.height()), lvl, hold)
        p.setPen(QColor(theme.TEXT))
        p.setFont(font(11, True))
        p.drawText(QRectF(r.left(), slot.bottom() + 6, r.width(), 18), Qt.AlignmentFlag.AlignCenter, db_text(fader))
        if not self.main:
            states = {"m": track.hidden, "s": bool(track.get("solo")), "inv": bool(track.get("invert"))}
            for key, letter in (("m", "M"), ("s", "S"), ("inv", "Ø")):
                b, on = k[key], states[key]
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(theme.family_gradient(b.left(), 0, b.right(), 0) if on else QColor(theme.BUTTON))
                p.drawRoundedRect(b, 4, 4)
                p.setPen(QColor("#FFFFFF" if on else theme.ON_DARK))
                p.setFont(font(10, True))
                p.drawText(b, Qt.AlignmentFlag.AlignCenter, letter)
        name = k["name"]
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.family_gradient(name.left(), 0, name.right(), 0, brightness=theme.DIM) if self.main
                   else QColor(theme.BUTTON))
        p.drawRoundedRect(name, 4, 4)
        p.setPen(QColor("#FFFFFF" if self.main else theme.ON_DARK))
        p.setFont(font(10, True))
        p.drawText(name, Qt.AlignmentFlag.AlignCenter, "MAIN" if self.main else track.name)


# ---------------------------------------------------------------------------------------------------- the timeline
class AudioTimeline(TimelineView):
    """Fairlight's timeline: the audio tracks only, in tall lanes. Over the EDIT page's clicks, drags, trims and blade:
    drag a clip's volume line up / down (its level, or all its points), Alt+click the line for a volume point, drag a
    point, double-click it away; drag a fade handle (the squares at a clip's top corners) or Alt+drag from a clip's
    edge for a fade. The heads have M / S and meters. Selection, tool, snapping and linking are the EDIT timeline's."""

    HEAD = 176
    VOLUME_LINE = False                      # draws its own line (points, fades) and takes its own drags

    def __init__(self, page: "AudioPage", edit, peaks):
        self.page = page
        self.edit_tl = None
        super().__init__(edit, peaks=peaks)
        self._sound_drag = None
        self.setMinimumHeight(RULER + 3 * 58 + 10)

    # the EDIT timeline's selection: Delete / Split / Ctrl+A act on the same clips from either page
    @property
    def selected(self):
        tl = getattr(self, "edit_tl", None)
        return tl.selected if tl is not None else self.__dict__.setdefault("_own_selection", set())

    @selected.setter
    def selected(self, value):
        tl = getattr(self, "edit_tl", None)
        if tl is not None:
            tl.selected = value
            tl.update()
        else:
            self.__dict__["_own_selection"] = value

    def lanes(self):
        return self.project.audio_tracks() if self.project else []

    def lane_h(self) -> float:
        n = max(1, len(self.lanes()))
        return max(58.0, (self.height() - RULER - 6) / n)

    def lane_hs(self) -> list[float]:
        return [self.lane_h()] * len(self.lanes())         # the AUDIO page shares the height out evenly

    # ------------------------------------------------------------------ a clip's sound on screen
    def line_y(self, r: QRectF, db: float) -> float:
        t = (max(LINE_BOTTOM, min(LINE_TOP, db)) - LINE_BOTTOM) / (LINE_TOP - LINE_BOTTOM)
        return r.top() + 18 + (r.height() - 24) * (1 - t)

    def line_db(self, r: QRectF, y: float) -> float:
        t = 1 - (y - r.top() - 18) / max(1.0, r.height() - 24)
        return LINE_BOTTOM + (LINE_TOP - LINE_BOTTOM) * max(0.0, min(1.0, t))

    def fade_handles(self, c, r: QRectF) -> tuple[QPointF, QPointF]:
        fi, fo = int(c.get("fade_in")), int(c.get("fade_out"))
        return (QPointF(r.left() + fi * self.ppf + 5, r.top() + 22),
                QPointF(r.right() - fo * self.ppf - 5, r.top() + 22))

    def sound_hit(self, pos: QPointF, alt: bool):
        """What a press on a clip's sound would take: (kind, track, clip, extra) or None. Kinds: fade_in, fade_out,
        point (extra = its index), line (extra = the frame in the clip)."""
        t, c, part = self.hit(pos)
        if c is None:
            return None
        r = self.clip_rect(self.lanes().index(t), c)
        if alt and part in ("in", "out"):
            return ("fade_in" if part == "in" else "fade_out"), t, c, None
        fin, fout = self.fade_handles(c, r)
        if (pos - fin).manhattanLength() <= 9:
            return "fade_in", t, c, None
        if (pos - fout).manhattanLength() <= 9:
            return "fade_out", t, c, None
        frame = (pos.x() - r.left()) / self.ppf
        for i, (f, v) in enumerate(c.get("points") or ()):
            if (QPointF(r.left() + f * self.ppf, self.line_y(r, v)) - pos).manhattanLength() <= 9:
                return "point", t, c, i
        if part == "body" and abs(pos.y() - self.line_y(r, audio.base_db(c, frame))) <= 5:
            return "line", t, c, frame
        return None

    def auto_hit(self, pos: QPointF, alt: bool):
        """A press on a shown automation curve: ("point", track, key index) or, with Alt on the line, ("add",
        track, frame); else None."""
        if not self.page.show_curves or self.project is None or pos.x() < self.HEAD:
            return None
        t = self.lane_at(pos.y())
        if t is None or t.kind != "audio":
            return None
        lane = self.lane_rect(self.lanes().index(t))
        for i, (f, v) in enumerate(automation.keys(t)):
            if (QPointF(self.x_of(f), self.line_y(lane, v)) - pos).manhattanLength() <= 9:
                return "point", t, i
        f = self.frame_at(pos.x())
        if alt and abs(pos.y() - self.line_y(lane, automation.value_at(t, f))) <= 6:
            return "add", t, f
        return None

    # ------------------------------------------------------------------ mouse
    def mousePressEvent(self, e):
        if self.project is not None and e.button() == Qt.MouseButton.LeftButton and self.tool == "select":
            hit = self.auto_hit(e.position(), bool(e.modifiers() & Qt.KeyboardModifier.AltModifier))
            if hit is not None:
                kind, t, extra = hit
                self.page.begin()
                ks = automation.keys(t)
                if kind == "add":
                    key = (extra, round(automation.value_at(t, extra), 1))
                    ks = sorted([k for k in ks if k[0] != extra] + [key])
                    self.page.set_auto_keys(t.id, ks)
                    extra = ks.index(key)
                self._auto_drag = {"track": t.id, "index": extra}
                self.page.choose(t.id)
                return
            alt = bool(e.modifiers() & Qt.KeyboardModifier.AltModifier)
            hit = self.sound_hit(e.position(), alt)
            if hit is not None:
                kind, t, c, extra = hit
                self.page.begin()
                if kind == "line" and alt:                     # a new volume point on the line, then dragged
                    f = int(round(extra))
                    pts = tuple(sorted(tuple(c.get("points") or ()) + ((f, round(audio.base_db(c, f), 1)),)))
                    self.page.set_clip(c.id, points=pts)
                    kind, extra = "point", pts.index((f, round(audio.base_db(c, f), 1)))
                self._sound_drag = {"kind": kind, "clip": c.id, "track": t.id, "extra": extra,
                                    "y": e.position().y(), "volume": float(c.get("volume")),
                                    "points": tuple(c.get("points") or ())}
                self.page.choose(t.id)
                return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        a = getattr(self, "_auto_drag", None)
        if a is not None and e.buttons():
            t = self.project.track(a["track"])
            lane = self.lane_rect(self.lanes().index(t))
            ks = automation.keys(t)
            i = a["index"]
            lo = ks[i - 1][0] + 1 if i > 0 else 0                   # a point stays between its neighbours
            hi = ks[i + 1][0] - 1 if i + 1 < len(ks) else 10 ** 9
            f = max(lo, min(hi, self.frame_at(e.position().x())))
            ks[i] = (f, round(max(automation.LOW, min(automation.HIGH, self.line_db(lane, e.position().y()))), 1))
            self.page.set_auto_keys(t.id, ks)
            self.update()
            return
        d = self._sound_drag
        if d is None:
            if self.project is not None and self._drag is None:
                alt = bool(e.modifiers() & Qt.KeyboardModifier.AltModifier)
                hit = self.sound_hit(e.position(), alt) if self.tool == "select" else None
                if hit is not None:
                    self.setCursor(Qt.CursorShape.SizeVerCursor if hit[0] == "line" else
                                   Qt.CursorShape.SizeHorCursor if hit[0].startswith("fade") else
                                   Qt.CursorShape.SizeAllCursor)
                    return
            super().mouseMoveEvent(e)
            return
        t, c = self.project.find(d["clip"])
        r = self.clip_rect(self.lanes().index(t), c)
        pos = e.position()
        if d["kind"] == "fade_in":
            n = max(0, min(c.frames - int(c.get("fade_out")), int(round((pos.x() - r.left()) / self.ppf))))
            self.page.set_clip(c.id, fade_in=n)
        elif d["kind"] == "fade_out":
            n = max(0, min(c.frames - int(c.get("fade_in")), int(round((r.right() - pos.x()) / self.ppf))))
            self.page.set_clip(c.id, fade_out=n)
        elif d["kind"] == "line":
            per_px = (LINE_TOP - LINE_BOTTOM) / max(1.0, r.height() - 24)
            delta = -(pos.y() - d["y"]) * per_px
            if d["points"]:
                self.page.set_clip(c.id, points=tuple((f, round(max(-60.0, min(12.0, v + delta)), 1))
                                                      for f, v in d["points"]))
            else:
                self.page.set_clip(c.id, volume=round(max(-60.0, min(12.0, d["volume"] + delta)), 1))
        else:
            pts = list(c.get("points") or ())
            f = max(0, min(c.frames - 1, int(round((pos.x() - r.left()) / self.ppf))))
            if any(i != d["extra"] and pf == f for i, (pf, _) in enumerate(pts)):
                f = pts[d["extra"]][0]                          # two points on one frame: keep it where it was
            pts[d["extra"]] = (f, round(self.line_db(r, pos.y()), 1))
            moved = pts[d["extra"]]
            pts.sort()
            d["extra"] = pts.index(moved)
            self.page.set_clip(c.id, points=tuple(pts))
        self.update()

    def mouseReleaseEvent(self, e):
        if getattr(self, "_auto_drag", None) is not None:
            self._auto_drag = None
            self.update()
            return
        if self._sound_drag is not None:
            self._sound_drag = None
            self.update()
            return
        super().mouseReleaseEvent(e)

    def mouseDoubleClickEvent(self, e):
        ah = self.auto_hit(e.position(), False)
        if ah is not None and ah[0] == "point":                    # a curve point away
            _k, t, i = ah
            self.page.begin()
            self.page.set_auto_keys(t.id, [k for j, k in enumerate(automation.keys(t)) if j != i])
            return
        hit = self.sound_hit(e.position(), False) if self.project is not None else None
        if hit is not None and hit[0] == "point":
            _k, _t, c, i = hit
            pts = tuple(x for j, x in enumerate(c.get("points") or ()) if j != i)
            self.page.begin()
            self.page.set_clip(c.id, points=pts)
            return
        super().mouseDoubleClickEvent(e)

    def head_buttons(self, lane: QRectF) -> dict:
        head = QRectF(4, lane.top(), self.HEAD - 10, lane.height())
        return {"head": head, "m": QRectF(head.left() + 10, head.bottom() - 30, 26, 20),
                "s": QRectF(head.left() + 40, head.bottom() - 30, 26, 20)}

    def _head_click(self, pos, alt: bool = False):
        t = self.lane_at(pos.y())
        if t is None:
            return
        b = self.head_buttons(self.lane_rect(self.lanes().index(t)))
        if b["m"].adjusted(-2, -2, 2, 2).contains(pos):
            self.page.toggle(t.id, "mute")
        elif b["s"].adjusted(-2, -2, 2, 2).contains(pos):
            self.page.toggle(t.id, "solo")
        else:
            self.page.choose(t.id)

    # ------------------------------------------------------------------ painting
    def paintEvent(self, e):
        super().paintEvent(e)
        if not self.page.show_curves or self.project is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        first, last = self.frame_at(self.HEAD), self.frame_at(self.width()) + 1
        for i, t in enumerate(self.lanes()):
            if t.kind != "audio":
                continue
            lane = self.lane_rect(i)
            p.save()
            p.setClipRect(QRectF(self.HEAD, lane.top(), self.width() - self.HEAD, lane.height()))
            ks = automation.keys(t)
            frames = [first] + [f for f, _ in ks if first < f < last] + [last]
            path = QPainterPath()
            for j, f in enumerate(frames):
                pt = QPointF(self.x_of(f), self.line_y(lane, automation.value_at(t, f)))
                (path.moveTo if j == 0 else path.lineTo)(pt)
            pen = QPen(QColor(PINK if ks else theme.TEXT_DIM), 1.8 if ks else 1.0)
            if not ks:
                pen.setStyle(Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
            p.setPen(QPen(QColor(theme.DOCK_BOTTOM), 1))
            p.setBrush(QColor(ORANGE))
            for f, v in ks:
                p.drawRect(QRectF(self.x_of(f) - 3.5, self.line_y(lane, v) - 3.5, 7, 7))
            p.restore()
        p.end()

    def _head(self, p, t, lane):
        p.fillRect(QRectF(0, lane.top(), self.HEAD, lane.height()), QColor(theme.DOCK_BOTTOM))
        b = self.head_buttons(lane)
        head = b["head"]
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.WIDGET))
        p.drawRoundedRect(head, 5, 5)
        if self.page.chosen == t.id:
            p.setPen(QPen(theme.family_gradient(head.left(), 0, head.right(), 0), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(head.adjusted(1, 1, -1, -1), 5, 5)
        p.setPen(QColor(theme.TEXT))
        p.setFont(font(13, True))
        p.drawText(QRectF(head.left() + 10, head.top() + 8, 60, 18), Qt.AlignmentFlag.AlignLeft, t.name)
        p.setPen(QColor(theme.TEXT_DIM))
        p.setFont(font(9))
        bits = [(t.get("format") or "stereo").upper(), db_text(float(self.page.get(t.id, "fader"))) + " dB"]
        if automation.active(t):
            bits.append("AUTO")
        if gangs.of(t):
            bits.append("GROUP " + gangs.of(t))
        if t.get("solo_safe"):
            bits.append("SOLO SAFE")
        if t.locked:
            bits.append("LOCKED")
        p.drawText(QRectF(head.left() + 10, head.top() + 28, head.width() - 40, 14), Qt.AlignmentFlag.AlignLeft,
                   "  ·  ".join(bits))
        if head.height() > 64:
            for key, letter, on in (("m", "M", t.hidden), ("s", "S", bool(t.get("solo")))):
                r = b[key]
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(theme.family_gradient(r.left(), 0, r.right(), 0) if on else QColor(theme.BUTTON))
                p.drawRoundedRect(r, 4, 4)
                p.setPen(QColor("#FFFFFF" if on else theme.ON_DARK))
                p.setFont(font(9.5, True))
                p.drawText(r, Qt.AlignmentFlag.AlignCenter, letter)
        for i, (lvl, hold) in enumerate(self.page.meters.get(t.id)):
            meter_bar(p, QRectF(head.right() - 22 + i * 8, head.top() + 8, 6, head.height() - 16), lvl, hold)

    def _wave(self, p, c, r):
        """The waveform as it will play: scaled by the clip's level, fades and points (Resolve's)."""
        peaks = self.peaks(c.media)
        if not peaks:
            return
        mid = r.center().y() + 6
        half = (r.height() - 22) / 2
        top, bottom = [], []
        n = max(2, int(r.width() / 2))
        for k in range(n + 1):
            rel = c.frames * k / n
            f = c.src_in + int(rel)
            v = peaks[min(len(peaks) - 1, f)] if f < len(peaks) else 0.0
            v *= min(2.0, audio.lin(audio.level_at(c, min(rel, c.frames - 1)))) * self.wave_zoom
            x = r.left() + r.width() * k / n
            top.append(QPointF(x, wave_top(mid, half, v, self.rectified)))
            bottom.append(QPointF(x, wave_foot(mid, half, v, self.rectified)))
        wave = QPainterPath(top[0])
        for pt in top[1:]:
            wave.lineTo(pt)
        for pt in reversed(bottom):
            wave.lineTo(pt)
        wave.closeSubpath()
        chosen = self.page.chosen == self.project.find(c.id)[0].id
        colour = QColor(ORANGE if chosen else PEACH)
        colour.setAlphaF(0.85)
        p.fillPath(wave, colour)

    def _clip(self, p, t, c, r, ghost=False, lifted=False):
        super()._clip(p, t, c, r, ghost, lifted)
        if ghost:
            return
        p.save()
        p.setClipRect(r)
        fi, fo = int(c.get("fade_in")), int(c.get("fade_out"))
        line = QPainterPath()
        n = max(2, int(r.width() / 3))
        for k in range(n + 1):
            f = (c.frames - 1) * k / n
            pt = QPointF(r.left() + r.width() * k / n, self.line_y(r, audio.base_db(c, f)))
            (line.moveTo if k == 0 else line.lineTo)(pt)
        p.setPen(QPen(QColor(255, 255, 255, 200), 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(line)
        for n_f, edge in ((fi, "in"), (fo, "out")):
            if not n_f:
                continue
            w = n_f * self.ppf
            if edge == "in":
                a, b = QPointF(r.left(), r.bottom()), QPointF(r.left() + w, self.line_y(r, audio.base_db(c, n_f)))
                shade = QRectF(r.left(), r.top() + 16, w, r.height() - 16)
            else:
                a = QPointF(r.right() - w, self.line_y(r, audio.base_db(c, c.frames - 1 - n_f)))
                b = QPointF(r.right(), r.bottom())
                shade = QRectF(r.right() - w, r.top() + 16, w, r.height() - 16)
            tri = QPainterPath()
            if edge == "in":
                tri.moveTo(shade.topLeft())
                tri.lineTo(b.x(), shade.top())
                tri.lineTo(b)
                tri.lineTo(a)
            else:
                tri.moveTo(a.x(), shade.top())
                tri.lineTo(shade.topRight())
                tri.lineTo(b)
                tri.lineTo(a)
            tri.closeSubpath()
            p.fillPath(tri, QColor(0, 0, 0, 120))
            p.setPen(QPen(QColor("#FFFFFF"), 1.2))
            p.drawLine(a, b)
        for f, v in c.get("points") or ():
            p.setPen(QPen(QColor("#FFFFFF"), 1.2))
            p.setBrush(QColor(ORANGE))
            p.drawEllipse(QPointF(r.left() + f * self.ppf, self.line_y(r, v)), 4, 4)
        for h in self.fade_handles(c, r):
            p.setPen(QPen(QColor("#FFFFFF"), 1))
            p.setBrush(QColor(20, 12, 16, 220))
            p.drawRect(QRectF(h.x() - 4, h.y() - 4, 8, 8))
        p.restore()


# ---------------------------------------------------------------------------------------------------- the page
class _Bridge(QObject):
    measured = Signal(object, int)          # loudness (or None), which measure
    progress = Signal(int, int)


class AudioPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.chosen: str = "a1"                  # the track (or "main") the EQ / DYNAMICS panel shows
        self.tab = "EQ"
        self.meters = Meters()
        self.loudness: dict = {}
        self.sync = False                        # NORMALIZE's measure inline (tests)
        self._measure = None                     # (thread, stop event) while NORMALIZE measures
        self._measure_gen = 0
        self.measured: dict | None = None       # NORMALIZE's last measurement
        self.bridge = _Bridge()
        self.bridge.measured.connect(self._measured, Qt.ConnectionType.QueuedConnection)
        self.bridge.progress.connect(self._progress, Qt.ConnectionType.QueuedConnection)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.viewer_slot = QVBoxLayout()
        holder = QWidget()
        holder.setLayout(self.viewer_slot)
        holder.setFixedWidth(650)          # the viewer's transport row needs ~630 px
        top.addWidget(holder)
        top.addWidget(self._eq_panel(), 1)
        top.addWidget(self._loudness_panel())
        lay.addLayout(top, 9)
        low = QHBoxLayout()
        low.setSpacing(8)
        low.addWidget(self._timeline_panel(), 1)
        low.addWidget(self._mixer_panel())
        lay.addLayout(low, 11)

    # ------------------------------------------------------------------ panels
    def _eq_panel(self):
        f = panel("eq")
        v = QVBoxLayout(f)
        v.setContentsMargins(14, 10, 14, 10)
        v.setSpacing(6)
        row = QHBoxLayout()
        self.eq_title = heading("EQ")
        row.addWidget(self.eq_title)
        row.addStretch(1)
        self.bypass = QPushButton("ON")
        self.bypass.setObjectName("split")
        self.bypass.setCheckable(True)
        self.bypass.setToolTip("Turn this EQ / dynamics section on or off")
        self.bypass.clicked.connect(self._bypass_clicked)
        row.addWidget(self.bypass)
        row.addSpacing(10)
        self.tab_keys = {}
        for name in ("EQ", "DYNAMICS"):
            k = QPushButton(name)
            k.setObjectName("tab")
            k.setCheckable(True)
            k.clicked.connect(lambda _=False, n=name: self.choose(self.chosen, n))
            row.addWidget(k)
            self.tab_keys[name] = k
        v.addLayout(row)
        self.eq_stack = QStackedWidget()
        # EQ
        eqw = QWidget()
        ev = QVBoxLayout(eqw)
        ev.setContentsMargins(0, 0, 0, 0)
        ev.setSpacing(4)
        self.eq_graph = EQGraph()
        self.eq_graph.begin.connect(self.begin)
        self.eq_graph.change.connect(lambda d: self.set_values(self.chosen, d))
        ev.addWidget(self.eq_graph, 1)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(0)
        self.fields: dict[str, Field] = {}
        self.band_kinds: dict[int, QLabel] = {}

        def field(key, fmt, low, high, per_px, log=False):
            w = Field(key, fmt, low, high, per_px, MIX[key], log)
            w.begin.connect(self.begin)
            w.change.connect(lambda k, val: self.set_value(self.chosen, k, val))
            self.fields[key] = w
            return w

        lab = QLabel("HIGH PASS")
        lab.setProperty("role", "field")
        grid.addWidget(lab, 0, 0)
        grid.addWidget(dim("12 dB/OCT"), 1, 0)
        grid.addWidget(field("eq_hp", lambda x: "OFF" if x < 20 else hz_text(x), 0, 1000, 0.01, log=False), 2, 0)
        self.fields["eq_hp"].per_px = 2.0
        for b in audio.BANDS:
            lab = QLabel(f"BAND {b}")
            lab.setProperty("role", "field")
            grid.addWidget(lab, 0, b)
            kind = QHBoxLayout()
            kind.setSpacing(4)
            self.band_kinds[b] = dim(audio.BAND_KIND[b].upper())
            kind.addWidget(self.band_kinds[b])
            kind.addWidget(field(f"eq{b}_q", lambda x: f"Q {x:.2g}", 0.1, 10, 0.01, log=True))
            kind.addStretch(1)
            grid.addLayout(kind, 1, b)
            vals = QHBoxLayout()
            vals.setSpacing(6)
            vals.addWidget(field(f"eq{b}_freq", hz_text, 20, 20000, 0.01, log=True))
            vals.addWidget(field(f"eq{b}_gain", lambda x: f"{x:+.1f} dB" if abs(x) >= 0.05 else "0.0 dB", -18, 18, 0.1))
            vals.addStretch(1)
            grid.addLayout(vals, 2, b)
        ev.addLayout(grid)
        self.eq_stack.addWidget(eqw)
        # DYNAMICS
        dw = QWidget()
        dv = QHBoxLayout(dw)
        dv.setContentsMargins(0, 0, 0, 0)
        dv.setSpacing(16)
        self.transfer = Transfer()
        dv.addWidget(self.transfer, 1)
        knobs = QGridLayout()
        knobs.setVerticalSpacing(6)
        knobs.setHorizontalSpacing(14)
        self.dyn_rows = []
        for i, (label, key, fmt, low, high, per_px, log) in enumerate((
                ("THRESHOLD", "comp_threshold", lambda x: f"{x:.1f} dB", -60, 0, 0.1, False),
                ("RATIO", "comp_ratio", lambda x: f"{x:.1f}:1", 1, 20, 0.01, True),
                ("ATTACK", "comp_attack", lambda x: f"{x:.3g} ms", 0.1, 2000, 0.01, True),
                ("RELEASE", "comp_release", lambda x: f"{x:.3g} ms", 1, 9000, 0.01, True),
                ("MAKE-UP", "comp_makeup", lambda x: f"{x:+.1f} dB" if abs(x) >= 0.05 else "0.0 dB", 0, 24, 0.1,
                 False))):
            lab = QLabel(label)
            lab.setProperty("role", "field")
            knobs.addWidget(lab, i, 0)
            knobs.addWidget(field(key, fmt, low, high, per_px, log), i, 1)
            self.dyn_rows.append((lab, self.fields[key]))
        lab = QLabel("CEILING")
        lab.setProperty("role", "field")
        self.ceiling = Field("ceiling", lambda x: f"{x:.1f} dBTP", -24, 0, 0.05, MAIN["ceiling"])
        self.ceiling.begin.connect(self.begin)
        self.ceiling.change.connect(lambda k, val: self.set_value("main", k, val))
        knobs.addWidget(lab, 5, 0)
        knobs.addWidget(self.ceiling, 5, 1)
        self.ceiling_row = (lab, self.ceiling)
        knobs.setRowStretch(6, 1)
        dv.addLayout(knobs)
        self.eq_stack.addWidget(dw)
        v.addWidget(self.eq_stack, 1)
        return f

    def _loudness_panel(self):
        f = panel("loud")
        f.setFixedWidth(360)
        v = QVBoxLayout(f)
        v.setContentsMargins(14, 10, 14, 10)
        row = QHBoxLayout()
        row.addWidget(heading("Loudness"))
        row.addStretch(1)
        self.target_combo = QComboBox()
        for name, lufs in audio.TARGETS:
            self.target_combo.addItem(f"{TARGET_NAMES.get(name, name)} · {lufs:g} LUFS", lufs)
        self.target_combo.activated.connect(self._target_chosen)
        row.addWidget(self.target_combo)
        v.addLayout(row)
        self.loud_view = LoudnessView()
        v.addWidget(self.loud_view, 1)
        self.phase_view = PhaseView()
        v.addWidget(self.phase_view)
        keys = QHBoxLayout()
        self.reset_key = QPushButton("RESET")
        self.reset_key.setFixedHeight(32)
        self.reset_key.setToolTip("Start measuring again")
        self.reset_key.clicked.connect(self.reset_loudness)
        keys.addWidget(self.reset_key)
        self.normalize_key = QPushButton("NORMALIZE TO -14")
        self.normalize_key.setObjectName("primary")
        self.normalize_key.setFixedHeight(32)
        self.normalize_key.setToolTip("Measure the whole timeline and set MAIN so it reaches the target")
        self.normalize_key.clicked.connect(self.normalize)
        keys.addWidget(self.normalize_key, 1)
        v.addLayout(keys)
        return f

    def _timeline_panel(self):
        f = panel("tl")
        v = QVBoxLayout(f)
        v.setContentsMargins(10, 8, 10, 8)
        v.setSpacing(6)
        bar = QHBoxLayout()
        self.tl_heading = heading("Timeline 1")
        bar.addWidget(self.tl_heading)
        self.tl_info = dim()
        bar.addWidget(self.tl_info)
        bar.addStretch(1)
        self.clip_info = dim()
        bar.addWidget(self.clip_info)
        bar.addSpacing(8)
        self.curves_key = QPushButton("CURVES")      # Fairlight's automation curves on the tracks
        self.curves_key.setObjectName("split")
        self.curves_key.setCheckable(True)
        self.curves_key.setToolTip("Show each track's fader automation as a line: drag a point, Alt+click the "
                                   "line for a new one, double-click a point to remove it")
        self.curves_key.clicked.connect(lambda on: self.set_show_curves(on))
        bar.addWidget(self.curves_key)
        v.addLayout(bar)
        self.tl = AudioTimeline(self, self.win.edit, peaks=lambda mid: self.win.analyser.peaks.get(mid))
        self.tl.edit_tl = self.win.tl
        self.tl.seek.connect(self.win.seek)
        self.tl.selection_changed.connect(self.win._selection_changed)
        v.addWidget(self.tl, 1)
        return f

    def _mixer_panel(self):
        f = panel("mixer")
        v = QVBoxLayout(f)
        v.setContentsMargins(10, 8, 10, 10)
        v.setSpacing(6)
        row = QHBoxLayout()
        row.addWidget(heading("Mixer"))
        row.addStretch(1)
        self.auto_key = QPushButton()             # Fairlight's automation mode: READ plays the keys, TOUCH writes
        self.auto_key.setObjectName("split")
        self.auto_key.setCheckable(True)
        self.auto_key.setToolTip("Fader and pan automation (click for the next mode): READ plays what's written, "
                                 "TOUCH writes a fader or pan move while playing (the old value comes back when you let "
                                 "go), LATCH keeps writing where you let go until playback stops")
        self.auto_key.clicked.connect(self.next_auto_mode)
        row.addWidget(self.auto_key)
        self.set_auto_mode(self.auto_mode)
        row.addSpacing(8)
        self.mixer_info = dim()
        row.addWidget(self.mixer_info)
        v.addLayout(row)
        self.scroll = QScrollArea()
        self.scroll.setObjectName("jobs")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.strip_holder = QWidget()
        self.strip_holder.setObjectName("rows")
        self.strip_row = QHBoxLayout(self.strip_holder)
        self.strip_row.setContentsMargins(0, 0, 0, 0)
        self.strip_row.setSpacing(4)
        self.scroll.setWidget(self.strip_holder)
        v.addWidget(self.scroll, 1)
        self.strips: dict[str, Strip] = {}
        self.mixer = f
        f.setFixedWidth(500)
        return f

    # ------------------------------------------------------------------ the project's values
    auto_mode = "read"                   # automation.MODES; never saved: writing is always chosen by hand

    def get(self, target: str, key: str):
        if target == "main":
            return self.win.project.main_get(key)
        t = self.win.project.track(target)
        if key in automation.KEYS:
            touch = getattr(self, "_touch", {}).get(target)
            if touch is not None and touch["param"] == key and touch["value"] is not None:
                return touch["value"]
            if automation.active(t, key):
                return round(automation.value_at(t, self.win._tl_frame(), key), 1 if key == "fader" else 2)
        return t.get(key)

    show_curves = False

    def set_show_curves(self, on: bool):
        self.show_curves = bool(on)
        self.curves_key.setChecked(self.show_curves)
        self.tl.update()

    def set_auto_keys(self, track_id: str, keys: list):
        """The automation curve edited by hand (after `begin`): [] removes the automation."""
        self.win.project.set_track_props(track_id, auto_fader=[[int(f), float(v)] for f, v in sorted(keys)] or ())
        self.changed()

    def next_auto_mode(self):
        """The AUTO key: READ -> TOUCH -> LATCH -> READ."""
        modes = automation.MODES
        self.set_auto_mode(modes[(modes.index(self.auto_mode) + 1) % len(modes)])

    def set_auto_mode(self, mode: str):
        if getattr(self, "_touch", None) and mode != self.auto_mode:
            self.latch_follow(0, False)              # leaving LATCH: what it was holding is written
        self.auto_mode = mode if mode in automation.MODES else "read"
        self.auto_key.setChecked(self.auto_mode != "read")
        self.auto_key.setText(f"AUTO · {self.auto_mode.upper()}")
        self.auto_key.setMinimumWidth(self.auto_key.sizeHint().width())

    def fader_begin(self, target: str, playing: bool | None = None, param: str = "fader") -> bool:
        """A fader (or pan, `param`) drag starts (False: refused, and said why). READ on an automated control refuses;
        TOUCH while playing writes keys over what it passes, stopped it changes the key under the playhead (or, without
        keys, the static control as ever)."""
        held = getattr(self, "_touch", {}).get(target)
        if held is not None and held.get("latched") and held["param"] == param:
            held["latched"] = False                  # a latched control taken again: the same write (one Undo step)
            return True
        self.begin()
        if target == "main":
            return True
        t = self.win.project.track(target)
        has = automation.active(t, param)
        if self.auto_mode == "read":
            if has:
                self.win._say("info", f"{t.name}'s {param} is automated. Choose AUTO · TOUCH (above the mixer) to write "
                                      f"over it, or Clear {param.capitalize()} Automation in the track's menu.")
                return False
            return True
        playing = self.win.player.playing if playing is None else playing
        if not playing and not has:
            return True                           # nothing written and nothing moving: the plain fader
        if not hasattr(self, "_touch"):
            self._touch = {}
        self._touch[target] = {"old": automation.keys(t, param), "base": float(t.get(param)), "take": [],
                               "guard": playing, "value": None, "param": param}
        return True

    def fader_end(self, target: str):
        """The fader is let go: the keys stay, the rebuild plays them. In LATCH while playing the last value keeps being
        written (`latch_follow`) until playback stops."""
        touch = getattr(self, "_touch", {}).get(target)
        if touch is None:
            return
        if self.auto_mode == "latch" and touch["guard"] and touch["value"] is not None:
            touch["latched"] = True
            return
        self._touch.pop(target, None)
        self.win._grade_timer.stop()
        self.win._rebuild()

    def begin(self):
        """A drag or a click starts: one Undo step (playback carries on)."""
        self.win.history.before("Mixer")

    def set_values(self, target: str, values: dict):
        """Controls moved: store them, show them, rebuild REBUILD_MS after the last move."""
        try:
            if target == "main":
                self.win.project.set_main(**values)
            else:
                self.win.project.set_track_props(target, **values)
        except (KeyError, EditError) as e:
            self.win._say("warning", str(e))
            return
        self.changed()

    def set_value(self, target: str, key: str, value):
        touch = getattr(self, "_touch", {}).get(target)
        if touch is not None and key == touch["param"]:
            touch["take"].append((self.win._tl_frame(), float(value)))
            touch["value"] = float(value)
            self._write_touch(target, touch)
            return
        if key == "fader" and target != "main":          # a fader group: the other members move as far
            try:
                old = float(self.win.project.track(target).get("fader"))
            except KeyError:
                old = None
            if old is not None:
                gangs.follow_fader(self.win.project, target, old, float(value))
        self.set_values(target, {key: value})

    def _write_touch(self, target: str, touch: dict):
        keys = automation.record(touch["old"], touch["base"], touch["take"], touch["guard"], touch["param"])
        self.win.project.set_track_props(target, **{automation.KEYS[touch["param"]]: keys})
        self.refresh()
        if not self.win._grade_timer.isActive():      # rebuilt while moving (heard as you go), not on every move
            self.win._grade_timer.start()
        self.win._sync()

    def latch_follow(self, position: int, playing: bool):
        """LATCH: a control let go keeps writing its last value at each frame played; when playback stops the write
        ends there (the old value comes back after it, as Touch's guard) and the track is rebuilt."""
        for target, touch in list(getattr(self, "_touch", {}).items()):
            if not touch.get("latched"):
                continue
            if playing:
                touch["take"].append((int(position), touch["value"]))
                self._write_touch(target, touch)
            else:
                self._touch.pop(target, None)
                self.win._grade_timer.stop()
                self.win._rebuild()

    def set_clip(self, clip_id: str, **props):
        try:
            self.win.project.set_props([clip_id], **props)
        except EditError as e:
            self.win._say("warning", str(e))
            return
        self.changed()

    def changed(self):
        self.refresh()
        self.win._grade_timer.start()           # the window's rebuild-after-the-last-move timer
        self.win._sync()

    def live(self, fn):
        """A one-click change (mute, solo, a tab's on / off): an Undo step and a rebuild now, playing on."""
        self.begin()
        fn(self.win.project)
        self.win._grade_timer.stop()
        self.win._rebuild()

    def toggle(self, track_id: str, what: str):
        if what == "mute":
            def mute(p):
                p.track(track_id).hidden = not p.track(track_id).hidden
                gangs.follow_switch(p, track_id, "mute")
            self.live(mute)
        elif what == "invert":
            self.live(lambda p: p.set_track_props(track_id, invert=not p.track(track_id).get("invert")))
        else:
            def solo(p):
                p.set_track_props(track_id, solo=not p.track(track_id).get("solo"))
                gangs.follow_switch(p, track_id, "solo")
            self.live(solo)

    def chosen_track(self):
        if self.chosen == "main":
            return None
        try:
            return self.win.project.track(self.chosen)
        except KeyError:
            return None

    def choose(self, target: str, tab: str | None = None):
        self.chosen = target
        if tab:
            self.tab = tab
        if target == "main":
            self.tab = "DYNAMICS"
        self.refresh()

    def _bypass_clicked(self):
        if self.chosen == "main":
            self.live(lambda p: p.set_main(limiter=not p.main_get("limiter")))
        elif self.tab == "EQ":
            t = self.chosen
            self.live(lambda p: p.set_track_props(t, eq_on=not p.track(t).get("eq_on")))
        else:
            t = self.chosen
            self.live(lambda p: p.set_track_props(t, comp_on=not p.track(t).get("comp_on")))

    def _target_chosen(self, index: int):
        lufs = float(self.target_combo.itemData(index))
        if lufs != self.win.project.main_get("target"):
            self.live(lambda p: p.set_main(target=lufs))

    # ------------------------------------------------------------------ showing it
    def fill(self):
        """The project's tracks into the mixer (after a rebuild: tracks may have come or gone)."""
        p = self.win.project
        ids = [t.id for t in p.audio_tracks()]
        if self.chosen != "main" and self.chosen not in ids:
            self.chosen = ids[0] if ids else "main"
        if list(self.strips) != ids + ["main"]:
            while self.strip_row.count():
                item = self.strip_row.takeAt(0)
                if item.widget():
                    item.widget().hide()            # deleteLater waits for the event loop: never shown meanwhile
                    item.widget().deleteLater()
            self.strips = {}
            for tid in ids:
                self.strips[tid] = Strip(self, tid)
                self.strip_row.addWidget(self.strips[tid])
            self.strip_row.addSpacing(8)
            self.strips["main"] = Strip(self, "main")
            self.strip_row.addWidget(self.strips["main"])
            self.strip_row.addStretch(1)
            self.mixer.setFixedWidth(min(740, 116 * len(self.strips) + 36))
        self.refresh()

    def refresh(self):
        p = self.win.project
        t = self.chosen_track()
        main = self.chosen == "main"
        if main:
            self.tab = "DYNAMICS"
        self.tab_keys["EQ"].setEnabled(not main)
        for name, k in self.tab_keys.items():
            k.setChecked(name == self.tab)
        self.eq_stack.setCurrentIndex(0 if self.tab == "EQ" else 1)
        self.eq_title.setText(("DYNAMICS · MAIN" if main else
                               f"{self.tab} · {t.name}" if t is not None else self.tab))
        if main:
            on = bool(p.main_get("limiter"))
            self.bypass.setText("LIMITER ON" if on else "LIMITER OFF")
        elif t is not None:
            on = bool(t.get("eq_on") if self.tab == "EQ" else t.get("comp_on"))
            self.bypass.setText(("EQ " if self.tab == "EQ" else "COMPRESSOR ") + ("ON" if on else "OFF"))
        else:
            on = False
        self.bypass.setChecked(on)
        self.bypass.setEnabled(main or t is not None)
        self.eq_graph.set_track(t)
        for key, w in self.fields.items():
            if t is not None:
                w.set_value(float(t.get(key)))
            w.setEnabled(t is not None)
        for b, lab in self.band_kinds.items():
            lab.setText(audio.BAND_KIND[b].upper())
        for lab, w in self.dyn_rows:
            lab.setVisible(not main)
            w.setVisible(not main)
        for w in self.ceiling_row:
            w.setVisible(main)
        self.ceiling.set_value(float(p.main_get("ceiling")))
        self.transfer.track = t
        self.transfer.ceiling = float(p.main_get("ceiling")) if main and p.main_get("limiter") else None
        self.transfer.update()
        target = float(p.main_get("target"))
        self.loud_view.target = target
        self.normalize_key.setText(self.normalize_key.text() if self._measure else f"NORMALIZE TO {target:g}")
        i = self.target_combo.findData(target)
        if i >= 0:
            self.target_combo.setCurrentIndex(i)
        self.loud_view.update()
        self.tl.update()
        for s in self.strips.values():
            s.update()
        rate = p.rate
        self.tl_info.setText(f"  48 kHz · STEREO · {timecode(p.length, rate)}")
        n = len(p.audio_tracks())
        self.mixer_info.setText(f"{n} TRACK{'S' if n != 1 else ''} · MAIN")
        sel = [p.find(i)[1] for i in sorted(self.tl.selected) if p.find(i)[0].kind == "audio"]
        if sel:
            c = sel[0]
            bits = [f"CLIP {p.find(c.id)[0].name}", p.media[c.media].name]
            if c.get("fade_in"):
                bits.append("FADE IN " + timecode(int(c.get("fade_in")), rate))
            if c.get("fade_out"):
                bits.append("OUT " + timecode(int(c.get("fade_out")), rate))
            if c.get("points"):
                bits.append(f"{len(c.get('points'))} POINTS")
            elif c.get("volume"):
                bits.append(db_text(float(c.get("volume"))) + " dB")
            self.clip_info.setText(" · ".join(bits))
        else:
            self.clip_info.setText("")

    def rebuilt(self):
        from . import compound
        self.tl_heading.setText(compound.path(self.win.project)[-1])       # the timeline (or compound clip) shown
        self.tl.set_project(self.win.project)
        self.fill()

    def shown(self, position: int):
        if getattr(self, "_touch", None):
            self.latch_follow(position, self.win.player.playing)
        for tid, s in self.strips.items():        # automated faders move with the playhead
            if tid != "main":
                try:
                    if automation.any_active(self.win.project.track(tid)):
                        s.update()
                except KeyError:
                    pass
        if self.win.player.playing:
            self.tl.follow(position)
        else:
            self.tl.playhead = position
            self.tl.update()

    def metered(self, meters):
        """A played frame's meters (None: stopped)."""
        if meters is None:
            self.meters.update(None)
            self.phase_view.clear()
            self.eq_graph.clear_spectrum()
        else:
            self.meters.update(meters.get("levels", {}))
            if "phase" in meters:
                self.phase_view.update_reading(meters["phase"])
            if "spectrum" in meters:
                self.eq_graph.set_spectrum(meters["spectrum"])
            if meters.get("loudness") is not None:
                self.loudness = meters["loudness"]
                self.loud_view.set_values(self.loudness)
            t = self.chosen_track()
            if t is not None and t.get("comp_on"):
                # how far the compressor is turning down now: the track's level before its fader, back through
                # the compressor's static curve (its meter is after the fader)
                out = max(self.meters.get(t.id)[0][0], self.meters.get(t.id)[1][0]) - float(self.get(t.id, "fader"))
                y = out - float(t.get("comp_makeup"))
                th, ratio = float(t.get("comp_threshold")), float(t.get("comp_ratio"))
                self.transfer.reduction = (y - th) * ratio - (y - th) if y > th else 0.0
            else:
                self.transfer.reduction = 0.0
            self.transfer.update()
        if self.win.page == "AUDIO":
            for s in self.strips.values():
                s.update()
            self.tl.update()
            self.win.status_left.setText(self.status())

    def status(self) -> str:
        n = len(self.win.project.audio_tracks())
        lufs = self.loudness.get("program")
        return f"{n} AUDIO TRACK{'S' if n != 1 else ''} · MAIN " + ("—" if lufs is None else f"{lufs:.1f} LUFS")

    # ------------------------------------------------------------------ loudness
    def reset_loudness(self):
        def reset():
            if self.win.loudness_meter is not None:
                self.win.loudness_meter["reset"] = 1
        self.win.player.call(reset)
        self.loudness = {}
        self.loud_view.clear()
        self.win._sync()

    def normalize(self):
        """Measure the whole timeline as it renders (its own engine, on a thread), then move MAIN's fader by the
        difference to the target. Pressed again while measuring: stop."""
        if self._measure is not None:
            self._measure[1].set()
            return
        if self.win.project.length <= 0:
            self.win._say("warning", "There's nothing on the timeline to measure.")
            return
        stop = threading.Event()
        self._measure_gen += 1
        gen = self._measure_gen
        snapshot = self.win.project.to_dict()

        def run():
            try:
                got = audio.measure(snapshot, lambda k, n: self.bridge.progress.emit(k, n), stop)
            except Exception as e:                 # an engine problem: say it, never crash the window
                got = {"error": str(e)}
            self.bridge.measured.emit(got, gen)

        if self.sync:
            self._measure = (None, stop)
            got = audio.measure(snapshot, None, stop)
            self._measured(got, gen)
            return
        th = threading.Thread(target=run, name="pr7ve-measure", daemon=True)
        self._measure = (th, stop)
        self.normalize_key.setText("MEASURING…")
        th.start()

    def _progress(self, k: int, n: int):
        if self._measure is not None:
            self.normalize_key.setText(f"MEASURING · {100 * k // max(1, n)}%")

    def _measured(self, got, gen: int):
        if gen != self._measure_gen:
            return
        self._measure = None
        target = float(self.win.project.main_get("target"))
        self.normalize_key.setText(f"NORMALIZE TO {target:g}")
        if got is None:
            return                                   # stopped
        if "error" in got:
            self.win._say("warning", "The timeline couldn't be measured: " + got["error"])
            return
        fader = audio.normalize_gain(got.get("program"), target, float(self.win.project.main_get("fader")))
        if fader is None:
            self.win._say("warning", "The timeline is silent: there's nothing to normalize.")
            return
        self.measured = got
        self.live(lambda p: p.set_main(fader=round(fader, 1)))
