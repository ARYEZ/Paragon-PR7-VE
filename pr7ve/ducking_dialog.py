"""A track's Ducker (Resolve's Fairlight Dynamics > Ducker): which track it listens to and how it turns down."""
from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QLabel

from . import ducking

FIELDS = (("duck_threshold", "THRESHOLD", " dBFS", 1.0), ("duck_depth", "DEPTH", " dB", 1.0),
          ("duck_attack", "ATTACK", " ms", 10.0), ("duck_hold", "HOLD", " ms", 50.0),
          ("duck_release", "RELEASE", " ms", 50.0))


class DuckingDialog(QDialog):
    def __init__(self, parent, name: str, tracks: list[tuple[str, str]], values: dict):
        super().__init__(parent)
        self.setWindowTitle(f"Ducking · {name}")
        form = QFormLayout(self)
        form.addRow(QLabel(f"{name.upper()} TURNS DOWN WHILE THE TRACK IT LISTENS TO HAS SOUND"))
        self.source = QComboBox()
        self.source.addItem("Off", "")
        for tid, tname in tracks:
            self.source.addItem(tname, tid)
        self.source.setCurrentIndex(max(0, self.source.findData(values.get("duck_source", ""))))
        form.addRow("LISTEN TO", self.source)
        self.spins: dict[str, QDoubleSpinBox] = {}
        for key, label, suffix, step in FIELDS:
            s = QDoubleSpinBox()
            s.setRange(*ducking.RANGES[key])
            s.setDecimals(0 if suffix == " ms" else 1)
            s.setSingleStep(step)
            s.setSuffix(suffix)
            s.setValue(float(values.get(key, ducking.DEFAULTS[key])))
            form.addRow(label, s)
            self.spins[key] = s
        keys = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        keys.button(QDialogButtonBox.StandardButton.Ok).setText("OK")
        keys.button(QDialogButtonBox.StandardButton.Cancel).setText("CANCEL")
        keys.accepted.connect(self.accept)
        keys.rejected.connect(self.reject)
        form.addRow(keys)

    def value(self) -> dict:
        out = {"duck_source": self.source.currentData()}
        out.update({k: s.value() for k, s in self.spins.items()})
        return out
