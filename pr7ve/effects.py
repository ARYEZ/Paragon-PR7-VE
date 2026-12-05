"""The Effects library (Resolve's, beside the media pool): TRANSITIONS, TITLES and GENERATORS as tiles. A title or a
generator is dragged onto a video track (TITLE_MIME carries its kind) or double-clicked to land at the playhead; the
dissolve is double-clicked to go on the selected cut (Ctrl+T). A tile's picture is the title itself, drawn by
titles.render, so what you see is what lands on the timeline."""
from __future__ import annotations

from PySide6.QtCore import QAbstractListModel, QMimeData, QModelIndex, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QListView, QPushButton, QStyle, QStyledItemDelegate,
                               QVBoxLayout, QWidget)

from . import theme, titles
from .project import TITLE, TITLE_NAMES, Project
from .timeline_view import TITLE_MIME, font

TABS = {"TRANSITIONS": ["dissolve"],
        "TITLES": ["text", "scroll", "lower_left", "lower_middle", "lower_right", "card"],
        "GENERATORS": ["solid"]}
NAMES = {**TITLE_NAMES, "dissolve": "Cross dissolve"}
HINTS = {"TRANSITIONS": "SELECT A CUT, THEN DOUBLE-CLICK (CTRL+T)",
         "TITLES": "DRAG A TITLE ONTO THE TIMELINE",
         "GENERATORS": "DRAG A GENERATOR ONTO THE TIMELINE"}
TILE = (120, 68)


def preset_values(kind: str) -> dict:
    """A kind's values as a new title has them (a 1920 x 1080 project's)."""
    return {**TITLE, **Project(1920, 1080).title_preset(kind)}


def preview(kind: str, size=TILE) -> QImage:
    """The tile's picture: the title over the family's dim gradient (or the dissolve's two crossing frames)."""
    w, h = size
    img = QImage(w * 2, h * 2, QImage.Format.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r = QRectF(0, 0, w * 2, h * 2)
    p.fillRect(r, theme.family_gradient(0, 0, r.right(), r.bottom(), brightness=theme.DIM))
    if kind == "dissolve":
        a = QRectF(r.width() * 0.16, r.height() * 0.24, r.width() * 0.42, r.height() * 0.52)
        p.setPen(QPen(QColor("#FFFFFF"), 3))
        p.setBrush(QColor(255, 255, 255, 50))
        p.drawRoundedRect(a, 6, 6)
        p.drawRoundedRect(a.translated(r.width() * 0.26, 0), 6, 6)
    else:
        v = preset_values(kind)
        if kind == "scroll":
            v = dict(v, scroll=False)                # a still of the credits, centred
        p.drawImage(r, titles.render(v, w * 2, h * 2, 1920, 1080))
    p.end()
    return img


class EffectsModel(QAbstractListModel):
    def __init__(self):
        super().__init__()
        self.kinds: list[str] = []
        self.pictures: dict[str, QImage] = {}

    def set_kinds(self, kinds):
        self.beginResetModel()
        self.kinds = list(kinds)
        self.endResetModel()

    def picture(self, kind: str) -> QImage:
        if kind not in self.pictures:
            self.pictures[kind] = preview(kind)
        return self.pictures[kind]

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.kinds)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        kind = self.kinds[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return NAMES[kind]
        if role == Qt.ItemDataRole.UserRole:
            return kind
        return None

    def flags(self, index):
        f = super().flags(index)
        if index.isValid() and self.kinds[index.row()] != "dissolve":
            f |= Qt.ItemFlag.ItemIsDragEnabled
        return f

    def mimeTypes(self):
        return [TITLE_MIME]

    def mimeData(self, indexes):
        md = QMimeData()
        if indexes:
            md.setData(TITLE_MIME, self.kinds[indexes[0].row()].encode())
        return md

    def supportedDragActions(self):
        return Qt.DropAction.CopyAction


class TileDelegate(QStyledItemDelegate):
    def __init__(self, model: EffectsModel):
        super().__init__()
        self.model = model

    def sizeHint(self, option, index):
        return QSize(TILE[0] + 10, TILE[1] + 28)

    def paint(self, p, option, index):
        kind = index.data(Qt.ItemDataRole.UserRole)
        o = option.rect
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(o.left() + 4, o.top() + 4, TILE[0], TILE[1])
        path = QPainterPath()
        path.addRoundedRect(r, 5, 5)
        p.setClipPath(path)
        p.drawImage(r, self.model.picture(kind))
        p.setClipping(False)
        if option.state & QStyle.StateFlag.State_Selected:
            p.setPen(QPen(theme.family_gradient(r.left(), 0, r.right(), 0), 2.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r, 5, 5)
        p.setPen(QColor(theme.TEXT))
        p.setFont(font(10, True))
        name = p.fontMetrics().elidedText(NAMES[kind].upper(), Qt.TextElideMode.ElideRight, int(r.width()))
        p.drawText(QRectF(r.left(), r.bottom() + 4, r.width(), 18),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)
        p.restore()


class EffectsLibrary(QWidget):
    place = Signal(str)            # double-clicked title / generator: at the playhead
    dissolve = Signal()            # double-clicked dissolve: on the selected cut

    def __init__(self):
        super().__init__()
        self.tab = "TITLES"
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search effects")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _t: self.refresh())
        v.addWidget(self.search)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.tab_keys = {}
        for name in TABS:
            k = QPushButton(name)
            k.setObjectName("bin")
            k.setCheckable(True)
            k.setCursor(Qt.CursorShape.PointingHandCursor)
            k.clicked.connect(lambda _=False, n=name: self.show_tab(n))
            row.addWidget(k)
            self.tab_keys[name] = k
        row.addStretch(1)
        v.addLayout(row)
        self.model = EffectsModel()
        self.view = QListView()
        self.view.setViewMode(QListView.ViewMode.IconMode)
        self.view.setResizeMode(QListView.ResizeMode.Adjust)
        self.view.setMovement(QListView.Movement.Static)
        self.view.setUniformItemSizes(True)
        self.view.setDragEnabled(True)
        self.view.setDragDropMode(QListView.DragDropMode.DragOnly)
        self.view.setModel(self.model)
        self.view.setItemDelegate(TileDelegate(self.model))
        self.view.doubleClicked.connect(lambda i: self.activate(i.data(Qt.ItemDataRole.UserRole)))
        v.addWidget(self.view, 1)
        self.hint = QLabel("")
        self.hint.setProperty("role", "dim")
        v.addWidget(self.hint)
        self.show_tab("TITLES")

    def show_tab(self, name: str):
        self.tab = name
        for n, k in self.tab_keys.items():
            k.setChecked(n == name)
        self.refresh()

    def refresh(self):
        words = self.search.text().casefold().split()
        if words:        # a search looks through every tab (Resolve's)
            kinds = [k for ks in TABS.values() for k in ks if all(w in NAMES[k].casefold() for w in words)]
        else:
            kinds = TABS[self.tab]
        self.model.set_kinds(kinds)
        self.hint.setText(HINTS[self.tab] if not words else f"{len(kinds)} FOUND")

    def shown(self) -> list[str]:
        return list(self.model.kinds)

    def activate(self, kind: str):
        if kind == "dissolve":
            self.dissolve.emit()
        else:
            self.place.emit(kind)

    def mime(self, kind: str) -> QMimeData:
        """What dragging the tile carries (tests drop it themselves)."""
        return self.model.mimeData([self.model.index(self.model.kinds.index(kind))])


