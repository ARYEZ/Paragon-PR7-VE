"""File > Project Settings (Resolve's Shift+9): MASTER SETTINGS (timeline resolution and frame rate) and SAVE (Live
Save, Project Backups). `values()` = {"width", "height", "fps", "live_save", "backups", "minutes", "keep"}; the window
applies them (project_settings.changed for the first three, the settings for the rest)."""
from __future__ import annotations

from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QGridLayout, QHBoxLayout, QLabel,
                               QSpinBox, QVBoxLayout)

from . import project_settings as ps

CUSTOM = "Custom"


class ProjectSettingsDialog(QDialog):
    def __init__(self, parent, p, rate_locked: bool, save: dict):
        super().__init__(parent)
        self.setWindowTitle("Project Settings")
        self.project = p
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 16, 20, 16)
        v.setSpacing(10)
        head = QLabel("PROJECT SETTINGS")
        head.setProperty("role", "heading")
        v.addWidget(head)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)

        def lab(text, row, role="field"):
            x = QLabel(text)
            x.setProperty("role", role)
            grid.addWidget(x, row, 0)
            return x
        sec = QLabel("MASTER SETTINGS")
        sec.setProperty("role", "dim")
        grid.addWidget(sec, 0, 0, 1, 2)
        lab("TIMELINE RESOLUTION", 1)
        self.size = QComboBox()
        for name, wh in ps.RESOLUTIONS:
            self.size.addItem(name, f"{wh[0]}x{wh[1]}")
        self.size.addItem(CUSTOM, "custom")
        grid.addWidget(self.size, 1, 1)
        lab("FOR CUSTOM", 2)
        row = QHBoxLayout()
        self.w = QSpinBox()
        self.w.setRange(16, ps.LARGEST)
        self.w.setSingleStep(2)
        self.h = QSpinBox()
        self.h.setRange(16, ps.LARGEST)
        self.h.setSingleStep(2)
        self.w.setValue(p.width)
        self.h.setValue(p.height)
        row.addWidget(self.w)
        row.addWidget(QLabel("×"))
        row.addWidget(self.h)
        row.addStretch(1)
        grid.addLayout(row, 2, 1)
        i = self.size.findData(f"{p.width}x{p.height}")
        self.size.setCurrentIndex(i if i >= 0 else self.size.count() - 1)
        self.size.currentIndexChanged.connect(self._size_chosen)
        self._size_chosen()
        lab("TIMELINE FRAME RATE", 3)
        self.rate = QComboBox()
        for name, f in ps.RATES:
            self.rate.addItem(name, f"{f[0]}/{f[1]}")
        key = f"{p.fps[0]}/{p.fps[1]}"
        if self.rate.findData(key) < 0:
            self.rate.addItem(ps.rate_name(p.fps), key)
        self.rate.setCurrentIndex(self.rate.findData(key))
        self.rate.setEnabled(not rate_locked)
        grid.addWidget(self.rate, 3, 1)
        if rate_locked:
            note = QLabel("The frame rate is locked because a timeline has clips in it (as in Resolve).")
            note.setProperty("role", "dim")
            note.setWordWrap(True)
            note.setMinimumHeight(note.fontMetrics().lineSpacing() * 2 + 4)   # a wrapped label's height isn't
            grid.addWidget(note, 4, 0, 1, 2)                                   # always asked for in a grid
        lab("RESIZE FILTER", 10)
        self.resize = QComboBox()
        for key, (name, _m) in ps.RESIZE_FILTERS.items():
            self.resize.addItem(name.upper(), key)
        self.resize.setCurrentIndex(max(0, self.resize.findData(getattr(p, "resize_filter", ps.DEFAULT_RESIZE))))
        self.resize.setToolTip("How pictures are scaled to the timeline's size: Sharper keeps fine detail, "
                               "Smoother softens it")
        grid.addWidget(self.resize, 10, 1)
        from . import outspace
        lab("OUTPUT COLOR SPACE", 11)
        self.space = QComboBox()
        for key, name in outspace.SPACES.items():
            self.space.addItem(name.upper(), key)
        self.space.setCurrentIndex(max(0, self.space.findData(outspace.normal(getattr(p, "output_space", None)))))
        self.space.setToolTip("What the viewer shows and DELIVER writes: the timeline works in Rec.709 Gamma 2.4 "
                              "and is turned into this space at the end (Resolve's Color Management)")
        grid.addWidget(self.space, 11, 1)
        self.drop = QCheckBox("Use drop frame timecode")
        self.drop.setChecked(bool(getattr(p, "drop_frame", False)))
        self.drop.setToolTip("At 29.97 and 59.94 fps: skip timecode labels so the timecode keeps up with the clock "
                             "(no frames are dropped)")
        grid.addWidget(self.drop, 12, 0, 1, 2)
        from . import scaling
        lab("MISMATCHED RESOLUTION", 13)
        self.mismatch = QComboBox()
        for key, name in scaling.MISMATCH.items():
            self.mismatch.addItem(name.upper(), key)
        self.mismatch.setCurrentIndex(max(0, self.mismatch.findData(scaling.project_mode(p))))
        self.mismatch.setToolTip("How a clip of another shape or size fills the frame when its Scaling is "
                                 "Project Settings (as Resolve's Mismatched resolution files)")
        grid.addWidget(self.mismatch, 13, 1)
        self.rate.currentIndexChanged.connect(self._drop_allowed)
        self._drop_allowed()
        sec2 = QLabel("SAVE")
        sec2.setProperty("role", "dim")
        grid.addWidget(sec2, 5, 0, 1, 2)
        self.live = QCheckBox("Live Save: save the project a moment after every change")
        self.live.setChecked(bool(save.get("live_save")))
        grid.addWidget(self.live, 6, 0, 1, 2)
        self.backups = QCheckBox("Project Backups")
        self.backups.setChecked(bool(save.get("backups", True)))
        grid.addWidget(self.backups, 7, 0, 1, 2)
        lab("SAVE A BACKUP EVERY", 8)
        self.minutes = QSpinBox()
        self.minutes.setRange(1, 240)
        self.minutes.setSuffix(" min")
        self.minutes.setValue(int(save.get("minutes", 10)))
        grid.addWidget(self.minutes, 8, 1)
        lab("KEEP THE NEWEST", 9)
        self.keep = QSpinBox()
        self.keep.setRange(1, 500)
        self.keep.setSuffix(" backups")
        self.keep.setValue(int(save.get("keep", 20)))
        grid.addWidget(self.keep, 9, 1)
        self.backups.toggled.connect(lambda on: (self.minutes.setEnabled(on), self.keep.setEnabled(on)))
        self.minutes.setEnabled(self.backups.isChecked())
        self.keep.setEnabled(self.backups.isChecked())
        v.addLayout(grid)
        self.why = QLabel("")
        self.why.setProperty("role", "dim")
        self.why.setWordWrap(True)
        v.addWidget(self.why)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("SAVE")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("CANCEL")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _size_chosen(self):
        data = self.size.currentData()
        custom = data == "custom"
        self.w.setEnabled(custom)
        self.h.setEnabled(custom)
        if not custom:
            w, h = (int(x) for x in data.split("x"))
            self.w.setValue(w)
            self.h.setValue(h)

    def values(self) -> dict:
        num, den = (int(x) for x in self.rate.currentData().split("/"))
        return {"width": self.w.value(), "height": self.h.value(), "fps": (num, den),
                "live_save": self.live.isChecked(), "backups": self.backups.isChecked(),
                "minutes": self.minutes.value(), "keep": self.keep.value(), "resize": self.resize.currentData(),
                "space": self.space.currentData(), "drop": self.drop.isChecked(),
                "mismatch": self.mismatch.currentData()}

    def _drop_allowed(self):
        from . import dropframe
        num, den = (int(x) for x in self.rate.currentData().split("/"))
        self.drop.setEnabled(dropframe.applies(num / den))

    def _ok(self):
        v = self.values()
        why = ps.problem(self.project, v["width"], v["height"], v["fps"])
        if why:
            self.why.setText(why)
            return
        self.accept()
