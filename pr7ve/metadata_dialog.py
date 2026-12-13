"""Clip metadata editor (Resolve's Metadata panel, "Shot & Scene" fields) for one or several media items.

A field the chosen items don't share shows empty with "Mixed" as its hint and is left alone unless typed in; the Good
Take box is three-state for the same reason. `values()` -> {field: value or None (leave alone)}.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QPlainTextEdit,
                               QVBoxLayout)

from . import metadata


class MetadataDialog(QDialog):
    def __init__(self, parent, names: list[str], shared: dict):
        super().__init__(parent)
        self.setWindowTitle("Clip metadata")
        self.shared = shared
        lay = QVBoxLayout(self)
        head = QLabel(names[0] if len(names) == 1 else f"{len(names)} CLIPS")
        head.setObjectName("dialoghead")
        lay.addWidget(head)
        form = QFormLayout()
        self.edits = {}
        for key, label in metadata.FIELDS.items():
            if key == "good_take":
                box = QCheckBox("GOOD TAKE")
                if shared[key] is None:
                    box.setTristate(True)
                    box.setCheckState(Qt.CheckState.PartiallyChecked)
                else:
                    box.setChecked(bool(shared[key]))
                self.edits[key] = box
                form.addRow("", box)
                continue
            box = QPlainTextEdit() if key == "comments" else QLineEdit()
            if key == "comments":
                box.setFixedHeight(64)
                box.setFont(self.font())              # Inter, as the line fields (not the monospaced default)
                box.setPlainText(shared[key] or "")
            else:
                box.setText(shared[key] or "")
            if shared[key] is None:
                box.setPlaceholderText("Mixed")
            elif key == "keywords":
                box.setPlaceholderText("Separate keywords with commas")
            self.edits[key] = box
            form.addRow(label.upper(), box)
        lay.addLayout(form)
        keys = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        keys.accepted.connect(self.accept)
        keys.rejected.connect(self.reject)
        lay.addWidget(keys)

    def values(self) -> dict:
        out = {}
        for key, box in self.edits.items():
            if key == "good_take":
                state = box.checkState()
                out[key] = None if state == Qt.CheckState.PartiallyChecked else state == Qt.CheckState.Checked
                continue
            text = box.toPlainText() if key == "comments" else box.text()
            if self.shared[key] is None and not text.strip():
                out[key] = None                       # mixed and untouched: each keeps its own
            else:
                out[key] = text
        return out
