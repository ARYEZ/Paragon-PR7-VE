"""A marker's dialog (Resolve's, M on a marker or a double-click on its flag): name, notes, colour, duration, and Delete.
`values()` is what the window hands to `markers.update`; `deleted` says Delete was pressed."""
from __future__ import annotations

from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QDialog, QDialogButtonBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QSpinBox, QVBoxLayout)

from . import markers


def swatch(hex_colour: str, size: int = 18) -> QIcon:
    pm = QPixmap(size, size)
    pm.fill(QColor(hex_colour))
    return QIcon(pm)


class MarkerDialog(QDialog):
    def __init__(self, parent, marker: dict, where: str, rate: float):
        super().__init__(parent)
        self.setWindowTitle("Marker")
        self.deleted = False
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 16, 20, 16)
        v.setSpacing(10)
        head = QLabel("MARKER")
        head.setProperty("role", "heading")
        v.addWidget(head)
        sub = QLabel(f"At {where}")
        sub.setProperty("role", "dim")
        v.addWidget(sub)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)

        def lab(text, row):
            x = QLabel(text)
            x.setProperty("role", "field")
            grid.addWidget(x, row, 0)
        lab("NAME", 0)
        self.name = QLineEdit(marker["name"])
        self.name.setMinimumWidth(280)
        grid.addWidget(self.name, 0, 1)
        lab("NOTES", 1)
        self.note = QPlainTextEdit(marker["note"])
        # Inter, as the name: the theme makes text editors monospaced (logs, code), and a widget's own sheet wins
        self.note.setStyleSheet('QPlainTextEdit { font-family: "Inter"; font-size: 13px; }')
        self.note.setFixedHeight(80)
        grid.addWidget(self.note, 1, 1)
        lab("COLOR", 2)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.colours = QButtonGroup(self)
        self.colour_keys: dict[str, QPushButton] = {}
        for name, hx in markers.COLORS.items():
            k = QPushButton()
            k.setCheckable(True)
            k.setIcon(swatch(hx))
            k.setIconSize(QSize(18, 18))
            k.setFixedSize(30, 28)
            k.setToolTip(name.title())
            k.setChecked(name == marker["color"])
            # the chosen colour's key gets the family's red ring (a checked key looks like the others otherwise)
            k.setStyleSheet(f"QPushButton:checked {{ border: 2px solid {markers.COLORS['red']}; }}")
            self.colours.addButton(k)
            self.colour_keys[name] = k
            row.addWidget(k)
        row.addStretch(1)
        grid.addLayout(row, 2, 1)
        lab("DURATION", 3)
        self.frames = QSpinBox()
        self.frames.setRange(1, 10 ** 7)
        self.frames.setValue(marker["frames"])
        self.frames.setSuffix(" frames")
        self.frames.setFixedWidth(150)
        self.seconds = QLabel()
        self.seconds.setProperty("role", "dim")
        self.frames.valueChanged.connect(lambda n: self.seconds.setText(f"{n / rate:.2f} s"))
        self.seconds.setText(f"{marker['frames'] / rate:.2f} s")
        dur = QHBoxLayout()
        dur.addWidget(self.frames)
        dur.addWidget(self.seconds)
        dur.addStretch(1)
        grid.addLayout(dur, 3, 1)
        v.addLayout(grid)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        delete = bb.addButton("Delete", QDialogButtonBox.ButtonRole.DestructiveRole)
        delete.clicked.connect(self._delete)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _delete(self):
        self.deleted = True
        self.accept()

    def values(self) -> dict:
        colour = next((n for n, k in self.colour_keys.items() if k.isChecked()), markers.DEFAULT_COLOR)
        return {"name": self.name.text().strip(), "note": self.note.toPlainText().strip(), "color": colour,
                "frames": self.frames.value()}
