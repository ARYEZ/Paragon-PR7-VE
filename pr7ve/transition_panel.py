"""The inspector's TRANSITION section (Resolve's): the selected transition's type, duration, alignment, ease and its
kind's own settings (angle for wipes and moves, feather for wipes, colour for a dip, reverse). An audio transition shows
its type, duration and alignment. The window fills it (`show_info`) and acts on `options` (tr_* props) and `length`."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from . import transitions
from .inspector import Knob
from .title_panel import Swatches, Switch

EASE_LABELS = {"linear": "None", "in": "In", "out": "Out", "inout": "In and out"}


def row(label: str, widget) -> QHBoxLayout:
    h = QHBoxLayout()
    h.setSpacing(6)
    lab = QLabel(label)
    lab.setProperty("role", "field")
    lab.setFixedWidth(92)
    h.addWidget(lab)
    if isinstance(widget, QHBoxLayout):
        h.addLayout(widget, 1)
    else:
        h.addWidget(widget, 1)
    return h


class TransitionPanel(QWidget):
    options = Signal(dict)            # tr_* props to set on the transition
    length = Signal(int)              # its new length in frames
    pick = Signal()                   # "…" on the colours: any colour

    def __init__(self):
        super().__init__()
        self.info: dict = {}
        self._filling = False
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        h = QHBoxLayout()
        self.heading = QLabel("VIDEO TRANSITION")
        self.heading.setProperty("role", "field")
        h.addWidget(self.heading)
        h.addStretch(1)
        v.addLayout(h)
        self.between = QLabel("")                 # the two clips: its own line, wrapped (names can be long)
        self.between.setProperty("role", "dim")
        self.between.setWordWrap(True)
        v.addWidget(self.between)
        self.kind = QComboBox()
        self.kind.currentIndexChanged.connect(self._kind_chosen)
        v.addLayout(row("TYPE", self.kind))
        self.duration = Knob("Duration", 2.0, 250.0, 25.0, self._duration_text, keys=False)
        self.duration.NUM_W = 126                 # "10.0 S · 250 FRAMES"
        self.duration.done.connect(lambda: self.length.emit(int(round(self.duration.value))))
        v.addWidget(self.duration)
        seg = QHBoxLayout()
        seg.setSpacing(4)
        self.aligns = {}
        for a in transitions.ALIGNS:
            k = QPushButton(a.upper())
            k.setObjectName("bin")
            k.setCheckable(True)
            k.setCursor(Qt.CursorShape.PointingHandCursor)
            k.clicked.connect(lambda _=False, a=a: self._send(tr_align=a))
            seg.addWidget(k, 1)
            self.aligns[a] = k
        v.addLayout(row("ALIGNMENT", seg))
        self.ease = QComboBox()
        for box in (self.kind, self.ease):      # never wider than the inspector
            box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            box.setMinimumContentsLength(6)
        for e in transitions.EASES:
            self.ease.addItem(EASE_LABELS[e], e)
        self.ease.currentIndexChanged.connect(lambda _i: self._send(tr_ease=self.ease.currentData()))
        self.ease_row = QWidget()
        er = row("EASE", self.ease)
        er.setContentsMargins(0, 0, 0, 0)
        self.ease_row.setLayout(er)
        v.addWidget(self.ease_row)
        self.angle = Knob("Angle", 0.0, 359.0, 0.0, lambda x: f"{x:.1f}°", keys=False)
        self.angle.done.connect(lambda: self._send(tr_angle=self.angle.value))
        v.addWidget(self.angle)
        self.feather = Knob("Feather", 0.0, 100.0, 0.0, lambda x: f"{x:.1f}", keys=False)
        self.feather.done.connect(lambda: self._send(tr_feather=self.feather.value))
        v.addWidget(self.feather)
        self.colour = Swatches()
        self.colour.chosen.connect(lambda c: self._send(tr_color=c))
        self.colour.more.connect(self.pick)
        self.colour_row = QWidget()
        cr = row("COLOR", self.colour)
        cr.setContentsMargins(0, 0, 0, 0)
        self.colour_row.setLayout(cr)
        v.addWidget(self.colour_row)
        self.reverse = Switch()
        self.reverse.toggled.connect(lambda on: self._send(tr_reverse=on))
        self.reverse_row = QWidget()
        rr = QHBoxLayout(self.reverse_row)
        rr.setContentsMargins(0, 0, 0, 0)
        lab = QLabel("REVERSE")
        lab.setProperty("role", "field")
        rr.addWidget(lab)
        rr.addStretch(1)
        rr.addWidget(self.reverse)
        v.addWidget(self.reverse_row)
        self.hint = QLabel("DRAG A TRANSITION'S END TO CHANGE ITS LENGTH; IT NEEDS SPARE FRAMES (HANDLES) PAST THE CUT "
                           "ON BOTH CLIPS. RIGHT-CLICK IT FOR ITS MENU.")
        self.hint.setProperty("role", "dim")
        self.hint.setWordWrap(True)
        v.addWidget(self.hint)

    def _duration_text(self, frames: float) -> str:
        rate = self.info.get("rate", 25.0)
        return f"{frames / rate:.1f} S · {int(round(frames))} FRAMES"

    def _send(self, **opts):
        if not self._filling:
            self.options.emit(opts)

    def _kind_chosen(self, _i):
        k = self.kind.currentData()
        if k is not None:
            self._send(tr_kind=k)

    def show_info(self, info: dict):
        """info: audio (bool), kind, frames, align, ease, angle, feather, color, reverse, rate, between (names)."""
        self._filling = True
        try:
            self.info = info
            audio = info["audio"]
            kinds = transitions.AUDIO_KINDS if audio else transitions.KINDS
            self.heading.setText("AUDIO TRANSITION" if audio else "VIDEO TRANSITION")
            self.between.setText(info.get("between", ""))
            if [self.kind.itemData(i) for i in range(self.kind.count())] != list(kinds):
                self.kind.clear()
                for k, name in kinds.items():
                    self.kind.addItem(name, k)
            self.kind.setCurrentIndex(list(kinds).index(info["kind"]))
            self.duration.high = float(max(250, info["frames"]))
            self.duration.set_value(float(info["frames"]))
            for a, k in self.aligns.items():
                k.setChecked(a == info["align"])
            kind = info["kind"]
            self.ease_row.setVisible(not audio)
            self.ease.setCurrentIndex(list(transitions.EASES).index(info["ease"]))
            self.angle.setVisible(kind in transitions.WIPES + transitions.MOVES + transitions.SPLITS
                                  and kind not in transitions.NO_ANGLE)
            self.angle.set_value(float(info["angle"]))
            self.feather.setVisible(kind in transitions.WIPES)
            self.feather.set_value(float(info["feather"]))
            self.colour_row.setVisible(kind == "dip")
            self.colour.set_colour(info["color"])
            self.reverse_row.setVisible(kind in transitions.WIPES + transitions.MOVES + transitions.ZOOMS
                                        + transitions.SPINS)
            self.reverse.set_on(bool(info["reverse"]))
        finally:
            self._filling = False
