"""Paste Attributes (Resolve's, Alt+V): which of the copied clip's settings go onto the chosen clips, video and audio in
two columns, and how keyframes fit ("Maintain timing" or "Stretch to fit"). `values()` = (groups, stretch), what the
window hands to `edits.paste_attributes`."""
from __future__ import annotations

from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QDialog, QDialogButtonBox, QGridLayout, QLabel, QRadioButton,
                               QVBoxLayout)

from . import edits


class PasteAttributesDialog(QDialog):
    def __init__(self, parent, name: str, video: bool, audio: bool):
        super().__init__(parent)
        self.setWindowTitle("Paste attributes")
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 16, 20, 16)
        v.setSpacing(10)
        head = QLabel("PASTE ATTRIBUTES")
        head.setProperty("role", "heading")
        v.addWidget(head)
        sub = QLabel(f"From {name}")
        sub.setProperty("role", "dim")
        v.addWidget(sub)
        grid = QGridLayout()
        grid.setHorizontalSpacing(28)
        grid.setVerticalSpacing(6)
        self.boxes: dict[str, QCheckBox] = {}
        for col, (kind, title, have) in enumerate((("video", "VIDEO ATTRIBUTES", video),
                                                   ("audio", "AUDIO ATTRIBUTES", audio))):
            lab = QLabel(title)
            lab.setProperty("role", "field")
            grid.addWidget(lab, 0, col)
            groups = edits.VIDEO_GROUPS if kind == "video" else edits.AUDIO_GROUPS
            for row, g in enumerate(groups, 1):
                b = QCheckBox(edits.GROUPS[g][0])
                b.setEnabled(have)
                b.setChecked(have and g != "grade")    # the grade is its own choice (the COLOR page's copy)
                grid.addWidget(b, row, col)
                self.boxes[g] = b
        v.addLayout(grid)
        lab = QLabel("KEYFRAMES")
        lab.setProperty("role", "field")
        v.addWidget(lab)
        self.maintain = QRadioButton("Maintain timing")
        self.stretch = QRadioButton("Stretch to fit")
        group = QButtonGroup(self)                   # siblings would otherwise be one set with nothing else
        group.addButton(self.maintain)
        group.addButton(self.stretch)
        self.maintain.setChecked(True)
        v.addWidget(self.maintain)
        v.addWidget(self.stretch)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Apply")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def values(self) -> tuple[list[str], bool]:
        return [g for g, b in self.boxes.items() if b.isEnabled() and b.isChecked()], self.stretch.isChecked()
