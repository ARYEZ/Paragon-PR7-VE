"""Resolve's Fairlight Bus Format, as a list: each submix bus's name, level and mute, ADD BUS and ✕ to remove one.
The window applies the answer with busses.replace (removed busses send their tracks back to MAIN)."""
from __future__ import annotations

from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QVBoxLayout, QWidget)

from PySide6.QtWidgets import QComboBox

from . import busses, fx

AUX_NOTE = ("AUX BUSSES: FEED ONE WITH A TRACK HEAD'S MENU > SENDS. EACH SEND ADDS A COPY OF THE TRACK (AFTER ITS FADER) "
            "THROUGH THE AUX'S EFFECT AND LEVEL; THE TRACK ITSELF PLAYS AS BEFORE.")


class BusDialog(QDialog):
    def __init__(self, parent, rows: list[dict], aux: bool = False):
        super().__init__(parent)
        self.aux = aux                       # Aux Format (auxsends.py): one more column, the aux's EFFECT
        self.word = "Aux" if aux else "Bus"
        self.setWindowTitle("Aux Format" if aux else "Bus Format")
        self.setMinimumWidth(560 if aux else 460)
        v = QVBoxLayout(self)
        note = QLabel(AUX_NOTE if aux else "SUBMIX BUSSES: ROUTE A TRACK WITH ITS HEAD'S MENU > BUS. A BUS'S LEVEL AND "
                      "MUTE ACT ON ALL ITS TRACKS, THEN MAIN.")
        note.setWordWrap(True)
        note.setProperty("role", "dim")
        v.addWidget(note)
        self.box = QWidget()
        self.grid = QGridLayout(self.box)
        self.grid.setContentsMargins(0, 6, 0, 6)
        for col, text in enumerate(("NAME", "LEVEL", "MUTE") + (("EFFECT",) if aux else ()) + ("",)):
            lab = QLabel(text)
            lab.setProperty("role", "heading")
            self.grid.addWidget(lab, 0, col)
        v.addWidget(self.box)
        self.empty = QLabel("NO AUXES: NO TRACK SENDS ANYWHERE." if aux else
                            "NO BUSSES: EVERY TRACK GOES STRAIGHT TO MAIN.")
        self.empty.setProperty("role", "dim")
        v.addWidget(self.empty)
        self.lines: list[dict] = []
        for r in rows:
            self._add(r)
        add = QPushButton("ADD AUX" if aux else "ADD BUS")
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
        while f"{self.word.lower()} {n}" in taken:
            n += 1
        r = r or {"id": None, "name": f"{self.word} {n}", "level": 0.0, "mute": False,
                  "effect": "reverb" if self.aux else ""}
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
        widgets = [name, level, mute]
        if self.aux:
            from . import auxsends
            effect = QComboBox()
            effect.addItem("NONE", "")
            for k in auxsends.AUX_EFFECTS:
                effect.addItem(fx.name(k).upper(), k)
            effect.setCurrentIndex(max(0, effect.findData(r.get("effect", ""))))
            line["effect"] = effect
            widgets.append(effect)
        widgets.append(gone)
        gone.clicked.connect(lambda: self._remove(line))
        for col, w in enumerate(widgets):
            self.grid.addWidget(w, row, col)
        self.lines.append(line)
        self._sync()

    def _remove(self, line: dict):
        line["alive"] = False
        for k in ("name", "level", "mute", "effect", "gone"):
            if k in line:
                line[k].hide()
        self._sync()

    def _sync(self):
        self.empty.setVisible(not any(x["alive"] for x in self.lines))

    def rows(self) -> list[dict]:
        return [{"id": x["id"], "name": x["name"].text().strip(), "level": x["level"].value(),
                 "mute": x["mute"].isChecked(), **({"effect": x["effect"].currentData()} if "effect" in x else {})}
                for x in self.lines if x["alive"]]
