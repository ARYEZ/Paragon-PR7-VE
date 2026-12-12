"""File > Media Management (Resolve's): copy or move the project's files into one folder. `values()` = {"dest",
"used_only", "move"}."""
from __future__ import annotations

from PySide6.QtWidgets import (QButtonGroup, QDialog, QDialogButtonBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QRadioButton, QVBoxLayout)


def size_text(n: int) -> str:
    for unit in ("bytes", "KB", "MB", "GB", "TB"):
        if n < 1000 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1000
    return ""


class MediaDialog(QDialog):
    def __init__(self, parent, counts: dict, folder: str):
        """counts: {"used": (files, bytes), "all": (files, bytes)}."""
        super().__init__(parent)
        self.setWindowTitle("Media Management")
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 16, 20, 16)
        v.setSpacing(10)
        head = QLabel("MEDIA MANAGEMENT")
        head.setProperty("role", "heading")
        v.addWidget(head)
        sub = QLabel("Copy or move the project's files into one folder; the project then uses the new files.")
        sub.setProperty("role", "dim")
        sub.setWordWrap(True)
        v.addWidget(sub)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)

        def lab(text, row):
            x = QLabel(text)
            x.setProperty("role", "field")
            grid.addWidget(x, row, 0)
        lab("ACTION", 0)
        row = QHBoxLayout()
        self.copy = QRadioButton("Copy")
        self.move = QRadioButton("Move")
        self.copy.setChecked(True)
        g = QButtonGroup(self)                 # siblings need a group, or Qt makes every radio one set
        g.addButton(self.copy)
        g.addButton(self.move)
        row.addWidget(self.copy)
        row.addWidget(self.move)
        row.addStretch(1)
        grid.addLayout(row, 0, 1)
        lab("FILES", 1)
        col = QVBoxLayout()
        uf, ub = counts["used"]
        af, ab = counts["all"]
        self.used = QRadioButton(f"Used in timelines: {uf} files, {size_text(ub)}")
        self.every = QRadioButton(f"Everything in the media pool: {af} files, {size_text(ab)}")
        self.used.setChecked(True)
        g2 = QButtonGroup(self)
        g2.addButton(self.used)
        g2.addButton(self.every)
        col.addWidget(self.used)
        col.addWidget(self.every)
        grid.addLayout(col, 1, 1)
        lab("TO", 2)
        row = QHBoxLayout()
        self.dest = QLineEdit(folder)
        self.dest.setMinimumWidth(320)
        browse = QPushButton("BROWSE")
        browse.clicked.connect(self._browse)
        row.addWidget(self.dest, 1)
        row.addWidget(browse)
        grid.addLayout(row, 2, 1)
        v.addLayout(grid)
        self.why = QLabel("")
        self.why.setProperty("role", "dim")
        v.addWidget(self.why)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("START")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("CANCEL")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "Copy or move the files to", self.dest.text())
        if d:
            self.dest.setText(d)

    def values(self) -> dict:
        return {"dest": self.dest.text().strip(), "used_only": self.used.isChecked(), "move": self.move.isChecked()}

    def _ok(self):
        if not self.values()["dest"]:
            self.why.setText("Choose the folder the files go to.")
            return
        self.accept()
