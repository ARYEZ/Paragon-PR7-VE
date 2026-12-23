"""The media pool: imported files as thumbnails in bins, dragged onto the timeline (MEDIA_MIME carries the media id),
double-clicked to open in the source viewer (compound clips and timelines: in the timeline). Thumbnails and the audio peaks the timeline draws are read on a
worker thread with an engine of their own (MLT producers aren't shared between threads)."""
from __future__ import annotations

import os

import array
import threading

from PySide6.QtCore import QAbstractListModel, QEvent, QMimeData, QModelIndex, QObject, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QHBoxLayout, QLineEdit, QListView, QPushButton, QStyle, QStyledItemDelegate,
                               QVBoxLayout, QWidget)

from . import imgseq
from . import markers, metadata, mlt, poolclean, powerbins, settings, smartbins, theme, widgets
from .player import to_image
from .timeline_view import MEDIA_MIME, font, timecode

THUMB = (240, 135)
# Resolve's media pool thumbnail size: the tile scaled (the picture is read at THUMB whatever the size)
THUMB_SIZES = {"small": 0.75, "medium": 1.0, "large": 1.5, "larger": 2.0}
TILE_W, BAND_H, NAME_H = 138, 72, 32       # a medium tile: its width, the picture band, the name under it


def tile(size: str) -> tuple[int, int, int]:
    """(width, height, picture band) of a thumbnail tile at `size` (unknown sizes are medium)."""
    k = THUMB_SIZES.get(size, 1.0)
    band = round(BAND_H * k)
    return round(TILE_W * k), band + NAME_H, band


def step_size(size: str, step: int) -> str:
    """The next size up (step > 0) or down; the ends stay."""
    order = list(THUMB_SIZES)
    i = order.index(size) if size in order else 1
    return order[max(0, min(len(order) - 1, i + (1 if step > 0 else -1)))]
SCRUB = (120, 68)          # hover scrub frames: half a thumbnail (they're drawn at the thumbnail's size)
SCRUB_FRAMES = 16          # how many, evenly spread over the file

# Resolve's list view: (column, heading, width in px; 0 = what's left)
COLUMNS = (("name", "CLIP NAME", 0), ("start_tc", "START TC", 84), ("duration", "DURATION", 84),
           ("resolution", "RESOLUTION", 92),
           ("type", "TYPE", 74), ("usage", "USAGE", 58), ("scene", "SCENE", 56), ("shot", "SHOT", 50), ("take", "TAKE", 48),
           ("keywords", "KEYWORDS", 120),
           # more of Resolve's list columns, off until chosen from the header's right-click menu
           ("end_tc", "END TC", 84), ("frames", "FRAMES", 64), ("file_name", "FILE NAME", 140),
           ("file_path", "FILE PATH", 200), ("size", "SIZE", 70), ("modified", "DATE MODIFIED", 120),
           ("audio_class", "AUDIO TYPE", 84))
SHOWN = ("name", "start_tc", "duration", "resolution", "type", "usage", "scene", "shot", "take", "keywords")


def shown_columns(text: str | None) -> tuple:
    """The `pool_columns` setting (keys, comma separated) as the columns to show, in COLUMNS' order; the name always,
    unknown keys dropped; empty / missing = SHOWN."""
    keys = {k.strip() for k in (text or "").split(",") if k.strip()} or set(SHOWN)
    return tuple(c for c in COLUMNS if c[0] == "name" or c[0] in keys)


def file_info(m) -> os.stat_result | None:
    if m.kind not in ("file", "subclip") or not m.path:
        return None
    try:
        return os.stat(m.path)
    except OSError:
        return None


def size_text(n: int) -> str:
    """Bytes in Resolve's units (decimal): 900 B, 12.3 KB, 4.56 MB, 1.23 GB."""
    for unit, k in (("GB", 1e9), ("MB", 1e6), ("KB", 1e3)):
        if n >= k:
            v = n / k
            return f"{v:.3g} {unit}" if v < 100 else f"{v:.0f} {unit}"
    return f"{n} B"
ROW_H = 24
NAME_MIN = 140


