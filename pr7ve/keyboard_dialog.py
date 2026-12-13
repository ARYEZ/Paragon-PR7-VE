"""Keyboard Customization (Resolve's): every command with its menu and key, a search, and a key field to change it.

Changes apply at once (as in Resolve), through `MainWindow.set_shortcut` / `reset_shortcuts`, which ask before a key
is taken from another command.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QHeaderView, QKeySequenceEdit, QLabel, QLineEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from . import shortcuts, theme


class KeyboardDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Keyboard Customization")
        self.resize(760, 620)
        lay = QVBoxLayout(self)
        head = QLabel("KEYBOARD CUSTOMIZATION")
        head.setObjectName("dialoghead")
        lay.addWidget(head)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search commands or keys")
        self.search.textChanged.connect(self.fill)
        lay.addWidget(self.search)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["MENU", "COMMAND", "KEY"])
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._chosen)
        self.table.setStyleSheet(                          # the family's band, not Qt's own selection colour
            f"QTableWidget::item:selected {{ background: {theme.qss_gradient()}; color: #FFFFFF; }}")
        lay.addWidget(self.table, 1)
        row = QHBoxLayout()
        row.addWidget(QLabel("KEY"))
        self.key = QKeySequenceEdit()
        self.key.setMaximumSequenceLength(1)
        row.addWidget(self.key, 1)
        self.assign = QPushButton("ASSIGN")
        self.assign.clicked.connect(self.assign_key)
        self.clear = QPushButton("CLEAR")
        self.clear.clicked.connect(lambda: self._set([]))
        self.default = QPushButton("DEFAULT")
        self.default.clicked.connect(self.default_key)
        self.reset_all = QPushButton("RESET ALL")
        self.reset_all.clicked.connect(self.reset)
        for b in (self.assign, self.clear, self.default, self.reset_all):
            row.addWidget(b)
        lay.addLayout(row)
        done = QPushButton("CLOSE")
        done.setObjectName("primary")
        done.clicked.connect(self.accept)
        lay.addWidget(done, 0, Qt.AlignmentFlag.AlignRight)
        self.fill()

    def fill(self):
        want = self.search.text().strip().casefold()
        keys = shortcuts.effective(self.win.default_keys, self.win.custom_keys())
        chosen = self.command()
        self.rows = [(k, path, name, ", ".join(keys[k])) for k, path, name in self.win.commands()
                     if not want or want in f"{path} {name} {', '.join(keys[k])}".casefold()]
        self.table.setRowCount(len(self.rows))
        custom = self.win.custom_keys()
        for i, (k, path, name, key) in enumerate(self.rows):
            for col, text in enumerate((path, name, key)):
                item = QTableWidgetItem(text)
                if col == 2 and k in custom:              # changed from Resolve's key
                    f = item.font()
                    f.setBold(True)
                    item.setFont(f)
                self.table.setItem(i, col, item)
            if k == chosen:
                self.table.selectRow(i)
        self._chosen()

    def command(self) -> str | None:
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        return self.rows[rows[0].row()][0] if rows and getattr(self, "rows", None) else None

    def _chosen(self):
        on = self.command() is not None
        for b in (self.assign, self.clear, self.default):
            b.setEnabled(on)

    def _set(self, keys):
        k = self.command()
        if k and self.win.set_shortcut(k, keys):
            self.fill()

    def assign_key(self):
        seq = self.key.keySequence().toString(QKeySequence.SequenceFormat.PortableText)
        if seq:
            k = self.command()
            have = shortcuts.effective(self.win.default_keys, self.win.custom_keys()).get(k, [])
            self._set(have + [seq] if seq not in have else have)
            self.key.clear()

    def default_key(self):
        k = self.command()
        if k:
            self.win.reset_shortcuts(k)
            self.fill()

    def reset(self):
        self.win.reset_shortcuts()
        self.fill()
