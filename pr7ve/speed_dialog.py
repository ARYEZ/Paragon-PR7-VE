"""Change Clip Speed (Resolve's, key R): the whole clip at one speed, as a speed, frames per second or a duration (each
follows the others), reversed or a freeze frame, Ripple Sequence and Pitch Correction. `values()` is what the window
hands to `Project.change_speed`."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout

from . import speed
from .timeline_view import timecode
from .title_panel import Switch


def parse_timecode(text: str, rate: float) -> int | None:
    """HH:MM:SS:FF (or fewer fields, from the right) -> frames."""
    try:
        parts = [int(x) for x in text.strip().split(":")]
    except ValueError:
        return None
    parts = [0] * (4 - len(parts)) + parts[-4:]
    h, m, s, f = parts
    return ((h * 60 + m) * 60 + s) * max(1, round(rate)) + f


class SpeedDialog(QDialog):
    def __init__(self, parent, name: str, pct: float, source_frames: int, rate: float, reverse=False,
                 ripple=True, pitch=True, segments=1):
        super().__init__(parent)
        self.setWindowTitle("Change clip speed")
        self.rate, self.source_frames = rate, max(1, source_frames)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 16, 20, 16)
        v.setSpacing(10)
        head = QLabel("CHANGE CLIP SPEED")
        head.setProperty("role", "heading")
        v.addWidget(head)
        sub = QLabel(name + (f" · the whole clip: its {segments} segments become one" if segments > 1 else
                             " · the whole clip"))
        sub.setProperty("role", "dim")
        sub.setWordWrap(True)
        v.addWidget(sub)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        self.fields = {}
        for i, (key, label) in enumerate((("speed", "SPEED %"), ("fps", "FRAMES PER SECOND"),
                                          ("duration", "DURATION"))):
            lab = QLabel(label)
            lab.setProperty("role", "field")
            grid.addWidget(lab, i, 0)
            e = QLineEdit()
            e.setFixedWidth(150)
            e.textEdited.connect(lambda _t, k=key: self._edited(k))
            grid.addWidget(e, i, 1)
            self.fields[key] = e
        v.addLayout(grid)
        self.switches = {}
        for key, label, on in (("reverse", "REVERSE SPEED", reverse), ("freeze", "FREEZE FRAME", False),
                               ("ripple", "RIPPLE SEQUENCE", ripple), ("pitch", "PITCH CORRECTION", pitch)):
            row = QHBoxLayout()
            lab = QLabel(label)
            lab.setProperty("role", "field")
            row.addWidget(lab)
            row.addStretch(1)
            sw = Switch()
            sw.set_on(on)
            sw.toggled.connect(lambda _on: self._check())
            row.addWidget(sw)
            v.addLayout(row)
            self.switches[key] = sw
        self.note = QLabel("")
        self.note.setProperty("role", "dim")
        self.note.setWordWrap(True)
        v.addWidget(self.note)
        keys = QHBoxLayout()
        keys.addStretch(1)
        cancel = QPushButton("CANCEL")
        cancel.clicked.connect(self.reject)
        self.ok = QPushButton("CHANGE")
        self.ok.setObjectName("primary")
        self.ok.setDefault(True)
        self.ok.clicked.connect(self.accept)
        keys.addWidget(cancel)
        keys.addWidget(self.ok)
        v.addLayout(keys)
        self.setFixedWidth(400)
        self.pct = abs(pct) or 100.0
        self._fill()

    def _fill(self, skip=None):
        v = self.pct / 100
        values = {"speed": f"{self.pct:.1f}", "fps": f"{self.rate * v:.3g}",
                  "duration": timecode(max(1, round((self.source_frames - 1) / v) + 1), self.rate)}
        for k, e in self.fields.items():
            if k != skip:
                e.setText(values[k])
        self._check()

    def _edited(self, key: str):
        text = self.fields[key].text().strip().replace("%", "")
        pct = None
        try:
            if key == "speed":
                pct = float(text)
            elif key == "fps":
                pct = float(text) / self.rate * 100
            else:
                n = parse_timecode(text, self.rate)
                pct = (self.source_frames - 1) / max(1, n - 1) * 100 if n else None
        except ValueError:
            pct = None
        if pct is not None and pct > 0:
            self.pct = round(pct, 3)
            self._fill(skip=key)
        else:
            self._check(False)

    def _check(self, good=True):
        try:
            speed.check(self.pct)
        except ValueError as e:
            good = False
            self.note.setText(str(e).upper())
        freeze = self.switches["freeze"].on if hasattr(self, "switches") and "freeze" in self.switches else False
        for e in self.fields.values():
            e.setEnabled(not freeze)
        if good:
            self.note.setText("FREEZE FRAME HOLDS THE FRAME AT THE PLAYHEAD FOR THE CLIP'S LENGTH." if freeze else
                              "RIPPLE SEQUENCE MOVES THE CLIPS AFTER IT WITH ITS END.")
        self.ok.setEnabled(good or freeze)

    def values(self) -> dict:
        return {"pct": self.pct, "reverse": self.switches["reverse"].on, "freeze": self.switches["freeze"].on,
                "ripple": self.switches["ripple"].on, "pitch": self.switches["pitch"].on}