def column_text(m, column: str, fps: float, usage: dict | None = None) -> str:
    if column == "usage":                                  # Resolve's Usage: clips using it in the project
        return str((usage or {}).get(m.id, 0))
    if column == "name":
        return m.name
    if column == "audio_class":                            # Resolve 20's audio classification (audioclass.py)
        return {"dialogue": "Dialogue", "music": "Music", "effects": "Effects"}.get(m.meta.get("audio_class", ""), "")
    if column == "duration":
        return "" if m.still else timecode(m.frames, fps)
    if column == "start_tc":
        return timecode(m.tc, fps) if getattr(m, "tc", -1) >= 0 else ""
    if column == "end_tc":                                 # the last frame's timecode (Resolve's End TC)
        return timecode(m.tc + m.frames - 1, fps) if getattr(m, "tc", -1) >= 0 and not m.still else ""
    if column == "frames":
        return "" if m.still else str(m.frames)
    if column in ("file_name", "file_path"):
        if m.kind not in ("file", "subclip") or not m.path:
            return ""
        return os.path.basename(m.path) if column == "file_name" else os.path.dirname(m.path)
    if column in ("size", "modified"):
        st = file_info(m)
        if st is None:
            return ""
        if column == "size":
            return size_text(st.st_size)
        import time
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime))
    if column == "resolution":
        return f"{m.width} × {m.height}" if m.width and m.height else ""
    if column == "type":
        return smartbins.TYPES.get(smartbins.kind_of(m), "").upper()
    return str(metadata.get(m, column) or "")


def sort_value(m, column: str, usage: dict | None = None):
    """What a column sorts by: numbers as numbers, words without case, natural order for names ("clip 2" < "clip 10")."""
    import re
    if column == "duration":
        return (m.still, m.frames)
    if column == "start_tc":
        return getattr(m, "tc", -1)
    if column == "usage":
        return (usage or {}).get(m.id, 0)
    if column == "frames":
        return (m.still, m.frames)
    if column == "end_tc":
        return getattr(m, "tc", -1) + m.frames if getattr(m, "tc", -1) >= 0 else -1
    if column in ("size", "modified"):
        st = file_info(m)
        return -1 if st is None else st.st_size if column == "size" else st.st_mtime
    if column == "resolution":
        return (m.width * m.height, m.width)
    text = column_text(m, column, 25).casefold()
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", text)]


def search_matches(m, text: str) -> bool:
    """The pool's search: every word somewhere in the name, the file's name or the clip metadata."""
    hay = " ".join([m.name, os.path.basename(m.path or "")] + [str(v) for k, v in m.meta.items()
                                                               if k != "good_take"]).casefold()
    return all(w in hay for w in text.casefold().split())


def scrub_frame(i: int, n: int, length: int) -> int:
    """The file frame shown for hover scrub picture i of n: the middle of its share of the file."""
    return min(length - 1, int((i + 0.5) * length / n))


def scrub_index(fraction: float, n: int) -> int:
    """Which of n hover scrub pictures a pointer `fraction` (0..1) across the thumbnail shows."""
    return max(0, min(n - 1, int(fraction * n)))


