"""Resolve's Clip Attributes dialog (Video tab: Data Levels and Image Orientation) for one or several media files.

A setting the chosen files don't share starts on "Mixed" and is left alone unless changed. `values()` ->
{"levels": key or None, "rotate": degrees or None, "deinterlace": bool or None} (None = leave alone)."""
from __future__ import annotations

from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QVBoxLayout

from PySide6.QtCore import Qt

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
        self.par = QComboBox()
        if shared.get("par") is None:
            self.par.addItem(MIXED, None)
        for k, (text, _v) in clipattrs.PARS.items():
            self.par.addItem(text.upper(), k)
        self.par.setCurrentIndex(max(0, self.par.findData(shared.get("par"))))
        self.par.setToolTip("Anamorphic footage is recorded squeezed sideways: choose its lens to widen it back")
        form.addRow("PIXEL ASPECT RATIO", self.par)
        self.superscale = self._combo(shared.get("superscale"), clipattrs.SUPERSCALES)
        self.superscale.setToolTip("Footage smaller than the timeline: enlarged and sharpened (no trained model, "
                                   "unlike Resolve's)")
        form.addRow("SUPER SCALE", self.superscale)
        self.sharpness = self._combo(shared.get("sharpness"), clipattrs.SHARPNESS)
        form.addRow("SHARPNESS", self.sharpness)
        self.input_space = self._combo(shared.get("input_space"), {k: (v, None) for k, v in clipattrs.INPUT_SPACES.items()})
        self.input_space.setToolTip("Log footage: PR7-VE turns it into normal Rec.709 contrast and colour wherever it's used")
        form.addRow("INPUT COLOR SPACE", self.input_space)
        self.fps = self._combo(shared.get("fps"), clipattrs.FRAME_RATES)
        self.fps.setToolTip("Read the file as if shot at this rate: high-frame-rate footage plays every frame (slow "
                            "motion) and gets longer. Its sound is left out meanwhile. Only before it's on a timeline")
        self._fps0 = self.fps.currentData()
        form.addRow("VIDEO FRAME RATE", self.fps)
        from PySide6.QtWidgets import QLineEdit
        from .interchange import tc as _tc
        rate = getattr(parent, "project", None).rate if getattr(parent, "project", None) else 25
        self.timecode = QLineEdit()
        t = shared.get("timecode")
        self.timecode.setText("" if t is None or t < 0 else _tc(t, rate))
        self.timecode.setPlaceholderText(MIXED if t is None else "NONE")
        self._timecode0 = self.timecode.text()
        self.timecode.setToolTip("The file's source start timecode, HH:MM:SS:FF (empty = none)")
        form.addRow("TIMECODE", self.timecode)
        self.channels = self._combo(shared.get("channels"), clipattrs.CHANNELS)
        self.channels.setToolTip("How the file's two sound channels reach the timeline")
        self.channels.setEnabled(shared.get("has_audio", True))
        form.addRow("AUDIO CHANNELS", self.channels)
        most = int(shared.get("streams") or 1)          # the most sound streams any chosen file has
        self.stream = self._combo(shared.get("stream"), {n: (f"Stream {n}", None) for n in range(1, most + 1)})
        self.stream.setToolTip("Files with several sound streams (cameras, screen recordings): the one that plays")
        self.stream.setEnabled(shared.get("has_audio", True) and most > 1)
        form.addRow("AUDIO STREAM", self.stream)
        self.deinterlace = QCheckBox("ENABLE DEINTERLACING")
        mixed = shared.get("deinterlace") is None
        self.deinterlace.setTristate(mixed)
        self.deinterlace.setCheckState(Qt.CheckState.PartiallyChecked if mixed else
                                       Qt.CheckState.Checked if shared.get("deinterlace") else Qt.CheckState.Unchecked)
        self.deinterlace.setToolTip("For interlaced footage that shows combs on movement: the two fields are put "
                                    "back together")
        form.addRow("", self.deinterlace)
        lay.addLayout(form)
        keys = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        keys.accepted.connect(self.accept)
        keys.rejected.connect(self.reject)
        lay.addWidget(keys)

    @staticmethod
    def _combo(current, table) -> QComboBox:
        c = QComboBox()
        if current is None:
            c.addItem(MIXED, None)
        for k, (text, _v) in table.items():
            c.addItem(text.upper(), k)
        c.setCurrentIndex(max(0, c.findData(current)))
        return c

    def values(self) -> dict:
        state = self.deinterlace.checkState()
        return {"levels": self.levels.currentData(), "rotate": self.rotate.currentData(), "par": self.par.currentData(),
                "superscale": self.superscale.currentData(), "sharpness": self.sharpness.currentData(),
                "input_space": self.input_space.currentData(),
                "fps": self.fps.currentData() if self.fps.currentData() != self._fps0 else None,
                "timecode": self.timecode.text() if self.timecode.text() != self._timecode0 else None,
                "channels": self.channels.currentData() if self.channels.isEnabled() else None,
                "stream": self.stream.currentData() if self.stream.isEnabled() else None,
                "deinterlace": None if state == Qt.CheckState.PartiallyChecked else state == Qt.CheckState.Checked}
