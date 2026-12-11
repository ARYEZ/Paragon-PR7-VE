"""A smart bin's dialog (Resolve's Add / Edit Smart Bin): name, match all / any, and its rules, one row each (field, how,
value; + adds a row, − takes one away). A count under the rules says how many of the pool's items match now.
`value()` is the smart bin as the window hands it to `smartbins.add` / `change`."""
from __future__ import annotations

from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout, QWidget)

from . import smartbins

NEW_RULE = {"field": "type", "op": "is", "value": "video"}


class RuleRow(QWidget):
    def __init__(self, dialog, rule: dict):
        super().__init__()
        self.dialog = dialog
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        self.field = QComboBox()
        for key, (label, _ops, _choices, _kind) in smartbins.FIELDS.items():
            self.field.addItem(label.upper(), key)
        self.op = QComboBox()
        self.choice = QComboBox()
        self.text = QLineEdit()
        self.text.setFixedWidth(150)
        self.choice.setFixedWidth(170)
        self.op.setFixedWidth(140)
        self.remove = QPushButton("−")
        self.remove.setFixedWidth(32)
        self.remove.setStyleSheet("padding: 0; font-size: 16px;")   # the family's button padding is wider than the key
        self.remove.setToolTip("REMOVE THIS RULE")
        self.remove.setToolTip("Remove this rule")
        self.remove.clicked.connect(lambda: dialog.remove_row(self))
        for w in (self.field, self.op, self.choice, self.text):
            h.addWidget(w)
        h.addStretch(1)
        h.addWidget(self.remove)
        self.field.setCurrentIndex(self.field.findData(rule["field"]))
        self._fill(rule)
        self.field.currentIndexChanged.connect(lambda _i: self._fill(None))
        for sig in (self.op.currentIndexChanged, self.choice.currentIndexChanged, self.text.textChanged):
            sig.connect(lambda *_: dialog.count_matches())

    def _fill(self, rule: dict | None):
        """The ops and the value widget for the field chosen (a typed value or a list)."""
        _label, ops, choices, kind = smartbins.FIELDS[self.field.currentData()]
        for w in (self.op, self.choice):
            w.blockSignals(True)
            w.clear()
        for key, label in ops.items():
            self.op.addItem(label.upper(), key)
        for key, label in (choices or {}).items():
            self.choice.addItem(label.upper(), key)
        if rule is not None:
            self.op.setCurrentIndex(max(0, self.op.findData(rule["op"])))
            if choices:
                self.choice.setCurrentIndex(max(0, self.choice.findData(rule["value"])))
            else:
                value = rule["value"]
                self.text.setText(f"{value:g}" if isinstance(value, float) else str(value))
        elif not choices:
            self.text.clear()
        for w in (self.op, self.choice):
            w.blockSignals(False)
        self.choice.setVisible(bool(choices))
        self.text.setVisible(not choices)
        self.text.setPlaceholderText("seconds" if kind == "seconds" else "text")
        self.dialog.count_matches()

    def rule(self) -> dict:
        field = self.field.currentData()
        choices = smartbins.FIELDS[field][2]
        value = self.choice.currentData() if choices else self.text.text()
        return {"field": field, "op": self.op.currentData(), "value": value}


class SmartBinDialog(QDialog):
    def __init__(self, parent, project, sb: dict | None = None):
        super().__init__(parent)
        self.project = project
        self.old = sb["name"] if sb else None
        self.setWindowTitle("Smart bin")
        self.rows: list[RuleRow] = []
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 16, 20, 16)
        v.setSpacing(10)
        head = QLabel("EDIT SMART BIN" if sb else "ADD SMART BIN")
        head.setProperty("role", "heading")
        v.addWidget(head)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        for row, text in enumerate(("NAME", "MATCH")):
            x = QLabel(text)
            x.setProperty("role", "field")
            grid.addWidget(x, row, 0)
        self.name = QLineEdit(sb["name"] if sb else self._new_name())
        self.name.setMinimumWidth(260)
        grid.addWidget(self.name, 0, 1)
        self.match = QComboBox()
        self.match.addItem("ALL OF THESE RULES", "all")
        self.match.addItem("ANY OF THESE RULES", "any")
        self.match.setCurrentIndex(self.match.findData(sb.get("match", "all") if sb else "all"))
        self.match.currentIndexChanged.connect(lambda _i: self.count_matches())
        grid.addWidget(self.match, 1, 1)
        v.addLayout(grid)
        self.rules_box = QVBoxLayout()
        self.rules_box.setSpacing(6)
        v.addLayout(self.rules_box)
        add = QPushButton("+ ADD RULE")
        add.clicked.connect(lambda: self.add_row(dict(NEW_RULE)))
        v.addWidget(add, 0)
        self.found = QLabel()
        self.found.setProperty("role", "dim")
        v.addWidget(self.found)
        self.problem = QLabel()
        self.problem.setProperty("role", "dim")
        self.problem.setWordWrap(True)
        v.addWidget(self.problem)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("SAVE" if sb else "CREATE")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("CANCEL")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        v.addWidget(buttons)
        for r in (sb["rules"] if sb else [dict(NEW_RULE)]):
            self.add_row(r)
        self.name.textChanged.connect(lambda _t: self.count_matches())
        self.count_matches()

    def _new_name(self) -> str:
        names = {b.casefold() for b in self.project.bins} | {s["name"].casefold() for s in self.project.smart_bins}
        n = 1
        while f"smart bin {n}" in names:
            n += 1
        return f"Smart Bin {n}"

    def add_row(self, rule: dict):
        row = RuleRow(self, rule)
        self.rows.append(row)
        self.rules_box.addWidget(row)
        self._removable()
        self.count_matches()

    def remove_row(self, row: RuleRow):
        if len(self.rows) == 1:
            return
        self.rows.remove(row)
        row.hide()                          # gone now: deleteLater waits for the event loop
        row.deleteLater()
        self._removable()
        self.count_matches()

    def _removable(self):
        for r in self.rows:
            r.remove.setEnabled(len(self.rows) > 1)

    def value(self) -> dict:
        return {"name": self.name.text(), "match": self.match.currentData(), "rules": [r.rule() for r in self.rows]}

    def count_matches(self):
        """How many of the pool's items the rules find now, or what's wrong with them (CREATE waits for a fix)."""
        if not hasattr(self, "problem"):
            return
        try:
            sb = smartbins.check(self.project, self.value(), self.old)
        except smartbins.EditError as e:
            self.found.setText("")
            self.problem.setText(str(e)[0].upper() + str(e)[1:] + ".")
            self._ok(False)
            return
        n = len(smartbins.items(self.project, sb))
        self.found.setText(f"{n} ITEM{'S' if n != 1 else ''} MATCH NOW")
        self.problem.setText("")
        self._ok(True)

    def _ok(self, on: bool):
        box = self.findChild(QDialogButtonBox)
        if box is not None:
            box.button(QDialogButtonBox.StandardButton.Ok).setEnabled(on)
