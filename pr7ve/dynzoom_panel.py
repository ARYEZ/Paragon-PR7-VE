"""The inspector's DYNAMIC ZOOM section (Resolve's, in the video inspector): ON, the ease (Linear / Ease In / Ease Out
/ Ease In and Out), SWAP, and the start and end boxes as PAN X / PAN Y / SIZE sliders (percent of the frame). A slider
drag is one Undo step (`begin`, then `change`), as with the transform."""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from . import dynzoom, keys

PARTS = (("x", "Pan X", 0, -0.5, 1.5), ("y", "Pan Y", 1, -0.5, 1.5), ("size", "Size", 2, dynzoom.SIZE_MIN,
                                                                         dynzoom.SIZE_MAX))


class DynZoomPanel(QWidget):
    begin = Signal()
    change = Signal(str, int, float)        # "start" | "end", 0 x / 1 y / 2 size, value (fraction of the frame)
    toggle = Signal(bool)
    ease = Signal(str)
    swap = Signal()

    def __init__(self):
        super().__init__()
        from .inspector import Knob
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(4)
        row = QHBoxLayout()
        head = QLabel("DYNAMIC ZOOM")
        head.setProperty("role", "field")
        row.addWidget(head)
        row.addStretch(1)
        self.on_key = QPushButton("ON")
        self.on_key.setObjectName("tab")
        self.on_key.setCheckable(True)
        self.on_key.setToolTip("A slow push in or pull out from the start box to the end box over the clip")
        self.on_key.clicked.connect(lambda on: self.toggle.emit(bool(on)))
        row.addWidget(self.on_key)
        v.addLayout(row)
        self.body = QWidget()
        b = QVBoxLayout(self.body)
        b.setContentsMargins(0, 0, 0, 0)
        b.setSpacing(2)
        row = QHBoxLayout()
        lab = QLabel("EASE")
        lab.setProperty("role", "field")
        row.addWidget(lab)
        row.addStretch(1)
        self.ease_box = QComboBox()
        for e in keys.EASES:
            self.ease_box.addItem(keys.EASE_NAMES[e].upper(), e)
        self.ease_box.activated.connect(lambda _i: self.ease.emit(str(self.ease_box.currentData())))
        row.addWidget(self.ease_box)
        self.swap_key = QPushButton("SWAP")
        self.swap_key.setObjectName("tab")
        self.swap_key.setToolTip("Swap the start and end boxes (a push in becomes a pull out)")
        self.swap_key.clicked.connect(self.swap)
        row.addWidget(self.swap_key)
        b.addLayout(row)
        self.knobs: dict[tuple[str, int], Knob] = {}
        for which in ("start", "end"):
            lab = QLabel(which.upper() + " BOX")
            lab.setProperty("role", "field")
            b.addWidget(lab)
            for _name, label, i, low, high in PARTS:
                k = Knob(label, low, high, dynzoom.DEFAULT[which][i], lambda val: f"{val * 100:.1f}", keys=False)
                k.begin.connect(self.begin)
                k.change.connect(lambda val, w=which, i=i: self.change.emit(w, i, val))
                b.addWidget(k)
                self.knobs[(which, i)] = k
        v.addWidget(self.body)

    def show_clip(self, clip):
        self.setVisible(clip is not None)
        if clip is None:
            return
        d = dynzoom.settings(clip)
        self.on_key.setChecked(d["on"])
        self.body.setVisible(d["on"])
        self.ease_box.setCurrentIndex(max(0, self.ease_box.findData(d["ease"])))
        for (which, i), k in self.knobs.items():
            k.set_value(d[which][i])
