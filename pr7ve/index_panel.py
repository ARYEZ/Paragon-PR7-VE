"""The EDIT page's INDEX panel (Resolve's Edit Index): EDITS / MARKERS keys, a search box and the table. A click on a
row moves the playhead there (and chooses the edit's clip); `refresh` follows the project after every change."""
from __future__ import annotations

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QGridLayout, QHeaderView, QLabel, QLineEdit, QPushButton, QTableView,
                               QVBoxLayout, QWidget)

from . import edit_index, markers, theme
from .timeline_view import timecode


class IndexModel(QAbstractTableModel):
    """A plain Python list of edit_index.Row (never QStandardItemModel: PR7-Z's crash)."""

    def __init__(self):
        super().__init__()
        self.rows: list[edit_index.Row] = []
        self.columns = edit_index.EDIT_COLUMNS

    def set_rows(self, rows, columns):
        self.beginResetModel()
        self.rows, self.columns = list(rows), columns
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.columns)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.columns[section]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        r = self.rows[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return str(r.cells[index.column()])
        if role == Qt.ItemDataRole.ForegroundRole:
            if index.column() == 0 and r.color in markers.COLORS:      # the clip's / marker's colour on its number
                return QColor(markers.COLORS[r.color])
            if r.off:
                return QColor(theme.TEXT_DIM)
        if role == Qt.ItemDataRole.ToolTipRole and r.off:
            return "Switched off (D)"
        return None


class IndexPanel(QWidget):
    chosen = Signal(object)          # an edit_index.Row

    def __init__(self):
        super().__init__()
        self.mode = "edits"
        self.project = None
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search the index")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _t: self.refresh())
        v.addWidget(self.search)
        row = QGridLayout()
        row.setSpacing(6)
        self.mode_keys = {}
        for n, mode in enumerate(("edits", "markers")):
            k = QPushButton(mode.upper())
            k.setObjectName("bin")
            k.setCheckable(True)
            k.setCursor(Qt.CursorShape.PointingHandCursor)
            k.clicked.connect(lambda _=False, m=mode: self.show_mode(m))
            row.addWidget(k, 0, n)
            self.mode_keys[mode] = k
        v.addLayout(row)
        self.model = IndexModel()
        self.view = QTableView()
        self.view.setModel(self.model)
        self.view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.view.setAlternatingRowColors(True)
        self.view.setShowGrid(False)
        self.view.verticalHeader().hide()
        self.view.verticalHeader().setDefaultSectionSize(24)
        self.view.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.view.horizontalHeader().setStretchLastSection(True)
        self.view.clicked.connect(lambda i: self.chosen.emit(self.model.rows[i.row()]))
        v.addWidget(self.view, 1)
        self.count = QLabel("")
        self.count.setProperty("role", "dim")
        v.addWidget(self.count)
        self.show_mode("edits")

    def show_mode(self, mode: str):
        self.mode = mode
        for m, k in self.mode_keys.items():
            k.setChecked(m == mode)
        self.refresh()

    def set_project(self, project):
        self.project = project
        self.refresh()

    def refresh(self):
        if self.project is None:
            self.model.set_rows([], edit_index.EDIT_COLUMNS)
            self.count.setText("")
            return
        keep = None
        sel = self.view.selectionModel().selectedRows() if self.view.selectionModel() else []
        if sel:
            r = self.model.rows[sel[0].row()]
            keep = (r.clip, r.frame)
        rows = edit_index.rows(self.project, self.mode, timecode, self.search.text())
        cols = edit_index.EDIT_COLUMNS if self.mode == "edits" else edit_index.MARKER_COLUMNS
        self.model.set_rows(rows, cols)
        for n, r in enumerate(rows):                  # the chosen row stays chosen when it's still there
            if keep is not None and (r.clip, r.frame) == keep:
                self.view.selectRow(n)
                break
        noun = "EDIT" if self.mode == "edits" else "MARKER"
        self.count.setText(f"{len(rows)} {noun}{'' if len(rows) == 1 else 'S'}")
