"""Stacked timelines (Resolve's View > Stacked Timelines): a row of tabs over the timeline, one per opened timeline.
A click opens that timeline, ✕ closes its tab (the timeline stays in the project and the media pool) and + offers the
timelines that have no tab. The window owns the list (`MainWindow.open_tabs`): tabs are a view of the project, not part
of it, so they never make an Undo step or mark the project changed."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget


class TimelineTabs(QWidget):
    chosen = Signal(str)            # a tab clicked: open that timeline
    closed = Signal(str)            # its ✕
    add = Signal()                  # +

    def __init__(self):
        super().__init__()
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(4)
        self.tabs: dict[str, QPushButton] = {}
        self.close_keys: dict[str, QPushButton] = {}
        self.plus = QPushButton("+")
        self.plus.setObjectName("bin")
        self.plus.setToolTip("Open another timeline in a tab")
        self.plus.setCursor(Qt.CursorShape.PointingHandCursor)
        self.plus.setFixedWidth(34)
        self.plus.clicked.connect(self.add.emit)
        self._shown: list | None = None

    def show_tabs(self, tabs: list[tuple[str, str]], current: str):
        """tabs: [(timeline media id, name)]; current: the open timeline. Rebuilt only when the list changed."""
        if tabs != self._shown:
            self._shown = list(tabs)
            while self.row.count():
                w = self.row.takeAt(0).widget()
                if w is not None and w is not self.plus:
                    w.hide()                      # hidden at once; deleteLater waits for the event loop
                    w.deleteLater()
            self.tabs.clear()
            self.close_keys.clear()
            for mid, name in tabs:
                k = QPushButton(name.upper())
                k.setObjectName("bin")
                k.setCheckable(True)
                k.setCursor(Qt.CursorShape.PointingHandCursor)
                k.clicked.connect(lambda _=False, m=mid: self.chosen.emit(m))
                x = QPushButton("✕")
                x.setObjectName("bin")
                x.setToolTip(f"Close the tab ({name} stays in the media pool)")
                x.setFixedWidth(26)
                x.setCursor(Qt.CursorShape.PointingHandCursor)
                x.setVisible(len(tabs) > 1)       # the last tab stays: a timeline is always open
                x.clicked.connect(lambda _=False, m=mid: self.closed.emit(m))
                self.row.addWidget(k)
                self.row.addWidget(x)
                self.row.addSpacing(6)
                self.tabs[mid] = k
                self.close_keys[mid] = x
            self.row.addWidget(self.plus)
            self.row.addStretch(1)
        for mid, k in self.tabs.items():
            k.setChecked(mid == current)
