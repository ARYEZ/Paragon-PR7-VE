"""Resolve's Fairlight Bus Format, as a list: each submix bus's name, level and mute, ADD BUS and ✕ to remove one.
The window applies the answer with busses.replace (removed busses send their tracks back to MAIN)."""
from __future__ import annotations

from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QVBoxLayout, QWidget)

from . import busses


class BusDialog(QDialog):
    def __init__(self, parent, rows: list[dict]):
        super().__init__(parent)
        self.setWindowTitle("Bus Format")
        self.setMinimumWidth(460)
        v = QVBoxLayout(self)
        note = QLabel("SUBMIX BUSSES: ROUTE A TRACK WITH ITS HEAD'S MENU > BUS. A BUS'S LEVEL AND MUTE ACT ON ALL ITS "
                      "TRACKS, THEN MAIN.")
        note.setWordWrap(True)
        note.setProperty("role", "dim")
        v.addWidget(note)
        self.box = QWidget()
        self.grid = QGridLayout(self.box)
        self.grid.setContentsMargins(0, 6, 0, 6)
        for col, text in enumerate(("NAME", "LEVEL", "MUTE", "")):
            lab = QLabel(text)
            lab.setProperty("role", "heading")
            self.grid.addWidget(lab, 0, col)
        v.addWidget(self.box)
        self.empty = QLabel("NO BUSSES: EVERY TRACK GOES STRAIGHT TO MAIN.")
        self.empty.setProperty("role", "dim")
        v.addWidget(self.empty)
        self.lines: list[dict] = []
        for r in rows:
            self._add(r)
        add = QPushButton("ADD BUS")
        add.clicked.connect(lambda: self._add(None))
        h = QHBoxLayout()
        h.addWidget(add)
        h.addStretch(1)
        v.addLayout(h)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        v.addWidget(buttons)
        self._sync()

    def _add(self, r: dict | None):
        taken = {x["name"].text().strip().casefold() for x in self.lines if x["alive"]}
        n = 1
        while f"bus {n}" in taken:
            n += 1
        r = r or {"id": None, "name": f"Bus {n}", "level": 0.0, "mute": False}
        row = len(self.lines) + 1
        name = QLineEdit(r["name"])
        level = QDoubleSpinBox()
        level.setRange(busses.LEVEL_MIN, busses.LEVEL_MAX)
        level.setDecimals(1)
        level.setSingleStep(0.5)
        level.setSuffix(" dB")
        level.setValue(float(r.get("level", 0.0)))
        mute = QCheckBox()
        mute.setChecked(bool(r.get("mute")))
        gone = QPushButton("✕")
        gone.setFixedWidth(34)
        line = {"id": r.get("id"), "name": name, "level": level, "mute": mute, "gone": gone, "alive": True}
        gone.clicked.connect(lambda: self._remove(line))
        for col, w in enumerate((name, level, mute, gone)):
            self.grid.addWidget(w, row, col)
        self.lines.append(line)
        self._sync()

    def _remove(self, line: dict):
        line["alive"] = False
        for k in ("name", "level", "mute", "gone"):
            line[k].hide()
        self._sync()

    def _sync(self):
        self.empty.setVisible(not any(x["alive"] for x in self.lines))

    def rows(self) -> list[dict]:
        return [{"id": x["id"], "name": x["name"].text().strip(), "level": x["level"].value(),
                 "mute": x["mute"].isChecked()} for x in self.lines if x["alive"]]
