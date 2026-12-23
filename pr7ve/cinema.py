"""Resolve's Cinema Viewer (Workspace > Viewer Mode > Cinema Viewer, P / Ctrl+F): the viewer's picture on its own over the
whole screen, black around it, nothing else. Playback keys keep working there: the window carries the main window's
actions (their shortcuts are WindowShortcut, so they fire in any window that holds them). Esc or P / Ctrl+F leaves.

The main window feeds it every frame it shows (`MainWindow._shown`) and, while it's open, asks the player for frames at
its size (`resized`), so the picture is as sharp as the screen."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QColor, QKeySequence, QPalette
from PySide6.QtWidgets import QVBoxLayout, QWidget

from .player import Viewer


class CinemaViewer(QWidget):
    closed = Signal()
    resized = Signal(int, int)

    def __init__(self, actions, aspect: float):
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle("PR7-VE · CINEMA VIEWER")
        pal = self.palette()
        pal.setColor(QPalette.ColorRole.Window, QColor("#000000"))
        self.setPalette(pal)
        self.setAutoFillBackground(True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.viewer = Viewer(aspect)
        self.viewer.safe = False
        self.viewer.resized.connect(self.resized)
        lay.addWidget(self.viewer)
        leave = QAction("Leave Cinema Viewer", self)
        leave.setShortcut(QKeySequence(Qt.Key.Key_Escape))
        leave.triggered.connect(self.close)
        self.addAction(leave)
        esc = QKeySequence(Qt.Key.Key_Escape)
        self.addActions([a for a in actions if esc not in a.shortcuts()])     # Esc is ours here

    def set_image(self, img):
        self.viewer.set_image(img)

    def open(self):
        self.showFullScreen()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, e):
        super().closeEvent(e)
        self.closed.emit()


class CleanFeed(CinemaViewer):
    """Resolve's Workspace > Video Clean Feed: the viewer's picture alone, full screen on another display, with no
    keys of its own (the main window keeps working beside it). Esc there, or choosing Off, closes it."""

    def __init__(self, aspect: float, screen):
        super().__init__([], aspect)
        self.setWindowTitle("PR7-VE · CLEAN FEED")
        self.target = screen

    def open(self):
        self.setScreen(self.target)
        self.setGeometry(self.target.geometry())
        self.showFullScreen()
