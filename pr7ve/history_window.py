"""Resolve's Undo History window (Edit > Undo History): every Undo step by name, oldest first, the state before them
all on the first row. The steps done so far are bright, undone ones dim; clicking a row undoes or redoes to it."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout

from . import theme


class HistoryWindow(QDialog):
    chosen = Signal(int)            # a row clicked: go to the state after that step

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Undo History")
        self.setModal(False)
        self.resize(360, 460)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(10)
        head = QLabel("UNDO HISTORY")
        head.setProperty("role", "heading")
        v.addWidget(head)
        self.note = QLabel("")
        self.note.setProperty("role", "dim")
        v.addWidget(self.note)
        self.list = QListWidget()
        self.list.itemClicked.connect(lambda item: self.chosen.emit(self.list.row(item)))
        v.addWidget(self.list, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        self.close_key = QPushButton("CLOSE")
        self.close_key.clicked.connect(self.close)
        row.addWidget(self.close_key)
        v.addLayout(row)
        self.rows: list[tuple[str, bool]] = []

    def set_steps(self, steps: list[tuple[str, bool]], position: int):
        """`steps` = History.steps(); `position` = the row shown now."""
        self.rows = list(steps)
        self.list.blockSignals(True)
        self.list.clear()
        for i, (name, done) in enumerate(steps):
            item = QListWidgetItem(f"{i:02d}   {name}" if i else name.upper())
            item.setForeground(QColor(theme.TEXT if done else theme.TEXT_DIM))
            item.setData(Qt.ItemDataRole.UserRole, done)
            self.list.addItem(item)
        self.list.setCurrentRow(position)
        self.list.scrollToItem(self.list.item(position))
        self.list.blockSignals(False)
        undone = len(steps) - 1 - position
        self.note.setText(f"{position} STEP{'S' if position != 1 else ''} DONE"
                          + (f" · {undone} UNDONE" if undone else ""))
