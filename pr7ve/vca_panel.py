"""The VCA Masters window (Timeline > VCA Masters…): Fairlight's four VCA faders (vca.py), each with its level and the
tracks it controls. Moving a fader changes the mix live; releasing it is one Undo step."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout

from . import vca

STEP = 10                     # slider units per dB (0.1 dB steps)


class VcaPanel(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("VCA Masters")
        row = QHBoxLayout(self)
        self.sliders, self.values, self.names = {}, {}, {}
        for g in vca.MASTERS:
            col = QVBoxLayout()
            head = QLabel(f"VCA {g}")
            head.setAlignment(Qt.AlignmentFlag.AlignCenter)
            col.addWidget(head)
            value = QLabel()
            value.setAlignment(Qt.AlignmentFlag.AlignCenter)
            col.addWidget(value)
            s = QSlider(Qt.Orientation.Vertical)
            s.setRange(int(vca.LOW * STEP), int(vca.HIGH * STEP))
            s.setMinimumHeight(220)
            s.valueChanged.connect(lambda v, g=g: self.moved(g, v / STEP))
            s.sliderReleased.connect(lambda g=g: self.commit(g))
            col.addWidget(s, 1, Qt.AlignmentFlag.AlignHCenter)
            zero = QPushButton("0 dB")
            zero.clicked.connect(lambda _=False, g=g: self.set_level(g, 0.0))
            col.addWidget(zero)
            names = QLabel()
            names.setWordWrap(True)
            names.setAlignment(Qt.AlignmentFlag.AlignCenter)
            names.setMinimumWidth(90)
            col.addWidget(names)
            row.addLayout(col)
            self.sliders[g], self.values[g], self.names[g] = s, value, names
        self._live = None              # (master, level before the drag) while a fader is held

    def refresh(self):
        p = self.win.project
        for g in vca.MASTERS:
            s = self.sliders[g]
            s.blockSignals(True)
            s.setValue(round(vca.level(p, g) * STEP))
            s.blockSignals(False)
            self.values[g].setText(f"{vca.level(p, g):+.1f} dB")
            tracks = [p.track(i).name for i in vca.members(p, g)]
            self.names[g].setText(", ".join(tracks) if tracks else "NO TRACKS")

    def moved(self, g: str, db: float):
        """Live while dragging: the project's level changes and the mix is rebuilt; Undo comes on release."""
        p = self.win.project
        if self._live is None:
            self._live = (g, vca.level(p, g))
        vca.set_level(p, g, db)
        self.values[g].setText(f"{vca.level(p, g):+.1f} dB")
        self.win._rebuild()
        if not self.sliders[g].isSliderDown():       # a click or a key: no release follows
            self.commit(g)

    def commit(self, g: str):
        if self._live is None:
            return
        master, before = self._live
        self._live = None
        now = vca.level(self.win.project, master)
        vca.set_level(self.win.project, master, before)  # back, then forward as one Undo step
        if now != before:
            self.win.edit(lambda p: vca.set_level(p, master, now), "VCA Master")
        self.refresh()

    def set_level(self, g: str, db: float):
        if vca.level(self.win.project, g) != db:
            self.win.edit(lambda p: vca.set_level(p, g, db), "VCA Master")
        self.refresh()
