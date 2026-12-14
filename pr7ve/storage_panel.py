"""The EDIT page's MEDIA STORAGE panel (Resolve's Media page browser): places, the folder's path (type one and press
Enter), UP, and the folder's sub folders and media files. A double-click opens a folder, or shows a file in the source
viewer without importing it; ADD TO MEDIA POOL imports the chosen files (a chosen folder: its media files).
SOUNDS is Fairlight's Sound Library (soundlib.py): folders of sound files indexed once and searched by name."""
from __future__ import annotations

from PySide6.QtCore import QAbstractListModel, QModelIndex, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QHBoxLayout, QLabel, QLineEdit, QListView, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from . import soundlib, storage, theme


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


class SoundModel(QAbstractListModel):
    """The Sound Library's results: a plain Python list of soundlib dicts."""

    def __init__(self):
        super().__init__()
        self.sounds: list[dict] = []

    def set_sounds(self, sounds):
        self.beginResetModel()
        self.sounds = list(sounds)
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.sounds)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        s = self.sounds[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return f"{s['name']}    {size_text(s.get('size', 0))}"
        if role == Qt.ItemDataRole.ToolTipRole:
            return s["path"]
        return None


def _key(text, tip, slot):
    k = QPushButton(text)
    k.setObjectName("tab")
    k.setToolTip(tip)
    k.clicked.connect(slot)
    return k


class StoragePanel(QWidget):
    preview = Signal(str)            # a file to show in the source viewer
    add = Signal(list)               # files to import into the media pool
    folder_changed = Signal(str)
    library_wanted = Signal()        # ADD FOLDER… (the window asks which folder)

    def __init__(self, folder: str | None = None):
        super().__init__()
        self.folder = ""
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(6)
        modes = QHBoxLayout()
        self.mode_keys = {}
        for mode, text, tip in (("folders", "FOLDERS", "Browse folders and drives"),
                                ("sounds", "SOUNDS", "The Sound Library: your sound folders, searched by name")):
            k = _key(text, tip, lambda _=False, m=mode: self.set_mode(m))
            k.setCheckable(True)
            self.mode_keys[mode] = k
            modes.addWidget(k, 1)
        outer.addLayout(modes)
        self.pages = QStackedWidget()
        outer.addWidget(self.pages, 1)
        browse = QWidget()
        self.pages.addWidget(browse)
        v = QVBoxLayout(browse)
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
        self.library = soundlib.Library()
        self._sound_page()
        self.mode = "folders"
        self.set_mode("folders")
        self.open(folder or storage.places()[0][1])

    # ------------------------------------------------------------------ the Sound Library
    def _sound_page(self):
        page = QWidget()
        self.pages.addWidget(page)
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        self.sound_search = QLineEdit()
        self.sound_search.setPlaceholderText("Search sounds")
        self.sound_search.textChanged.connect(lambda _t: self.show_sounds())
        v.addWidget(self.sound_search)
        self.libraries = QComboBox()
        self.libraries.setToolTip("Which library")
        self.libraries.activated.connect(lambda _i: self.show_sounds())
        v.addWidget(self.libraries)
        self.sound_model = SoundModel()
        self.sound_list = QListView()
        self.sound_list.setModel(self.sound_model)
        self.sound_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.sound_list.setUniformItemSizes(True)
        self.sound_list.doubleClicked.connect(lambda i: self.preview.emit(self.sound_model.sounds[i.row()]["path"]))
        v.addWidget(self.sound_list, 1)
        self.sound_note = QLabel("")
        self.sound_note.setStyleSheet(f"color: {theme.TEXT_DIM}; font-size: 11px;")
        self.sound_note.setWordWrap(True)
        v.addWidget(self.sound_note)
        row = QHBoxLayout()
        row.addWidget(_key("ADD FOLDER…", "Add a folder of sounds to the library", self.library_wanted.emit), 1)
        self.remove_library_key = _key("REMOVE", "Forget the library chosen above (its files stay)",
                                       self.remove_library)
        row.addWidget(self.remove_library_key)
        row.addWidget(_key("RESCAN", "Index every library again", self.rescan))
        v.addLayout(row)
        v.addWidget(_key("ADD TO MEDIA POOL", "Import the chosen sounds", self.add_sounds))
        self._fill_libraries()

    def set_mode(self, mode: str):
        self.mode = mode
        self.pages.setCurrentIndex(0 if mode == "folders" else 1)
        for m, k in self.mode_keys.items():
            k.setChecked(m == mode)
        if mode == "sounds":
            self.library.load()
            self._fill_libraries()

    def _fill_libraries(self):
        chosen = self.libraries.currentData()
        self.libraries.clear()
        self.libraries.addItem("ALL LIBRARIES", "")
        for f in self.library.folders:
            self.libraries.addItem(f, f)
        i = self.libraries.findData(chosen) if chosen else 0
        self.libraries.setCurrentIndex(max(i, 0))
        self.remove_library_key.setEnabled(bool(self.library.folders))
        self.show_sounds()

    def show_sounds(self):
        found = self.library.search(self.sound_search.text(), self.libraries.currentData() or None)
        self.sound_model.set_sounds(found)
        if not self.library.folders:
            self.sound_note.setText("NO SOUND LIBRARY YET: ADD A FOLDER OF SOUNDS")
        elif not found:
            self.sound_note.setText("NO SOUNDS MATCH")
        else:
            more = " (THE FIRST ONES: TYPE TO NARROW IT)" if len(found) >= soundlib.LIMIT else ""
            self.sound_note.setText(f"{len(found)} SOUND{'S' if len(found) != 1 else ''}{more}")

    def add_library(self, folder: str) -> int | None:
        """Index a folder; None (and the reason under the list) when it can't be read."""
        try:
            n = self.library.add_folder(folder)
        except OSError as e:
            self.sound_note.setText(f"CAN'T READ {folder}: {getattr(e, 'strerror', None) or e}".upper())
            return None
        self._fill_libraries()
        i = self.libraries.findData(folder)
        if i >= 0:
            self.libraries.setCurrentIndex(i)
        self.show_sounds()
        return n

    def remove_library(self):
        folder = self.libraries.currentData()
        if folder and self.library.remove_folder(folder):
            self.libraries.setCurrentIndex(0)
            self._fill_libraries()

    def rescan(self):
        self.library.rescan()
        self._fill_libraries()

    def chosen_sounds(self) -> list[dict]:
        rows = sorted(i.row() for i in self.sound_list.selectionModel().selectedRows())
        return [self.sound_model.sounds[r] for r in rows]

    def choose_sounds(self, names):
        sel = self.sound_list.selectionModel()
        sel.clearSelection()
        for r, s in enumerate(self.sound_model.sounds):
            if s["name"] in names:
                sel.select(self.sound_model.index(r), sel.SelectionFlag.Select)

    def add_sounds(self):
        paths = [s["path"] for s in self.chosen_sounds()]
        if paths:
            self.add.emit(paths)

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
