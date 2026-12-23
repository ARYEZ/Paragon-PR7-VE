"""Preferences (Resolve's Ctrl+,): the user's own settings that apply to every project, in one window. SYSTEM
(Hardware Decoding), MEDIA (Proxy Handling, the proxy and recordings folders), PLAYBACK (Audio Scrubbing),
EDITING (Ripple Timeline Markers, Record Punch-In), TRANSCRIPTION (the speech model). `values()` = the same keys as
`MainWindow.preferences_now()`; the window applies the changed ones through the setters its menus use."""
from __future__ import annotations

from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QDialogButtonBox, QFileDialog, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QPushButton, QVBoxLayout)

from . import hwdecode, proxies, transcribe


class PreferencesDialog(QDialog):
    def __init__(self, parent, now: dict):
        super().__init__(parent)
        self.setWindowTitle("Preferences")
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 16, 20, 16)
        v.setSpacing(10)
        head = QLabel("PREFERENCES")
        head.setProperty("role", "heading")
        v.addWidget(head)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        v.addLayout(grid)
        self.row = 0

        def section(text):
            x = QLabel(text)
            x.setProperty("role", "dim")
            grid.addWidget(x, self.row, 0, 1, 2)
            self.row += 1

        def field(text, w):
            x = QLabel(text)
            x.setProperty("role", "field")
            grid.addWidget(x, self.row, 0)
            if isinstance(w, QHBoxLayout):
                grid.addLayout(w, self.row, 1)
            else:
                grid.addWidget(w, self.row, 1)
            self.row += 1

        def combo(items, value):
            c = QComboBox()
            for k, name in items.items():
                c.addItem(name, k)
            c.setCurrentIndex(max(0, c.findData(value)))
            return c

        def folder(value, placeholder):
            row = QHBoxLayout()
            e = QLineEdit(value)
            e.setPlaceholderText(placeholder)
            b = QPushButton("BROWSE…")
            b.clicked.connect(lambda: self._browse(e))
            row.addWidget(e, 1)
            row.addWidget(b)
            return row, e

        section("SYSTEM")
        self.hw = combo(hwdecode.MODES, now["hw_decode"])
        field("HARDWARE DECODING", self.hw)
        section("MEDIA")
        self.proxy_mode = combo(proxies.MODES, now["proxy_handling"])
        field("PROXY HANDLING", self.proxy_mode)
        row, self.proxy_folder = folder(now["proxy_folder"], "Beside the media, in a Proxy folder")
        field("PROXY FOLDER", row)
        row, self.record_folder = folder(now["record_folder"], "Beside the project, in a Recordings folder")
        field("RECORDINGS FOLDER", row)
        section("PLAYBACK AND EDITING")
        self.scrub = QCheckBox("Audio scrubbing")
        self.scrub.setChecked(now["audio_scrub"])
        field("", self.scrub)
        self.loop_jog = QCheckBox("Loop jog (a short loop while scrubbing)")
        self.loop_jog.setChecked(now.get("loop_jog", False))
        field("", self.loop_jog)
        self.ripple = QCheckBox("Ripple timeline markers")
        self.ripple.setChecked(now["ripple_markers"])
        field("", self.ripple)
        self.punch = QCheckBox("Record between In and Out (punch-in)")
        self.punch.setChecked(now["record_punch"])
        field("", self.punch)
        self.rolls = {}
        for which, label in (("pre_roll", "PRE-ROLL"), ("post_roll", "POST-ROLL")):
            box = QDoubleSpinBox()
            box.setRange(0.0, 30.0)
            box.setSingleStep(0.5)
            box.setDecimals(1)
            box.setSuffix(" s")
            box.setValue(float(now.get(which, 2.0)))
            box.setToolTip("Play Around Current Frame and Play Around Clip start this long before and run this long after")
            self.rolls[which] = box
            field(label, box)
        section("TRANSCRIPTION")
        self.model = combo({k: f"{n} · {size}" for k, (n, size) in transcribe.MODELS.items()}, now["whisper_model"])
        field("SPEECH MODEL", self.model)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        v.addWidget(buttons)

    def _browse(self, edit: QLineEdit):
        d = QFileDialog.getExistingDirectory(self, "Choose a folder", edit.text())
        if d:
            edit.setText(d)

    def values(self) -> dict:
        return {"hw_decode": self.hw.currentData(), "proxy_handling": self.proxy_mode.currentData(),
                "proxy_folder": self.proxy_folder.text().strip(), "record_folder": self.record_folder.text().strip(),
                "audio_scrub": self.scrub.isChecked(), "loop_jog": self.loop_jog.isChecked(),
                "ripple_markers": self.ripple.isChecked(),
                "record_punch": self.punch.isChecked(), "whisper_model": self.model.currentData(),
                **{k: box.value() for k, box in self.rolls.items()}}
