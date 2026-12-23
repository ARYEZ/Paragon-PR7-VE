"""Fairlight's ADR panel (Timeline > ADR…): the open timeline's cue list (adr.py) with the chosen cue's character, line
and takes; ADD CUE (from In / Out, else two seconds from the playhead), DELETE CUE, RECORD TAKE (In / Out set to the
cue, recorded on the armed track as a punch-in, the take added to the cue), stars and USE TAKE, CSV in and out.
Questions through the window's `_ask` (tests answer them)."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QAbstractItemView, QHeaderView)

from . import adr, starttc
from .project import EditError

COLUMNS = ["CUE IN", "CUE OUT", "CHARACTER", "LINE", "TAKES"]


def stars(n: int) -> str:
    return "★" * n + "☆" * (adr.STARS - n)


class AdrPanel(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("ADR")
        self.resize(820, 560)
        lay = QVBoxLayout(self)
        head = QLabel("CUE LIST")
        head.setObjectName("dialoghead")
        lay.addWidget(head)
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.currentCellChanged.connect(lambda *_: self._show_cue())
        self.table.cellDoubleClicked.connect(lambda r, _c: self.go_to(r))
        lay.addWidget(self.table, 2)
        form = QHBoxLayout()
        self.fields = {}
        for key, label in (("character", "CHARACTER"), ("line", "LINE")):
            form.addWidget(QLabel(label))
            e = QLineEdit()
            e.editingFinished.connect(lambda k=key: self.set_field(k, self.fields[k].text()))
            form.addWidget(e, 1 if key == "character" else 3)
            self.fields[key] = e
        lay.addLayout(form)
        lay.addWidget(QLabel("TAKES"))
        self.takes = QListWidget()
        self.takes.itemDoubleClicked.connect(lambda _i: self.use_take(self.takes.currentRow()))
        lay.addWidget(self.takes, 1)
        keys = QHBoxLayout()
        self.keys = {}
        for name, slot in (("ADD CUE", self.add_cue), ("DELETE CUE", self.delete_cue),
                           ("RECORD TAKE", self.record_take), ("USE TAKE", lambda: self.use_take(self.takes.currentRow())),
                           ("IMPORT CSV…", self.import_csv), ("EXPORT CSV…", self.export_csv)):
            b = QPushButton(name)
            b.clicked.connect(slot)
            keys.addWidget(b)
            self.keys[name] = b
        keys.addStretch(1)
        for n in range(adr.STARS + 1):
            b = QPushButton(str(n) + "★" if n else "0")
            b.setToolTip(f"Rate the chosen take {n} star{'s' if n != 1 else ''}")
            b.clicked.connect(lambda _=False, n=n: self.rate(self.takes.currentRow(), n))
            keys.addWidget(b)
        lay.addLayout(keys)
        self.refresh()

    # ------------------------------------------------------------------ showing
    def cue(self) -> dict | None:
        cs = adr.cues(self.win.project)
        row = self.table.currentRow()
        return cs[row] if 0 <= row < len(cs) else None

    def refresh(self, select: str | None = None):
        p = self.win.project
        cs = adr.cues(p)
        keep = select or (self.cue() or {}).get("id")
        self.table.blockSignals(True)
        self.table.setRowCount(len(cs))
        for r, c in enumerate(cs):
            values = [starttc.at(p, c["start"]), starttc.at(p, c["end"]), c["character"], c["line"],
                      str(len(c["takes"]))]
            for col, v in enumerate(values):
                self.table.setItem(r, col, QTableWidgetItem(v))
        row = next((r for r, c in enumerate(cs) if c["id"] == keep), 0 if cs else -1)
        self.table.setCurrentCell(row, 0) if row >= 0 else None
        self.table.blockSignals(False)
        self._show_cue()

    def _show_cue(self):
        c = self.cue()
        for k, e in self.fields.items():
            e.blockSignals(True)
            e.setText(c[k] if c else "")
            e.setEnabled(c is not None)
            e.blockSignals(False)
        self.takes.clear()
        for i, t in enumerate(c["takes"] if c else []):
            m = self.win.project.media.get(t["media"])
            name = m.name if m is not None else "(gone)"
            mark = "   ·   IN USE" if c["chosen"] == i else ""
            item = QListWidgetItem(f"TAKE {i + 1}   {stars(t['stars'])}   {name}{mark}")
            item.setData(Qt.ItemDataRole.UserRole, i)
            self.takes.addItem(item)
        if c and c["takes"]:
            self.takes.setCurrentRow(max(0, c["chosen"]))
        for name in ("DELETE CUE", "RECORD TAKE", "USE TAKE"):
            self.keys[name].setEnabled(c is not None)

    def go_to(self, row: int):
        cs = adr.cues(self.win.project)
        if 0 <= row < len(cs):
            self.win.seek(cs[row]["start"])

    # ------------------------------------------------------------------ changes (each one Undo step)
    def _edit(self, fn, label: str, select: str | None = None) -> bool:
        ok = self.win.edit(fn, label)
        self.refresh(select)
        return ok

    def add_cue(self):
        a, b = (tuple(self.win.marks) + (None, None))[:2]
        if a is not None and b is not None and b >= a:
            start, end = a, b + 1
        else:
            start = self.win._tl_frame()
            end = start + max(1, round(2 * self.win.project.rate))
        made = []
        self._edit(lambda p: made.append(adr.add_cue(p, start, end)), "Add ADR cue")
        if made:
            self.refresh(made[0])

    def set_field(self, key: str, value: str):
        c = self.cue()
        if c is None or c[key] == value.strip():
            return
        cid = c["id"]
        self._edit(lambda p: adr.edit_cue(p, cid, **{key: value}), "Edit ADR cue", cid)

    def delete_cue(self):
        c = self.cue()
        if c is not None:
            cid = c["id"]
            self._edit(lambda p: adr.delete_cue(p, cid), "Delete ADR cue")

    def record_take(self):
        """In / Out set to the cue and Record on the armed track (the window's countdown applies); the take joins
        the cue when recording stops."""
        c = self.cue()
        if c is None:
            return
        if self.win._rec is not None or self.win._counting is not None:
            self.win.toggle_record()                  # Record again: stop (or cancel the count)
            return
        self.win.marks[:] = [c["start"], c["end"] - 1]
        self.win._sync()
        self.win.adr_next = c["id"]
        self.win.toggle_record()
        if self.win._rec is None and self.win._counting is None:
            self.win.adr_next = None                 # refused (nothing armed ...): no take waits for this cue

    def rate(self, index: int, n: int):
        c = self.cue()
        if c is None or not 0 <= index < len(c["takes"]):
            return
        cid = c["id"]
        self._edit(lambda p: adr.rate(p, cid, index, n), "Rate take", cid)
        self.takes.setCurrentRow(index)

    def use_take(self, index: int):
        c = self.cue()
        if c is None or not 0 <= index < len(c["takes"]):
            return
        track = self.win.armed or next((t.id for t in self.win.project.tracks if t.kind == "audio"), None)
        cid = c["id"]
        self._edit(lambda p: adr.use_take(p, cid, index, track), "Use take", cid)

    def import_csv(self):
        path = self.win._ask("adr_csv_open")
        if not path:
            return
        try:
            text = Path(path).read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as e:
            self.win._say("warning", f"PR7-VE can't read {Path(path).name}: {e}")
            return
        try:
            adr.parse_csv(self.win.project, text)
        except EditError as e:
            self.win._say("warning", str(e))
            return
        self._edit(lambda p: adr.import_csv(p, text), "Import ADR cues")

    def export_csv(self):
        if not adr.cues(self.win.project):
            self.win._say("info", "The cue list is empty.")
            return
        path = self.win._ask("adr_csv_save")
        if not path:
            return
        try:
            Path(path).write_text(adr.export_csv(self.win.project), encoding="utf-8", newline="")
        except OSError as e:
            self.win._say("warning", f"PR7-VE can't write {Path(path).name}: {e}")
