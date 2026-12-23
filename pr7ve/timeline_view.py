"""The EDIT page's timeline: ruler, track heads and clips, painted as in the mock-up, edited with the mouse as in
Resolve: click selects (with the linked clip while Linked selection is on), drag moves (overwriting where it lands),
dragging a clip's edge trims it, the blade tool cuts, the ruler moves the playhead. As PR7-S: RANGE (2) drags a
stretch of time over the tracks (Backspace empties it, Delete takes the time out), GLUE (4) joins a clip to the piece
cut from it after it (Alt: to every one after it). Snapping pulls drags to clip
edges, the playhead and markers within SNAP_PX.

Keyframes (Resolve's): a clip with keys shows a ◆ key at the right of its name bar; clicking it opens the KEYFRAMES
lane under the clip's track (`keys_open`): a row per animated value with its curve and keys. Click a key to go to it,
drag it sideways to move it, up / down to change its value (the curve editor: rows of one value; the drag keeps to
the way it first goes, Shift = finer), right-click it for its easing (`key_menu`).

Speed (Resolve's retime controls, Ctrl+R): the clips in `retime_ids` show a speed bar under their name: a segment per
speed (its speed and ▾: a click opens the segment's menu, `speed_menu`), white handles at the speed points (drag one to
move it), chevrons over the picture (closer together = faster, two bars = a freeze). A retimed clip's name says its
speed (or RETIMED for several).

Transitions (Resolve's): a box across the cut (its name and a diagonal; on audio tracks the cross fade's two curves).
Click it to choose it (`tr_selected`: the inspector shows it), drag an end to change its length, right-click it for
its menu (`transition_menu`). A transition tile dragged from the Effects library lands on the cut nearest the pointer
(`transition_dropped`).

Markers (Resolve's): a flag on the ruler in the marker's colour, a bar for its duration and its name when there's
room. Click a flag to go to it, drag it to move it, double-click it to edit it (`marker_edit`), right-click it for its
menu (`marker_menu`).

Every change goes through `edit(fn, label)`, which the window gives: it takes an Undo snapshot, calls fn(project),
rebuilds the timeline. The view itself never changes the project.
"""
from __future__ import annotations

import os

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QFontMetricsF, QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from . import keys as keyframes
from . import audio, boring, clipmarkers, edits, fx, markers, speed, theme, transitions, trims, widgets
from .project import Clip, EditError, Project, Track

MEDIA_MIME = "application/x-pr7ve-media"
SOURCE_MIME = "application/x-pr7ve-source"   # with MEDIA_MIME, a drag from the source viewer: {"in", "out", "part"}
TITLE_MIME = "application/x-pr7ve-title"      # a title from the Effects library: the kind (project.TITLE_KINDS)
TRANSITION_MIME = "application/x-pr7ve-transition"   # a transition from the Effects library: its kind
FX_MIME = "application/x-pr7ve-fx"            # a video effect from the Effects library: its kind (fx.EFFECTS)
DROP_PX = 30                                   # how near a cut a dropped transition must land
ORANGE, PEACH, PINK = "#FF7A1A", "#F4B49A", "#F06292"
HEAD, RULER, LANE, EDGE, SNAP_PX = 118, 26, 58, 6, 8
ROLL_PX = 3                                     # Trim Edit mode: this close to a cut, both clips roll
LANE_MIN = 34
TRACK_HEIGHTS = {"small": LANE_MIN, "medium": LANE, "large": 96}   # View Options' track heights (video / audio apart)
TRACK_SIZES = tuple(TRACK_HEIGHTS)
KEY_ROW, KEY_PAD, KEY_TOP = 26, 6, 18          # the KEYFRAMES lane: its heading, a row per animated value
NAME_H, SPEED_H = 16, 18                       # a clip's name bar, the retime controls' speed bar under it
FADE_HANDLE = 8                                # a fade handle's square (Resolve's, under the clip's top corners)
FADE_INSET = EDGE + 5                          # at no fade the handle sits this far in, clear of the trim edge
VOL_TOP, VOL_BOTTOM = 12.0, -48.0              # a sound clip's volume overlay: +12 dB at the body's top, -48 at its foot
VOL_GRAB = 4                                   # how near the line (px) a press takes it
KEY_AXIS_PX = 4         # a key drag picks sideways (its frame) or up / down (its value) after this many px
KEY_ROWS = {"video": [("ZOOM", ("zoom",)), ("POSITION", ("x", "y")), ("ROTATION", ("rotation",)),
                      ("OPACITY", ("opacity",))],
            "audio": [("VOLUME", ("volume",)), ("PAN", ("pan",))], "subtitle": []}


def key_text(param: str, v: float) -> str:
    """A dragged key's value as the inspector writes it."""
    if param == "volume":
        return f"{v:+.1f} dB" if v else "0.0 dB"
    if param == "rotation":
        return f"{v:.1f}°"
    if param == "zoom":
        return f"{v:.3f}"
    if param == "pan":
        return f"{v:+.2f}"
    return f"{v:.1f}"


def font(px, bold=False):
    f = QFont("Inter", 1)
    f.setPixelSize(int(px))
    if bold:
        f.setWeight(QFont.Weight.DemiBold)
    return f


def timecode(frames: int, fps: float) -> str:
    from . import dropframe
    if dropframe.active(fps):
        return dropframe.text(frames, fps)
    rate = max(1, round(fps))
    s, f = divmod(max(0, int(frames)), rate)
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}:{f:02d}"


def wave_top(mid: float, half: float, v: float, rectified: bool) -> float:
    """The waveform's upper edge for a peak v (0..1, clipped at the lane): centred, or rectified (Resolve's choice:
    the whole height drawn up from the foot, so quiet sound shows twice as tall)."""
    if rectified:
        return mid + half - max(1.0, min(2 * half, 2 * half * v))
    return mid - max(0.5, min(half, half * v))


def wave_foot(mid: float, half: float, v: float, rectified: bool) -> float:
    return mid + half if rectified else mid + max(0.5, min(half, half * v))


