"""The inspector (Resolve's): the selected clip's Transform, Composite and Audio values as the mock-up's slim
sliders. Drag one (the picture follows as you drag), double-click it to put it back, or type a value after a
double-click on the number. A drag is one Undo step: `begin` is sent when it starts, `change` while it moves.

Keyframes (Resolve's): each row ends in ◀ ◆ ▶. ◆ adds or removes a key at the playhead (filled = a key here, hollow
orange = keys elsewhere), ◀ / ▶ go to the previous / next key, a right-click on ◆ opens the easing menu.

SPEED (Resolve's): the speed of the segment under the playhead (a drag shows the new speed, letting go applies it), its
frames per second, the clip's duration, and switches for Reverse (that segment), Pitch Correction and Ripple Sequence.

A transition chosen on the timeline shows only its TRANSITION section (transition_panel.py)."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QInputDialog, QLabel, QPushButton, QScrollArea, QVBoxLayout,
                               QWidget)

from . import keys as keyframes
from . import theme
from .project import COMPOSITE_MODES, SOUND, TRANSFORM
from .timeline_view import font

ORANGE = "#FF7A1A"


def pan_text(v: float) -> str:
    if abs(v) < 0.005:
        return "C"
    return f"{'L' if v < 0 else 'R'} {abs(v) * 100:.0f}"


def curve_text(v: float) -> str:
    return "STRAIGHT" if abs(v) < 0.005 else f"{'FAST' if v > 0 else 'SLOW'} {abs(v) * 100:.0f}"


# key, label, low, high, how it's written
VIDEO = [("Transform", [("zoom", "Zoom X", 0.1, 4.0, lambda v: f"{v:.3f}"),
                        ("zoom_y", "Zoom Y", 0.1, 4.0, lambda v: f"{v:.3f}"),
                        ("x", "Position X", -1920.0, 1920.0, lambda v: f"{v:.1f}"),
                        ("y", "Position Y", -1080.0, 1080.0, lambda v: f"{v:.1f}"),
                        ("rotation", "Rotation", -180.0, 180.0, lambda v: f"{v:.1f}°"),
                        ("anchor_x", "Anchor Point X", -1920.0, 1920.0, lambda v: f"{v:.1f}"),
                        ("anchor_y", "Anchor Point Y", -1080.0, 1080.0, lambda v: f"{v:.1f}"),
                        ("pitch_3d", "Pitch", -60.0, 60.0, lambda v: f"{v:.1f}°"),
                        ("yaw_3d", "Yaw", -60.0, 60.0, lambda v: f"{v:.1f}°")]),
         ("Cropping", [("crop_l", "Crop Left", 0.0, 1920.0, lambda v: f"{v:.0f}"),
                       ("crop_r", "Crop Right", 0.0, 1920.0, lambda v: f"{v:.0f}"),
                       ("crop_t", "Crop Top", 0.0, 1080.0, lambda v: f"{v:.0f}"),
                       ("crop_b", "Crop Bottom", 0.0, 1080.0, lambda v: f"{v:.0f}"),
                       ("crop_soft", "Softness", 0.0, 200.0, lambda v: f"{v:.0f}")]),
         ("Composite", [("opacity", "Opacity", 0.0, 100.0, lambda v: f"{v:.1f}")]),
         ("Fades", [("fade_in_curve", "Fade In Curve", -1.0, 1.0, curve_text),
                    ("fade_out_curve", "Fade Out Curve", -1.0, 1.0, curve_text)])]
AUDIO = [("Audio", [("volume", "Volume", -40.0, 12.0, lambda v: f"{v:+.1f} dB" if v else "0.0 dB"),
                    ("pan", "Pan", -1.0, 1.0, pan_text)]),
         ("Fades", [("fade_in_curve", "Fade In Curve", -1.0, 1.0, curve_text),
                    ("fade_out_curve", "Fade Out Curve", -1.0, 1.0, curve_text)]),
         ("EQ", [("ceq_hp", "Low Cut", 0.0, 1000.0, lambda v: f"{v:.0f} Hz" if v else "OFF")]
          + [row for b, name, lo, hi in ((1, "Low", 30.0, 450.0), (2, "Low Mid", 100.0, 2000.0),
                                         (3, "High Mid", 500.0, 10000.0), (4, "High", 1500.0, 16000.0))
             for row in ((f"ceq{b}_gain", f"{name} Gain", -20.0, 20.0, lambda v: f"{v:+.1f} dB"),
                         (f"ceq{b}_freq", f"{name} Freq", lo, hi, lambda v: f"{v:.0f} Hz"))]),
         ("Pitch", [("pitch_semi", "Semitones", -24.0, 24.0, lambda v: f"{v:+.0f}" if round(v) else "0"),
                    ("pitch_cents", "Cents", -100.0, 100.0, lambda v: f"{v:+.0f}" if round(v) else "0")])]
DEFAULTS = {**TRANSFORM, **SOUND}
NO_KEYS = {"crop_l", "crop_r", "crop_t", "crop_b", "crop_soft", "pitch_3d", "yaw_3d", "anchor_x", "anchor_y",
           "pitch_semi", "pitch_cents", "fade_in_curve", "fade_out_curve", *(k for k in SOUND if k.startswith("ceq"))}     # Cropping isn't keyframed here (its build is one drawbox)


class Knob(QWidget):
    """A value row: label, a slim slider with the family gradient up to the value, the number."""

    begin = Signal()
    change = Signal(float)
    key = Signal()                   # ◆ clicked
    step = Signal(int)               # ◀ (-1) / ▶ (1)
    key_menu = Signal(object)        # right-click on ◆: the global QPoint
    done = Signal()                  # a drag let go, or a value typed / put back

    KEYS_W = 62                      # room for ◀ ◆ ▶ at the right
    NUM_W = 80                       # room for the number (a knob with a longer text sets its own)

    def __init__(self, label, low, high, default, fmt, keys=True):
        super().__init__()
        self.label, self.low, self.high, self.default, self.fmt = label.upper(), low, high, default, fmt
        self.keys = keys
        if not keys:
            self.KEYS_W = 0
        self.value = default
        self.state, self.prev, self.next = "off", False, False     # the diamond, and whether ◀ / ▶ lead anywhere
        self.setFixedHeight(24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def track(self) -> QRectF:
        return QRectF(96, self.height() / 2 - 2, max(20.0, self.width() - 96 - self.NUM_W - self.KEYS_W), 4)

    def key_x(self, which: str) -> float:
        """The centre of ◀ ("prev"), ◆ ("key") or ▶ ("next")."""
        return self.width() - {"prev": 54, "key": 31, "next": 8}[which] if self.keys else -100.0

    def set_keys(self, state: str, prev: bool, nxt: bool):
        if (state, prev, nxt) != (self.state, self.prev, self.next):
            self.state, self.prev, self.next = state, prev, nxt
            self.update()

    def _key_hit(self, x: float) -> str | None:
        for which in ("prev", "key", "next"):
            if abs(x - self.key_x(which)) <= 10:
                return which
        return None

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
        hit = self._key_hit(e.position().x())
        if hit is not None:
            if e.button() == Qt.MouseButton.RightButton:
                if hit == "key" and self.state == "on":
                    self.key_menu.emit(self.mapToGlobal(e.position().toPoint()))
            elif hit == "key":
                self.key.emit()
            elif hit == "prev" and self.prev:
                self.step.emit(-1)
            elif hit == "next" and self.next:
                self.step.emit(1)
            return
        if e.button() != Qt.MouseButton.LeftButton or e.position().x() > self.track().right() + 4:
            return
        self.begin.emit()
        self.set_value(self._at(e.position().x()))
        self.change.emit(self.value)

    def mouseMoveEvent(self, e):
        if e.buttons() and e.position().x() <= self.track().right() + 40:
            self.set_value(self._at(e.position().x()))
            self.change.emit(self.value)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self._key_hit(e.position().x()) is None:
            self.done.emit()

    def mouseDoubleClickEvent(self, e):
        if self._key_hit(e.position().x()) is not None:
            return self.mousePressEvent(e)          # quick clicks on the keys are clicks
        self.begin.emit()
        if e.position().x() > self.track().right() + 4:
            v, ok = QInputDialog.getDouble(self, self.label, self.label, self.value, self.low, self.high, 3)
            if not ok:
                return
            self.set_value(v)
        else:
            self.set_value(self.default)
        self.change.emit(self.value)
        self.done.emit()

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
        p.setPen(QColor(ORANGE if self.value != self.default or self.state != "off" else theme.TEXT))
        p.setFont(font(11))
        p.drawText(QRectF(t.right() + 8, 0, self.NUM_W - 8, self.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, self.fmt(self.value))
        cy = self.height() / 2
        if not self.keys:
            return
        for which, lit in (("prev", self.prev), ("next", self.next)):
            x = self.key_x(which)
            d = -1 if which == "prev" else 1
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.TEXT if lit else theme.WIDGET))
            p.drawPolygon(QPolygonF([QPointF(x - 3.5 * d, cy - 5), QPointF(x + 3.5 * d, cy), QPointF(x - 3.5 * d, cy + 5)]))
        x = self.key_x("key")
        diamond = QPainterPath()
        diamond.addPolygon(QPolygonF([QPointF(x, cy - 6), QPointF(x + 6, cy), QPointF(x, cy + 6), QPointF(x - 6, cy),
                                      QPointF(x, cy - 6)]))
        p.setBrush(QColor(ORANGE) if self.state == "on" else Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(ORANGE if self.state != "off" else theme.TEXT_DIM), 1.4))
        p.drawPath(diamond)


class SpeedPanel(QWidget):
    """The SPEED section. The window fills it (`show`) and acts on its signals."""

    speed = Signal(float)            # the segment under the playhead to this speed (on letting go)
    reverse = Signal(bool)
    pitch = Signal(bool)
    ripple = Signal(bool)
    process = Signal(str)            # Retime Process (retime.PROCESSES' key)

    def __init__(self):
        super().__init__()
        from .title_panel import Switch
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(4)
        h = QHBoxLayout()
        lab = QLabel("SPEED")
        lab.setProperty("role", "field")
        h.addWidget(lab)
        h.addStretch(1)
        self.tag = QLabel("")
        self.tag.setStyleSheet(f"color: {ORANGE}; font-weight: 600;")
        h.addWidget(self.tag)
        v.addLayout(h)
        self.knob = Knob("Speed", 10.0, 400.0, 100.0, lambda x: f"{x:.1f} %", keys=False)
        self.knob.change.connect(lambda _v: None)
        self.knob.done.connect(lambda: self.speed.emit(self.knob.value))
        v.addWidget(self.knob)
        self.values = {}
        for key, label in (("fps", "FRAMES PER SECOND"), ("duration", "CLIP DURATION")):
            row = QHBoxLayout()
            lab = QLabel(label)
            lab.setProperty("role", "field")
            row.addWidget(lab)
            row.addStretch(1)
            val = QLabel("")
            row.addWidget(val)
            v.addLayout(row)
            self.values[key] = val
        self.switches = {}
        for key, label in (("reverse", "REVERSE"), ("pitch", "PITCH CORRECTION"), ("ripple", "RIPPLE SEQUENCE")):
            row = QHBoxLayout()
            lab = QLabel(label)
            lab.setProperty("role", "field")
            row.addWidget(lab)
            row.addStretch(1)
            sw = Switch()
            sw.toggled.connect(getattr(self, key).emit)
            row.addWidget(sw)
            v.addLayout(row)
            self.switches[key] = sw
        from . import retime
        row = QHBoxLayout()
        lab = QLabel("RETIME PROCESS")
        lab.setProperty("role", "field")
        row.addWidget(lab)
        row.addStretch(1)
        self.process_box = QComboBox()
        for key, name in retime.PROCESSES.items():
            self.process_box.addItem(name.upper(), key)
        self.process_box.activated.connect(lambda i: self.process.emit(self.process_box.itemData(i)))
        row.addWidget(self.process_box)
        v.addLayout(row)

    def show_info(self, info: dict):
        """info: pct (the segment under the playhead), fps, duration (text), segments, pitch, ripple."""
        pct = info["pct"]
        self.knob.set_value(abs(pct) if pct else 100.0)
        self.knob.default = 100.0 if pct >= 0 else -100.0
        self.knob.setEnabled(pct != 0)
        self.values["fps"].setText("FREEZE" if pct == 0 else f"{info['fps']:.3g}")
        self.values["duration"].setText(info["duration"])
        n = info["segments"]
        self.tag.setText("" if not info["retimed"] else f"RETIMED · {n} SEGMENT{'S' if n != 1 else ''}" if n > 1
                         else "RETIMED")
        self.switches["reverse"].set_on(pct < 0)
        self.switches["pitch"].set_on(info["pitch"])
        self.switches["ripple"].set_on(info["ripple"])
        self.process_box.setCurrentIndex(max(0, self.process_box.findData(info.get("process", ""))))
        self.process_box.setEnabled(bool(info.get("video", True)))


class Inspector(QWidget):
    begin = Signal()
    change = Signal(str, str, float)          # "video" | "audio", key, value
    key_toggle = Signal(str, str)             # ◆: kind, key
    key_step = Signal(str, str, int)          # ◀ / ▶
    key_menu = Signal(str, str, object)       # right-click on ◆ (a global QPoint)
    composite = Signal(str)                   # the Composite Mode chosen (COMPOSITE_MODES' key)
    scaling = Signal(str)                     # Retime and Scaling > Scaling (scaling.MODES' key)
    channels = Signal(str)
    zoom_link = Signal(bool)                  # Transform's chain between Zoom X and Zoom Y (True = linked)
    flip = Signal(str, bool)                  # Transform > Flip: ("flip_h" | "flip_v", on)                    # Clip Attributes > Audio (project.CHANNELS' key)

    def __init__(self):
        super().__init__()
        from .title_panel import TitlePanel
        self.knobs: dict[tuple[str, str], Knob] = {}
        self.tab = "TITLE"                     # a title's tabs: TITLE (its text and look) or VIDEO (transform)
        self.is_title = False
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        self.tab_row = QWidget()
        tr = QHBoxLayout(self.tab_row)
        tr.setContentsMargins(0, 0, 0, 0)
        tr.setSpacing(6)
        self.tab_keys = {}
        for name in ("TITLE", "VIDEO"):
            k = QPushButton(name)
            k.setObjectName("bin")
            k.setCheckable(True)
            k.setCursor(Qt.CursorShape.PointingHandCursor)
            k.clicked.connect(lambda _=False, n=name: self.show_tab(n))
            tr.addWidget(k)
            self.tab_keys[name] = k
        tr.addStretch(1)
        v.addWidget(self.tab_row)
        self.title = TitlePanel()
        self.title_scroll = QScrollArea()
        self.title_scroll.setWidgetResizable(True)
        self.title_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.title_scroll.setObjectName("jobs")          # see-through, as the other pages' scrolling lists
        self.title_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.title_scroll.setWidget(self.title)
        v.addWidget(self.title_scroll, 1)
        self.name = QLabel("")
        self.name.setProperty("role", "dim")
        self.empty = QLabel("Select a clip on the timeline.")
        self.empty.setProperty("role", "dim")
        self.empty.setWordWrap(True)
        v.addWidget(self.empty)
        self.groups = {}
        self.tags = []                         # (kind, keys, the section's ANIMATED label)
        self.hint = QLabel("◆ ADDS OR REMOVES A KEYFRAME AT THE PLAYHEAD. CHANGE A VALUE BETWEEN KEYS AND A NEW KEY "
                           "IS MADE THERE. RIGHT-CLICK ◆ FOR EASING.")
        self.hint.setProperty("role", "dim")
        self.hint.setWordWrap(True)
        self._clips = (None, None)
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
                tag = QLabel("ANIMATED")
                tag.setStyleSheet(f"color: {ORANGE}; font-weight: 600;")
                tag.setVisible(False)
                h.addWidget(tag)
                self.tags.append((kind, [r[0] for r in rows], tag))
                sec.addLayout(h)
                for key, label, low, high, fmt in rows:
                    k = Knob(label, low, high, DEFAULTS[key], fmt, keys=key not in NO_KEYS)
                    k.begin.connect(self.begin)
                    k.change.connect(lambda val, kind=kind, key=key: self.change.emit(kind, self._real(kind, key), val))
                    k.key.connect(lambda kind=kind, key=key: self.key_toggle.emit(kind, self._real(kind, key)))
                    k.step.connect(lambda d, kind=kind, key=key: self.key_step.emit(kind, self._real(kind, key), d))
                    k.key_menu.connect(lambda pt, kind=kind, key=key:
                                       self.key_menu.emit(kind, self._real(kind, key), pt))
                    sec.addWidget(k)
                    self.knobs[(kind, key)] = k
                bl.addLayout(sec)
                if title == "Transform":            # Resolve's chain between Zoom X and Zoom Y
                    self.link_key = QPushButton("ZOOM X / Y LINKED")
                    self.link_key.setObjectName("bin")
                    self.link_key.setCheckable(True)
                    self.link_key.setChecked(True)
                    self.link_key.setToolTip("Linked: Zoom X and Zoom Y change together. Unlink to stretch the "
                                             "picture one way")
                    self.link_key.setCursor(Qt.CursorShape.PointingHandCursor)
                    self.link_key.clicked.connect(lambda on: self.zoom_link.emit(bool(on)))
                    sec.insertWidget(3, self.link_key)  # under the two zooms (the heading is item 0)
                if title == "Transform":            # Resolve's Flip keys, under Rotation
                    row = QHBoxLayout()
                    lab = QLabel("FLIP")
                    lab.setProperty("role", "field")
                    row.addWidget(lab)
                    row.addStretch(1)
                    self.flip_keys = {}
                    for key, name, tip in (("flip_h", "HORIZONTAL", "Mirror the picture left to right"),
                                           ("flip_v", "VERTICAL", "Turn the picture upside down")):
                        b = QPushButton(name)
                        b.setObjectName("bin")
                        b.setCheckable(True)
                        b.setToolTip(tip)
                        b.setCursor(Qt.CursorShape.PointingHandCursor)
                        b.clicked.connect(lambda on, key=key: self.flip.emit(key, bool(on)))
                        row.addWidget(b)
                        self.flip_keys[key] = b
                    sec.addLayout(row)
                if title == "Composite":            # Resolve's Composite Mode, above Opacity
                    row = QHBoxLayout()
                    lab = QLabel("COMPOSITE MODE")
                    lab.setProperty("role", "field")
                    row.addWidget(lab)
                    row.addStretch(1)
                    self.mode = QComboBox()
                    for value, name in COMPOSITE_MODES.items():
                        self.mode.addItem(name.upper(), value)
                    self.mode.currentIndexChanged.connect(
                        lambda _i: self.composite.emit(str(self.mode.currentData())))
                    row.addWidget(self.mode)
                    sec.insertLayout(1, row)
                    from . import scaling
                    row = QHBoxLayout()                 # Resolve's Retime and Scaling > Scaling
                    lab = QLabel("SCALING")
                    lab.setProperty("role", "field")
                    row.addWidget(lab)
                    row.addStretch(1)
                    self.scale_mode = QComboBox()
                    for value, name in scaling.MODES.items():
                        self.scale_mode.addItem(name.upper(), value)
                    self.scale_mode.setToolTip("How a picture of another shape fills the frame: Fit (bars), Fill "
                                               "(covered, edges cut), Stretch (squashed) or Crop (pixel for pixel)")
                    self.scale_mode.currentIndexChanged.connect(
                        lambda _i: self.scaling.emit(str(self.scale_mode.currentData())))
                    row.addWidget(self.scale_mode)
                    sec.insertLayout(2, row)
                if title == "Audio":                # Resolve's Clip Attributes > Audio: which channels play
                    from .project import CHANNELS
                    row = QHBoxLayout()
                    lab = QLabel("CHANNELS")
                    lab.setProperty("role", "field")
                    row.addWidget(lab)
                    row.addStretch(1)
                    self.channel_mode = QComboBox()
                    for value, name in CHANNELS.items():
                        self.channel_mode.addItem(name.upper(), value)
                    self.channel_mode.setToolTip("A microphone recorded on one side only: MONO FROM LEFT / RIGHT puts "
                                                 "it on both")
                    self.channel_mode.currentIndexChanged.connect(
                        lambda _i: self.channels.emit(str(self.channel_mode.currentData())))
                    row.addWidget(self.channel_mode)
                    sec.addLayout(row)
            v.addWidget(box)
            self.groups[kind] = box
        from .fx_panel import FxPanel
        from .dynzoom_panel import DynZoomPanel
        self.dynzoom = DynZoomPanel()          # Resolve's Dynamic Zoom, under Composite
        self.groups["video"].layout().addWidget(self.dynzoom)
        self.fx = FxPanel()                    # Resolve's effects sit under the transform, in the video section
        self.groups["video"].layout().addWidget(self.fx)
        self.afx = FxPanel("AUDIO EFFECTS", "Drag an effect from the library's AUDIO FX onto the sound clip.")
        self.groups["audio"].layout().addWidget(self.afx)       # Fairlight FX on the sound clip
        self.speed = SpeedPanel()
        self.speed.setVisible(False)
        v.addWidget(self.speed)
        from .transition_panel import TransitionPanel
        self.transition = TransitionPanel()
        self.transition.setVisible(False)
        self._transition = False
        v.addWidget(self.transition)
        v.addWidget(self.hint)
        self.stretch = QWidget()
        v.addWidget(self.stretch, 1)
        self.show_clips(None, None)

    def show_tab(self, name: str):
        self.tab = name
        self._shown()

    def _shown(self):
        title_tab = self.is_title and self.tab == "TITLE"
        self.transition.setVisible(self._transition)
        if self._transition:                   # a transition: its section alone
            for w in (self.tab_row, self.title_scroll, self.empty, self.hint, self.speed, *self.groups.values()):
                w.setVisible(False)
            self.stretch.setVisible(True)
            return
        self.tab_row.setVisible(self.is_title)
        for n, k in self.tab_keys.items():
            k.setChecked(n == self.tab)
        self.title_scroll.setVisible(title_tab)
        self.stretch.setVisible(not title_tab)
        self.groups["video"].setVisible(self._video and not title_tab)
        self.groups["audio"].setVisible(self._audio and not self.is_title)
        self.hint.setVisible((self._video or self._audio) and not title_tab)

    def show_clips(self, video, audio, width=1920, height=1080, title=None, at=None):
        """The selected video clip and audio clip (either may be None); `title`: the video clip's TITLE values when
        it's a title; `at`: the playhead (timeline frame), for animated values and the keys' states."""
        self._transition = False
        self.empty.setVisible(video is None and audio is None)
        self._video, self._audio = video is not None, audio is not None
        self.is_title = title is not None
        if title is not None:
            self.title.set_clip(title, video.frames, width, height)
        self._shown()
        for kind, clip in (("video", video), ("audio", audio)):
            if clip is None:
                continue
            for (k, key), knob in self.knobs.items():
                if k == kind:
                    if key == "x":
                        knob.low, knob.high = -float(width), float(width)
                    if key == "y":
                        knob.low, knob.high = -float(height), float(height)
                    if key in ("crop_l", "crop_r"):
                        knob.high = float(width)
                    if key in ("crop_t", "crop_b"):
                        knob.high = float(height)
        self._clips = (video, audio)
        self.fx.show_clip(video if video is not None and title is None or self.tab == "VIDEO" else None)
        self.dynzoom.show_clip(video if video is not None and title is None or self.tab == "VIDEO" else None)
        self.afx.show_clip(audio)
        self.update_values(at)

    def show_transition(self, info: dict):
        """A transition instead of clips (info: TransitionPanel.show_info's)."""
        self._transition = True
        self._clips = (None, None)
        self.transition.show_info(info)
        self._shown()

    def _real(self, kind: str, key: str) -> str:
        """The prop a control changes for the clip shown (Zoom Y is Zoom X while they're linked)."""
        clip = dict(zip(("video", "audio"), self._clips)).get(kind)
        return key if clip is None else keyframes.zoom_key(clip, key)

    def update_values(self, at=None):
        """The values playing at `at` (a timeline frame) and the ◀ ◆ ▶ states: called as the playhead moves."""
        for kind, clip in zip(("video", "audio"), self._clips):
            if clip is None:
                continue
            rel = None if at is None else at - clip.start
            if kind == "video":
                self.fx.show_at(clip, rel)
            for (k, shown), knob in self.knobs.items():
                if k != kind:
                    continue
                key = keyframes.zoom_key(clip, shown)          # linked, Zoom Y shows Zoom X
                if rel is None or not keyframes.animated(clip, key):
                    knob.set_value(float(clip.get(key)) if not keyframes.animated(clip, key)
                                   else keyframes.value_at(clip, key, 0))
                    knob.set_keys(keyframes.state(clip, key, -1) if rel is None else "off", False, False)
                    continue
                knob.set_value(keyframes.value_at(clip, key, rel))
                knob.set_keys(keyframes.state(clip, key, rel), keyframes.neighbour(clip, [key], rel, -1) is not None,
                              keyframes.neighbour(clip, [key], rel, 1) is not None)
            if kind == "video":
                i = self.mode.findData(str(clip.get("composite") or "normal"))
                self.mode.blockSignals(True)
                self.mode.setCurrentIndex(max(0, i))
                self.mode.blockSignals(False)
                i = self.scale_mode.findData(str(clip.get("scaling") or ""))
                self.scale_mode.blockSignals(True)
                self.scale_mode.setCurrentIndex(max(0, i))
                self.scale_mode.blockSignals(False)
                self.link_key.blockSignals(True)
                self.link_key.setChecked(not clip.get("zoom_unlinked"))
                self.link_key.setText("ZOOM X / Y LINKED" if self.link_key.isChecked() else "ZOOM X / Y UNLINKED")
                self.link_key.blockSignals(False)
                for key, b in self.flip_keys.items():
                    b.blockSignals(True)
                    b.setChecked(bool(clip.get(key)))
                    b.blockSignals(False)
            else:
                i = self.channel_mode.findData(str(clip.get("channels") or ""))
                self.channel_mode.blockSignals(True)
                self.channel_mode.setCurrentIndex(max(0, i))
                self.channel_mode.blockSignals(False)
            for kd, ks, tag in self.tags:
                if kd == kind:
                    tag.setVisible(any(keyframes.animated(clip, x) for x in ks))
