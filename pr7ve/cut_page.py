"""The CUT page (Resolve's Cut page, Shift+3): the media pool and the viewer side by side, the quick edit keys
(SMART INSERT, APPEND, RIPPLE OVERWRITE, CLOSE UP, PLACE ON TOP), and Resolve's two-level timeline: the upper one
always shows the whole timeline, the lower one is zoomed in around the playhead and keeps it in the middle. Both are
the EDIT page's timeline: the same clips, selection, Undo; every edit goes through the window's `edit`."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .timeline_view import RULER, TimelineView

DETAIL_PPF = 6.0               # the lower timeline's pixels per frame (Resolve's is zoomed in this far)
OVERVIEW_H = 150               # the upper timeline's height in pixels
KEYS = (("tape", "SOURCE TAPE", "Every clip in the bin end to end in the viewer: scrub the whole shoot"),
        ("review", "FAST REVIEW", "Play the clip through faster the longer it is (In to Out when marked)"),
        ("smart", "SMART INSERT", "Insert at the edit nearest the playhead"),
        ("append", "APPEND", "Put the source clip at the end of the timeline (Shift+F12)"),
        ("ripple", "RIPPLE OVERWRITE", "Replace the clip under the playhead, the timeline moves (Shift+F10)"),
        ("closeup", "CLOSE UP", "Over the clip under the playhead, zoomed in"),
        ("top", "PLACE ON TOP", "On the track above, at the playhead (F12)"),
        ("source", "SOURCE OVERWRITE", "On a free track above, lined up by the files' timecode"))


class CutTimeline(TimelineView):
    """One of the CUT page's two timelines: `kind` "overview" fits the whole timeline in its width; "detail" stays at
    DETAIL_PPF with the playhead in the middle. Selection is the EDIT timeline's, as the AUDIO page's."""

    def __init__(self, kind: str, edit, peaks):
        self.kind = kind
        self.edit_tl = None
        super().__init__(edit, peaks=peaks)
        if kind == "detail":
            self.ppf = DETAIL_PPF
        self.setMinimumHeight(RULER + 60)

    @property
    def selected(self):
        tl = getattr(self, "edit_tl", None)
        return tl.selected if tl is not None else self.__dict__.setdefault("_own_selection", set())

    @selected.setter
    def selected(self, value):
        tl = getattr(self, "edit_tl", None)
        if tl is not None:
            tl.selected = value
            tl.update()
        else:
            self.__dict__["_own_selection"] = value

    def set_project(self, project):
        super().set_project(project)
        if self.kind == "overview":
            self.fit()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.kind == "overview":
            self.fit()
        else:
            self.centre(self.playhead)

    def fit(self):
        if self.project is not None:
            self.ppf = max(0.01, (self.width() - self.HEAD - 20) / max(25, self.project.length))
            self.first = 0
            self.update()

    def centre(self, frame: int):
        """The lower timeline: the playhead in the middle (as far as the timeline's start allows)."""
        self.playhead = frame
        self.first = max(0, frame - self.visible_frames() // 2)
        self.update()

    def follow(self, frame: int):
        if self.kind == "detail":
            self.centre(frame)
        else:
            self.playhead = frame
            self.update()

    def zoom(self, factor, around=None):
        if self.kind == "detail":                     # the lower one zooms, still centred
            self.ppf = max(0.5, min(40.0, self.ppf * factor))
            self.centre(self.playhead)


class CutPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.pool_slot = QVBoxLayout()               # the media pool moves here while the page shows (as the viewer)
        top.addLayout(self.pool_slot)
        right = QVBoxLayout()
        right.setSpacing(6)
        self.viewer_slot = QVBoxLayout()
        right.addLayout(self.viewer_slot, 1)
        keys = QHBoxLayout()
        keys.setSpacing(6)
        keys.addStretch(1)
        self.keys = {}
        for key, label, tip in KEYS:
            k = QPushButton(label)
            k.setObjectName("bin")
            k.setToolTip(tip)
            k.setCursor(Qt.CursorShape.PointingHandCursor)
            k.clicked.connect(lambda _=False, how=key: self.win.cut_edit(how))
            keys.addWidget(k)
            self.keys[key] = k
        keys.addStretch(1)
        right.addLayout(keys)
        top.addLayout(right, 1)
        v.addLayout(top, 11)
        frame = QFrame()
        frame.setObjectName("panel")
        tv = QVBoxLayout(frame)
        tv.setContentsMargins(10, 8, 10, 8)
        tv.setSpacing(4)
        self.title = QLabel("")
        self.title.setProperty("role", "field")
        tv.addWidget(self.title)
        peaks = lambda mid: win.analyser.peaks.get(mid)          # noqa: E731
        self.overview = CutTimeline("overview", win.edit, peaks)
        self.detail = CutTimeline("detail", win.edit, peaks)
        for tl in (self.overview, self.detail):
            tl.edit_tl = win.tl
            tl.seek.connect(win._timeline_seek)
            tl.selection_changed.connect(win._selection_changed)
        self.overview.setFixedHeight(OVERVIEW_H)
        tv.addWidget(self.overview)
        tv.addWidget(self.detail, 1)
        v.addWidget(frame, 9)

    def timelines(self):
        return (self.overview, self.detail)

    def rebuilt(self):
        from . import compound
        self.title.setText(" > ".join(compound.path(self.win.project)).upper())
        for tl in self.timelines():
            tl.set_project(self.win.project)
        self.detail.centre(self.win.tl.playhead)

    def shown(self, position: int):
        self.overview.follow(position)
        self.detail.follow(position)
