"""The Effects library (Resolve's, beside the media pool): TRANSITIONS, TITLES and GENERATORS as tiles. A title or a
generator is dragged onto a video track (TITLE_MIME carries its kind) or double-clicked to land at the playhead. A
transition is dragged onto a cut (TRANSITION_MIME) or double-clicked to go on the selected cut; ★ marks the standard
one (Ctrl+T). A title tile's picture is the title itself, drawn by titles.render, so what you see is what lands on the
timeline; a transition tile shows its own movement partway through (or a cross fade's two curves)."""
from __future__ import annotations

import math

from PySide6.QtCore import QAbstractListModel, QMimeData, QModelIndex, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QListView, QPushButton, QStyle, QStyledItemDelegate,
                               QVBoxLayout, QWidget)

from . import theme, titles, transitions
from .project import TITLE, TITLE_NAMES, Project
from .timeline_view import TITLE_MIME, TRANSITION_MIME, font

TRANSITION_KINDS = list(transitions.KINDS) + list(transitions.AUDIO_KINDS)
TABS = {"TRANSITIONS": TRANSITION_KINDS,
        "TITLES": ["text", "scroll", "lower_left", "lower_middle", "lower_right", "card"],
        "GENERATORS": ["solid"]}
NAMES = {**TITLE_NAMES, **transitions.KINDS, **transitions.AUDIO_KINDS}
HINTS = {"TRANSITIONS": "DRAG ONTO A CUT · ★ = CTRL+T",
         "TITLES": "DRAG A TITLE ONTO THE TIMELINE",
         "GENERATORS": "DRAG A GENERATOR ONTO THE TIMELINE"}
TILE = (120, 68)


def preset_values(kind: str) -> dict:
    """A kind's values as a new title has them (a 1920 x 1080 project's)."""
    return {**TITLE, **Project(1920, 1080).title_preset(kind)}


def shot(p: QPainter, r: QRectF, which: int):
    """A tile's stand-in shots: A dark with a pearl sun, B the family gradient with an onyx hill."""
    if which == 0:
        p.fillRect(r, QColor("#1A1214"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#F6EEEA"))
        p.drawEllipse(QPointF(r.left() + r.width() * 0.3, r.top() + r.height() * 0.42), r.height() * 0.18,
                      r.height() * 0.18)
    else:
        p.fillRect(r, theme.family_gradient(r.left(), r.top(), r.right(), r.bottom()))
        hill = QPainterPath()
        hill.moveTo(r.left(), r.bottom())
        hill.quadTo(r.center().x(), r.top() + r.height() * 0.35, r.right(), r.bottom())
        p.fillPath(hill, QColor("#1A1214"))


def transition_picture(p: QPainter, r: QRectF, kind: str, t: float):
    """Shot A giving way to shot B by `kind`, `t` of the way through (the mock-up's drawing)."""
    p.save()
    p.setClipRect(r)
    if kind in transitions.AUDIO_KINDS:          # two curves crossing: how loud each side is through the fade
        p.fillRect(r, QColor("#1A1214"))
        for side, colour in ((0, "#F4B49A"), (1, "#FF7A1A")):
            pts = [QPointF(r.left() + 10 + x / 40 * (r.width() - 20),
                           r.bottom() - 10 - transitions.gains(kind, x / 40)[side] * (r.height() - 20))
                   for x in range(41)]
            p.setPen(QPen(QColor(colour), 3))
            p.drawPolyline(pts)
    elif kind == "dissolve":
        shot(p, r, 0)
        p.setOpacity(t)
        shot(p, r, 1)
    elif kind == "dip":
        shot(p, r, 0 if t < 0.5 else 1)
        p.fillRect(r, QColor(0, 0, 0, int(255 * (1 - abs(t - 0.5) * 2))))
    elif kind == "push":
        shot(p, r.translated(-r.width() * t, 0), 0)
        shot(p, r.translated(r.width() * (1 - t), 0), 1)
    elif kind == "slide":
        shot(p, r, 0)
        shot(p, r.translated(r.width() * (1 - t), 0), 1)
    else:
        shot(p, r, 0)
        shape = QPainterPath()
        c = r.center()
        if kind == "edge":
            shape.addRect(QRectF(r.left(), r.top(), r.width() * t, r.height()))
        elif kind == "clock":
            rr = math.hypot(r.width(), r.height())
            shape.moveTo(c)
            shape.arcTo(QRectF(c.x() - rr, c.y() - rr, 2 * rr, 2 * rr), 90, -360 * t)
            shape.closeSubpath()
        elif kind == "iris":
            rr = math.hypot(r.width(), r.height()) / 2 * t
            shape.addEllipse(c, rr, rr)
        else:                                    # barn door
            w = r.width() * t
            shape.addRect(QRectF(c.x() - w / 2, r.top(), w, r.height()))
        p.setClipPath(shape, Qt.ClipOperation.IntersectClip)
        shot(p, r, 1)
    p.restore()


def preview(kind: str, size=TILE) -> QImage:
    """The tile's picture: the title over the family's dim gradient, or the transition partway through."""
    w, h = size
    img = QImage(w * 2, h * 2, QImage.Format.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r = QRectF(0, 0, w * 2, h * 2)
    p.fillRect(r, theme.family_gradient(0, 0, r.right(), r.bottom(), brightness=theme.DIM))
    if kind in TRANSITION_KINDS:
        transition_picture(p, r, kind, 0.3 if kind == "dip" else 0.45)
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
        self.standard = {"dissolve", transitions.AUDIO_DEFAULT}    # ★: what Ctrl+T puts on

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
        if index.isValid():
            f |= Qt.ItemFlag.ItemIsDragEnabled
        return f

    def mimeTypes(self):
        return [TITLE_MIME, TRANSITION_MIME]

    def mimeData(self, indexes):
        md = QMimeData()
        if indexes:
            kind = self.kinds[indexes[0].row()]
            md.setData(TRANSITION_MIME if kind in TRANSITION_KINDS else TITLE_MIME, kind.encode())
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
        star = kind in self.model.standard and kind in TRANSITION_KINDS
        room = int(r.width()) - (14 if star else 0)
        name = p.fontMetrics().elidedText(NAMES[kind].upper(), Qt.TextElideMode.ElideRight, room)
        p.drawText(QRectF(r.left(), r.bottom() + 4, r.width(), 18),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)
        if star:                                     # the standard transition (Ctrl+T)
            p.setPen(QColor("#FF7A1A"))
            p.drawText(QRectF(r.left(), r.bottom() + 4, r.width(), 18),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, "★")
        p.restore()


class EffectsLibrary(QWidget):
    place = Signal(str)            # double-clicked title / generator: at the playhead
    transition = Signal(str)       # double-clicked transition: on the selected cut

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

    def set_standard(self, video: str, audio: str):
        self.model.standard = {video, audio}
        self.view.viewport().update()

    def activate(self, kind: str):
        if kind in TRANSITION_KINDS:
            self.transition.emit(kind)
        else:
            self.place.emit(kind)

    def mime(self, kind: str) -> QMimeData:
        """What dragging the tile carries (tests drop it themselves)."""
        return self.model.mimeData([self.model.index(self.model.kinds.index(kind))])


