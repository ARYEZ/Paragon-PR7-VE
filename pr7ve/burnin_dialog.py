"""Workspace > Data Burn-In… (Resolve's Data Burn-In panel): which fields are written over the picture and where."""
from __future__ import annotations

from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                               QGridLayout, QLabel, QLineEdit)

from . import burnin


class BurninDialog(QDialog):
    def __init__(self, parent, current: dict):
        super().__init__(parent)
        self.setWindowTitle("Data Burn-In")
        b = burnin.normal(current)
        form = QFormLayout(self)
        self.on = QCheckBox("Show data burn-in (viewer and renders)")
        self.on.setChecked(b["on"])
        form.addRow(self.on)
        grid = QGridLayout()
        grid.addWidget(QLabel("FIELD"), 0, 0)
        grid.addWidget(QLabel("POSITION"), 0, 1)
        self.ticks: dict[str, QCheckBox] = {}
        self.where: dict[str, QComboBox] = {}
        for row, item in enumerate(burnin.ITEMS, start=1):
            tick = QCheckBox(burnin.NAMES[item])
            tick.setChecked(item in b["items"])
            pos = QComboBox()
            for p in burnin.POSITIONS:
                pos.addItem(burnin.POSITION_NAMES[p], p)
            pos.setCurrentIndex(burnin.POSITIONS.index(b["items"].get(item, burnin.DEFAULTS[item])))
            pos.setEnabled(tick.isChecked())
            tick.toggled.connect(pos.setEnabled)
            grid.addWidget(tick, row, 0)
            grid.addWidget(pos, row, 1)
            self.ticks[item], self.where[item] = tick, pos
        form.addRow(grid)
        self.custom = QLineEdit(b["custom"])
        self.custom.setPlaceholderText("Shown with Custom Text ticked")
        form.addRow("CUSTOM TEXT", self.custom)
        self.size = QDoubleSpinBox()
        self.size.setRange(*burnin.SIZE)
        self.size.setSingleStep(0.5)
        self.size.setSuffix(" %")
        self.size.setValue(b["size"])
        form.addRow("TEXT SIZE", self.size)
        self.opacity = QDoubleSpinBox()
        self.opacity.setRange(0, 100)
        self.opacity.setSingleStep(5)
        self.opacity.setSuffix(" %")
        self.opacity.setValue(b["opacity"] * 100)
        form.addRow("BACKGROUND", self.opacity)
        keys = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        keys.button(QDialogButtonBox.StandardButton.Ok).setText("OK")
        keys.button(QDialogButtonBox.StandardButton.Cancel).setText("CANCEL")
        keys.accepted.connect(self.accept)
        keys.rejected.connect(self.reject)
        form.addRow(keys)

    def value(self) -> dict:
        return burnin.normal({
            "on": self.on.isChecked(),
            "items": {i: self.where[i].currentData() for i in burnin.ITEMS if self.ticks[i].isChecked()},
            "custom": self.custom.text(), "size": self.size.value(), "opacity": self.opacity.value() / 100})
