"""Resolve's Create Subtitles from Audio box: language, the speech model (PR7-VE's addition: models are downloaded on
first use, so their size shows), characters per line, single or double lines, the gap between subtitles."""
from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QSpinBox

from . import transcribe


class SubtitlesDialog(QDialog):
    def __init__(self, parent, payload: dict, subtitles: bool = True):
        super().__init__(parent)
        self.setWindowTitle("Create Subtitles from Audio" if subtitles else "Transcribe")
        form = QFormLayout(self)
        self.language = QComboBox()
        for key, name in transcribe.LANGUAGES.items():
            self.language.addItem(name, key)
        self.language.setCurrentIndex(max(0, self.language.findData(payload.get("language", "auto"))))
        form.addRow("LANGUAGE", self.language)
        self.model = QComboBox()
        got = payload.get("downloaded", {})
        for key, (name, size) in transcribe.MODELS.items():
            self.model.addItem(name if got.get(key) else f"{name} · downloads {size} once", key)
        self.model.setCurrentIndex(max(0, self.model.findData(payload.get("model", transcribe.DEFAULT_MODEL))))
        form.addRow("SPEECH MODEL", self.model)
        self.chars = QSpinBox()
        self.chars.setRange(10, 80)
        self.chars.setValue(int(payload.get("chars", transcribe.CHARS)))
        if subtitles:
            form.addRow("CHARACTERS PER LINE", self.chars)
        self.lines = QComboBox()
        self.lines.addItem("Single line", 1)
        self.lines.addItem("Double lines", 2)
        self.lines.setCurrentIndex(max(0, self.lines.findData(int(payload.get("lines", transcribe.LINES)))))
        if subtitles:
            form.addRow("SUBTITLE LINES", self.lines)
        self.gap = QSpinBox()
        self.gap.setRange(0, 30)
        self.gap.setSuffix(" frames")
        self.gap.setValue(int(payload.get("gap", 0)))
        if subtitles:
            form.addRow("GAP BETWEEN SUBTITLES", self.gap)
            form.addRow(QLabel("Uses the NVIDIA card when it can, else the processor. The timeline's In to Out when "
                               "both are set, else all of it."))
        else:
            for w in (self.chars, self.lines, self.gap):
                w.hide()
            form.addRow(QLabel("Uses the NVIDIA card when it can, else the processor. The whole clip is read."))
        keys = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        keys.button(QDialogButtonBox.StandardButton.Ok).setText("CREATE" if subtitles else "TRANSCRIBE")
        keys.accepted.connect(self.accept)
        keys.rejected.connect(self.reject)
        form.addRow(keys)

    def values(self) -> dict:
        return {"language": self.language.currentData(), "model": self.model.currentData(),
                "chars": self.chars.value(), "lines": self.lines.currentData(), "gap": self.gap.value()}
