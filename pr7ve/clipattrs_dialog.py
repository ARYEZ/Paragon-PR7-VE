"""Resolve's Clip Attributes dialog (Video tab: Data Levels and Image Orientation) for one or several media files.

A setting the chosen files don't share starts on "Mixed" and is left alone unless changed. `values()` ->
{"levels": key or None, "rotate": degrees or None} (None = leave alone)."""
from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QVBoxLayout

from . import clipattrs

MIXED = "MIXED"


class ClipAttributesDialog(QDialog):
    def __init__(self, parent, names: list[str], shared: dict):
        super().__init__(parent)
        self.setWindowTitle("Clip attributes")
        lay = QVBoxLayout(self)
        head = QLabel(names[0] if len(names) == 1 else f"{len(names)} CLIPS")
        head.setObjectName("dialoghead")
        lay.addWidget(head)
        form = QFormLayout()
        self.levels = QComboBox()
        self.rotate = QComboBox()
        if shared.get("levels") is None:
            self.levels.addItem(MIXED, None)
        for k, text in clipattrs.LEVELS.items():
            self.levels.addItem(text.upper(), k)
        if shared.get("rotate") is None:
            self.rotate.addItem(MIXED, None)
        for deg in clipattrs.ROTATIONS:
            self.rotate.addItem(f"{deg}°" if deg else "NONE", deg)
        self.levels.setCurrentIndex(max(0, self.levels.findData(shared.get("levels"))))
        self.rotate.setCurrentIndex(max(0, self.rotate.findData(shared.get("rotate"))))
        self.levels.setToolTip("Auto: what the file says. Video: 16-235. Full: 0-255 (a file that looks washed out "
                               "is often full range without saying so)")
        self.rotate.setToolTip("Turns the picture, for clips recorded without their rotation flag")
        form.addRow("DATA LEVELS", self.levels)
        form.addRow("IMAGE ORIENTATION", self.rotate)
        lay.addLayout(form)
        keys = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        keys.accepted.connect(self.accept)
        keys.rejected.connect(self.reject)
        lay.addWidget(keys)

    def values(self) -> dict:
        return {"levels": self.levels.currentData(), "rotate": self.rotate.currentData()}
