"""Resolve's Workspace > Video Scopes (Ctrl+Shift+W): a floating window with the COLOR page's scopes that follows
whatever the viewer shows, on every page (the timeline, the source viewer, a graded COLOR preview)."""
from __future__ import annotations

import time

from PySide6.QtCore import Signal
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from . import settings
from .color_page import Scopes

MODES = (("waveform", "WAVEFORM"), ("parade", "PARADE"), ("histogram", "HISTOGRAM"), ("vector", "VECTOR"),
         ("cie", "CIE"))
PLAYING_GAP = 0.1          # while playing, the scope redraws at most this often (seconds): the numpy maths is per frame


class ScopesWindow(QDialog):
    closed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Video Scopes")
        self.setModal(False)
        self.resize(520, 360)
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(8)
        row = QHBoxLayout()
        head = QLabel("VIDEO SCOPES")
        head.setProperty("role", "heading")
        row.addWidget(head)
        row.addStretch(1)
        self.keys: dict[str, QPushButton] = {}
        for mode, text in MODES:
            b = QPushButton(text)
            b.setObjectName("tab")
            b.setCheckable(True)
            b.clicked.connect(lambda _c=False, m=mode: self.set_mode(m))
            self.keys[mode] = b
            row.addWidget(b)
        v.addLayout(row)
        self.scopes = Scopes()
        v.addWidget(self.scopes, 1)
        self._last = 0.0
        mode = settings.get("video_scopes_mode", "waveform")
        self.set_mode(mode if mode in self.keys else "waveform")

    def set_mode(self, mode: str):
        for m, b in self.keys.items():
            b.setChecked(m == mode)
        self.scopes.set_mode(mode)
        settings.set("video_scopes_mode", mode)

    def set_image(self, img: QImage, playing: bool = False):
        """The viewer's picture; while playing only every PLAYING_GAP seconds, so playback isn't held up."""
        now = time.monotonic()
        if playing and now - self._last < PLAYING_GAP:
            return
        self._last = now
        self.scopes.set_image(img)

    def closeEvent(self, e):
        super().closeEvent(e)
        self.closed.emit()