class TimelineView(QWidget):
    selection_changed = Signal()
    seek = Signal(int)
    edit_title = Signal(str)                 # a title clip double-clicked: edit its text
    edit_caption = Signal(str)               # a caption double-clicked: edit its words
    open_compound = Signal(str)              # a compound clip double-clicked: open it in the timeline
    key_menu = Signal(str, object, int, object)   # right-click on a key: clip id, its params, frame in the clip, QPoint
    speed_menu = Signal(str, int, object)    # a click on a speed segment: clip id, a timeline frame in it, global QPoint
    transition_menu = Signal(str, object)    # right-click on a transition: the clip it goes into, global QPoint
    transition_dropped = Signal(str, str)    # a transition tile dropped on a cut: the clip after it, the kind
    fx_dropped = Signal(str, str)            # an effect tile dropped on a video clip: the clip, the effect kind
    marker_edit = Signal(int)                # a marker's flag double-clicked: its frame
    marker_menu = Signal(int, object)        # right-click on a marker's flag: its frame, global QPoint
    track_menu = Signal(str, object)         # right-click on a track's head: its id, global QPoint
    trim_changed = Signal()                  # the chosen edit point (Trim Edit mode) changed
    HEAD = HEAD                              # the track heads' width (the AUDIO page's are wider)

    track_heights = {"video": "medium", "audio": "medium"}     # Resolve's View Options: video / audio track height

    def lane_hs(self) -> list[float]:
        """Each track's height: its kind's View Options height (subtitles: medium), all shrunk by one factor when the
        tracks (and an open KEYFRAMES lane) wouldn't fit otherwise, down to LANE_MIN."""
        lanes = self.lanes()
        want = [float(TRACK_HEIGHTS.get(self.track_heights.get(t.kind, "medium"), LANE)) for t in lanes]
        room = self.height() - RULER - 6 - self._rows_h()
        if sum(want) > room > 0:
            k = room / sum(want)
            want = [max(LANE_MIN, h * k) for h in want]
        return want

    def lane_h(self) -> float:
        """A typical track's height (the average; LANE with no tracks): drags count tracks by it."""
        hs = self.lane_hs()
        return sum(hs) / len(hs) if hs else LANE

    def __init__(self, edit, peaks=None):
        super().__init__()
        self.outside = lambda media_id: None     # a power bin item (not the project's yet): its Media, for the drop box
        self.take = lambda media_id: media_id    # at the drop: the project's media id for it (imported when needed)
        self.sub_range = lambda media_id: None   # a subclip: (In, Out) of its parent (the window's subclips.resolve)
        self.edit = edit                     # edit(fn, label) from the window
        self.peaks = peaks or (lambda media_id: None)   # media id -> list of 0..1 per frame, or None (not yet)
        self.thumbs = lambda media_id: None             # media id -> QImage, or None (not yet)
        self.video_view = "filmstrip"            # Timeline View Options: "filmstrip" / "thumbnail" / "none" (names only)
        self.show_waves = True                   # Timeline View Options: audio waveforms
        self.show_dups = False                   # View > Show Duplicate Frames
        self.dups = {}                           # edits.duplicate_frames, kept in step by set_project
        self.boring_limits = None                # Resolve's Boring Detector: (long s, short s) while it's on
        self.boring = {}                         # boring.find: {clip id: "boring" | "jump"}
        self.cache_state = {}                    # Render Cache: clip id -> "done" | "wait" (the window sets it)
        self._hover = None                       # the clip under the pointer (its fade handles show)
        self.project: Project | None = None
        self.offline: set = set()                # media whose file is missing: "MEDIA OFFLINE" on their clips
        self.selected: set[str] = set()
        self.playhead = 0
        self.wave_zoom = 1.0                     # Fairlight's waveform zoom: quiet sound drawn taller (WAVE_ZOOMS)
        self.rectified = False                   # Resolve's rectified waveform: drawn up from the clip's foot
        self.shadow: int | None = None           # Resolve's playhead shadow: where playback last started
        self.tool = "select"                 # select | range | blade | glue (keys 1 to 4, as PR7-S; A and B) | trim (T)
        self.trim_sel: dict | None = None    # Trim Edit mode's chosen edit (trims.apply's form)
        self.range: tuple[int, int, frozenset] | None = None    # RANGE: (first frame, frame after, track ids)
        self.snapping = True
        self.linked = True
        self.ppf = 4.0                       # pixels per frame
        self.first = 0                       # the frame at the left edge
        self._drag = None
        self._drop = None                    # (track id, frame, frames) while media is dragged over
        self.keys_open: str | None = None    # the clip whose KEYFRAMES lane is open
        self.key_sel: tuple | None = None    # the chosen key there: (clip id, row label, frame in the clip)
        self.retime_ids: set[str] = set()    # clips showing the retime controls (Ctrl+R)
        self.curve_ids: set[str] = set()     # clips showing the Retime Curve (Ctrl+Shift+C)
        self.gap: tuple[str, int, int] | None = None   # a chosen gap (track id, first frame, end): Delete closes it
        self.tr_selected: str | None = None  # the chosen transition: the clip it goes into
        self._tr_drop = None                 # (track id, clip id) while a transition tile is over a cut
        self._fx_drop = None                 # (track id, clip id) while an effect tile is over a video clip
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumHeight(RULER + 2 * self.lane_h() + 10)

    # ------------------------------------------------------------------ geometry
    def set_project(self, project: Project):
        self.project = project
        self.offline = {m.id for m in project.files() if not os.path.exists(m.path)}
        ids = {c.id for t in project.tracks for c in t.clips}
        self.selected &= ids
        if self.gap is not None and edits.gap_at(project, self.gap[0], self.gap[1]) != self.gap[1:]:
            self.gap = None
        self.refresh_dups()

    def refresh_dups(self):
        self.dups = edits.duplicate_frames(self.project) if self.show_dups and self.project else {}
        self.boring = (boring.find(self.project, *self.boring_limits)
                       if self.boring_limits and self.project else {})
        self.update()

    def _boring(self, p, c, r):
        """The Boring Detector's marks: a boring clip's picture hatched in onyx, a jump cut outlined in the family red."""
        what = self.boring.get(c.id)
        if what == "boring":
            body = QRectF(r.left(), r.top() + NAME_H, r.width(), r.height() - NAME_H)
            p.save()
            p.setClipRect(body)
            p.setPen(QPen(QColor(0, 0, 0, 120), 3))
            step = 12
            x = body.left() - body.height()
            while x < body.right():
                p.drawLine(QPointF(x, body.bottom()), QPointF(x + body.height(), body.top()))
                x += step
            p.restore()
        elif what == "jump":
            p.setPen(QPen(QColor(theme.ACCENT), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(r.adjusted(1, 1, -1, -1))

    def _dups(self, p, c, r):
        """Resolve's duplicate frames: a bar in the pair's colour along the top of the picture, over the repeated part."""
        for first, last, colour in self.dups.get(c.id, ()):
            x0, x1 = max(r.left(), self.x_of(first)), min(r.right(), self.x_of(last + 1))
            if x1 <= x0:
                continue
            bar = QRectF(x0, r.top() + NAME_H, x1 - x0, 4)
            p.fillRect(bar, QColor(markers.COLORS[colour]))
            p.setPen(QPen(QColor(0, 0, 0, 140), 1))
            p.drawLine(QPointF(x0, bar.bottom()), QPointF(x1, bar.bottom()))

    def lanes(self) -> list[Track]:
        """Top to bottom: subtitle tracks, video tracks highest first, then audio tracks A1 first (Resolve's order)."""
        p = self.project
        if not p:
            return []
        subs = [t for t in p.tracks if t.kind == "subtitle"]
        return list(reversed(subs)) + list(reversed(p.video_tracks())) + p.audio_tracks()

    # the KEYFRAMES lane
    def key_clip(self):
        """(lane index, track, clip) of the open KEYFRAMES lane, or None (closed, or the clip has no keys now)."""
        if self.keys_open is None or self.project is None:
            return None
        for i, t in enumerate(self.lanes()):
            for c in t.clips:
                if c.id == self.keys_open:
                    return (i, t, c) if self.key_rows(t, c) else None
        return None

    def key_rows(self, t, c) -> list:
        """The rows the clip's lane shows: (label, params) with keys."""
        rows = [(label, ps) for label, ps in KEY_ROWS[t.kind] if any(keyframes.animated(c, x) for x in ps)]
        if t.kind == "video":
            effects = fx.of(c)
            for name in keyframes.effect_keys(c):
                i, setting = keyframes.effect_key(name)
                if i < len(effects) and setting in fx.params(effects[i]["kind"]):
                    rows.append((f"{fx.name(effects[i]['kind'])} {fx.params(effects[i]['kind'])[setting][0]}"
                                 .upper(), (name,)))
        return rows

    def _rows_h(self) -> float:
        """The open KEYFRAMES lane's height (0 when closed)."""
        kc = self.key_clip()
        return KEY_TOP + KEY_PAD + KEY_ROW * len(self.key_rows(kc[1], kc[2])) if kc is not None else 0.0

    def key_band(self) -> QRectF | None:
        """The open KEYFRAMES lane's area (under its track)."""
        kc = self.key_clip()
        if kc is None:
            return None
        lane = self.lane_rect(kc[0])
        return QRectF(0, lane.bottom() + 3, self.width(), self._rows_h())

    def band_h(self) -> float:
        h = self._rows_h()
        return h + 3 if h else 0.0

    def lane_top(self, i: int) -> float:
        hs = self.lane_hs()
        top = RULER + 3 + sum(hs[:max(0, i)]) + max(0, i - len(hs)) * (hs[-1] if hs else LANE) + min(0, i) * LANE
        kc = self.key_clip()
        if kc is not None and kc[0] < i:
            top += self.band_h()
        return top

    def lane_rect(self, i: int) -> QRectF:
        hs = self.lane_hs()
        h = hs[i] if 0 <= i < len(hs) else (hs[-1] if hs else LANE)
        return QRectF(0, self.lane_top(i), self.width(), h - 3)

    def lane_index(self, y: float) -> int:
        """The lane under y (may be outside 0..len - 1; the KEYFRAMES lane counts as its track's)."""
        kc = self.key_clip()
        if kc is not None and y >= self.lane_top(kc[0] + 1) - self.band_h():
            if y < self.lane_top(kc[0] + 1):
                return kc[0]
            y -= self.band_h()
        y -= RULER + 3
        if y < 0:
            return int(y // LANE)
        hs = self.lane_hs()
        for i, h in enumerate(hs):
            if y < h:
                return i
            y -= h
        return len(hs) + int(y // (hs[-1] if hs else LANE))

    def key_toggle_rect(self, r: QRectF) -> QRectF:
        """The ◆ key on a clip's name bar (clips with keys)."""
        return QRectF(r.right() - 16, r.top() + 2, 12, 12)

    def key_points(self):
        """Every key shown in the open lane: (QPointF, row label, params, frame in the clip)."""
        kc, band = self.key_clip(), self.key_band()
        if kc is None:
            return []
        _i, t, c = kc
        out = []
        for n, (label, ps) in enumerate(self.key_rows(t, c)):
            row = self.key_row_rect(band, n)
            for f in keyframes.frames(c, ps):
                out.append((QPointF(self.x_of(c.start + f), self.key_y(c, ps, f, row)), label, ps, f))
        return out

    def key_row_rect(self, band: QRectF, n: int) -> QRectF:
        return QRectF(self.HEAD, band.top() + KEY_TOP + n * KEY_ROW, self.width() - self.HEAD, KEY_ROW)

    @staticmethod
    def key_y(c, ps, frame: float, row: QRectF) -> float:
        """Where the row's line is at `frame`: one value's course scaled to the row (its keys sit on it); a row of two
        values (POSITION) is a straight line through the middle, as in the mock-up."""
        if len(ps) != 1:
            return row.center().y()
        ks = keyframes.of(c, ps[0])
        lo, hi = min(k[1] for k in ks), max(k[1] for k in ks)
        if hi == lo:
            return row.center().y()
        v = keyframes.value_at(c, ps[0], frame)
        return row.bottom() - 6 - (v - lo) / (hi - lo) * (row.height() - 12)

    def key_hit(self, pos: QPointF):
        for pt, label, ps, f in self.key_points():
            if abs(pt.x() - pos.x()) <= 6 and abs(pt.y() - pos.y()) <= 8:
                return label, ps, f
        return None

    # the retime controls
    def speed_bar(self, r: QRectF) -> QRectF:
        return QRectF(r.left(), r.top() + NAME_H, r.width(), SPEED_H)

    def speed_parts(self, c, r: QRectF) -> list:
        """The speed bar's segments: (their rect, first clip frame, frames, speed %)."""
        bar = self.speed_bar(r)
        return [(QRectF(self.x_of(c.start + a), bar.top(), n * self.ppf, bar.height()), a, n, pct)
                for a, n, pct in speed.clip_segments(c)]

    def curve_rect(self, c, r: QRectF) -> QRectF:
        """Where the Retime Curve is drawn: the clip's body under its name bar (and speed bar)."""
        top = r.top() + NAME_H + (SPEED_H if c.id in self.retime_ids else 0) + 3
        return QRectF(r.left() + 2, top, max(1.0, r.width() - 4), max(4.0, r.bottom() - 3 - top))

    def curve_range(self, c) -> tuple[float, float]:
        """The source frames the curve's height spans: the clip's own, with room above and below to drag into."""
        vals = [s for _rel, s in speed.curve(c)]
        lo, hi = min(vals), max(vals)
        pad = max(4.0, (hi - lo) * 0.25)
        last = max(1, self.project.media[c.media].frames - 1)
        return max(0.0, lo - pad), min(float(last), hi + pad) if hi + pad > max(0.0, lo - pad) else lo + 1

    def curve_y(self, box: QRectF, rng, value: float) -> float:
        lo, hi = rng
        return box.bottom() - (value - lo) / max(1e-6, hi - lo) * box.height()

    def curve_value(self, box: QRectF, rng, y: float) -> float:
        lo, hi = rng
        return lo + (box.bottom() - y) / max(1e-6, box.height()) * (hi - lo)

    def curve_hit(self, pos: QPointF):
        """On a speed point's dot of a shown Retime Curve: (clip, clip frame); else None."""
        for i, t in enumerate(self.lanes()):
            for c in t.clips:
                if c.id not in self.curve_ids:
                    continue
                r = self.clip_rect(i, c)
                if not r.contains(pos):
                    continue
                box, rng = self.curve_rect(c, r), self.curve_range(c)
                for rel, s in speed.curve(c)[1:-1]:
                    pt = QPointF(self.x_of(c.start + rel + 0.5), self.curve_y(box, rng, s))
                    if abs(pt.x() - pos.x()) <= 6 and abs(pt.y() - pos.y()) <= 6:
                        return c, rel
        return None

    def speed_hit(self, pos: QPointF):
        """On a clip's speed bar: (clip, "point", clip frame) near a speed point's handle, else (clip, "segment", a
        timeline frame in it); None elsewhere."""
        for i, t in enumerate(self.lanes()):
            for c in t.clips:
                if c.id not in self.retime_ids:
                    continue
                r = self.clip_rect(i, c)
                bar = self.speed_bar(r)
                if not bar.adjusted(0, -2, 0, 0).contains(pos):
                    continue
                for rel in speed.points(c):
                    if abs(self.x_of(c.start + rel) - pos.x()) <= 5:
                        return c, "point", rel
                return c, "segment", self.frame_at(pos.x())
        return None

    SCROLL_MODES = {"page": "Page Scroll", "smooth": "Smooth Scroll", "none": "No Scroll"}

    def x_of(self, frame: float) -> float:
        return self.HEAD + (frame - self.first) * self.ppf

    def frame_at(self, x: float) -> int:
        return max(0, int(round((x - self.HEAD) / self.ppf + self.first)))

    def lane_at(self, y: float) -> Track | None:
        i = self.lane_index(y)
        lanes = self.lanes()
        return lanes[i] if 0 <= i < len(lanes) and y >= RULER else None

    def clip_rect(self, i: int, c: Clip) -> QRectF:
        lane = self.lane_rect(i)
        return QRectF(self.x_of(c.start) + 1, lane.top() + 3, max(2.0, c.frames * self.ppf - 2), lane.height() - 6)

    def hit(self, pos: QPointF):
        """(track, clip, part) under the pointer; part is "in" / "out" near an edge, else "body"."""
        for i, t in enumerate(self.lanes()):
            if not self.lane_rect(i).contains(pos) or pos.x() < self.HEAD:
                continue
            for c in t.clips:
                r = self.clip_rect(i, c)
                if r.left() - EDGE <= pos.x() <= r.right() + EDGE:
                    if abs(pos.x() - r.left()) <= EDGE and r.width() > 3 * EDGE:
                        return t, c, "in"
                    if abs(pos.x() - r.right()) <= EDGE and r.width() > 3 * EDGE:
                        return t, c, "out"
                    if r.left() <= pos.x() <= r.right():
                        return t, c, "body"
            return t, None, None
        return None, None, None

    def fade_handle(self, i: int, c: Clip, side: str, frames: int | None = None) -> QRectF | None:
        """Where the clip's fade-in ("in") or fade-out ("out") handle is drawn, or None when the clip is too small;
        `frames` = a fade being dragged."""
        r = self.clip_rect(i, c)
        if r.width() < 4 * FADE_INSET or r.height() < NAME_H + FADE_HANDLE + 6:
            return None
        n = int(c.get("fade_" + side)) if frames is None else frames
        x = r.left() + FADE_INSET + n * self.ppf if side == "in" else r.right() - FADE_INSET - n * self.ppf
        x = min(max(x, r.left() + FADE_INSET), r.right() - FADE_INSET)
        return QRectF(x - FADE_HANDLE / 2, r.top() + NAME_H + 2, FADE_HANDLE, FADE_HANDLE)

    def fade_hit(self, pos: QPointF):
        """(clip, side) when the pointer is on a fade handle (video and audio clips; not captions or adjustment
        clips), else None."""
        for i, t in enumerate(self.lanes()):
            if t.kind == "subtitle" or not self.lane_rect(i).contains(pos):
                continue
            for c in t.clips:
                if self.project.is_title(c) and self.project.is_adjustment(c):
                    continue
                for side in ("in", "out"):
                    h = self.fade_handle(i, c, side)
                    if h is not None and h.adjusted(-3, -3, 3, 3).contains(pos):
                        return c, side
        return None

    # ------------------------------------------------------------------ the volume overlay (Resolve's, on sound clips)
    VOLUME_LINE = True                         # the AUDIO page's timeline draws its own (points, fades)

    def volume_body(self, r: QRectF) -> QRectF | None:
        """The part of a sound clip the volume line moves in (under the name bar), or None when the lane is too low."""
        if not self.VOLUME_LINE or r.height() < NAME_H + 14 or r.width() < 3 * EDGE:
            return None
        return QRectF(r.left(), r.top() + NAME_H + 3, r.width(), r.height() - NAME_H - 6)

    def volume_y(self, body: QRectF, db: float) -> float:
        t = (max(VOL_BOTTOM, min(VOL_TOP, db)) - VOL_BOTTOM) / (VOL_TOP - VOL_BOTTOM)
        return body.top() + body.height() * (1 - t)

    def volume_hit(self, pos: QPointF):
        """The sound clip whose volume line is under the pointer (clear of its trim edges), else None."""
        if not self.VOLUME_LINE or self.project is None:
            return None
        t, c, part = self.hit(pos)
        if c is None or part != "body" or t.kind != "audio":
            return None
        body = self.volume_body(self.clip_rect(self.lanes().index(t), c))
        if body is None:
            return None
        f = (pos.x() - body.left()) / self.ppf
        return c if abs(pos.y() - self.volume_y(body, audio.base_db(c, f))) <= VOL_GRAB else None

    def volume_moved(self, d: dict, c: Clip) -> dict:
        """The clip's volume props after the drag `d` (dB up the line; all the points move together, as on the
        AUDIO page), clamped to the inspector's -60..+12."""
        delta = d["delta"]
        if d["points"]:
            return {"points": tuple((f, round(max(-60.0, min(12.0, v + delta)), 1)) for f, v in d["points"])}
        return {"volume": round(max(-60.0, min(12.0, d["volume"] + delta)), 1)}

    def trim_hit(self, pos: QPointF) -> dict | None:
        """What Trim Edit mode would do from here (Resolve's): on a cut, ROLL_PX either side of it, both clips roll;
        a little further in, that clip's edge ripples; inside a clip, the name bar slides it and below slips it."""
        t, c, part = self.hit(pos)
        if c is None:
            return None
        if part in ("in", "out"):
            at = c.start if part == "in" else c.end
            left, right = trims.edit_at(self.project, t.id, at)
            dx = pos.x() - self.x_of(at)
            if left is not None and right is not None and abs(dx) <= ROLL_PX:
                return {"mode": "roll", "left": left.id, "right": right.id}
            if dx < 0 and left is not None or right is None:
                return {"mode": "ripple", "clip": left.id, "edge": "out"}
            return {"mode": "ripple", "clip": right.id, "edge": "in"}
        r = self.clip_rect(self.lanes().index(t), c)
        return {"mode": "slide" if pos.y() < r.top() + NAME_H else "slip", "clip": c.id}

    def transition_rect(self, i: int, t: Track, c: Clip, frames: int | None = None) -> QRectF | None:
        """The box of the transition into `c` (under the clip's name bar), or None; `frames`: a length being dragged."""
        if frames is None:
            before, after = self.project.transition_span(t, c)
        else:
            before, after = transitions.split(c.get("tr_align"), frames)
        if not before + after:
            return None
        lane = self.lane_rect(i)
        top = lane.top() + 3 + (NAME_H if lane.height() > 2 * NAME_H + 6 else 0)
        x0, x1 = self.x_of(c.start - before), self.x_of(c.start + after)
        if x1 - x0 < 10:
            mid = (x0 + x1) / 2
            x0, x1 = mid - 5, mid + 5
        return QRectF(x0, top, x1 - x0, lane.bottom() - 3 - top)

    def transition_hit(self, pos: QPointF):
        """(track, clip it goes into, "left" | "right" end or "body") under the pointer, or None."""
        for i, t in enumerate(self.lanes()):
            if not self.lane_rect(i).contains(pos) or pos.x() < self.HEAD:
                continue
            for c in t.clips:
                r = self.transition_rect(i, t, c)
                if r is not None and r.adjusted(-3, 0, 3, 0).contains(pos):
                    if abs(pos.x() - r.left()) <= 5:
                        return t, c, "left"
                    if abs(pos.x() - r.right()) <= 5:
                        return t, c, "right"
                    return t, c, "body"
        return None

    def cut_near(self, t: Track, x: float) -> Clip | None:
        """The clip whose start is the cut (with a clip right before it) nearest x, within DROP_PX."""
        best = None
        for c in t.clips:
            if any(o.end == c.start for o in t.clips):
                d = abs(self.x_of(c.start) - x)
                if d <= DROP_PX and (best is None or d < best[0]):
                    best = (d, c)
        return best[1] if best else None

    def visible_frames(self) -> int:
        return int((self.width() - self.HEAD - 10) / self.ppf)

    def zoom(self, factor: float, around: int | None = None):
        around = self.playhead if around is None else around
        x = self.x_of(around)
        self.ppf = max(0.05, min(40.0, self.ppf * factor))
        self.first = max(0, int(round(around - (x - self.HEAD) / self.ppf)))
        self._before_detail = None
        self.update()

    def fit(self):
        """Zoom so the whole timeline shows (Shift+Z)."""
        self._before_detail = None
        if self.project:
            self.ppf = max(0.05, min(40.0, (self.width() - self.HEAD - 20) / max(25, self.project.length)))
            self.first = 0
            self.update()

    def zoom_to(self, first: int, last: int) -> bool:
        """Zoom so frames first..last fill the width, with a little room either side (Zoom to Selection)."""
        if last < first:
            return False
        span = last - first + 1
        pad = max(2, span // 20)
        self._before_detail = None
        self.ppf = max(0.05, min(40.0, (self.width() - self.HEAD - 20) / (span + 2 * pad)))
        self.first = max(0, first - pad)
        self.update()
        return True

    DETAIL_SECONDS = 2.0                     # Detail Zoom shows about this much either side of the playhead

    def detail_zoom(self):
        """Resolve's Detail Zoom: a close look round the playhead (about DETAIL_SECONDS either side, playhead in the
        middle); pressed again it goes back to the zoom it came from."""
        back = getattr(self, "_before_detail", None)
        if back is not None:
            self.ppf, self.first = back
            self._before_detail = None
            self.update()
            return False
        fps = self.project.rate if self.project else 25.0
        span = max(10.0, 2 * self.DETAIL_SECONDS * fps)
        self._before_detail = (self.ppf, self.first)
        self.ppf = max(0.05, min(40.0, (self.width() - self.HEAD - 10) / span))
        self.first = max(0, int(round(self.playhead - span / 2)))
        self.update()
        return True

    scroll_mode = "page"       # Resolve's View > Timeline Scroll Mode while playing: SCROLL_MODES

    def follow(self, frame: int):
        """Keep the playhead in view while playing, as Resolve's scroll modes: "page" turns a page when the playhead
        leaves the view, "smooth" keeps it in the middle and slides the timeline under it (from the start it walks to
        the middle first), "none" leaves the view where it is."""
        self.playhead = frame
        span = self.visible_frames()
        if self.scroll_mode == "smooth":
            self.first = max(0, frame - span // 2)
        elif self.scroll_mode != "none" and (frame < self.first or frame > self.first + span):
            self.first = max(0, frame - span // 10)
        self.update()

    # ------------------------------------------------------------------ snapping
    def snap_points(self, skip=()) -> list[int]:
        pts = {self.playhead}
        for t in self.project.tracks:
            for c in t.clips:
                if c.id not in skip:
                    pts.update((c.start, c.end))
                    pts.update(f for f, _m in clipmarkers.shown(c))      # Resolve snaps to clip markers too (beats)
        pts.update(self.project.markers)
        return sorted(pts)

    def snap(self, frame: int, skip=()) -> int:
        if not self.snapping:
            return frame
        best = min(self.snap_points(skip), key=lambda f: abs(f - frame), default=frame)
        return best if abs(best - frame) * self.ppf <= SNAP_PX else frame

    # ------------------------------------------------------------------ mouse
    def mousePressEvent(self, e):
        if self.project is None:
            return
        pos = e.position()
        flag = self.marker_hit(pos)
        if flag is not None:
            self.seek.emit(flag)
            if e.button() == Qt.MouseButton.RightButton:
                self.marker_menu.emit(flag, self.mapToGlobal(pos.toPoint()))
            else:
                self._drag = {"kind": "marker", "frame": flag, "to": flag, "x": pos.x(), "moved": False}
            return
        if pos.y() < RULER and pos.x() >= self.HEAD:
            self._drag = {"kind": "scrub"}
            self.seek.emit(self.frame_at(pos.x()))
            return
        if pos.x() < self.HEAD:
            if e.button() == Qt.MouseButton.RightButton:
                t = self.lane_at(pos.y())
                if t is not None:
                    self.track_menu.emit(t.id, self.mapToGlobal(pos.toPoint()))
                return
            self._head_click(pos, bool(e.modifiers() & Qt.KeyboardModifier.AltModifier))
            return
        band = self.key_band()
        if band is not None and band.contains(pos):
            self._key_press(e, pos)
            return
        if self.tool == "select":
            t, c, _part = self.hit(pos)
            if c is not None and keyframes.any_keys(c):
                i = self.lanes().index(t)
                if self.key_toggle_rect(self.clip_rect(i, c)).adjusted(-3, -3, 3, 3).contains(pos):
                    self.keys_open = None if self.keys_open == c.id else c.id
                    self.key_sel = None
                    self.selected = set(self.project.linked([c.id]) if self.linked else [c.id])
                    self.selection_changed.emit()
                    self.update()
                    return
        if self.tool == "select" and self.curve_ids and e.button() == Qt.MouseButton.LeftButton:
            hit = self.curve_hit(pos)
            if hit is not None:
                c, rel = hit
                r = self.clip_rect(self.lanes().index(self.project.find(c.id)[0]), c)
                box, rng = self.curve_rect(c, r), self.curve_range(c)
                s = speed.source_at(c, c.src_in + rel)
                self._drag = {"kind": "curvepoint", "clip": c.id, "rel": rel, "y": pos.y(), "start": s, "value": s,
                              "box": box, "range": rng, "moved": False}
                return
        if self.tool == "select" and self.retime_ids:
            hit = self.speed_hit(pos)
            if hit is not None:
                c, part, at = hit
                if part == "point" and e.button() == Qt.MouseButton.LeftButton:
                    self._drag = {"kind": "speedpoint", "clip": c.id, "rel": at, "to": at, "x": pos.x(),
                                  "moved": False}
                else:                                    # a point's own menu: the frame it starts
                    frame = c.start + at if part == "point" else at
                    self.speed_menu.emit(c.id, min(c.end - 1, max(c.start, frame)), self.mapToGlobal(pos.toPoint()))
                return
        if self.tool == "select":
            th = self.transition_hit(pos)
            if th is not None:
                t, c, part = th
                self.tr_selected = c.id
                self.selected.clear()
                self.selection_changed.emit()
                if e.button() == Qt.MouseButton.RightButton:
                    self.transition_menu.emit(c.id, self.mapToGlobal(pos.toPoint()))
                elif part != "body":
                    n = self.project.dissolve_frames(t, c)
                    self._drag = {"kind": "trend", "clip": c.id, "x": pos.x(), "frames": n, "to": n, "moved": False}
                self.update()
                return
        if self.tr_selected is not None:
            self.tr_selected = None
            self.selection_changed.emit()
        if self.tool == "range":                         # a new range from here (a click alone clears it)
            lane = self.lane_at(pos.y())
            self.range = None
            if lane is not None:
                self._drag = {"kind": "range", "a": self.snap(self.frame_at(pos.x())),
                              "lane": self.lanes().index(lane), "x": pos.x(), "moved": False}
            self.update()
            return
        if self.tool == "trim":                          # choose an edit point (a drag trims it)
            hit = self.trim_hit(pos)
            if e.modifiers() & Qt.KeyboardModifier.ControlModifier:          # Ctrl+click: more edit points
                self.trim_sel = trims.with_edit(self.trim_sel if trims.still_there(self.project, self.trim_sel)
                                                else None, hit)
                self.trim_changed.emit()
                self.update()
                return
            if not (hit is not None and self.trim_sel and self.trim_sel["mode"] == "multi"
                    and hit in trims.parts(self.trim_sel)):          # a drag on one of several drags them all
                self.trim_sel = hit
            if self.trim_sel is not None and e.button() == Qt.MouseButton.LeftButton:
                self._drag = {"kind": "trim", "sel": self.trim_sel, "x": pos.x(), "delta": 0, "moved": False,
                              "preview": None}
            self.trim_changed.emit()
            self.update()
            return
        fh = self.fade_hit(pos) if self.tool == "select" and e.button() == Qt.MouseButton.LeftButton else None
        if fh is not None:                               # a fade handle: drag it in to fade that end
            fc, side = fh
            n = int(fc.get("fade_" + side))
            self._drag = {"kind": "fade", "clip": fc.id, "side": side, "x": pos.x(), "frames": n, "to": n,
                          "moved": False}
            return
        vc = self.volume_hit(pos) if self.tool == "select" and e.button() == Qt.MouseButton.LeftButton else None
        if vc is not None:                               # the volume line: drag it up / down for the clip's level
            self._drag = {"kind": "volume", "clip": vc.id, "y": pos.y(), "delta": 0.0, "moved": False,
                          "volume": float(vc.get("volume")), "points": tuple(vc.get("points") or ())}
            return
        t, c, part = self.hit(pos)
        if c is None:
            if not e.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self.selected.clear()
                gap = edits.gap_at(self.project, t.id, self.frame_at(pos.x())) \
                    if t is not None and self.tool == "select" else None
                self.gap = (t.id, *gap) if gap else None          # Resolve: a click in a gap chooses it
                self.selection_changed.emit()
                self.update()
            return
        self.gap = None
        if self.tool == "blade":
            at = self.frame_at(pos.x())
            ids = self.project.linked([c.id]) if self.linked else [c.id]
            tracks = {self.project.find(i)[0].id for i in ids}
            self.edit(lambda p: p.blade(at, tracks), "Blade")
            return
        if self.tool == "glue":                          # join it to the next piece (Alt: to all after it)
            alt = bool(e.modifiers() & Qt.KeyboardModifier.AltModifier)
            self.edit(lambda p, i=c.id, linked=self.linked: p.glue(i, linked, alt), "Glue")
            return
        ids = set(self.project.linked([c.id]) if self.linked else [c.id])
        shuffle = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier and (e.modifiers() & shuffle) != shuffle:
            self.selected ^= ids
        elif c.id not in self.selected:
            self.selected = ids
        self.selection_changed.emit()
        self._drag = {"kind": "move" if part == "body" else part, "clip": c.id, "x": pos.x(), "y": pos.y(),
                      "delta": 0, "tracks": 0, "moved": False}
        self.update()

    def mouseMoveEvent(self, e):
        pos = e.position()
        d = self._drag
        if d is None:
            t, c, part = self.hit(pos) if self.project else (None, None, None)
            hover = c.id if c is not None else None
            if hover != self._hover:
                self._hover = hover
                self.update()
            if self.tool == "select" and self.project and self.fade_hit(pos) is not None:
                self.setCursor(Qt.CursorShape.SizeHorCursor)
                return
            if self.tool == "select" and self.volume_hit(pos) is not None:
                self.setCursor(Qt.CursorShape.SizeVerCursor)
                return
            if self.tool == "trim" and c is not None:
                mode = (self.trim_hit(pos) or {}).get("mode")
                self.setCursor({"roll": Qt.CursorShape.SplitHCursor, "ripple": Qt.CursorShape.SizeHorCursor,
                                "slide": Qt.CursorShape.SizeAllCursor}.get(mode, Qt.CursorShape.OpenHandCursor))
            elif self.tool == "blade" and c is not None:
                self.setCursor(Qt.CursorShape.IBeamCursor)
            elif self.tool == "glue" and c is not None:
                self.setCursor(Qt.CursorShape.PointingHandCursor)
            elif self.tool == "range" and t is not None:
                self.setCursor(Qt.CursorShape.CrossCursor)
            elif part in ("in", "out"):
                self.setCursor(Qt.CursorShape.SizeHorCursor)
            else:
                self.unsetCursor()
            return
        if d["kind"] == "scrub":
            self.seek.emit(self.frame_at(pos.x()))
            return
        if d["kind"] == "marker":
            to = max(0, d["frame"] + int(round((pos.x() - d["x"]) / self.ppf)))
            to = self.snap(to) if to != d["frame"] else to
            if to != d["to"] and (to == d["frame"] or to not in self.project.markers):
                d["to"], d["moved"] = to, True
                self.seek.emit(to)
            self.update()
            return
        if d["kind"] == "key":
            c = self.project.find(d["clip"])[1]
            dx, dy = pos.x() - d["x"], pos.y() - d["y"]
            if d["axis"] is None and max(abs(dx), abs(dy)) >= KEY_AXIS_PX:
                # the curve editor: the drag keeps to the way it first went (a one-value row can go up and down)
                d["axis"] = "value" if abs(dy) > abs(dx) and d["start"] is not None else "frame"
            d["pointer"] = pos.y()
            if d["axis"] == "value":
                fine = bool(e.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                v = keyframes.dragged_value(d["params"][0], d["start"], dy, fine)
                if v != d["value"]:
                    d["value"], d["moved"] = v, True
            elif d["axis"] == "frame":
                to = max(0, min(c.frames - 1, d["frame"] + int(round(dx / self.ppf))))
                if to != d["to"]:
                    d["to"], d["moved"] = to, True
                    self.seek.emit(c.start + to)
            self.update()
            return
        if d["kind"] == "range":
            self._range_drag(d, pos)
            return
        if d["kind"] == "trim":
            self._trim_drag(d, pos)
            return
        if d["kind"] == "volume":                        # the volume line: dB by how far it's dragged (Shift: finer)
            t, c = self.project.find(d["clip"])
            body = self.volume_body(self.clip_rect(self.lanes().index(t), c))
            per_px = (VOL_TOP - VOL_BOTTOM) / max(1.0, body.height() if body is not None else 40.0)
            if e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                per_px /= 10
            delta = round(-(pos.y() - d["y"]) * per_px, 1)
            if delta != d["delta"]:
                d["delta"], d["moved"] = delta, True
            self.update()
            return
        if d["kind"] == "fade":                          # a fade handle: the fade's new length (the other kept)
            c = self.project.find(d["clip"])[1]
            other = int(c.get("fade_out" if d["side"] == "in" else "fade_in"))
            dx = (pos.x() - d["x"]) / self.ppf
            n = d["frames"] + (dx if d["side"] == "in" else -dx)
            to = max(0, min(c.frames - other, int(round(n))))
            if to != d["to"]:
                d["to"], d["moved"] = to, True
            self.update()
            return
        if d["kind"] == "trend":                         # a transition's end: its new length
            c = self.project.find(d["clip"])[1]
            edge = int(round((pos.x() - self.x_of(0)) / self.ppf))
            align = c.get("tr_align")
            n = edge - c.start if align == "start" else c.start - edge if align == "end" else 2 * abs(edge - c.start)
            to = max(2, n)
            if to != d["to"]:
                d["to"], d["moved"] = to, True
            self.update()
            return
        if d["kind"] == "curvepoint":                    # up / down: the source frame the point shows
            box, (lo, hi) = d["box"], d["range"]
            v = d["start"] + (d["y"] - pos.y()) / max(1e-6, box.height()) * (hi - lo)
            last = max(1, self.project.media[self.project.find(d["clip"])[1].media].frames - 1)
            v = float(round(max(0.0, min(float(last), v))))
            if v != d["value"]:
                d["value"], d["moved"] = v, True
            self.update()
            return
        if d["kind"] == "speedpoint":
            c = self.project.find(d["clip"])[1]
            to = max(1, min(c.frames - 1, d["rel"] + int(round((pos.x() - d["x"]) / self.ppf))))
            if to != d["to"]:
                d["to"], d["moved"] = to, True
            self.update()
            return
        raw = int(round((pos.x() - d["x"]) / self.ppf))
        if abs(pos.x() - d["x"]) > 3:
            d["moved"] = True
        _t, c = self.project.find(d["clip"])
        if d["kind"] == "move":
            moving = [self.project.find(i)[1] for i in self.selected]
            first = min(x.start for x in moving)
            skip = set(self.selected)
            snapped = self.snap(first + raw, skip)
            if snapped == first + raw:                       # the ends can snap too
                last = max(x.end for x in moving)
                end = self.snap(last + raw, skip)
                raw = end - last
            else:
                raw = snapped - first
            d["delta"] = max(-first, raw)
            d["tracks"] = -int(round((pos.y() - d["y"]) / self.lane_h()))
        else:
            edge = c.start if d["kind"] == "in" else c.end
            d["delta"] = self.snap(edge + raw, {c.id}) - edge
        self.update()

    def mouseReleaseEvent(self, e):
        d, self._drag = self._drag, None
        if not d or d["kind"] == "scrub" or not d.get("moved"):
            self.update()
            return
        if d["kind"] == "marker":
            if d["to"] != d["frame"]:
                a, b = d["frame"], d["to"]
                self.edit(lambda p: markers.move(p, a, b), "Move marker")
            self.update()
            return
        if d["kind"] == "key":
            if d["axis"] == "value" and d["value"] != d["start"]:
                clip, param, f, v = d["clip"], d["params"][0], d["frame"], d["value"]
                self.edit(lambda p: p.set_key_value(clip, param, f, v), "Keyframe value")
            elif d["axis"] == "frame" and d["to"] != d["frame"]:
                clip, ps, a, b = d["clip"], d["params"], d["frame"], d["to"]

                def move(p):
                    c = p.find(clip)[1]
                    for x in ps:
                        if keyframes.key_at(c, x, a):
                            p.move_key(clip, x, a, b)
                self.key_sel = (clip, d["label"], b)
                self.edit(move, "Move keyframe")
            self.update()
            return
        if d["kind"] == "volume":
            c = self.project.find(d["clip"])[1]
            props = self.volume_moved(d, c)
            if d["moved"] and props != {k: c.props.get(k) for k in props}:
                clip = d["clip"]
                self.edit(lambda p: p.set_props([clip], **props), "Clip volume")
            self.update()
            return
        if d["kind"] == "fade":
            if d["to"] != d["frames"]:
                clip, key, to = d["clip"], "fade_" + d["side"], d["to"]
                self.edit(lambda p: p.set_props([clip], **{key: to}), "Fade in" if key == "fade_in" else "Fade out")
            self.update()
            return
        if d["kind"] == "trend":
            if d["to"] != d["frames"]:
                clip, to = d["clip"], d["to"]
                self.edit(lambda p: p.set_transition(clip, to), "Transition length")
            self.update()
            return
        if d["kind"] == "curvepoint":
            if d["value"] != d["start"]:
                clip, rel, value = d["clip"], d["rel"], d["value"]
                last = max(1, self.project.media[self.project.find(clip)[1].media].frames - 1)
                self.edit(lambda p: p.retime(clip, "source_point", p.find(clip)[1].start + rel, value, last),
                          "Retime curve")
            self.update()
            return
        if d["kind"] == "speedpoint":
            if d["to"] != d["rel"]:
                clip, rel, to = d["clip"], d["rel"], d["to"]
                self.edit(lambda p: p.retime(clip, "move_point", p.find(clip)[1].start + rel, to), "Move speed point")
            self.update()
            return
        if d["kind"] == "trim":
            if d["delta"]:
                sel, n = d["sel"], d["delta"]
                self.edit(lambda p: trims.apply(p, sel, n), trims.LABELS[sel["mode"]])
            self.update()
            return
        if d["kind"] == "move" and (d["delta"] or d["tracks"]):
            ids, delta, tracks = sorted(self.selected), d["delta"], d["tracks"]
            video = [i for i in ids if self.project.find(i)[0].kind == "video"]
            shuffle = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier
            if (e.modifiers() & shuffle) == shuffle:                 # Resolve's Ctrl+Shift+drag: shuffle insert
                made = []
                self.edit(lambda p: made.extend(edits.shuffle_insert(p, ids, delta)), "Shuffle insert")
                if made:                                             # the clips came back with new ids: keep them chosen
                    self.selected = set(made)
                    self.selection_changed.emit()
            elif e.modifiers() & Qt.KeyboardModifier.AltModifier:   # Resolve's Alt+drag: copies, originals stay
                self.edit(lambda p: edits.duplicate_move(p, ids, delta, tracks if video else 0), "Duplicate")
            else:
                self.edit(lambda p: p.move(ids, delta, tracks if video else 0), "Move")
        elif d["kind"] in ("in", "out") and d["delta"]:
            clip, edge, delta = d["clip"], d["kind"], d["delta"]
            self.edit(lambda p: p.trim(clip, edge, delta), "Trim")
        self.update()

    def _trim_drag(self, d, pos):
        """A trim drag: the frames moved (snapping the edit point, or a sliding clip's ends), tried on a copy of the
        project that the timeline paints until the release makes it one Undo step."""
        if abs(pos.x() - d["x"]) > 3:
            d["moved"] = True
        sel, raw = d["sel"], int(round((pos.x() - d["x"]) / self.ppf))
        skip = {sel.get("clip"), sel.get("left"), sel.get("right")}
        at = trims.edit_frame(self.project, sel)
        if sel["mode"] == "slide":
            at = self.project.find(sel["clip"])[1].start
        if at is not None and raw:
            raw = self.snap(at + raw, skip) - at
        preview = type(self.project).from_dict(self.project.to_dict())     # the Undo snapshot's copy
        try:
            d["delta"] = trims.apply(preview, sel, raw)
        except EditError:
            d["delta"], preview = 0, None
        d["preview"] = preview if d["delta"] else None
        self.update()

    def _range_drag(self, d, pos):
        """The range from where the drag began to the pointer, over the lanes between (PR7-S's RANGE)."""
        if abs(pos.x() - d["x"]) > 3:
            d["moved"] = True
        lanes = self.lanes()
        i = max(0, min(len(lanes) - 1, self.lane_index(pos.y())))
        lo, hi = sorted((d["lane"], i))
        a, b = sorted((d["a"], self.snap(self.frame_at(pos.x()))))
        self.range = (a, b, frozenset(t.id for t in lanes[lo:hi + 1])) if d["moved"] and b > a else None
        self.update()

    def _key_press(self, e, pos):
        """A press in the KEYFRAMES lane: on a key, choose it and go there (a drag moves it; right-click: easing)."""
        _i, _t, c = self.key_clip()
        hit = self.key_hit(pos)
        if hit is None:
            self.key_sel = None
            if pos.x() >= self.HEAD:
                self.seek.emit(self.frame_at(pos.x()))
            self.update()
            return
        label, ps, f = hit
        self.key_sel = (c.id, label, f)
        self.seek.emit(c.start + f)
        if e.button() == Qt.MouseButton.RightButton:
            self.update()
            self.key_menu.emit(c.id, ps, f, self.mapToGlobal(pos.toPoint()))
            return
        one = len(ps) == 1 and ps[0] in keyframes.CURVE_LIMITS
        start = keyframes.key_at(c, ps[0], f)[1] if one else None
        self._drag = {"kind": "key", "clip": c.id, "label": label, "params": ps, "frame": f, "to": f, "x": pos.x(),
                      "y": pos.y(), "pointer": pos.y(), "axis": None, "start": start, "value": start, "moved": False}
        self.update()

    def clear_range(self) -> bool:
        had, self.range = self.range is not None, None
        self.update()
        return had

    def mouseDoubleClickEvent(self, e):
        flag = self.marker_hit(e.position())
        if flag is not None:
            self._drag = None
            self.marker_edit.emit(flag)
            return
        if e.position().y() < RULER:
            return
        t, c, part = self.hit(e.position())
        if c is not None and self.project.media[c.media].kind in ("compound", "timeline", "multicam"):
            self.selected = {c.id}
            self.selection_changed.emit()
            self.open_compound.emit(c.id)
        elif c is not None and t.kind == "subtitle":
            self.selected = {c.id}
            self.selection_changed.emit()
            self.edit_caption.emit(c.id)
        elif c is not None and self.project.is_title(c) and not self.project.is_adjustment(c):
            self.selected = {c.id}
            self.selection_changed.emit()
            self.edit_title.emit(c.id)
        elif c is not None and part == "body":
            self.seek.emit(c.start)

    wave_zoomed = Signal(int)                   # Alt+Shift+wheel: a step up (+1) or down (-1) of the waveform zoom

    def wheelEvent(self, e):
        steps = e.angleDelta().y() / 120
        mods = e.modifiers()
        if mods & Qt.KeyboardModifier.AltModifier and mods & Qt.KeyboardModifier.ShiftModifier:
            d = e.angleDelta().y() or e.angleDelta().x()          # Qt turns Alt+wheel sideways on some systems
            if d:
                self.wave_zoomed.emit(1 if d > 0 else -1)
            return
        if e.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
            self.zoom(1.25 ** steps, self.frame_at(e.position().x()))
        else:
            self.first = max(0, int(self.first - steps * 60 / self.ppf))
            self.update()

    def _head_click(self, pos, alt: bool = False):
        t = self.lane_at(pos.y())
        if t is None:
            return
        i = self.lanes().index(t)
        lane = self.lane_rect(i)
        head = QRectF(4, lane.top(), self.HEAD - 10, lane.height())
        lock = QRectF(head.right() - 24, head.center().y() - 9, 18, 18)
        eye = QRectF(head.right() - 48, head.center().y() - 9, 18, 18)
        if self.patch_rect(head).adjusted(-3, -3, 3, 3).contains(pos) and t.kind in ("video", "audio"):
            self.edit(lambda p, tid=t.id: edits.set_patch(p, tid), "Destination track")
        elif self.auto_rect(head).adjusted(-2, -3, 1, 3).contains(pos) and t.kind in ("video", "audio"):
            self.edit(lambda p, tid=t.id: edits.set_auto(p, tid), "Auto Track Selector")
        elif lock.adjusted(-3, -3, 3, 3).contains(pos):
            if alt:                                    # Alt+click: every track of this kind follows the new state
                self.edit(lambda p, k=t.kind, on=not t.locked: edits.set_all_tracks(p, k, "locked", on), "Lock tracks")
            else:
                self.edit(lambda p, tid=t.id: setattr(p.track(tid), "locked", not p.track(tid).locked), "Lock track")
        elif eye.adjusted(-3, -3, 3, 3).contains(pos):
            word = "Mute" if t.kind == "audio" else "Hide"
            if alt:
                self.edit(lambda p, k=t.kind, on=not t.hidden: edits.set_all_tracks(p, k, "hidden", on), f"{word} tracks")
            else:
                self.edit(lambda p, tid=t.id: setattr(p.track(tid), "hidden", not p.track(tid).hidden), f"{word} track")

    # ------------------------------------------------------------------ dropping media from the pool
    def dragEnterEvent(self, e):
        md = e.mimeData()
        if md.hasFormat(MEDIA_MIME) or md.hasFormat(TITLE_MIME) or md.hasFormat(TRANSITION_MIME) or \
                md.hasFormat(FX_MIME):
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        if self.project is None:
            return
        if e.mimeData().hasFormat(FX_MIME):                 # an effect: onto a clip of its kind
            t, c, _part = self.hit(e.position())
            want = "audio" if fx.is_audio(bytes(e.mimeData().data(FX_MIME)).decode()) else "video"
            ok = t is not None and c is not None and t.kind == want and not t.locked
            self._fx_drop = (t.id, c.id) if ok else None
            if ok:
                e.acceptProposedAction()
            else:
                e.ignore()
            self.update()
            return
        if e.mimeData().hasFormat(TRANSITION_MIME):         # onto a cut on a track of its kind
            kind = bytes(e.mimeData().data(TRANSITION_MIME)).decode()
            t = self.lane_at(e.position().y())
            want = "audio" if kind in transitions.AUDIO_KINDS else "video"
            c = self.cut_near(t, e.position().x()) if t is not None and t.kind == want and not t.locked else None
            self._tr_drop = (t.id, c.id) if c is not None else None
            if c is None:
                e.ignore()
            else:
                e.acceptProposedAction()
            self.update()
            return
        if e.mimeData().hasFormat(TITLE_MIME):              # a title: video tracks only, five seconds (Resolve)
            t = self.lane_at(e.position().y())
            if t is None or t.kind != "video" or t.locked:
                self._drop = None
                e.ignore()
                self.update()
                return
            self._drop = (t.id, self.snap(self.frame_at(e.position().x())), int(round(5 * self.project.rate)))
            e.acceptProposedAction()
            self.update()
            return
        if not e.mimeData().hasFormat(MEDIA_MIME):
            return
        media_id = bytes(e.mimeData().data(MEDIA_MIME)).decode()
        source, part = self._source_of(e.mimeData())
        t = self.lane_at(e.position().y())
        m = self.project.media.get(media_id) or self.outside(media_id)
        wrong = t is not None and m is not None and (
            (part == "video" and (t.kind != "video" or not m.video)) or
            (part == "audio" and (t.kind != "audio" or not m.audio)))
        if t is None or m is None or t.kind == "subtitle" or wrong:   # never onto a subtitle track; a video-only drag
            self._drop = None                                         # onto video tracks, audio-only onto audio
            e.ignore()
            self.update()
            return
        at = self.snap(self.frame_at(e.position().x()))
        if m.kind == "file":
            s_in, s_out = edits.source_span(m, self.project.rate, source)
            self._drop = (t.id, at, s_out - s_in + 1)                    # a picture: five seconds (Resolve)
        else:
            self._drop = (t.id, at, m.frames)
        e.acceptProposedAction()
        self.update()

    @staticmethod
    def _source_of(md):
        """A source viewer drag's (In, Out) and part ("all" / "video" / "audio"); a pool drag's is the whole clip."""
        if not md.hasFormat(SOURCE_MIME):
            return (None, None), "all"
        import json
        d = json.loads(bytes(md.data(SOURCE_MIME)).decode())
        return (d.get("in"), d.get("out")), d.get("part", "all")

    def dragLeaveEvent(self, e):
        self._drop = self._tr_drop = self._fx_drop = None
        self.update()

    def dropEvent(self, e):
        if e.mimeData().hasFormat(FX_MIME):
            drop, self._fx_drop = self._fx_drop, None
            if drop is not None:
                self.fx_dropped.emit(drop[1], bytes(e.mimeData().data(FX_MIME)).decode())
                e.acceptProposedAction()
            self.update()
            return
        if e.mimeData().hasFormat(TRANSITION_MIME):
            drop, self._tr_drop = self._tr_drop, None
            if drop is not None:
                self.transition_dropped.emit(drop[1], bytes(e.mimeData().data(TRANSITION_MIME)).decode())
                e.acceptProposedAction()
            self.update()
            return
        drop, self._drop = self._drop, None
        if drop is None:
            return
        if e.mimeData().hasFormat(TITLE_MIME):
            self.place_title(bytes(e.mimeData().data(TITLE_MIME)).decode(), drop[0], drop[1])
            e.acceptProposedAction()
            return
        source, part = self._source_of(e.mimeData())
        raw = bytes(e.mimeData().data(MEDIA_MIME)).decode()
        sub = self.sub_range(raw)
        if sub is not None:                      # a subclip: its parent, its frames
            raw, source = sub
        media_id = self.take(raw)
        if media_id is None:                     # a power bin's file that can't be read now
            return
        self.place(media_id, drop[0], drop[1], source, part)
        e.acceptProposedAction()

    def place(self, media_id: str, track_id: str, at: int, source=(None, None), part: str = "all"):
        """Media dropped on a track: on a video track its sound goes to A1 (the first unlocked audio track); on an
        audio track only its sound goes there (Resolve's). From the source viewer: its In..Out, and with `part` only
        the picture ("video") or only the sound ("audio")."""
        p = self.project
        m = p.media[media_id]
        t = p.track(track_id)
        if m.kind == "file":
            s_in, out = edits.source_span(m, p.rate, source)
        else:
            s_in, out = 0, None
        if t.kind == "video":
            audio = next((a.id for a in p.audio_tracks() if not a.locked), None) if m.audio and part == "all" else None
            video = t.id if m.video else None
        else:
            video, audio = None, t.id
        made = []
        self.edit(lambda p: made.extend(p.place(media_id, video, audio, at, s_in, out)), "Place clip")
        self.selected = {c.id for c in made}
        self.selection_changed.emit()

    def place_title(self, kind: str, track_id: str, at: int):
        """A title from the Effects library dropped on a video track (overwriting what's there), then selected."""
        made = []
        self.edit(lambda p: made.append(p.add_title(kind, track_id, at)),
                  "Add adjustment clip" if kind == "adjustment" else "Add title")
        if made:
            self.selected = {made[0].id}
            self.selection_changed.emit()

    # ------------------------------------------------------------------ painting
    def paintEvent(self, e):
        d = self._drag
        if d and d.get("kind") == "trim" and d.get("preview") is not None:
            real, self.project = self.project, d["preview"]     # a trim being dragged: paint its result
            try:
                self._paint(e)
            finally:
                self.project = real
        else:
            self._paint(e)

    def _paint(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(theme.DOCK_BOTTOM))
        if self.project is None:
            return
        self._ruler(p)
        drag = self._drag if self._drag and self._drag.get("moved") else None
        for i, t in enumerate(self.lanes()):
            lane = self.lane_rect(i)
            p.fillRect(QRectF(self.HEAD, lane.top(), self.width() - self.HEAD, lane.height()),
                       QColor(theme.DOCK_TOP if t.kind == "audio" else theme.ALT_ROW))
            p.save()
            p.setClipRect(QRectF(self.HEAD, lane.top(), self.width() - self.HEAD, lane.height()))
            for c in t.clips:
                r = self.clip_rect(i, c)
                if drag and c.id in self.selected and drag["kind"] == "move":
                    self._clip(p, t, c, r, ghost=True)
                    j = i
                    if t.kind == "video" and drag["tracks"]:
                        j = max(0, min(len(self.project.video_tracks()) - 1, i - drag["tracks"]))
                    moved = self.clip_rect(j, c).translated(drag["delta"] * self.ppf, 0)
                    self._clip(p, t, c, moved, lifted=True)
                    continue
                if drag and c.id == drag.get("clip") and drag["kind"] in ("in", "out"):
                    if drag["kind"] == "in":
                        r = r.adjusted(drag["delta"] * self.ppf, 0, 0, 0)
                    else:
                        r = r.adjusted(0, 0, drag["delta"] * self.ppf, 0)
                self._clip(p, t, c, r)
            for c in t.clips:
                frames = drag["to"] if drag and drag["kind"] == "trend" and drag["clip"] == c.id else None
                r = self.transition_rect(i, t, c, frames)
                if r is not None:
                    self._transition(p, t, c, r, c.id == self.tr_selected)
            if self._fx_drop and self._fx_drop[0] == t.id:       # the clip the effect will go on
                c = self.project.find(self._fx_drop[1])[1]
                p.setPen(QPen(QColor(ORANGE), 2, Qt.PenStyle.DashLine))
                p.setBrush(QColor(255, 122, 26, 40))
                p.drawRoundedRect(self.clip_rect(i, c), 4, 4)
            if self._tr_drop and self._tr_drop[0] == t.id:
                c = self.project.find(self._tr_drop[1])[1]
                half = self.project.rate / 2
                r = QRectF(self.x_of(c.start - half), lane.top() + 3, self.project.rate * self.ppf, lane.height() - 6)
                p.setPen(QPen(QColor(ORANGE), 1.5, Qt.PenStyle.DashLine))
                p.setBrush(QColor(255, 122, 26, 50))
                p.drawRoundedRect(r, 4, 4)
            if self._drop and self._drop[0] == t.id:
                _tid, at, n = self._drop
                r = QRectF(self.x_of(at), lane.top() + 3, n * self.ppf, lane.height() - 6)
                p.setPen(QPen(QColor(ORANGE), 1.5, Qt.PenStyle.DashLine))
                p.setBrush(QColor(255, 122, 26, 50))
                p.drawRoundedRect(r, 4, 4)
            p.restore()
            self._head(p, t, lane)
        self._key_lane(p)
        self._range_band(p)
        self._gap_band(p)
        self._trim_marks(p)
        self._markers_and_playhead(p)

    def _key_lane(self, p):
        """The open KEYFRAMES lane (the mock-up's): the head boxed in orange with the rows' names; per row the value's
        course from the first key to the last, the keys as diamonds, the chosen one white with an orange ring."""
        kc, band = self.key_clip(), self.key_band()
        if kc is None:
            return
        _i, t, c = kc
        rows = self.key_rows(t, c)
        p.fillRect(QRectF(0, band.top(), self.HEAD, band.height()), QColor(theme.DOCK_BOTTOM))
        head = QRectF(4, band.top() + 1, self.HEAD - 10, band.height() - 2)
        p.setPen(QPen(QColor(ORANGE), 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(head, 4, 4)
        p.setFont(font(10, True))
        p.setPen(QColor(ORANGE))
        p.drawText(QRectF(head.left() + 8, band.top() + 2, head.width(), KEY_TOP),
                   Qt.AlignmentFlag.AlignVCenter, "KEYFRAMES")
        area = QRectF(self.HEAD, band.top(), self.width() - self.HEAD, band.height())
        p.fillRect(area, QColor(theme.DOCK_TOP))
        x0, x1 = self.x_of(c.start), self.x_of(c.end)
        p.save()
        p.setClipRect(area)
        p.fillRect(QRectF(x0, band.top(), x1 - x0, band.height()), QColor(theme.ALT_ROW))
        p.restore()
        drag = self._drag if self._drag and self._drag.get("kind") == "key" else None
        for n, (label, ps) in enumerate(rows):
            row = self.key_row_rect(band, n)
            p.setFont(font(9, True))
            p.setPen(QColor(theme.TEXT_DIM))
            p.drawText(QRectF(head.left() + 8, row.top(), head.width() - 10, row.height()),
                       Qt.AlignmentFlag.AlignVCenter, label)
            p.save()
            p.setClipRect(area)
            if n:
                line = QColor(theme.TEXT_DIM)
                line.setAlpha(40)
                p.setPen(QPen(line, 1))
                p.drawLine(QPointF(x0, row.top()), QPointF(x1, row.top()))
            fs = keyframes.frames(c, ps)
            path = QPainterPath()                     # the row's line from the first key to the last
            steps = max(1, int((fs[-1] - fs[0]) * self.ppf / 3))
            for j in range(steps + 1):
                fr = fs[0] + (fs[-1] - fs[0]) * j / steps
                pt = QPointF(self.x_of(c.start + fr), self.key_y(c, ps, fr, row))
                path.lineTo(pt) if j else path.moveTo(pt)
            p.setPen(QPen(QColor(ORANGE), 1.4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
            for f in fs:
                at = f
                if drag and drag["label"] == label and drag["frame"] == f:
                    at = drag["to"]
                chosen = self.key_sel == (c.id, label, f)
                pt = QPointF(self.x_of(c.start + at), self.key_y(c, ps, f, row))
                held = drag and drag["label"] == label and drag["frame"] == f and drag["axis"] == "value"
                if held:                               # a value drag: the key follows the pointer, its value beside it
                    pt.setY(max(row.top() + 4, min(row.bottom() - 4, drag["pointer"])))
                    p.setFont(font(9, True))
                    p.setPen(QColor("#FFFFFF"))
                    p.drawText(QRectF(pt.x() + 9, row.top(), 90, row.height()), Qt.AlignmentFlag.AlignVCenter,
                               key_text(ps[0], drag["value"]))
                d = 5.5 if chosen else 4.5
                p.setPen(QPen(QColor(ORANGE), 1.6) if chosen else Qt.PenStyle.NoPen)
                p.setBrush(QColor("#FFFFFF") if chosen else QColor(ORANGE))
                p.drawPolygon([QPointF(pt.x(), pt.y() - d), QPointF(pt.x() + d, pt.y()), QPointF(pt.x(), pt.y() + d),
                               QPointF(pt.x() - d, pt.y())])
            p.restore()

    def _gap_band(self, p):
        """The chosen gap: shaded in its track, outlined in the family gradient."""
        if self.gap is None:
            return
        tid, a, b = self.gap
        lanes = self.lanes()
        i = next((k for k, t in enumerate(lanes) if t.id == tid), None)
        if i is None:
            return
        lane = self.lane_rect(i)
        x0, x1 = max(self.HEAD, self.x_of(a)), self.x_of(b)
        if x1 <= x0:
            return
        r = QRectF(x0, lane.top() + 3, x1 - x0, lane.height() - 6)
        p.save()
        p.setClipRect(QRectF(self.HEAD, 0, self.width() - self.HEAD, self.height()))
        p.fillRect(r, QColor(255, 122, 26, 50))
        p.setPen(QPen(theme.family_gradient(r.left(), 0, r.right(), 0), 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, 4, 4)
        p.restore()

    def _range_band(self, p):
        """The RANGE tool's stretch, shaded over its tracks (and marked on the ruler)."""
        if self.range is None:
            return
        a, b, ids = self.range
        x0, x1 = max(self.HEAD, self.x_of(a)), self.x_of(b)
        if x1 <= x0:
            return
        p.save()
        p.setClipRect(QRectF(self.HEAD, 0, self.width() - self.HEAD, self.height()))
        p.fillRect(QRectF(x0, RULER - 5, x1 - x0, 5), QColor(ORANGE))
        for i, t in enumerate(self.lanes()):
            if t.id in ids:
                lane = self.lane_rect(i)
                p.fillRect(QRectF(x0, lane.top(), x1 - x0, lane.height()), QColor(255, 122, 26, 60))
                p.setPen(QPen(QColor(ORANGE), 1.2))
                p.drawLine(QPointF(self.x_of(a), lane.top()), QPointF(self.x_of(a), lane.bottom()))
                p.drawLine(QPointF(x1, lane.top()), QPointF(x1, lane.bottom()))
        p.restore()

    def _ruler(self, p):
        p.fillRect(QRectF(self.HEAD, 0, self.width() - self.HEAD, RULER), QColor(theme.TAB_FRAME))
        fps = self.project.rate
        # a label every step seconds so they don't run into each other
        step = next(s for s in (1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 1800, 3600) if s * fps * self.ppf >= 90)
        tick = step * fps / 5                       # frames between ticks; labels on every fifth
        k = int(self.first // tick)
        names = [r.adjusted(-4, 0, 4, 0) for _f, r, _t in self._marker_names()]
        p.setFont(font(10))
        while self.x_of(k * tick) < self.width():
            frame = int(round(k * tick))
            x = self.x_of(frame)
            big = k % 5 == 0
            if x >= self.HEAD:
                p.setPen(QPen(QColor(theme.TEXT_DIM), 1))
                p.drawLine(QPointF(x, RULER - (10 if big else 4)), QPointF(x, RULER))
                shown = timecode(frame + self.project.start_tc, fps)         # the timeline's Starting Timecode
                label = QRectF(x + 3, 2, p.fontMetrics().horizontalAdvance(shown), 14)
                if big and x + 80 < self.width() and not any(label.intersects(r) for r in names):
                    p.drawText(label, Qt.AlignmentFlag.AlignLeft, shown)   # a marker's name wins
            k += 1

    def _head(self, p, t, lane):
        p.fillRect(QRectF(0, lane.top(), self.HEAD, lane.height()), QColor(theme.DOCK_BOTTOM))
        head = QRectF(4, lane.top(), self.HEAD - 10, lane.height())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.WIDGET))
        p.drawRoundedRect(head, 5, 5)
        if t.get("track_color") in markers.COLORS:           # Change Track Color: a strip down the head's left edge
            p.setBrush(QColor(markers.COLORS[t.get("track_color")]))
            p.drawRoundedRect(QRectF(head.left(), head.top() + 4, 4, head.height() - 8), 2, 2)
        self._patch(p, t, self.patch_rect(head))
        if t.kind in ("video", "audio"):
            self._auto(p, t, self.auto_rect(head))
        lock = QRectF(head.right() - 24, head.center().y() - 9, 18, 18)
        eye = QRectF(head.right() - 48, head.center().y() - 9, 18, 18)
        on, off = QColor(ORANGE), QColor(theme.TEXT_DIM)
        p.setPen(QPen(on if t.locked else off, 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(lock.left() + 3, lock.top() + 8, 12, 9), 1.5, 1.5)
        p.drawArc(QRectF(lock.left() + 5, lock.top() + 2, 8, 10), 0, 180 * 16)
        if t.kind != "audio":
            p.setPen(QPen(on if t.hidden else off, 1.4))
            path = QPainterPath()
            path.moveTo(eye.left() + 1, eye.center().y())
            path.quadTo(eye.center().x(), eye.top() - 1, eye.right() - 1, eye.center().y())
            path.quadTo(eye.center().x(), eye.bottom() + 1, eye.left() + 1, eye.center().y())
            p.drawPath(path)
            p.drawEllipse(eye.center(), 2.5, 2.5)
            if t.hidden:
                p.drawLine(eye.topLeft() + QPointF(2, 2), eye.bottomRight() - QPointF(2, 2))
        else:
            widgets.draw_icon(p, "volume", eye, on if t.hidden else off, 1.4)
            if t.hidden:
                p.setPen(QPen(on, 1.4))
                p.drawLine(eye.topLeft() + QPointF(2, 2), eye.bottomRight() - QPointF(2, 2))

    @staticmethod
    def auto_rect(head: QRectF) -> QRectF:
        """Resolve's Auto Track Selector box, between the track's name and the eye."""
        return QRectF(head.left() + 43, head.center().y() - 8, 16, 16)

    def _auto(self, p, t, r):
        """On: an orange box with a filled square in it; off: a dim empty box (this track stays put on ripples)."""
        on = t.props.get("auto") != "off"
        colour = QColor(ORANGE) if on else QColor(theme.TEXT_DIM)
        p.setPen(QPen(colour, 1.3))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r.adjusted(2, 2, -2, -2), 2, 2)
        if on:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(colour)
            p.drawRect(r.adjusted(5.5, 5.5, -5.5, -5.5))

    @staticmethod
    def patch_rect(head: QRectF) -> QRectF:
        """The track's name = Resolve's destination control."""
        return QRectF(head.left() + 5, head.center().y() - 10, 36, 20)

    def _patch(self, p, t, r):
        """The destination track's name on the family gradient, the others plain; an unplugged kind's struck out."""
        p.setFont(font(12, True))
        if t.kind in ("video", "audio"):
            dest = edits.destination(self.project, t.kind)
            if dest is t:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(theme.family_gradient(r.left(), 0, r.right(), 0))
                p.drawRoundedRect(r, 4, 4)
                p.setPen(QColor("#FFFFFF"))
                p.drawText(r, Qt.AlignmentFlag.AlignCenter, t.name)
                return
            if dest is None and t.props.get("patch") == "off":
                p.setPen(QPen(QColor(theme.TEXT_DIM), 1.2, Qt.PenStyle.DashLine))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 4, 4)
                p.setPen(QColor(theme.TEXT_DIM))
                p.drawText(r, Qt.AlignmentFlag.AlignCenter, t.name)
                p.drawLine(QPointF(r.left() + 6, r.center().y()), QPointF(r.right() - 6, r.center().y()))
                return
        p.setPen(QColor(theme.TEXT))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, t.name)

    def _caption(self, p, c, r):
        from . import subtitles
        p.fillRect(r, QColor("#1E1418"))
        p.fillRect(QRectF(r.left(), r.top(), 3, r.height()), QColor(ORANGE))
        words = " / ".join(x for x in subtitles.text(c).split("\n") if x.strip())
        p.setPen(QColor("#FFFFFF"))
        p.setFont(font(11))
        box = r.adjusted(8, 2, -4, -2)
        p.drawText(box, Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(words, Qt.TextElideMode.ElideRight, int(max(0.0, box.width()))))

    def _clip_markers(self, p, c, r):
        """Clip markers: a small flag in the name bar in the marker's colour, a line down the clip under it."""
        for frame, m in clipmarkers.shown(c):
            x = self.x_of(frame)
            if not r.left() - 1 <= x <= r.right() + 1:
                continue
            colour = QColor(markers.COLORS.get(m["color"], markers.COLORS[markers.DEFAULT_COLOR]))
            line = QColor(colour)
            line.setAlpha(150)
            p.setPen(QPen(line, 1))
            p.drawLine(QPointF(x, r.top() + NAME_H), QPointF(x, r.bottom()))
            flag = QPainterPath()
            flag.moveTo(x - 4, r.top() + 2)
            flag.lineTo(x + 4, r.top() + 2)
            flag.lineTo(x + 4, r.top() + NAME_H - 6)
            flag.lineTo(x, r.top() + NAME_H - 2)
            flag.lineTo(x - 4, r.top() + NAME_H - 6)
            flag.closeSubpath()
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(colour)
            p.drawPath(flag)

    def _fades(self, p, t, c, r):
        """A clip's fades as dark wedges from its ends (the picture or sound faded), and Resolve's fade handles under
        the top corners while the pointer is on the clip or it's chosen; a dragged fade shows its new length."""
        if self.project.is_title(c) and self.project.is_adjustment(c):
            return
        d = self._drag if self._drag and self._drag.get("kind") == "fade" and self._drag["clip"] == c.id else None
        top = r.top() + NAME_H
        for side in ("in", "out"):
            n = d["to"] if d and d["side"] == side else int(c.get("fade_" + side))
            if n:
                w = min(n * self.ppf, r.width())
                x0, x1 = (r.left(), r.left() + w) if side == "in" else (r.right(), r.right() - w)
                wedge = QPainterPath()
                wedge.moveTo(x0, top)
                wedge.lineTo(x1, top)
                wedge.lineTo(x0, r.bottom())
                wedge.closeSubpath()
                p.fillPath(wedge, QColor(0, 0, 0, 120))
                p.setPen(QPen(QColor(theme.ON_DARK), 1))
                p.drawLine(QPointF(x0, r.bottom()), QPointF(x1, top))
        if c.id == self._hover or c.id in self.selected or d:
            i = self.lanes().index(t) if t in self.lanes() else None
            if i is None:
                return
            for side in ("in", "out"):
                h = self.fade_handle(i, c, side, d["to"] if d and d["side"] == side else None)
                if h is not None:
                    p.setPen(QPen(QColor(0, 0, 0, 160), 1))
                    p.setBrush(QColor(theme.ON_DARK))
                    p.drawRect(h)

    def _volume(self, p, t, c, r):
        """Resolve's volume overlay: a thin line through the sound clip at its level (the points' envelope when it has
        them); a drag shows the new level in dB beside the pointer."""
        body = self.volume_body(r)
        if body is None:
            return
        d = self._drag if self._drag and self._drag.get("kind") == "volume" and self._drag["clip"] == c.id else None
        shown = c
        if d is not None:
            shown = Clip(c.id, c.media, c.start, c.src_in, c.src_out, props={**c.props, **self.volume_moved(d, c)})
        n = max(2, int(r.width() / 3))
        line = QPainterPath()
        for k in range(n + 1):
            f = c.frames * k / n
            pt = QPointF(r.left() + r.width() * k / n, self.volume_y(body, audio.base_db(shown, f)))
            line.moveTo(pt) if k == 0 else line.lineTo(pt)
        hot = d is not None or c.id == self._hover or c.id in self.selected
        p.setPen(QPen(QColor(theme.ON_DARK if hot else theme.TEXT_DIM), 1.5 if hot else 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(line)
        if d is not None:
            db = audio.base_db(shown, 0)
            p.setFont(font(9, True))
            p.setPen(QColor(theme.ON_DARK))
            y = self.volume_y(body, db)
            p.drawText(QRectF(r.left() + 6, y - 16 if y - 16 > body.top() else y + 2, 90, 14),
                       Qt.AlignmentFlag.AlignLeft, f"{db:+.1f} dB")

    def _cache_line(self, p, c, r):
        """Resolve's render cache line along the top of the clip: pearl once cached, the family red while waiting."""
        state = self.cache_state.get(c.id)
        if not state:
            return
        p.fillRect(QRectF(r.left(), r.top(), r.width(), 3),
                   QColor(markers.COLORS["pearl"] if state == "done" else theme.ACCENT))

    def _flags(self, p, c, r):
        """Resolve's clip flags: small squares in their colours at the right end of the name bar."""
        from . import flags
        shown = flags.of(c)
        if not shown or r.width() < 30:
            return
        size = NAME_H - 8
        x = r.right() - 4 - size
        p.setPen(QPen(QColor(0, 0, 0, 140), 1))            # a dark edge: pearl and onyx flags still show
        for name in reversed(shown):
            if x < r.left() + 4:
                break
            p.setBrush(QColor(markers.COLORS[name]))
            p.drawRect(QRectF(x, r.top() + 4, size, size))
            x -= size + 3

    def _clip(self, p, t, c, r, ghost=False, lifted=False):
        m = self.project.media[c.media]
        p.save()
        if ghost:
            p.setOpacity(0.3)
        elif c.props.get("disabled"):                     # switched off (D): Resolve dims it
            p.setOpacity(0.35)
        path = QPainterPath()
        path.addRoundedRect(r, 4, 4)
        p.setClipPath(path, Qt.ClipOperation.IntersectClip)
        if t.kind == "subtitle":                             # a caption: onyx with an orange edge and its words
            self._caption(p, c, r)
            p.restore()
            if c.id in self.selected or lifted:
                p.setPen(QPen(theme.family_gradient(r.left(), 0, r.right(), 0), 2.5))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(r, 4, 4)
            return
        if self.project.is_title(c):                         # the mock-up's title: a gradient bar, "T" and its text
            bar = QRectF(r.left(), r.top(), r.width(), min(r.height(), 26))
            p.fillRect(r, theme.family_gradient(r.left(), 0, r.right(), 0, brightness=theme.DIM))
            p.fillRect(bar, theme.family_gradient(bar.left(), 0, bar.right(), 0))
            p.setPen(QColor("#FFFFFF"))
            p.setFont(font(12, True))
            adjust = self.project.is_adjustment(c)
            p.drawText(QRectF(bar.left() + 8, bar.top(), 16, bar.height()), Qt.AlignmentFlag.AlignVCenter,
                       "A" if adjust else "T")
            p.setFont(font(11, True))
            text = "ADJUSTMENT CLIP" if adjust else (str(c.get("text")).split("\n")[0] or m.name).upper()
            p.drawText(QRectF(bar.left() + 22, bar.top(), max(0.0, bar.width() - 26), bar.height()),
                       Qt.AlignmentFlag.AlignVCenter, p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight,
                                                                                 int(max(0.0, bar.width() - 26))))
            p.restore()
            if keyframes.any_keys(c) and r.width() > 40:
                self._key_toggle(p, c, r)
            if c.id in self.selected or lifted:
                p.setPen(QPen(theme.family_gradient(r.left(), 0, r.right(), 0), 2.5))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(r, 4, 4)
            return
        from . import edits as _edits
        tint = (_edits.media_color(self.project, c) if self.project is not None else c.props.get("clip_color")) \
            or t.get("track_color")                                              # the clip's / media's, else its track's
        tint = QColor(markers.COLORS[tint]) if tint in markers.COLORS else None   # Resolve's Clip / Track Color
        if tint is not None and t.kind == "audio":           # sound: the body in that colour
            body = QColor(tint)
            body.setAlpha(110)
            p.fillRect(r, QColor("#140C10"))
            p.fillRect(r, body)
            self._wave(p, c, r)
        elif t.kind == "video":
            g = theme.family_gradient(r.left(), r.top(), r.right(), r.bottom(), brightness=theme.DIM)
            p.fillRect(r, g)
            img = self.thumbs(c.media) if self.video_view != "none" else None
            if img is not None and not img.isNull():       # the clip's picture along it (the mock-up's filmstrip)
                body = QRectF(r.left(), r.top() + 16, r.width(), r.height() - 16)
                tw = body.height() * img.width() / max(1, img.height())
                if self.video_view == "thumbnail":         # Resolve's Thumbnail view: head and tail only
                    p.drawImage(QRectF(body.left(), body.top(), tw, body.height()), img)
                    if body.width() > 2 * tw + 4:
                        p.drawImage(QRectF(body.right() - tw, body.top(), tw, body.height()), img)
                else:
                    x = body.left()
                    while x < body.right():
                        p.drawImage(QRectF(x, body.top(), tw, body.height()), img)
                        x += tw + 1
        else:
            p.fillRect(r, QColor("#2E1A1C"))
            self._wave(p, c, r)
        p.fillRect(QRectF(r.left(), r.top(), r.width(), NAME_H), QColor(20, 12, 16, 220))
        if tint is not None and t.kind == "video":           # picture: the name bar, so the filmstrip stays
            bar = QColor(tint)
            bar.setAlpha(200)
            p.fillRect(QRectF(r.left(), r.top(), r.width(), NAME_H), bar)
        if c.props.get("disabled"):
            name_font = font(10, True)
            name_font.setStrikeOut(True)
            p.setFont(name_font)
        p.setPen(QColor("#FFFFFF"))
        if not c.props.get("disabled"):
            p.setFont(font(10, True))
        name = m.name
        if c.media in self.offline:                          # Resolve's "Media Offline"
            name += "  ·  MEDIA OFFLINE"
        if speed.retimed(c):
            segs = speed.clip_segments(c)
            name += "  ·  " + (speed.label(segs[0][2]) if len(segs) == 1 else "RETIMED")
        p.drawText(QRectF(r.left() + 6, r.top(), r.width() - 8, NAME_H), Qt.AlignmentFlag.AlignVCenter, name)
        self._clip_markers(p, c, r)
        self._flags(p, c, r)
        self._dups(p, c, r)
        self._boring(p, c, r)
        self._cache_line(p, c, r)
        if not ghost:
            self._fades(p, t, c, r)
            if t.kind == "audio":
                self._volume(p, t, c, r)
        if c.id in self.retime_ids:
            self._speed_bar(p, t, c, r)
        if c.id in self.curve_ids and r.height() > NAME_H + 16:
            self._retime_curve(p, c, r)
        p.restore()
        if keyframes.any_keys(c) and r.width() > 40:
            self._key_toggle(p, c, r)
        if c.id in self.selected or lifted:
            p.setPen(QPen(theme.family_gradient(r.left(), 0, r.right(), 0), 2.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r, 4, 4)

    def _speed_bar(self, p, t, c, r):
        """The retime controls (the mock-up's): the speed bar with each segment's speed and ▾, chevrons over the
        picture for each segment (closer together = faster), handles at the speed points."""
        bar = self.speed_bar(r)
        p.fillRect(bar, QColor(theme.TAB_FRAME))
        drag = self._drag if self._drag and self._drag.get("kind") == "speedpoint" and \
            self._drag["clip"] == c.id else None
        for seg, a, _n, pct in self.speed_parts(c, r):
            p.setPen(QColor(PINK if pct == 0 else (ORANGE if pct != 100 else theme.TEXT)))
            p.setFont(font(10, True))
            pad = 12 if a else 6                         # past the speed point's handle
            if seg.width() > 28 + pad:
                p.drawText(seg.adjusted(pad, 0, -14, 0), Qt.AlignmentFlag.AlignVCenter, speed.label(pct))
            p.setPen(QColor(theme.TEXT_DIM))
            if seg.width() > 14:
                p.drawText(seg.adjusted(0, 0, -4, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, "▾")
            if t.kind != "video" or r.height() < NAME_H + SPEED_H + 14:
                continue
            band = QRectF(seg.left(), r.bottom() - 14, seg.width(), 11)
            p.fillRect(band, QColor(20, 12, 16, 150))
            p.setPen(QPen(QColor(PINK if pct == 0 else ORANGE), 1.3))
            if pct == 0:
                cx = band.center().x()
                for dx in (-3, 3):
                    p.drawLine(QPointF(cx + dx, band.top() + 2), QPointF(cx + dx, band.bottom() - 2))
                continue
            step = max(6.0, 28 * 100 / abs(pct))
            d = 1 if pct > 0 else -1
            cx = band.left() + step / 2
            while cx < band.right() - 3:
                p.drawPolyline([QPointF(cx - 2.5 * d, band.top() + 2), QPointF(cx + 2.5 * d, band.center().y()),
                                QPointF(cx - 2.5 * d, band.bottom() - 2)])
                cx += step
        for rel in speed.points(c):
            x = self.x_of(c.start + (drag["to"] if drag and drag["rel"] == rel else rel))
            ink = QColor(theme.TEXT)                     # light on OBSIDIAN, dark on AURORA's pale bar
            p.setPen(QPen(ink, 1.2))
            p.drawLine(QPointF(x, bar.top()), QPointF(x, r.bottom()))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(ink)
            p.drawPolygon([QPointF(x - 5, bar.top()), QPointF(x + 5, bar.top()), QPointF(x, bar.top() + 6)])

    def _retime_curve(self, p, c, r):
        """Resolve's Retime Curve: the source frame each clip frame shows (a dark band behind it), dots at the speed
        points (dragged up or down: the frame the point shows)."""
        box = self.curve_rect(c, r)
        rng = self.curve_range(c)
        drag = self._drag if self._drag and self._drag.get("kind") == "curvepoint" and \
            self._drag["clip"] == c.id else None
        if drag:
            rng = drag["range"]
        pts = [(rel, drag["value"] if drag and rel == drag["rel"] else s) for rel, s in speed.curve(c)]
        p.fillRect(box, QColor(20, 12, 16, 170))
        line = [QPointF(self.x_of(c.start + rel + (0 if k == 0 else 1 if k == len(pts) - 1 else 0.5)),
                        self.curve_y(box, rng, s)) for k, (rel, s) in enumerate(pts)]
        p.setPen(QPen(QColor(ORANGE), 1.6))
        p.drawPolyline(line)
        p.setPen(Qt.PenStyle.NoPen)
        for k, pt in enumerate(line):
            if 0 < k < len(line) - 1:
                p.setBrush(QColor(theme.TEXT) if not drag or pts[k][0] != drag["rel"] else QColor(PINK))
                p.drawEllipse(pt, 4, 4)
        if drag:
            p.setPen(QColor(theme.TEXT))
            p.setFont(font(10, True))
            p.drawText(box.adjusted(4, 2, -4, 0), Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft,
                       f"SOURCE FRAME {int(drag['value'])}")

    def _key_toggle(self, p, c, r):
        """The ◆ key on the name bar: lit while the clip's KEYFRAMES lane is open."""
        k = self.key_toggle_rect(r)
        open_ = self.keys_open == c.id
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(ORANGE) if open_ else QColor(20, 12, 16, 230))
        p.drawRoundedRect(k, 2, 2)
        m = k.center()
        p.setBrush(QColor("#FFFFFF") if open_ else QColor(ORANGE))
        p.drawPolygon([QPointF(m.x(), m.y() - 3.5), QPointF(m.x() + 3.5, m.y()), QPointF(m.x(), m.y() + 3.5),
                       QPointF(m.x() - 3.5, m.y())])

    def _wave(self, p, c, r):
        peaks = self.peaks(c.media) if self.show_waves else None
        if not peaks:
            return
        mid = r.center().y() + 6
        half = (r.height() - 22) / 2
        top, bottom = [], []
        n = max(2, int(r.width() / 2))
        for k in range(n + 1):
            f = c.src_in + int(c.frames * k / n)
            if speed.retimed(c):                          # the sound the retimed frame plays
                f = int(round(speed.source_at(c, f)))
            v = (peaks[min(len(peaks) - 1, f)] if f < len(peaks) else 0.0) * self.wave_zoom
            x = r.left() + r.width() * k / n
            top.append(QPointF(x, wave_top(mid, half, v, self.rectified)))
            bottom.append(QPointF(x, wave_foot(mid, half, v, self.rectified)))
        wave = QPainterPath(top[0])
        for pt in top[1:]:
            wave.lineTo(pt)
        for pt in reversed(bottom):
            wave.lineTo(pt)
        wave.closeSubpath()
        colour = QColor(PEACH)
        colour.setAlphaF(0.85)
        p.fillPath(wave, colour)

    def _transition(self, p, t, c, box: QRectF, chosen: bool):
        """A transition's box: dark, its name and a diagonal (video) or the cross fade's curves (audio); chosen: the
        family gradient round it and its ends to drag."""
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(20, 12, 16, 235))
        p.drawRoundedRect(box, 4, 4)
        if t.kind == "audio":
            kind = transitions.kind_of(c, True)
            for side, colour in ((0, PEACH), (1, ORANGE)):
                pts = []
                for k in range(21):
                    g = transitions.gains(kind, k / 20)[side]
                    pts.append(QPointF(box.left() + 3 + k / 20 * (box.width() - 6),
                                       box.bottom() - 3 - g * (box.height() - 6)))
                p.setPen(QPen(QColor(colour), 1.3))
                p.drawPolyline(pts)
        else:
            p.setPen(QPen(QColor(255, 255, 255, 120), 1))
            p.drawLine(box.bottomLeft() + QPointF(3, -3), box.topRight() + QPointF(-3, 3))
            name = transitions.name(transitions.kind_of(c, False)).upper()
            p.setFont(font(8.5, True))
            text = p.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, int(box.width() - 6))
            if box.width() > 40 and text != "…":
                p.setPen(QColor("#FFFFFF" if chosen else theme.ON_DARK))
                p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        p.setPen(QPen(theme.family_gradient(box.left(), 0, box.right(), 0), 2.2) if chosen
                 else QPen(QColor(theme.TEXT_DIM), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(box, 4, 4)
        if chosen:                                   # its ends: drag to change the length
            for x in (box.left(), box.right()):
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(ORANGE))
                p.drawRoundedRect(QRectF(x - 2, box.center().y() - 8, 4, 16), 2, 2)
        p.restore()

    def marker_frames(self) -> dict:
        """Where each marker is drawn: its own frame, or where it's being dragged to."""
        d = self._drag
        out = {f: f for f in self.project.markers}
        if d and d.get("kind") == "marker":
            out[d["frame"]] = d["to"]
        return out

    def marker_hit(self, pos) -> int | None:
        """The marker whose flag is under `pos` (on the ruler), the nearest one."""
        if self.project is None or pos.y() >= RULER or pos.x() < self.HEAD:
            return None
        near = [(abs(self.x_of(at) - pos.x()), f) for f, at in self.marker_frames().items()
                if abs(self.x_of(at) - pos.x()) <= 6]
        return min(near)[1] if near else None

    def _trim_marks(self, p):
        """Trim Edit mode's chosen edit in the family orange (Resolve's green): a bar inside each edge that will ripple
        (both sides of a roll), an outline round a clip being slipped or slid; on its linked clips too."""
        chosen = self._drag["sel"] if self._drag and self._drag.get("kind") == "trim" else self.trim_sel
        if not trims.still_there(self.project, chosen):
            return
        for sel in trims.parts(chosen):
            self._trim_mark(p, sel)

    def _trim_mark(self, p, sel: dict):
        lanes = self.lanes()
        where = {c.id: (i, c) for i, t in enumerate(lanes) for c in t.clips}
        bars = []                                        # (clip id, edge)
        if sel["mode"] == "roll":
            for a, b in trims.pairs_at_cut(self.project, sel["left"], sel["right"]):
                bars += [(a.id, "out"), (b.id, "in")]
        elif sel["mode"] == "ripple":
            bars = [(i, sel["edge"]) for i in self.project.linked([sel["clip"]])]
        colour = QColor(ORANGE)
        if sel["mode"] in ("slip", "slide"):
            p.setPen(QPen(colour, 2.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            for cid in self.project.linked([sel["clip"]]):
                if cid in where:
                    i, c = where[cid]
                    p.drawRoundedRect(self.clip_rect(i, c).adjusted(1, 1, -1, -1), 4, 4)
            return
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(colour)
        for cid, edge in bars:
            if cid not in where:
                continue
            i, c = where[cid]
            r = self.clip_rect(i, c)
            x = r.left() if edge == "in" else r.right() - 4
            p.drawRoundedRect(QRectF(x, r.top() + 1, 4, r.height() - 2), 1.5, 1.5)

    def _marker_names(self) -> list[tuple[int, QRectF, str]]:
        """(marker frame, where its name goes on the ruler, the name as shown): up to the next flag, elided; the ruler
        leaves its timecodes out where these are."""
        shown = sorted(self.marker_frames().items(), key=lambda fa: fa[1])
        fm = QFontMetricsF(self._marker_font())
        out = []
        for n, (f, at) in enumerate(shown):
            name = markers.normal(self.project.markers[f])["name"]
            mx = self.x_of(at)
            if not name or mx < self.HEAD:
                continue
            nxt = self.x_of(shown[n + 1][1]) - 10 if n + 1 < len(shown) else self.width()
            room = nxt - (mx + 9)
            if room <= 24:
                continue
            text = fm.elidedText(name.upper(), Qt.TextElideMode.ElideRight, room)
            out.append((f, QRectF(mx + 9, 1, fm.horizontalAdvance(text), 14), text))
        return out

    @staticmethod
    def _marker_font() -> QFont:
        f = QFont("Inter")
        f.setPixelSize(10)
        f.setWeight(QFont.Weight.DemiBold)
        return f

    def _markers_and_playhead(self, p):
        for f, at in self.marker_frames().items():
            m = markers.normal(self.project.markers[f])
            mx = self.x_of(at)
            if mx < self.HEAD:
                continue
            colour = QColor(markers.COLORS[m["color"]])
            p.setPen(Qt.PenStyle.NoPen)
            if m["frames"] > 1:                          # its duration: a bar along the ruler's foot
                end = min(self.width(), self.x_of(at + m["frames"]))
                bar = QColor(colour)
                bar.setAlpha(150)
                p.setBrush(bar)
                p.drawRoundedRect(QRectF(mx, RULER - 6, max(2.0, end - mx), 4), 2, 2)
            p.setBrush(colour)
            p.drawPolygon([QPointF(mx - 5, 3), QPointF(mx + 5, 3), QPointF(mx + 5, 11), QPointF(mx, 16),
                           QPointF(mx - 5, 11)])
        p.setFont(self._marker_font())
        for f, rect, text in self._marker_names():       # its name, up to the next flag
            p.setPen(QColor(markers.COLORS[markers.normal(self.project.markers[f])["color"]]))
            p.drawText(rect.adjusted(0, 0, 2, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
        if self.shadow is not None and self.shadow != self.playhead:
            sx = self.x_of(self.shadow)
            if sx >= self.HEAD:
                shade = QColor(ORANGE)
                shade.setAlpha(90)
                p.setPen(QPen(shade, 1.2, Qt.PenStyle.DashLine))
                p.drawLine(QPointF(sx, RULER - 2), QPointF(sx, self.height()))
        x = self.x_of(self.playhead)
        if x < self.HEAD:
            return
        p.setPen(QPen(QColor(ORANGE), 1.6))
        p.drawLine(QPointF(x, RULER - 2), QPointF(x, self.height()))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(ORANGE))
        p.drawPolygon([QPointF(x - 7, 0), QPointF(x + 7, 0), QPointF(x + 7, 8), QPointF(x, 15), QPointF(x - 7, 8)])
