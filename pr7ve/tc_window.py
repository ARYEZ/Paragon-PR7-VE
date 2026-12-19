"""Resolve's Workspace > Timecode Window: a floating window that shows the playhead's timecode in large digits, so it
can be read from across the room or kept on a second screen. It follows whatever the viewer shows: the timeline (its
start timecode applied) or the source viewer's file."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QDialog, QLabel, QVBoxLayout

from . import theme

MIN_PT = 18            # the digits never get smaller than this
FILL = 0.62            # the digits' height as a share of the window's


class TimecodeWindow(QDialog):
    closed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Timecode")
        self.setModal(False)
        self.resize(460, 170)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 10, 16, 12)
        v.setSpacing(2)
        self.side = QLabel("TIMELINE")
        self.side.setProperty("role", "heading")
        v.addWidget(self.side)
        self.digits = QLabel("00:00:00:00")
        self.digits.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(self.digits, 1)
        self._fit()

    def show_time(self, text: str, side: str, name: str = ""):
        """`side` is "TIMELINE" or "SOURCE"; `name` the timeline's or the file's."""
        self.digits.setText(text)
        self.side.setText(f"{side} · {name}" if name else side)

    def text(self) -> str:
        return self.digits.text()

    def _fit(self):
        """The digits' size follows the window. Set through the label's own style sheet: the application's style
        sheet sets every label's font, and a style sheet rule wins over setFont."""
        width_px = self.width() / 7.2                                  # 11 characters fit across
        self.digit_px = max(MIN_PT, int(min(self.height() * FILL * 0.75, width_px)))
        self.digits.setStyleSheet(f"color: {theme.LED_ORANGE}; font-family: Inter; font-weight: 600; "
                                  f"font-size: {self.digit_px}px;")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    def closeEvent(self, e):
        super().closeEvent(e)
        self.closed.emit()