class Analyser(QObject):
    """Reads each media file once on a thread: a thumbnail (a frame a tenth of the way in) and, for sound, one peak
    per frame (0..1). `sync = True` does it inline (tests)."""

    done = Signal(str, QImage, list, list)

    def __init__(self, width: int, height: int, fps: tuple):
        super().__init__()
        self.size, self.fps = (width, height), fps
        self.sync = False
        self.thumbs: dict[str, QImage] = {}
        self.peaks: dict[str, list] = {}
        self.strips: dict[str, list] = {}           # Live Media Preview: SCRUB_FRAMES pictures across each video file
        self.posters: dict[str, int] = {}           # the poster frame each thumbnail was read for (-1 = auto)
        self.done.connect(self._store, Qt.ConnectionType.QueuedConnection)
        self._lock = threading.Lock()

    def add(self, media):
        self.posters[media.id] = getattr(media, "poster", -1)
        if self.sync:
            self._store(media.id, *self._read(media))
            return
        threading.Thread(target=lambda: self.done.emit(media.id, *self._read(media)), daemon=True,
                         name="pr7ve-analyse").start()

    def _read(self, media) -> tuple[QImage, list, list]:
        with self._lock:                           # one engine at a time: MLT's factory isn't built for crowds
            eng = mlt.Engine(*self.size, self.fps)
            try:
                img, peaks, strip = QImage(), [], []
                if media.video:
                    p = eng.media(imgseq.open_path(media, eng.fps))
                    at = 0 if media.still else min(p.length - 1, p.length // 10)
                    if not media.still and getattr(media, "poster", -1) >= 0:      # Set Poster Frame
                        at = min(p.length - 1, media.poster)
                    img = to_image(p.picture(at, *THUMB))
                    if not media.still and p.length > 1:
                        n = min(SCRUB_FRAMES, p.length)
                        strip = [to_image(p.picture(scrub_frame(i, n, p.length), *SCRUB)) for i in range(n)]
                    p.close()
                if media.audio:
                    a = eng.media(media.path)
                    a["video_index"] = -1
                    for f in range(a.length):
                        s = a.sound(f, frequency=8000, channels=1)
                        data = array.array("h", s.s16)
                        peaks.append(max((abs(x) for x in data), default=0) / 32768)
                    a.close()
                return img, peaks, strip
            except OSError:
                return QImage(), [], []
            finally:
                eng.close()

    def _store(self, media_id: str, img: QImage, peaks: list, strip: list = ()):
        self.thumbs[media_id] = img
        if strip:
            self.strips[media_id] = list(strip)
        if peaks:
            self.peaks[media_id] = peaks
        self.changed(media_id)

    def changed(self, media_id: str):          # the window points this at its repaint
        pass


class PoolModel(QAbstractListModel):
    def __init__(self):
        super().__init__()
        self.items = []                         # Media, the shown bin's
        self.thumbs: dict = {}

    def set_items(self, items):
        self.beginResetModel()
        self.items = list(items)
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.items)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        m = self.items[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return m.name
        if role == Qt.ItemDataRole.UserRole:
            return m
        if role == Qt.ItemDataRole.ToolTipRole:
            about = metadata.describe(m)
            return f"{m.path}\n{about}" if about and m.path else (about or m.path)
        return None

    def flags(self, index):
        return super().flags(index) | Qt.ItemFlag.ItemIsDragEnabled

    def mimeTypes(self):
        return [MEDIA_MIME]

    def mimeData(self, indexes):
        md = QMimeData()
        if indexes:
            md.setData(MEDIA_MIME, self.items[indexes[0].row()].id.encode())
        return md

    def supportedDragActions(self):
        return Qt.DropAction.CopyAction


class ThumbDelegate(QStyledItemDelegate):
    """The mock-up's thumbnails: the picture in a rounded frame, the length on it, the name under it."""

    def __init__(self, pool):
        super().__init__()
        self.pool = pool

    def sizeHint(self, option, index):
        w, h, _ = tile(self.pool.thumb_size)
        return QSize(w, h)

    def paint(self, p, option, index):
        m = index.data(Qt.ItemDataRole.UserRole)
        o = option.rect
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        band = tile(self.pool.thumb_size)[2]
        r = QRectF(o.left() + 3, o.top() + 3, o.width() - 6, band)
        path = QPainterPath()
        path.addRoundedRect(r, 5, 5)
        p.setClipPath(path)
        img = self.pool.analyser.thumbs.get(m.id) if self.pool.analyser else None
        hover = self.pool.hover if self.pool.hover_scrub else None
        strip = self.pool.analyser.strips.get(m.id) if self.pool.analyser and hover and hover[0] == m.id else None
        if strip:                                             # Live Media Preview: the frame under the pointer
            p.drawImage(r, strip[scrub_index(hover[1], len(strip))])
            x = r.left() + r.width() * max(0.0, min(1.0, hover[1]))
            p.fillRect(QRectF(x - 1, r.top(), 2, r.height()), theme.family_gradient(0, r.top(), 0, r.bottom()))
        elif img is not None and not img.isNull():
            p.drawImage(r, img)
        elif m.video:
            p.fillRect(r, theme.family_gradient(r.left(), r.top(), r.right(), r.bottom(), brightness=theme.DIM))
        else:
            p.fillRect(r, QColor("#2E1A1C"))
            widgets.draw_icon(p, "volume", QRectF(r.center().x() - 14, r.center().y() - 14, 28, 28),
                              QColor("#F4B49A"), 1.6)
        p.setClipping(False)
        if m.color in markers.COLORS:                          # Resolve's Clip Color: a band under the picture
            p.fillRect(QRectF(r.left() + 3, r.bottom() - 4, r.width() - 6, 4), QColor(markers.COLORS[m.color]))
        if option.state & QStyle.StateFlag.State_Selected:
            p.setPen(QPen(theme.family_gradient(r.left(), 0, r.right(), 0), 2.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r, 5, 5)
        self._proxy_badge(p, m, r)
        if m.kind == "file" and m.id in self.pool.offline:   # Resolve's red "Media Offline"
            p.setFont(font(9, True))
            word = "MEDIA OFFLINE"
            badge = QRectF(r.left() + 4, r.top() + 4, p.fontMetrics().horizontalAdvance(word) + 10, 15)
            p.fillRect(badge, QColor("#B8122E"))
            p.setPen(QColor(255, 255, 255))
            p.drawText(badge, Qt.AlignmentFlag.AlignCenter, word)
        if m.kind in ("compound", "timeline", "multicam", "subclip"):   # what it is (no file of its own)
            p.setFont(font(9, True))
            word = m.kind.upper()
            if m.kind == "timeline" and self.pool.project is not None and m.id == self.pool.project.timeline:
                word = "TIMELINE · OPEN"
            badge = QRectF(r.left() + 4, r.top() + 4, p.fontMetrics().horizontalAdvance(word) + 10, 15)
            p.fillRect(badge, QColor(0, 0, 0, 150))
            p.setPen(QColor(255, 255, 255))
            p.drawText(badge, Qt.AlignmentFlag.AlignCenter, word)
        if m.meta.get("good_take"):                         # clip metadata's Good Take: a star, top right
            star = QRectF(r.right() - 20, r.top() + 4, 16, 15)
            p.fillRect(star, theme.family_gradient(star.left(), 0, star.right(), 0))
            p.setPen(QColor(255, 255, 255))
            p.setFont(font(10, True))
            p.drawText(star, Qt.AlignmentFlag.AlignCenter, "★")
        if not m.still:
            p.setFont(font(10, True))
            badge = QRectF(r.right() - 58, r.bottom() - 18, 54, 15)
            p.fillRect(badge, QColor(0, 0, 0, 150))
            p.setPen(QColor(255, 255, 255))
            p.drawText(badge, Qt.AlignmentFlag.AlignCenter, timecode(m.frames, self.pool.fps)[3:])
        p.setPen(QColor(theme.TEXT))
        p.setFont(font(11))
        name = p.fontMetrics().elidedText(m.name, Qt.TextElideMode.ElideMiddle, o.width() - 6)
        p.drawText(QRectF(o.left() + 3, o.top() + band + 8, o.width() - 6, 20),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)
        p.restore()


    def _proxy_badge(self, p, m, r: QRectF):
        """The clip's proxy, top left: PROXY (linked), PROXY OFFLINE (linked, file gone), PROXY 42 % with a bar along
        the bottom (being made), PROXY · WAITING (queued)."""
        state, frac = self.pool.proxy_state(m) if self.pool.proxy_state else ("", 0.0)
        if not state:
            return
        text = {"linked": "PROXY", "offline": "PROXY OFFLINE", "waiting": "PROXY · WAITING",
                "making": f"PROXY {int(round(frac * 100))} %"}[state]
        p.setFont(font(9, True))
        w = p.fontMetrics().horizontalAdvance(text) + 10
        chip = QRectF(r.left() + 4, r.top() + 4, w, 14)
        p.setPen(Qt.PenStyle.NoPen)
        if state == "linked":
            p.setBrush(theme.family_gradient(chip.left(), 0, chip.right(), 0))
        else:
            p.setBrush(QColor(0, 0, 0, 170))
        p.drawRoundedRect(chip, 3, 3)
        p.setPen(QColor(255, 255, 255) if state != "offline" else QColor("#F4B49A"))
        p.drawText(chip, Qt.AlignmentFlag.AlignCenter, text)
        if state == "making":
            bar = QRectF(r.left(), r.bottom() - 3, r.width(), 3)
            p.fillRect(bar, QColor(0, 0, 0, 150))
            done = QRectF(bar.left(), bar.top(), bar.width() * frac, bar.height())
            p.fillRect(done, theme.family_gradient(done.left(), 0, bar.right(), 0))


class ListDelegate(QStyledItemDelegate):
    """Resolve's list view: one row per item, the columns of COLUMNS (widths from `column_rects`)."""

    def __init__(self, pool):
        super().__init__()
        self.pool = pool

    def sizeHint(self, option, index):
        return QSize(self.pool.view.viewport().width(), ROW_H)

    def paint(self, p, option, index):
        m = index.data(Qt.ItemDataRole.UserRole)
        o = option.rect
        p.save()
        if option.state & QStyle.StateFlag.State_Selected:
            p.fillRect(o, theme.family_gradient(o.left(), 0, o.right(), 0))
            ink = QColor(255, 255, 255)
        else:
            if index.row() % 2:
                p.fillRect(o, QColor(255, 255, 255, 8))
            ink = QColor(theme.TEXT)
        if m.color in markers.COLORS:                          # Resolve's Clip Color: a bar at the row's start
            p.fillRect(QRectF(o.left(), o.top() + 3, 4, o.height() - 6), QColor(markers.COLORS[m.color]))
        p.setFont(font(11))
        for (col, _head, _w), (x, w) in zip(self.pool.columns, self.pool.column_rects(o.width())):
            text = column_text(m, col, self.pool.fps, self.pool.usage)
            if col == "name":
                if m.meta.get("good_take"):
                    text = "★ " + text
                if m.kind == "file" and m.id in self.pool.offline:
                    text += "  · OFFLINE"
            p.setPen(ink if col == "name" or option.state & QStyle.StateFlag.State_Selected
                     else QColor(theme.TEXT_DIM))
            shown = p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(w) - 10)
            p.drawText(QRectF(o.left() + x + 6, o.top(), w - 8, o.height()),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, shown)
        p.restore()


class ListHeader(QWidget):
    """The list view's headings; a click sorts by that column (again: the other way round, a third time: off)."""

    def __init__(self, pool):
        super().__init__()
        self.pool = pool
        self.setFixedHeight(22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(theme.PANEL))
        p.setFont(font(9, True))
        col, desc = self.pool.sort_by or (None, False)
        for (key, head, _w), (x, w) in zip(self.pool.columns, self.pool.column_rects(self.width())):
            text = head + ((" ▼" if desc else " ▲") if key == col else "")
            p.setPen(QColor(theme.TEXT) if key == col else QColor(theme.TEXT_DIM))
            p.drawText(QRectF(x + 6, 0, w - 8, self.height()), Qt.AlignmentFlag.AlignVCenter, text)
        p.end()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.RightButton:
            self.pool.column_menu(e.globalPosition().toPoint())
            return
        for (key, _h, _w), (x, w) in zip(self.pool.columns, self.pool.column_rects(self.width())):
            if x <= e.position().x() < x + w:
                self.pool.click_column(key)
                return


class MediaPool(QWidget):
    append = Signal(str)          # double-clicked: the window shows it (source viewer, or opens a timeline)
    import_media = Signal()
    menu = Signal(object)         # right-click: the global QPoint (the window's proxy menu)
    smart_menu = Signal(str, object)   # right-click on a smart bin's button: its name, the global QPoint
    bin_menu = Signal(str, object)     # right-click on a plain bin's button (MASTER too): its name, the global QPoint
    power_menu = Signal(str, object)   # right-click on a power bin's button: its name, the global QPoint
    sized = Signal(str)                # the thumbnail size changed (Ctrl+wheel too): the window's menu follows

    def __init__(self, fps: float = 25):
        super().__init__()
        self.fps = fps
        self.project = None
        self.usage = {}                             # media id -> clips using it (the USAGE column)
        self.offline: set = set()                # media whose file is missing (MEDIA OFFLINE badge)
        self.hover_scrub = settings.get_bool("live_preview", True)   # Resolve's Live Media Preview (hover scrub)
        self.hover: tuple | None = None          # (media id, fraction across its thumbnail) under the pointer
        self.analyser: Analyser | None = None
        self.proxy_state = None       # media -> (state, fraction): the window's ProxyManager.pool_state
        self.bin = "MASTER"
        self.power: str | None = None   # the power bin shown (powerbins.py: outside the project), None = a project bin
        self.bin_keys: list[QPushButton] = []   # the bins row's buttons now (removed ones wait for deleteLater)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        self.mode = settings.get("pool_view", "thumbs")     # Resolve's thumbnail / list view, remembered
        self.columns = shown_columns(settings.get("pool_columns", ""))   # the list view's columns, remembered
        self.mode = self.mode if self.mode in ("thumbs", "list") else "thumbs"
        self.thumb_size = settings.get("pool_thumb_size", "medium")    # Resolve's pool slider, remembered
        self.thumb_size = self.thumb_size if self.thumb_size in THUMB_SIZES else "medium"
        self.sort_by: tuple | None = None        # (column, descending) or None = the pool's own order
        self.search_text = ""
        tools = self.tools = QHBoxLayout()     # the window puts its import key first
        tools.setSpacing(6)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search clips, keywords, scene ...")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.set_search)
        tools.addWidget(self.search, 1)
        self.mode_keys = {}
        for mode, label, tip in (("thumbs", "▦", "Thumbnail view"), ("list", "☰", "List view")):
            k = QPushButton(label)
            k.setObjectName("bin")
            k.setToolTip(tip)
            k.setCheckable(True)
            k.setFixedWidth(30)
            k.clicked.connect(lambda _=False, m=mode: self.set_mode(m))
            tools.addWidget(k)
            self.mode_keys[mode] = k
        v.addLayout(tools)
        self.bins_row = QHBoxLayout()
        self.bins_row.setSpacing(6)
        v.addLayout(self.bins_row)
        self.header = ListHeader(self)
        v.addWidget(self.header)
        self.model = PoolModel()
        self.view = QListView()
        self.view.setViewMode(QListView.ViewMode.IconMode)
        self.view.setResizeMode(QListView.ResizeMode.Adjust)
        self.view.setMovement(QListView.Movement.Static)
        self.view.setSpacing(2)
        self.view.setUniformItemSizes(True)
        self.view.setDragEnabled(True)
        self.view.setDragDropMode(QListView.DragDropMode.DragOnly)
        self.view.setSelectionMode(QListView.SelectionMode.ExtendedSelection)
        self.view.setModel(self.model)
        self.thumb_delegate, self.list_delegate = ThumbDelegate(self), ListDelegate(self)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self._menu)
        self.view.doubleClicked.connect(lambda i: self.append.emit(i.data(Qt.ItemDataRole.UserRole).id))
        self.view.setMouseTracking(True)
        self.view.viewport().installEventFilter(self)
        v.addWidget(self.view, 1)
        self.set_mode(self.mode, save=False)

    # ------------------------------------------------------------------ Live Media Preview (hover scrub)
    def eventFilter(self, obj, e):
        if obj is self.view.viewport():
            t = e.type()
            if (t == QEvent.Type.Wheel and self.mode == "thumbs"
                    and e.modifiers() & Qt.KeyboardModifier.ControlModifier):
                dy = e.angleDelta().y()
                if dy:
                    self.set_thumb_size(step_size(self.thumb_size, dy))
                return True                                   # Ctrl+wheel sizes, never scrolls
            if t == QEvent.Type.MouseMove and not e.buttons():
                self.scrub_at(e.position())
            elif t in (QEvent.Type.Leave, QEvent.Type.MouseButtonPress):
                self.scrub_at(None)
        return super().eventFilter(obj, e)

    def scrub_at(self, pos):
        """The pointer at `pos` on the view (None: gone): over a video thumbnail, which picture of the file it shows
        (Resolve's Live Media Preview scrubs a clip by moving across its thumbnail)."""
        old = self.hover
        self.hover = None
        if pos is not None and self.hover_scrub and self.mode == "thumbs":
            index = self.view.indexAt(pos.toPoint())
            if index.isValid():
                m = index.data(Qt.ItemDataRole.UserRole)
                o = self.view.visualRect(index)
                left, width = o.left() + 3, o.width() - 6
                band = tile(self.thumb_size)[2]
                if m is not None and m.video and not m.still and o.top() + 3 <= pos.y() <= o.top() + 3 + band \
                        and width > 0:
                    self.hover = (m.id, max(0.0, min(1.0, (pos.x() - left) / width)))
        if self.hover != old:
            self.view.viewport().update()

    def set_thumb_size(self, size: str, save: bool = True):
        """Resolve's media pool thumbnail size (THUMB_SIZES): every tile grows or shrinks; remembered."""
        if size not in THUMB_SIZES:
            return
        changed = size != self.thumb_size
        self.thumb_size = size
        if save:
            settings.set("pool_thumb_size", size)
        self.view.setUniformItemSizes(False)        # QListView keeps the first tile's size while sizes are uniform
        self.view.setUniformItemSizes(True)
        self.view.scheduleDelayedItemsLayout()
        self.view.viewport().update()
        if changed:
            self.sized.emit(size)

    def set_hover_scrub(self, on: bool):
        self.hover_scrub = bool(on)
        settings.set("live_preview", "1" if on else "0")
        if not on:
            self.scrub_at(None)

    # ------------------------------------------------------------------ list view, sort, search (Resolve's pool header)
    def set_mode(self, mode: str, save: bool = True):
        self.mode = mode
        lst = mode == "list"
        self.view.setViewMode(QListView.ViewMode.ListMode if lst else QListView.ViewMode.IconMode)
        self.view.setSpacing(0 if lst else 2)
        self.view.setItemDelegate(self.list_delegate if lst else self.thumb_delegate)
        self.view.setMovement(QListView.Movement.Static)
        self.view.setDragEnabled(True)
        self.header.setVisible(lst)
        for k, b in self.mode_keys.items():
            b.setChecked(k == mode)
        if save:
            settings.set("pool_view", mode)
        self.view.scheduleDelayedItemsLayout()
        self.view.viewport().update()

    def column_rects(self, width: float) -> list:
        """(x, width) per column of COLUMNS that fits: the name column keeps NAME_MIN at least, the other columns
        come in order while there's room (a narrow pool shows fewer), and the name column takes what's left."""
        cols = self.columns
        n, used = 1, NAME_MIN
        while n < len(cols) and used + cols[n][2] <= width:
            used += cols[n][2]
            n += 1
        out, x = [], 0.0
        for i, (_c, _h, w) in enumerate(cols[:n]):
            w = w or max(NAME_MIN, width - (used - NAME_MIN))
            out.append((x, w))
            x += w
        return out

    def set_column(self, column: str, on: bool):
        """Show or hide a list column (the header's right-click menu); the name always shows. Sorting by a column
        that goes stops."""
        keys = [c[0] for c in self.columns]
        if column == "name" or column not in [c[0] for c in COLUMNS] or (column in keys) == on:
            return
        keys = keys + [column] if on else [k for k in keys if k != column]
        self.columns = shown_columns(",".join(keys))
        settings.set("pool_columns", ",".join(c[0] for c in self.columns))
        if not on and self.sort_by and self.sort_by[0] == column:
            self.sort_by = None
            self.refresh()
        self.header.update()
        self.view.viewport().update()

    def column_menu(self, pos):
        """The header's right-click: every column with a tick, as Resolve's column chooser."""
        from PySide6.QtWidgets import QMenu
        menu = QMenu(self)
        keys = {c[0] for c in self.columns}
        acts = {}
        for key, head, _w in COLUMNS[1:]:
            a = menu.addAction(head)
            a.setCheckable(True)
            a.setChecked(key in keys)
            acts[a] = key
        chosen = menu.exec(pos)
        if chosen in acts:
            self.set_column(acts[chosen], chosen.isChecked())

    def click_column(self, column: str):
        col, desc = self.sort_by or (None, False)
        if col != column:
            self.sort_by = (column, False)
        elif not desc:
            self.sort_by = (column, True)
        else:
            self.sort_by = None                   # the third click: the pool's own order again
        self.header.update()
        self._refill()

    def set_search(self, text: str):
        self.search_text = text.strip()
        self._refill()

    def _refill(self):
        chosen = {m.id for m in self.selected()}
        self.model.set_items(self._shown())
        sm = self.view.selectionModel()
        for i, m in enumerate(self.model.items):  # the choice survives a sort or a search that keeps the item
            if m.id in chosen:
                sm.select(self.model.index(i), sm.SelectionFlag.Select)

    def set_project(self, project):
        self.project = project
        self.usage = poolclean.usage(project)
        self.offline = {m.id for m in project.files() if not os.path.exists(m.path)}
        self.fps = project.rate
        if self.bin not in self._bin_names():
            self.bin = "MASTER"
        if self.power not in self._power_names():
            self.power = None
        self.refresh()

    def refresh(self):
        while self.bins_row.count():
            w = self.bins_row.takeAt(0).widget()
            if w:
                w.hide()                          # gone now: deleteLater waits for the event loop
                w.deleteLater()
        self.bin_keys = []
        for b in self._bin_names():
            sb = smartbins.find(self.project, b)
            k = QPushButton(b.upper())
            k.setProperty("bin_name", b)
            k.setObjectName("smartbin" if sb else "bin")     # outlined: it fills itself
            k.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            if sb:
                k.setToolTip("SMART BIN · " + smartbins.describe(sb))
                k.customContextMenuRequested.connect(
                    lambda pos, b=b, k=k: self.smart_menu.emit(b, k.mapToGlobal(pos)))
            else:
                k.customContextMenuRequested.connect(
                    lambda pos, b=b, k=k: self.bin_menu.emit(b, k.mapToGlobal(pos)))
            k.setCheckable(True)
            k.setChecked(self.power is None and b == self.bin)
            k.setCursor(Qt.CursorShape.PointingHandCursor)
            k.clicked.connect(lambda _=False, b=b: self.show_bin(b))
            colour = self.project.bin_colors.get(b) if not sb else None
            if colour:                                       # Resolve's bin colour: a bar under the name
                from .markers import COLORS
                k.setProperty("bin_color", colour)
                k.setStyleSheet(f"QPushButton {{ border-bottom: 3px solid {COLORS[colour]}; }}")
            self.bins_row.addWidget(k)
            self.bin_keys.append(k)
        for b in self._power_names():               # Resolve lists power bins apart: these are in every project
            k = QPushButton(b.upper())
            k.setProperty("power_name", b)
            k.setObjectName("powerbin")
            k.setToolTip("POWER BIN · in every project")
            k.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            k.customContextMenuRequested.connect(lambda pos, b=b, k=k: self.power_menu.emit(b, k.mapToGlobal(pos)))
            k.setCheckable(True)
            k.setChecked(b == self.power)
            k.setCursor(Qt.CursorShape.PointingHandCursor)
            k.clicked.connect(lambda _=False, b=b: self.show_power(b))
            self.bins_row.addWidget(k)
            self.bin_keys.append(k)
        self.bins_row.addStretch(1)
        self.model.set_items(self._shown())
        self._analyse_power()

    def _bin_names(self) -> list[str]:
        """The bins row: the bins, then the smart bins."""
        return list(self.project.bins) + [s["name"] for s in self.project.smart_bins]

    def _power_names(self) -> list[str]:
        return powerbins.Store().names()

    def _keys_wanted(self) -> list:
        """What the bins row should hold: (kind, name, tooltip) per button."""
        return ([("bin", b, self.project.bin_colors.get(b, "")) for b in self.project.bins]
                + [("smart", s["name"], "SMART BIN · " + smartbins.describe(s)) for s in self.project.smart_bins]
                + [("power", b, "") for b in self._power_names()])

    def _keys_shown(self) -> list:
        out = []
        for k in self.bin_keys:
            if k.objectName() == "powerbin":
                out.append(("power", k.property("power_name"), ""))
            elif k.objectName() == "smartbin":
                out.append(("smart", k.property("bin_name"), k.toolTip()))
            else:
                out.append(("bin", k.property("bin_name"), k.property("bin_color") or ""))
        return out

    def smart(self) -> dict | None:
        """The smart bin shown, None when a plain bin (or a power bin) is."""
        if self.project is None or self.power is not None:
            return None
        return smartbins.find(self.project, self.bin)

    def _analyse_power(self):
        """A power bin's thumbnails: its files aren't the project's, so the analyser hasn't seen them yet."""
        if self.power is None or self.analyser is None:
            return
        for m in self.model.items:
            if m.id not in self.analyser.thumbs:
                self.analyser.thumbs[m.id] = QImage()          # asked once
                self.analyser.add(m)

    def _shown(self) -> list:
        if self.power is not None:
            items = powerbins.Store().items(self.power, self.project.rate)
        elif (sb := self.smart()) is not None:
            items = smartbins.items(self.project, sb)
        else:
            items = [m for m in self.project.pool_items() if self.bin == "MASTER" or m.bin == self.bin]
        if self.search_text:
            items = [m for m in items if search_matches(m, self.search_text)]
        if self.sort_by:
            col, desc = self.sort_by
            items = sorted(items, key=lambda m: sort_value(m, col, self.usage), reverse=desc)
        return items

    def follow(self, project):
        """After an edit or Undo: the project's media again, refilled only when what's shown changed (a refill loses
        the pool's selection, which F9 ... F12 use)."""
        self.project = project
        self.usage = poolclean.usage(project)
        self.offline = {m.id for m in project.files() if not os.path.exists(m.path)}
        if self.bin not in self._bin_names():
            self.bin = "MASTER"
        if self.power is not None and self.power not in self._power_names():
            self.power = None
        if self._keys_wanted() != self._keys_shown():
            self.refresh()                        # other bins (Undo, a smart or power bin made, changed, gone)
            return
        shown = self._shown()
        if [m.id for m in shown] != [m.id for m in self.model.items]:
            self.model.set_items(shown)           # the list only: the bins row stays
        else:                                     # the same items (a length or a name changed): the selection stays
            self.model.items = shown
            if shown:
                self.model.dataChanged.emit(self.model.index(0), self.model.index(len(shown) - 1))

    def show_bin(self, name: str):
        self.bin, self.power = name, None
        self.refresh()

    def show_power(self, name: str):
        self.power = name
        self.refresh()

    def _menu(self, pos):
        i = self.view.indexAt(pos)
        if i.isValid() and not self.view.selectionModel().isSelected(i):
            self.view.selectionModel().select(i, self.view.selectionModel().SelectionFlag.ClearAndSelect)
        if self.selected():
            self.menu.emit(self.view.viewport().mapToGlobal(pos))

    def reveal(self, media_ids) -> bool:
        """Resolve's Find in Media Pool: show the bin holding these media (MASTER when they're in different bins and
        the one on show doesn't hold them all), choose them and scroll to the first. False when none is in the pool."""
        items = {m.id: m for m in self.project.pool_items()}
        want = [i for i in dict.fromkeys(media_ids) if i in items]
        if not want:
            return False
        bins = {items[i].bin for i in want}
        own = bins.pop() if len(bins) == 1 else None
        if own in self.project.bins:                # Resolve opens the bin the media lives in
            self.show_bin(own)
        elif self.power is not None or not set(want) <= {m.id for m in self._shown()}:
            self.show_bin("MASTER")
        rows = [r for r, m in enumerate(self.model.items) if m.id in want]
        sel = self.view.selectionModel()
        sel.clearSelection()
        for r in rows:
            sel.select(self.model.index(r), sel.SelectionFlag.Select)
        if rows:                                    # the view's setCurrentIndex would clear all but this one
            sel.setCurrentIndex(self.model.index(rows[0]), sel.SelectionFlag.NoUpdate)
            self.view.scrollTo(self.model.index(rows[0]))
        return bool(rows)

    def selected(self) -> list:
        return [i.data(Qt.ItemDataRole.UserRole) for i in self.view.selectedIndexes()]
