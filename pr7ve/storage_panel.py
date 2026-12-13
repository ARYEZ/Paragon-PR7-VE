"""The EDIT page's MEDIA STORAGE panel (Resolve's Media page browser): places, the folder's path (type one and press
Enter), UP, and the folder's sub folders and media files. A double-click opens a folder, or shows a file in the source
viewer without importing it; ADD TO MEDIA POOL imports the chosen files (a chosen folder: its media files)."""
from __future__ import annotations

from PySide6.QtCore import QAbstractListModel, QModelIndex, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QHBoxLayout, QLabel, QLineEdit, QListView, QPushButton,
                               QVBoxLayout, QWidget)

from . import storage, theme


def size_text(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1000 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1000.0
    return ""


class StorageModel(QAbstractListModel):
    """A plain Python list of storage.Entry (never QStandardItemModel: PR7-Z's crash)."""

    def __init__(self):
        super().__init__()
        self.entries: list[storage.Entry] = []

    def set_entries(self, entries):
        self.beginResetModel()
        self.entries = list(entries)
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.entries)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        e = self.entries[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return f"▸  {e.name}" if e.folder else f"{e.name}    {e.kind.upper()} · {size_text(e.size)}"
        if role == Qt.ItemDataRole.ForegroundRole:
            return QColor(theme.TEXT if e.folder else theme.TEXT_DIM if e.kind == "audio" else theme.TEXT)
        if role == Qt.ItemDataRole.ToolTipRole:
            return e.path
        return None


class StoragePanel(QWidget):
    preview = Signal(str)            # a file to show in the source viewer
    add = Signal(list)               # files to import into the media pool
    folder_changed = Signal(str)

    def __init__(self, folder: str | None = None):
        super().__init__()
        self.folder = ""
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        row = QHBoxLayout()
        self.places = QComboBox()
        self.places.setToolTip("Places")
        for label, path in storage.places():
            self.places.addItem(label, path)
        self.places.activated.connect(lambda i: self.open(self.places.itemData(i)))
        row.addWidget(self.places, 1)
        self.up_key = QPushButton("UP")
        self.up_key.setObjectName("tab")
        self.up_key.setToolTip("The folder above")
        self.up_key.clicked.connect(self.up)
        row.addWidget(self.up_key)
        v.addLayout(row)
        self.path = QLineEdit()
        self.path.setPlaceholderText("Folder")
        self.path.returnPressed.connect(lambda: self.open(self.path.text().strip()))
        v.addWidget(self.path)
        self.model = StorageModel()
        self.list = QListView()
        self.list.setModel(self.model)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list.setUniformItemSizes(True)
        self.list.doubleClicked.connect(self._activated)
        v.addWidget(self.list, 1)
        self.note = QLabel("")
        self.note.setStyleSheet(f"color: {theme.TEXT_DIM}; font-size: 11px;")
        self.note.setWordWrap(True)
        v.addWidget(self.note)
        self.add_key = QPushButton("ADD TO MEDIA POOL")
        self.add_key.setObjectName("tab")
        self.add_key.setToolTip("Import the chosen files (a chosen folder: the media files in it)")
        self.add_key.clicked.connect(self.add_chosen)
        v.addWidget(self.add_key)
        self.open(folder or storage.places()[0][1])

    def open(self, folder: str) -> bool:
        """Show a folder; False (and the reason under the list) when it can't be read."""
        try:
            entries = storage.listing(folder)
        except OSError as e:
            self.note.setText(f"CAN'T OPEN {folder}: {e.strerror or e}".upper())
            self.path.setText(self.folder)
            return False
        self.folder = folder
        self.path.setText(folder)
        self.model.set_entries(entries)
        files = sum(1 for e in entries if not e.folder)
        self.note.setText(f"{files} MEDIA FILE{'S' if files != 1 else ''}" if files else "NO MEDIA FILES HERE")
        self.folder_changed.emit(folder)
        return True

    def up(self):
        p = storage.parent(self.folder)
        if p:
            self.open(p)

    def chosen(self) -> list[storage.Entry]:
        rows = sorted(i.row() for i in self.list.selectionModel().selectedRows())
        return [self.model.entries[r] for r in rows]

    def choose(self, names):
        """Choose entries by name (tests)."""
        sel = self.list.selectionModel()
        sel.clearSelection()
        for r, e in enumerate(self.model.entries):
            if e.name in names:
                sel.select(self.model.index(r), sel.SelectionFlag.Select)

    def _activated(self, index):
        e = self.model.entries[index.row()]
        if e.folder:
            self.open(e.path)
        else:
            self.preview.emit(e.path)

    def add_chosen(self):
        paths = []
        for e in self.chosen():
            paths.extend(storage.media_in(e.path) if e.folder else [e.path])
        if paths:
            self.add.emit(paths)
