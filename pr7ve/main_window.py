"""PR7-VE's window: the EDIT page of the approved mock-up (media pool, timeline viewer, inspector, the timeline) with
Resolve's menus and keys. One project at a time; every edit goes through `edit(fn, label)`: playback stops, an Undo
snapshot is taken, fn changes the project, the timeline is rebuilt and the viewer shows the playhead's frame.

Every question goes through `_ask(kind)` and every message through `_say` (tests: `answers`, `said`).
`analyser.sync = True` reads thumbnails and peaks inline (tests).
"""
from __future__ import annotations


import copy
import os
from pathlib import Path

import threading

from PySide6.QtCore import QObject, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import (QButtonGroup, QColorDialog, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox,
                               QPushButton, QScrollArea, QScrollBar, QSlider, QSplitter, QStackedWidget, QVBoxLayout,
                               QWidget)

from . import (__version__, audio, bins, build, transcribe, backups, compound, dynzoom, edits, finish, fx, hwdecode, interchange, media_manage, project_settings, markers, mlt, powerbins, proxies, settings,
               smartbins, speed, subtitles, theme, timelines, titles, transitions, trims, widgets)
from . import keys as keyframes
from . import transcripts
from . import recent
from . import syncbin
from . import uilayout
from . import adr
from . import metacsv
from . import boring
from . import imgseq
from . import fastreview
from . import dustbuster
from . import matchmove, recording, denoise, dirt, hum, optflow, panfollow, reframe, sizing, timelinecompare, tracker
from . import archive, audioclass, blanking, bounce, colortrace, guides, offline, onscreen, clipattrs, clipmarkers, deliver, splitscreen, flags, groups, metadata, shortcuts, multicam, poolclean, render_place, retime, scenecuts, lutexport, clonetool, audiosync, markeredl, nodes, rendercache, powergrades, storage, subclips, starttc, tcentry, sourcetape, replaceclip, wipes
from .multicam_view import AngleGrid
from . import audio_page
from .audio_page import AudioPage
from .color_page import HIGHLIGHT_MODES, RECENT_LUTS, REBUILD_MS, ColorPage
from .deliver_page import DeliverPage, folder_dialog
from .effects import EffectsLibrary
from .index_panel import IndexPanel
from .transcript_panel import TranscriptPanel
from .cut_page import CutPage
from .storage_panel import StoragePanel
from .inspector import Inspector
from .player import DragKey, Player, Scrubber, Viewer, to_image
from .pool import Analyser, MediaPool
from .pool import THUMB_SIZES as POOL_SIZES
from .proxy_ui import ProxyManager
from .project import COMPOSITE_MODES, SUFFIX, TITLE_NAMES, EditError, History, Project
from .timeline_view import ORANGE, TRACK_SIZES, TimelineView, timecode
from .deliver import output_size as deliver_size

MEDIA_FILTER = ("Media (*.mp4 *.mov *.mkv *.avi *.mts *.m2ts *.mxf *.webm *.wmv *.mpg *.mpeg *.m4v *.3gp *.flv "
                "*.wav *.mp3 *.m4a *.aac *.flac *.ogg *.opus *.wma *.aif *.aiff "
                "*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp);;All files (*)")
# icon, name, Resolve's key, built yet
PAGES = [("cut", "CUT", "Shift+3", True), ("timeline", "EDIT", "Shift+4", True), ("wheels", "COLOR", "Shift+6", True),
         ("volume", "AUDIO", "Shift+7", True), ("render", "DELIVER", "Shift+8", True)]
# the timeline's tools on PR7-S's keys: 1 SELECT, 2 RANGE, 3 BLADE (SPLIT there), 4 GLUE; A and B are Resolve's
TOOLS = [("select", "Selection mode (1, A)", "select"), ("range", "Range selection mode (2)", "range"),
         ("blade", "Blade edit mode (3, B)", "blade"), ("glue", "Glue mode (4)", "glue"),
         ("trim", "Trim edit mode (T)", "trim")]


NUDGE_MANY = 5                  # Resolve's multi-frame nudge (Shift+, / Shift+.)


def panel(name: str) -> QFrame:
    f = QFrame()
    f.setObjectName(name)
    return f


def heading(text: str) -> QLabel:
    lab = QLabel(text.upper())
    lab.setProperty("role", "heading")
    return lab


def dim(text: str = "") -> QLabel:
    lab = QLabel(text)
    lab.setProperty("role", "dim")
    return lab


class PageKey(QWidget):
    """The page buttons along the foot (Resolve's): an icon and a name, the open page lit by the family gradient."""

    def __init__(self, icon, name, on, enabled=True, clicked=None):
        super().__init__()
        self.icon, self.name, self.on, self.clicked = icon, name, on, clicked
        self.setEnabled(enabled)
        self.setFixedSize(QSize(104, 50))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if not enabled:
            self.setToolTip("Not built yet")

    def mousePressEvent(self, e):
        if self.clicked and e.button() == Qt.MouseButton.LeftButton:
            self.clicked(self.name)

    def paintEvent(self, _):
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QPainter
        from .timeline_view import font
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        colour = QColor(theme.TEXT if self.on else theme.TEXT_DIM)
        if not self.isEnabled():
            colour.setAlphaF(0.4)
        widgets.draw_icon(p, self.icon, QRectF(self.width() / 2 - 11, 4, 22, 22), colour, 1.6)
        p.setPen(colour)
        p.setFont(font(10.5, True))
        p.drawText(QRectF(0, 28, self.width(), 14), Qt.AlignmentFlag.AlignCenter, self.name)
        if self.on:
            bar = QRectF(self.width() / 2 - 22, self.height() - 4, 44, 3)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.family_gradient(bar.left(), 0, bar.right(), 0))
            p.drawRoundedRect(bar, 1.5, 1.5)


class _TcEntry(QLineEdit):
    """The viewer's timecode field while a timecode is typed: Esc gives up."""
    cancelled = Signal()

    def event(self, e):
        from PySide6.QtCore import QEvent
        if e.type() == QEvent.Type.ShortcutOverride and e.key() == Qt.Key.Key_Escape:
            e.accept()                          # Esc is ours here, not the window's Clear Range
            return True
        return super().event(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()
            return
        super().keyPressEvent(e)


class _SceneBridge(QObject):
    found = Signal(object, int)          # {clip id: source frames} (or {"error": text}, None when stopped), which run
    progress = Signal(int, int)


VIEWER_MODES = ("normal", "enhanced", "full")
PLAY_RES = {"full": "Full", "half": "Half", "quarter": "Quarter"}     # Playback > Timeline Proxy Resolution
PLAY_DIVISOR = {"full": 1, "half": 2, "quarter": 4}

VIDEO_VIEWS = (("filmstrip", "Video: Filmstrip"), ("thumbnail", "Video: Thumbnail"), ("none", "Video: Name Only"))

class MainWindow(QMainWindow):
    _hw_news = Signal(str, object)       # Hardware Decoding's probe answered (mode asked, method or None)
    position_lock = False   # Timeline > Position Lock (Resolve's): see `edit`
    ripple_markers = False  # Timeline > Ripple Timeline Markers (Resolve's): see `edit` and markers.ripple
    annotating = False      # View > Annotations (Resolve's viewer annotations): see `set_annotating`
    stacked = False          # Timeline View Options > Stacked Timelines (Resolve's): the tabs over the timeline
    transform_overlay = False  # View > On-Screen Transform (Resolve's Transform overlay): see `_xform_box`
    crop_overlay = False       # View > On-Screen Crop (Resolve's Crop overlay); one of the two at a time
    dual_viewer = False      # Workspace > Single Viewer Mode off (Resolve's dual viewer): see `set_dual_viewer`
    show_offline = False     # the left viewer shows the offline reference clip (offline.py): see `set_show_offline`
    _offline_src = None      # (engine, path, producer) of the reference being shown
    armed = None             # the audio track armed for recording (Fairlight's R), window only: never saved
    recording_input = None   # tests: a stand-in for mic.MicInput (rate, channels, start(on_data), stop())
    _rec = None              # the take being recorded: {writer, input, track, frame, out (punch-in's Out | None)}
    record_punch = True      # Playback > Record Between In and Out (Fairlight's punch-in; setting record_punch)
    record_countdown = 0     # Playback > Record Countdown: seconds counted before a take (setting record_countdown)
    COUNTDOWNS = (0, 3, 5, 10)
    _counting = None         # the seconds left while a countdown runs, else None
    adr_next = None          # the ADR cue the next take is recorded for (adr_panel.py), else None
    _adr = None              # the ADR panel once opened
    follow_playhead = False  # Timeline > Selection Follows Playhead (Resolve's): see `_follow_selection`
    play_res = "full"        # Playback > Timeline Proxy Resolution (Resolve's): see `_frame_size`
    hw_mode = "auto"         # Playback > Hardware Decoding (hwdecode.MODES; setting `hw_decode`)
    hw_method = None         # what it uses on this PC: "cuda" | "d3d11va" | None (the processor)
    render_cache = "none"    # Playback > Render Cache (Resolve's): rendercache.MODES none / smart / user
    _cache_job = None        # (thread, stop event, clip id) while a cache file is being written
    sync = False        # tests set True: long jobs (media management, scene cuts) run inline, without progress boxes
    def __init__(self, project: Project | None = None, audio: bool = True):
        super().__init__()
        self.answers: dict = {}
        import uuid
        self._untitled = uuid.uuid4().hex[:8]     # this session's backups of a project with no file yet
        self.said: list = []
        self.path: Path | None = None
        self.saved_at = 0                       # the Undo depth when last saved
        self.marks = [None, None]               # In / Out
        # the source viewer (Resolve's single-viewer mode: the one viewer shows a media file or the timeline):
        # {"media": id (a power bin item's too), "name", "pos", "marks": [In, Out], "length"}; its own one-clip build
        self.source: dict | None = None
        self.viewing = "timeline"
        self._tl_pos = 0                        # the timeline's playhead while the viewer shows the source
        self.source_tl = None
        self.source_sources: dict = {}          # its own producers: the timeline's prune never closes them
        p = project or Project(1920, 1080, (25, 1))
        self.history = History(p)
        self.engine = mlt.Engine(p.width, p.height, p.fps)
        self.sources: dict = {}
        self.timeline: build.Timeline | None = None
        self.loudness_meter = None              # MAIN's loudness meter: kept across rebuilds (the AUDIO page)
        self.player = Player(p.rate, audio=audio)
        self.player.probe = self._probe
        self.analyser = Analyser(p.width, p.height, p.fps)
        self.analyser.changed = lambda _id: (self.pool.view.viewport().update(), self.tl.update(), self._wave_follow(_id))
        self._dragging_knob = False
        self.ripple_speed = settings.get_bool("speed_ripple", True)     # Resolve's Ripple Sequence for speed changes
        self.links_changed = False              # proxy links changed since the last save (they're not Undo steps)
        self.proxy = ProxyManager(self)
        self.resize(1640, 1000)
        self._build()
        self._menus()
        self.default_keys = {k: [s.toString() for s in a.shortcuts()] for k, a in self.acts.items()}
        self.apply_shortcuts()                          # Keyboard Customization: the user's keys over Resolve's
        self._sync_wipe()
        self.restyle()
        self._load_project(p)
        self.set_timeline_view()                        # Timeline View Options as they were left
        self._apply_boring()                            # the Boring Detector as it was left
        self.set_audio_scrub(settings.get_bool("audio_scrub", True))
        self.set_loop_jog(settings.get_bool("loop_jog", False))
        self.set_scroll_mode(settings.get("timeline_scroll", "page") or "page")    # on unless turned off, as in Resolve
        if settings.get_bool("stacked_timelines", False):  # Stacked Timelines was left on
            self.set_stacked(True)
        self.acts["livepreview"].setChecked(self.pool.hover_scrub)     # Live Media Preview as it was left
        self.set_guides(guides.normal(settings.get("viewer_guides", "")), save=False)
        self.set_transform_overlay(settings.get("onscreen_transform", "0") == "1", save=False)
        if settings.get("onscreen_crop", "0") == "1":
            self.set_crop_overlay(True, save=False)
        if settings.get_bool("ripple_markers", False):     # Ripple Timeline Markers was left on
            self.set_ripple_markers(True)
        if not settings.get_bool("single_viewer", True):     # the dual viewer was left on
            self.set_dual_viewer(True)
        if not settings.get_bool("record_punch", True):    # recording between In and Out was switched off
            self.set_record_punch(False)
        try:
            wanted = int(settings.get("record_countdown", "0") or 0)
        except (TypeError, ValueError):
            wanted = 0
        self.set_record_countdown(wanted if wanted in self.COUNTDOWNS else 0)
        self._count_timer = QTimer(self)
        self._count_timer.setInterval(1000)
        self._count_timer.timeout.connect(self._countdown_tick)
        if settings.get_bool("follow_playhead", False):    # Selection Follows Playhead was left on
            self.set_follow_playhead(True)
        if settings.get("render_cache", "none") in ("user", "smart"):    # Render Cache as it was left
            self.render_cache = settings.get("render_cache", "none")
            if "rendercache_user" in self.acts:
                self.acts["rendercache_user"].setChecked(True)
        self.set_meter_reference(settings.get("meter_reference", "") or None, save=False)
        self._hw_news.connect(self._hw_found)
        self.set_hw_decode(settings.get("hw_decode", hwdecode.DEFAULT))    # tried on a thread: the window opens now
        if settings.get("play_res", "full") != "full":      # Timeline Proxy Resolution as it was left
            self.set_play_res(settings.get("play_res"))
        self._autosave = QTimer(self, interval=5000)    # Live Save and Project Backups look every 5 s
        self._autosave.timeout.connect(lambda: self.autosave_tick())
        self._autosave.start()

    @property
    def project(self) -> Project:
        return self.history.project

    # ================================================================ building
    def _build(self):
        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)
        lay = QVBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.header = widgets.Header("VIDEO EDITOR")
        lay.addWidget(self.header)
        # the pages share one viewer (Resolve's): `show_page` moves its panel into the page shown
        self.pages = QStackedWidget()
        body = QWidget()
        v = QVBoxLayout(body)
        v.setContentsMargins(10, 10, 10, 8)
        v.setSpacing(8)
        # Resolve's panels: drag the borders between pool, viewer, inspector and timeline (uilayout.py)
        top = QSplitter(Qt.Orientation.Horizontal)
        top.setObjectName("layout")
        top.setHandleWidth(8)
        top.setChildrenCollapsible(False)
        self.pool_frame = self._pool_panel()
        top.addWidget(self.pool_frame)
        self.viewer_panel = self._viewer_panel()
        viewer_box = QWidget()
        viewer_box.setMinimumWidth(uilayout.VIEWER_MIN)
        self.edit_viewer_slot = QVBoxLayout(viewer_box)
        self.edit_viewer_slot.setContentsMargins(0, 0, 0, 0)
        self.edit_viewer_slot.addWidget(self.viewer_panel)
        top.addWidget(viewer_box)
        self.insp_frame = self._inspector_panel()
        top.addWidget(self.insp_frame)
        for i, stretch in enumerate((0, 1, 0)):
            top.setStretchFactor(i, stretch)
        self.edit_top = top                           # the media pool goes back here from the CUT page
        main = self.edit_main = QSplitter(Qt.Orientation.Vertical)
        main.setObjectName("layout")
        main.setHandleWidth(8)
        main.setChildrenCollapsible(False)
        main.addWidget(top)
        self.tl_frame = self._timeline_panel()
        main.addWidget(self.tl_frame)
        main.setStretchFactor(0, 11)
        main.setStretchFactor(1, 9)
        v.addWidget(main, 1)
        top.setSizes([uilayout.POOL_W, 10000, uilayout.INSPECTOR_W])
        saved = uilayout.normal(settings.get("edit_layout", ""))
        if saved:                                     # the borders where they were left
            top.setSizes(saved["top"])
            main.setSizes(saved["main"])
        top.splitterMoved.connect(self._layout_moved)
        main.splitterMoved.connect(self._layout_moved)
        self.pages.addWidget(body)
        holder = QWidget()
        hv = QVBoxLayout(holder)
        hv.setContentsMargins(10, 10, 10, 8)
        self.deliver = DeliverPage(self)
        hv.addWidget(self.deliver)
        self.pages.addWidget(holder)
        holder = QWidget()
        hv = QVBoxLayout(holder)
        hv.setContentsMargins(10, 10, 10, 8)
        self.color = ColorPage(self)
        hv.addWidget(self.color)
        self.pages.addWidget(holder)
        holder = QWidget()
        hv = QVBoxLayout(holder)
        hv.setContentsMargins(10, 10, 10, 8)
        self.audio = AudioPage(self)
        hv.addWidget(self.audio)
        self.pages.addWidget(holder)
        self.player.metered.connect(self.audio.metered)
        self.player.metered.connect(self._edit_metered)
        holder = QWidget()
        hv = QVBoxLayout(holder)
        hv.setContentsMargins(10, 10, 10, 8)
        self.cut_page = CutPage(self)                      # Resolve's Cut page (index 4 in the stack)
        for tl in self._timeline_views():                 # Fairlight's waveform zoom on every timeline
            tl.wave_zoomed.connect(self.step_wave_zoom)
        self.set_wave_zoom(settings.get_float("wave_zoom", 1.0), save=False)
        audio_page.REFERENCE = None
        self.set_rectified(settings.get_bool("wave_rectified", False), save=False)
        hv.addWidget(self.cut_page)
        self.pages.addWidget(holder)
        self.viewer_head.insertWidget(self.viewer_head.count() - 1, self.color.split_key)
        self.color.split_key.hide()
        self.viewer.window_begin.connect(self.color.window_begin)
        self.viewer.window_moved.connect(self.color.window_drag)
        self.viewer.picked.connect(self.color.pick_at)
        self.viewer.stroke_done.connect(self.add_annotation)
        self._grade_timer = QTimer(self, singleShot=True, interval=REBUILD_MS)
        self._grade_timer.timeout.connect(self._rebuild)
        self.page = "EDIT"
        lay.addWidget(self.pages, 1)
        lay.addWidget(self._foot())

    def _pool_panel(self):
        f = panel("pool")
        f.setMinimumWidth(uilayout.POOL_MIN)          # wider by dragging its border (Resolve's panels)
        v = QVBoxLayout(f)
        v.setContentsMargins(12, 10, 12, 10)
        v.setSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.left_tabs = {}
        for name in ("MEDIA POOL", "EFFECTS", "INDEX", "STORAGE", "TRANSCRIPT"):   # Resolve's Media Pool / Effects / Edit Index /
            #                                                              the Media page's Media Storage
            k = QPushButton("TEXT" if name == "TRANSCRIPT" else name)     # five must fit the panel's width
            if name == "TRANSCRIPT":
                k.setToolTip("The clip's words (Audio Transcription): select words to edit them in")
            k.setObjectName("paneltab")
            k.setCheckable(True)
            k.setCursor(Qt.CursorShape.PointingHandCursor)
            k.clicked.connect(lambda _=False, n=name: self.show_left(n))
            row.addWidget(k)
            self.left_tabs[name] = k
        row.addStretch(1)
        v.addLayout(row)
        self.left = QStackedWidget()
        self.pool = MediaPool()
        # the import key lives in the pool's own search row: the five tabs above keep the panel's whole width
        # (on the CUT page the pool panel is narrower and the tabs were clipped beside it)
        self.import_key = widgets.SmallKey("open", "Import media (Ctrl+I)")
        self.import_key.clicked.connect(self.import_media)
        self.pool.tools.insertWidget(0, self.import_key)
        self.pool.analyser = self.analyser
        self.pool.proxy_state = self.proxy.pool_state
        self.pool.append.connect(self.pool_open)
        self.pool.smart_menu.connect(self.smart_bin_menu)
        self.pool.power_menu.connect(self.power_bin_menu)
        self.pool.bin_menu.connect(self.bin_menu)
        self.pool.menu.connect(self.proxy.pool_menu)
        self.left.addWidget(self.pool)
        self.effects = EffectsLibrary()
        self.effects.place.connect(self.place_title)
        self.effects.transition.connect(lambda kind: self.add_transition(kind=kind))
        self.effects.effect.connect(self.add_effect)
        self.standard = {"video": settings.get("standard_transition", "dissolve"),
                         "audio": settings.get("standard_audio_transition", transitions.AUDIO_DEFAULT)}
        if self.standard["video"] not in transitions.KINDS:
            self.standard["video"] = "dissolve"
        if self.standard["audio"] not in transitions.AUDIO_KINDS:
            self.standard["audio"] = transitions.AUDIO_DEFAULT
        self.effects.set_standard(self.standard["video"], self.standard["audio"])
        self.clipboard = edits.Copied()           # copied clips (Ctrl+C / Ctrl+X): edits.py
        self.tr_clipboard = None                 # a copied transition: (track kind, tr_* props, frames)
        self.left.addWidget(self.effects)
        self.index = IndexPanel()
        self.index.chosen.connect(self.index_chosen)
        self.left.addWidget(self.index)
        self.storage_media = {}                  # files only previewed from MEDIA STORAGE: storage id -> Media
        self.storage = StoragePanel(settings.get("storage_folder") or None)
        self.storage.preview.connect(self.preview_storage)
        self.storage.add.connect(self.add_from_storage)
        self.storage.folder_changed.connect(lambda folder: settings.set("storage_folder", folder))
        self.storage.library_wanted.connect(self.add_sound_library)
        self.left.addWidget(self.storage)
        self.transcript = TranscriptPanel()           # Resolve 19's Audio Transcription: text-based editing
        self.transcript.seek.connect(self._transcript_seek)
        self.transcript.chosen.connect(self._transcript_chosen)
        self.transcript.transcribe.connect(lambda: self.transcribe_media())
        self.transcript.insert.connect(lambda: self.edit_key("insert"))
        self.transcript.append.connect(self.append_selected)
        self.left.addWidget(self.transcript)
        v.addWidget(self.left, 1)
        self.show_left("MEDIA POOL")
        return f

    def show_left(self, name: str):
        for n, k in self.left_tabs.items():
            k.setChecked(n == name)
        self.left.setCurrentWidget({"MEDIA POOL": self.pool, "EFFECTS": self.effects, "INDEX": self.index,
                                    "STORAGE": self.storage, "TRANSCRIPT": self.transcript}[name])
        if name == "INDEX":
            self.index.set_project(self.project)
        if name == "TRANSCRIPT":
            self.transcript.show_media(self.project, self._transcript_media())

    def _viewer_panel(self):
        f = panel("viewer")
        v = QVBoxLayout(f)
        v.setContentsMargins(12, 10, 12, 10)
        v.setSpacing(6)
        row = QHBoxLayout()
        self.viewer_title = heading("Timeline viewer")
        row.addWidget(self.viewer_title)
        row.addSpacing(10)
        self.side_keys = {}
        for side in ("source", "timeline"):                # Resolve's single viewer: SOURCE / TIMELINE (Q)
            k = QPushButton(side.upper())
            k.setObjectName("bin")
            k.setCheckable(True)
            k.setChecked(side == "timeline")
            k.setCursor(Qt.CursorShape.PointingHandCursor)
            k.clicked.connect(lambda _=False, s=side: self.show_viewer(s))
            row.addWidget(k)
            self.side_keys[side] = k
        self.mc_key = QPushButton("MULTICAM")           # Resolve's viewer mode: every angle beside the viewer
        self.mc_key.setObjectName("bin")
        self.mc_key.setCheckable(True)
        self.mc_key.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mc_key.setToolTip("Show the angles of the multicam clip under the playhead: click one to cut to it")
        self.mc_key.clicked.connect(lambda on: self.show_multicam(on))
        row.addSpacing(6)
        row.addWidget(self.mc_key)
        self.part_keys = {}
        row.addSpacing(14)
        for part in ("video", "audio"):                    # Resolve's video-only / audio-only drag handles
            k = DragKey(part.upper(), lambda pt=part: self.source_mime(pt))
            k.setToolTip(f"Drag only the {'picture' if part == 'video' else 'sound'} onto the timeline")
            k.hide()
            row.addWidget(k)
            self.part_keys[part] = k
        row.addStretch(1)
        self.viewer_head = row
        self.viewer_info = dim()
        row.addWidget(self.viewer_info)
        row.addSpacing(8)
        self.zoom_combo = QComboBox()                   # Resolve's viewer zoom menu (Ctrl+wheel, middle drag pans)
        self.zoom_combo.setObjectName("viewerzoom")
        self.zoom_combo.addItem("FIT", None)
        for z in Viewer.ZOOMS:
            self.zoom_combo.addItem(f"{round(z * 100)}%", z)
        self.zoom_combo.setToolTip("Viewer zoom (Ctrl+scroll in the viewer; drag with the middle button to move)")
        self.zoom_combo.activated.connect(lambda i: self.viewer.set_zoom(self.zoom_combo.itemData(i)))
        row.addWidget(self.zoom_combo)
        v.addLayout(row)
        self.cinema = None                            # the Cinema Viewer window while it's open
        self.clean_feed = None                        # the Video Clean Feed window while it's open
        self.viewer = Viewer()
        self.viewer.drag_data = lambda part: None if self.dual_viewer else self.source_mime(part)
        self.viewer.resized.connect(self._viewer_resized)
        self.viewer.drop_zones = self._overlay_wanted
        self.viewer.edit_dropped.connect(self.viewer_edit)
        self.viewer.zoom_changed.connect(
            lambda z: self.zoom_combo.setCurrentIndex(max(0, self.zoom_combo.findData(z)) if z is not None else 0))
        self.viewer.box_begin.connect(self._box_begin)
        self.viewer.xform_begin.connect(self._xform_begin)
        self.viewer.xform_moved.connect(self._xform_moved)
        self.viewer.box_moved.connect(self._box_moved)
        self.viewer.pressed.connect(lambda: self.dual_viewer and self.viewing == "source"
                                    and self.show_viewer("timeline"))
        pair = QHBoxLayout()
        pair.setSpacing(8)
        self.angle_grid = AngleGrid()
        self.angle_grid.chosen.connect(self.cut_angle)
        self.angle_grid.hide()
        pair.addWidget(self.angle_grid, 1)
        # Resolve's dual viewer (Workspace > Single Viewer Mode off): the source viewer on the left, the timeline's
        # on the right; the side that plays is the one last clicked (or Q), the other keeps its last frame
        self.source_box = QWidget()
        sv = QVBoxLayout(self.source_box)
        sv.setContentsMargins(0, 0, 0, 0)
        sv.setSpacing(4)
        self.source_label = heading("Source")
        sv.addWidget(self.source_label)
        self.source_viewer = Viewer()
        self.source_viewer.safe = False
        self.source_viewer.drag_data = lambda part: self.source_mime(part)
        self.source_viewer.pressed.connect(lambda: self.source is not None and self.viewing != "source"
                                           and self.show_viewer("source"))
        sv.addWidget(self.source_viewer, 1)
        self.source_box.hide()
        pair.addWidget(self.source_box, 1)
        pair.addWidget(self.viewer, 1)
        v.addLayout(pair, 1)
        self.scrubber = Scrubber()
        self.scrubber.moved.connect(self.seek)
        v.addWidget(self.scrubber)
        row = QHBoxLayout()
        row.setSpacing(4)
        self.marks_label = dim()
        self.marks_label.setMinimumWidth(170)
        row.addWidget(self.marks_label)
        row.addStretch(1)
        self.transport = {}
        for icon, tip, slot in (("skipback", "Go to start (Home)", self.go_start),
                                ("back", "Play reverse (J)", lambda: self.player.shuttle(-1)),
                                ("stop", "Stop (K)", self.stop),
                                ("play", "Play (Space)", self.player.toggle),
                                ("framestep", "Next frame (Right)", lambda: self.step(1)),
                                ("skipnext", "Go to end (End)", self.go_end),
                                ("loop", "Loop (Ctrl+/)", self.toggle_loop)):
            k = widgets.SmallKey(icon, tip, checkable=icon in ("play", "loop"))
            k.clicked.connect(lambda _=False, s=slot: s())
            row.addWidget(k)
            self.transport[icon] = k
        row.addStretch(1)
        self.tc = QLabel("00:00:00:00")
        self.tc.setStyleSheet(f"QLabel {{ color: {ORANGE}; font-size: 17px; font-weight: 600; letter-spacing: 1px; }}")
        self.tc.setMinimumWidth(170)
        self.tc.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.tc)
        self.tc_entry = _TcEntry()                      # typing a timecode (tcentry.py): shown over the timecode
        self.tc_entry.setObjectName("tcentry")
        self.tc_entry.setMinimumWidth(170)
        self.tc_entry.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.tc_entry.setStyleSheet(f"QLineEdit#tcentry {{ color: {ORANGE}; font-size: 17px; font-weight: 600; }}")
        self.tc_entry.hide()
        self.tc_entry.returnPressed.connect(lambda: self.goto_timecode(self.tc_entry.text()))
        self.tc_entry.editingFinished.connect(self._end_tc_entry)
        self.tc_entry.cancelled.connect(self._end_tc_entry)
        row.addWidget(self.tc_entry)
        self.tc.mousePressEvent = self._tc_press      # left: type a timecode; right: Copy / Paste Timecode
        v.addLayout(row)
        self.player.shown.connect(self._shown)
        self.player.state.connect(self._play_state)
        return f

    def _inspector_panel(self):
        f = panel("insp")
        f.setMinimumWidth(uilayout.INSPECTOR_MIN)
        v = QVBoxLayout(f)
        v.setContentsMargins(14, 10, 14, 10)
        v.setSpacing(10)
        row = QHBoxLayout()
        row.addWidget(heading("Inspector"))
        row.addStretch(1)
        self.insp_name = dim()
        row.addWidget(self.insp_name)
        v.addLayout(row)
        self.inspector = Inspector()
        self.inspector.begin.connect(self._knob_begin)
        self.inspector.change.connect(self._knob_change)
        self.inspector.key_toggle.connect(self.toggle_key)
        self.inspector.key_step.connect(lambda kind, key, d: self.jump_key(d, [key], kind))
        self.inspector.key_menu.connect(self.key_menu)
        self.inspector.composite.connect(self.set_composite)
        self.inspector.scaling.connect(self.set_scaling)
        self.inspector.channels.connect(self.set_channels)
        self.inspector.flip.connect(self.set_flip)
        self.inspector.zoom_link.connect(self.set_zoom_link)
        self.inspector.title.begin.connect(self._knob_begin)
        self.inspector.title.change.connect(self._title_change)
        self.inspector.title.pick.connect(self._pick_colour)
        self.inspector.title.said.connect(lambda text: self._say("warning", text))
        self.inspector.speed.speed.connect(lambda pct: self.retime("segment", None, pct))
        self.inspector.speed.reverse.connect(lambda _on: self.retime("reverse", None))
        self.inspector.speed.pitch.connect(self.set_pitch)
        self.inspector.speed.ripple.connect(self.set_ripple)
        self.inspector.speed.process.connect(self.set_retime_process)
        self.inspector.transition.options.connect(lambda opts: self.set_transition(**opts))
        self.inspector.transition.length.connect(lambda n: self.set_transition(frames=n))
        self.inspector.transition.pick.connect(self._pick_transition_colour)
        for fxp, side in ((self.inspector.fx, "video"), (self.inspector.afx, "audio")):
            fxp.begin.connect(self._knob_begin)
            fxp.change.connect(lambda i, k, v, s=side: self._fx_change(i, k, v, s))
            fxp.toggle.connect(lambda i, on, s=side: self._fx_edit(
                lambda p, cid: fx.change(p, cid, i, on=on), "Switch effect on" if on else "Switch effect off", s))
            fxp.remove.connect(lambda i, s=side: self._fx_edit(lambda p, cid: fx.remove(p, cid, i),
                                                               "Remove effect", s))
            fxp.move.connect(lambda a, b, s=side: self._fx_edit(lambda p, cid: fx.move(p, cid, a, b),
                                                                "Move effect", s))
        self.inspector.fx.pick_color.connect(self._fx_color)
        self.inspector.fx.key.connect(self.fx_key)
        self.inspector.fx.key_step.connect(lambda i, k, s: self.jump_key(s, [keyframes.effect_name(i, k)], "video"))
        dz = self.inspector.dynzoom
        dz.begin.connect(self._knob_begin)
        dz.change.connect(self._dynzoom_change)
        dz.toggle.connect(lambda on: self._dynzoom_edit(lambda c: dynzoom.change(c, on=on),
                                                        "Dynamic zoom on" if on else "Dynamic zoom off"))
        dz.ease.connect(lambda e: self._dynzoom_edit(lambda c: dynzoom.change(c, ease=e), "Dynamic zoom ease"))
        dz.swap.connect(lambda: self._dynzoom_edit(dynzoom.swap, "Swap dynamic zoom"))
        scroll = QScrollArea()                  # Resolve's inspector scrolls: its sections never squeeze the timeline
        scroll.setObjectName("inspscroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(self.inspector)
        v.addWidget(scroll, 1)
        self._knob_timer = QTimer(self, singleShot=True, interval=40)
        self._knob_timer.timeout.connect(self._rebuild)
        return f

    def _timeline_panel(self):
        f = panel("tl")
        v = QVBoxLayout(f)
        v.setContentsMargins(10, 8, 10, 8)
        v.setSpacing(6)
        from .timeline_tabs import TimelineTabs
        self.open_tabs: list[str] = []          # the opened timelines' media ids, in tab order (window only)
        self.tl_tabs = TimelineTabs()
        self.tl_tabs.chosen.connect(self.open_timeline)
        self.tl_tabs.closed.connect(self.close_timeline_tab)
        self.tl_tabs.add.connect(self.add_timeline_tab)
        self.tl_tabs.setVisible(False)
        v.addWidget(self.tl_tabs)
        bar = QHBoxLayout()
        bar.setSpacing(4)
        self.tool_keys = {}
        for icon, tip, tool in TOOLS:
            k = widgets.SmallKey(icon, tip, checkable=True)
            k.clicked.connect(lambda _=False, t=tool: self.set_tool(t))
            bar.addWidget(k)
            self.tool_keys[tool] = k
        bar.addSpacing(10)
        self.snap_key = widgets.SmallKey("snap", "Snapping (N)", checkable=True)
        self.snap_key.clicked.connect(lambda: self.set_snapping(self.snap_key.isChecked()))
        bar.addWidget(self.snap_key)
        self.link_key = widgets.SmallKey("link", "Linked selection (Ctrl+Shift+L)", checkable=True)
        self.link_key.clicked.connect(lambda: self.set_linked(self.link_key.isChecked()))
        bar.addWidget(self.link_key)
        k = widgets.SmallKey("marker", "Add marker (M)")
        k.clicked.connect(self.add_marker)
        bar.addWidget(k)
        bar.addSpacing(18)
        self.tl_name = heading("Timeline 1")          # a breadcrumb inside compound clips: a click goes back out
        self.tl_name.setTextFormat(Qt.TextFormat.RichText)
        self.tl_name.linkActivated.connect(lambda level: self.close_compound(len(self.project.stack) - int(level)))
        bar.addWidget(self.tl_name)
        self.tl_info = dim()
        bar.addWidget(self.tl_info)
        bar.addStretch(1)
        k = widgets.SmallKey("zoomout", "Zoom out (Ctrl+-)")
        k.clicked.connect(lambda: self.tl.zoom(1 / 1.5))
        bar.addWidget(k)
        self.zoom_slider = QSlider(Qt.Orientation.Horizontal)
        self.zoom_slider.setRange(0, 100)
        self.zoom_slider.setFixedWidth(140)
        self.zoom_slider.valueChanged.connect(self._zoom_slid)
        bar.addWidget(self.zoom_slider)
        k = widgets.SmallKey("zoomin", "Zoom in (Ctrl+=)")
        k.clicked.connect(lambda: self.tl.zoom(1.5))
        bar.addWidget(k)
        v.addLayout(bar)
        self.tl = TimelineView(self.edit, peaks=lambda mid: self.analyser.peaks.get(mid))
        self.tl.outside = self._power_media                      # power bin items dragged onto the timeline
        self.tl.take = self.take_power
        self.tl.track_menu.connect(self.track_menu)
        self.tl.sub_range = lambda mid: (subclips.resolve(self.project, mid) if subclips.is_subclip(
            self.project.media.get(mid)) else None)
        self.tl.thumbs = lambda mid: self.analyser.thumbs.get(mid)
        self.tl.seek.connect(self._timeline_seek)
        self.tl.selection_changed.connect(self._selection_changed)
        self.tl.edit_title.connect(self.edit_title)
        self.tl.edit_caption.connect(self.edit_caption)
        self.tl.open_compound.connect(self.open_compound)
        self.tl.key_menu.connect(lambda cid, ps, rel, where: self.ease_menu(cid, ps, rel, where))
        self.tl.speed_menu.connect(self.speed_menu)
        self.tl.transition_menu.connect(self.transition_menu)
        self.tl.marker_edit.connect(self.edit_marker)
        self.tl.marker_menu.connect(self.marker_menu)
        self.tl.trim_changed.connect(self._sync)
        self.tl.transition_dropped.connect(self.drop_transition)
        self.tl.fx_dropped.connect(lambda cid, kind: self.add_effect(kind, cid))
        from .edit_meters import EditMeters
        self.edit_meters = EditMeters(lambda: self.audio.meters, lambda: self.project)
        self.edit_meters.setVisible(settings.get("edit_meters", "0") == "1")
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(self.tl, 1)
        row.addWidget(self.edit_meters)
        v.addLayout(row, 1)
        self.hbar = QScrollBar(Qt.Orientation.Horizontal)
        self.hbar.valueChanged.connect(self._scrolled)
        v.addWidget(self.hbar)
        self._paint_timer = QTimer(self, interval=100)
        self._paint_timer.timeout.connect(self._sync_scroll)
        self._paint_timer.start()
        return f

    def _foot(self):
        f = QFrame()
        f.setObjectName("foot")
        lay = QHBoxLayout(f)
        lay.setContentsMargins(16, 2, 16, 2)
        self.status_left, self.status_right = dim(), dim()
        self.status_left.setMinimumWidth(340)
        self.status_right.setMinimumWidth(340)
        self.status_right.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lay.addWidget(self.status_left)
        lay.addStretch(1)
        self.page_keys = []
        for icon, name, _key, built in PAGES:
            k = PageKey(icon, name, name == "EDIT", enabled=built, clicked=self.show_page)
            self.page_keys.append(k)
            lay.addWidget(k)
        lay.addStretch(1)
        lay.addWidget(self.status_right)
        self.foot = f
        return f

    # ================================================================ menus
    def _act(self, menu, text, slot, keys=None, key=None, checkable=False):
        a = QAction(text, self)
        if keys:
            a.setShortcuts([QKeySequence(k) for k in (keys if isinstance(keys, (list, tuple)) else [keys])])
            a.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        a.setCheckable(checkable)
        a.triggered.connect(lambda *_: slot())
        menu.addAction(a)
        if key:
            self.acts[key] = a
        return a

    def output_sizing(self, values: dict | None = None):
        """Color > Output Sizing: zoom / position / rotation / flips for the whole timeline (one Undo step)."""
        if values is None:
            values = self._ask("output_sizing", sizing.values(self.project))
            if not values:
                return
        self.edit(lambda p: sizing.change(p, **values), "Output sizing")

    def _input_targets(self) -> list[str]:
        """Input Sizing's clips: the COLOR page's (every chosen video clip, else the current one), else the chosen
        video clips on the timeline, else the one under the playhead."""
        if self.page == "COLOR":
            return self.color._reset_targets()
        chosen = [cid for cid in self._chosen_clips() if self.project.find(cid)[0].kind == "video"]
        if chosen:
            return chosen
        clip = edits.clip_under(self.project, self._tl_frame(), [])
        return [clip.id] if clip is not None and self.project.find(clip.id)[0].kind == "video" else []

    def input_sizing(self, values: dict | None = None):
        """Color > Input Sizing: zoom / position / rotation / flips of each chosen clip's own picture, before its
        effects and transform (one Undo step)."""
        ids = self._input_targets()
        if not ids:
            self._say("info", "Choose a video clip for Input Sizing.")
            return
        if values is None:
            values = self._ask("input_sizing", sizing.input_values(self.project.find(ids[0])[1]))
            if not values:
                return
        try:
            self.edit(lambda p: sizing.set_input(p, ids, **values), "Input sizing")
        except EditError as e:
            self._say("warning", str(e))

    def reset_input_sizing(self):
        ids = self._input_targets()
        if any(sizing.input_active(self.project.find(i)[1]) for i in ids):
            self.edit(lambda p: sizing.reset_input(p, ids), "Reset input sizing")

    def reset_output_sizing(self):
        if sizing.active(self.project):
            self.edit(sizing.reset, "Reset output sizing")

    def toggle_timeline_grade(self):
        """Color > Timeline Grade: the COLOR page's controls change the grade over the whole timeline (Resolve's
        node editor set to Timeline), or back to the clip's; from another page it opens COLOR first."""
        if self.page != "COLOR":
            self.show_page("COLOR")
            level = "timeline"
        else:
            level = "clip" if self.color.level == "timeline" else "timeline"
        self.color.set_level(level)

    def _group_targets(self) -> list[str]:
        """Clips for a group command: the video clips chosen on the timeline, else the clip under the playhead."""
        chosen = [cid for cid in self._chosen_clips() if self.project.find(cid)[0].kind == "video"]
        if chosen:
            return chosen
        here = self.color.clip_here() if self.page == "COLOR" else edits.clip_under(self.project, self._tl_frame())
        return [here.id] if here is not None else []

    def _group_here(self) -> str | None:
        """The colour group of the clip under the playhead (else of the first chosen clip)."""
        for cid in self._group_targets():
            gid = groups.of(self.project, self.project.find(cid)[1])
            if gid:
                return gid
        return None

    def group_action(self, what: str):
        """Color > Groups (Resolve's): new group from the clips, add them to a group, remove them from theirs,
        rename or delete the group of the clip under the playhead. Each is one Undo step."""
        p, ids = self.project, self._group_targets()
        if what == "new":
            name = self._ask("group_name", groups.suggest(p))
            if name:
                self.edit(lambda pr: groups.create(pr, name, ids), "New colour group")
        elif what == "add":
            if not p.groups:
                self._say("warning", "There are no groups yet: use Add into a New Group.")
                return
            gid = self._ask("group_choice", [(g, d["name"]) for g, d in p.groups.items()])
            if gid:
                self.edit(lambda pr: groups.assign(pr, gid, ids), "Add to colour group")
        elif what == "remove":
            self.edit(lambda pr: groups.remove(pr, ids), "Remove from colour group")
        else:
            gid = self._group_here()
            if gid is None:
                self._say("warning", "The clip under the playhead isn't in a colour group.")
                return
            if what == "rename":
                name = self._ask("group_name", p.groups[gid]["name"])
                if name:
                    self.edit(lambda pr: groups.rename(pr, gid, name), "Rename colour group")
            elif what == "delete":
                self.edit(lambda pr: groups.delete(pr, gid), "Delete colour group")
                if self.color.level in ("pre", "post"):
                    self.color.set_level("clip")
        if self.page == "COLOR":
            self.color.fill()

    def show_group_grade(self, part: str):
        """Color > Groups > Pre-Clip / Post-Clip Grade: the COLOR page's controls on the group's grade."""
        if self.page != "COLOR":
            self.show_page("COLOR")
        self.color.set_level(part)

    def toggle_split_screen(self):
        """Color > Split Screen (Ctrl+Alt+W): the COLOR viewer tiled (from another page it goes there first)."""
        if self.page != "COLOR":
            self.show_page("COLOR")
            self.color.set_split_screen(self.color.split_mode)
        else:
            self.color.set_split_screen(None if self.color.split_on else self.color.split_mode)

    def split_screen_mode(self, mode: str):
        if self.page != "COLOR":
            self.show_page("COLOR")
        self.color.set_split_screen(mode)

    def _sync_wipe(self):
        for style in wipes.STYLES:
            self.acts["wipestyle_" + style].setChecked(style == self.color.wipe_style)
        self.acts["invertwipe"].setChecked(self.color.wipe_invert)

    def _sync_split_screen(self):
        c = self.color
        self.acts["splitscreen"].setChecked(c.split_on)
        for mode in splitscreen.MODES:
            self.acts["splitmode_" + mode].setChecked(mode == c.split_mode)

    def toggle_lightbox(self):
        """Color > Lightbox: open on the COLOR page (from another page it goes there first), else close."""
        if self.page != "COLOR":
            self.show_page("COLOR")
            self.color.toggle_lightbox(True)
        else:
            self.color.toggle_lightbox()

    def _menus(self):
        self.acts: dict[str, QAction] = {}
        mb = self.menuBar()
        m = mb.addMenu("&File")
        self._act(m, "New Project", self.new_project, None, "new")
        self._act(m, "Project Manager…", self.project_manager, "Shift+1", "projectmanager")
        self._act(m, "New Timeline…", self.new_timeline, "Ctrl+N", "newtimeline")
        self._act(m, "Create Timeline from Script…", self.script_timeline, None, "intelliscript")
        self._act(m, "Project Settings…", self.project_settings, "Shift+9", "projectsettings")
        self._act(m, "Project Notes…", self.project_notes, None, "projectnotes")
        self._act(m, "Preferences…", self.preferences, "Ctrl+,", "preferences")
        self._act(m, "Project Backups…", self.project_backups, None, "projectbackups")
        self._act(m, "Import Timeline…", self.import_timeline, "Ctrl+Shift+I", "importtimeline")
        self._act(m, "Export Timeline…", self.export_timeline, "Ctrl+Shift+O", "exporttimeline")
        self._act(m, "Relink Media…", self.relink_media, None, "relink")
        self._act(m, "Media Management…", self.media_management, None, "mediamanagement")
        self._act(m, "Clone Tool…", self.clone_tool, None, "clonetool")
        self._act(m, "Remove Unused Clips…", self.remove_unused, None, "removeunused")
        self._act(m, "Export Project Archive…", self.export_archive, None, "exportarchive")
        self._act(m, "Export Current Frame as Still…", self.export_frame, None, "exportframe")
        self._act(m, "Quick Export…", self.quick_export, None, "quickexport")
        self._act(m, "Restore Project Archive…", self.restore_archive, None, "restorearchive")
        self._act(m, "Duplicate Timeline", self.duplicate_timeline, None, "duplicatetimeline")
        self._act(m, "Rename Timeline…", self.rename_timeline, None, "renametimeline")
        self._act(m, "Delete Timeline", self.delete_timeline, None, "deletetimeline")
        self._act(m, "Compare with Current Timeline…", self.compare_timeline, None, "comparetimeline")
        m.addSeparator()
        self._act(m, "New Bin…", self.new_bin, "Ctrl+Shift+N", "newbin")
        self._act(m, "Rename Bin…", self.rename_bin, None, "renamebin")
        self._act(m, "Delete Bin", self.delete_bin, None, "deletebin")
        self._act(m, "New Smart Bin…", self.new_smart_bin, None, "newsmartbin")
        self._act(m, "Edit Smart Bin…", self.edit_smart_bin, None, "editsmartbin")
        self._act(m, "Delete Smart Bin", self.delete_smart_bin, None, "deletesmartbin")
        self._act(m, "New Power Bin…", self.new_power_bin, None, "newpowerbin")
        self._act(m, "Add to Power Bin…", self.add_to_power_bin, None, "addtopowerbin")
        self._act(m, "Rename Power Bin…", self.rename_power_bin, None, "renamepowerbin")
        self._act(m, "Delete Power Bin", self.delete_power_bin, None, "deletepowerbin")
        m.addSeparator()
        self._act(m, "Open Project…", self.open_project, "Ctrl+O", "open")
        self.recent_menu = m.addMenu("Open Recent Project")     # filled as it opens (_fill_recent)
        self.recent_menu.aboutToShow.connect(self._fill_recent)
        self._act(m, "Save Project", self.save, "Ctrl+S", "save")
        self._act(m, "Save Project As…", self.save_as, "Ctrl+Shift+S", "saveas")
        m.addSeparator()
        self._act(m, "Import Media…", self.import_media, "Ctrl+I", "import")
        self._act(m, "Import Folders and Subfolders into Bins…", self.import_folder, None, "importfolder")
        m.addSeparator()
        self._act(m, "Export Markers as YouTube Chapters…", lambda: self.export_markers("youtube"), None,
                  "export_chapters")
        self._act(m, "Export Markers as CSV…", lambda: self.export_markers("csv"), None, "export_markers_csv")
        self._act(m, "Export Markers as EDL…", lambda: self.export_markers("edl"), None, "export_markers_edl")
        self._act(m, "Import Markers from EDL…", self.import_markers_edl, None, "import_markers_edl")
        self._act(m, "Export Metadata from Media Pool Clips…", self.export_metadata, None, "export_metadata")
        self._act(m, "Import Metadata to Media Pool…", self.import_metadata, None, "import_metadata")
        m.addSeparator()
        self._act(m, "Import Subtitle…", self.import_subtitle, None, "import_subtitle")
        self._act(m, "Export Subtitle…", self.export_subtitle, None, "export_subtitle")
        m.addSeparator()
        self._act(m, "Exit", self.close, "Alt+F4")
        m = mb.addMenu("&Edit")
        self._act(m, "Undo", self.undo, "Ctrl+Z", "undo")
        self._act(m, "Redo", self.redo, "Ctrl+Shift+Z", "redo")       # Ctrl+Y is Select Clips Backward (Resolve)
        self._act(m, "Undo History…", self.show_history, None, "history")
        m.addSeparator()
        # one set of keys: on the COLOR page Ctrl+C / Ctrl+V copy and paste the grade (Resolve's)
        self._act(m, "Cut", lambda: self.cut(ripple=False), "Ctrl+X", "cut")
        self._act(m, "Ripple Cut", lambda: self.cut(ripple=True), "Ctrl+Shift+X", "ripplecut")
        self._act(m, "Copy", self.copy, "Ctrl+C", "copy")
        self._act(m, "Paste", self.paste, "Ctrl+V", "paste")
        self._act(m, "Paste Insert", lambda: self.paste(insert=True), "Ctrl+Shift+V", "pasteinsert")
        self._act(m, "Paste Attributes…", self.paste_attributes, "Alt+V", "pasteattributes")
        self._act(m, "Remove Attributes…", self.remove_attributes, None, "removeattributes")
        m.addSeparator()
        self._act(m, "Delete", lambda: self.delete(ripple=False), "Backspace", "delete")
        self._act(m, "Ripple Delete", lambda: self.delete(ripple=True), ["Delete", "Shift+Backspace"], "ripple")
        self._act(m, "Delete Gaps", self.delete_gaps, None, "deletegaps")
        self._act(m, "Detect Scene Cuts", self.detect_scene_cuts, None, "scenecuts")
        m.addSeparator()
        # Resolve's Trim Start / End to the playhead (Qt may report Shift+[ as {), and their ripple forms
        self._act(m, "Trim Start", lambda: self.trim_to_playhead("start", False), ["Shift+[", "{"], "trimstart")
        self._act(m, "Trim End", lambda: self.trim_to_playhead("end", False), ["Shift+]", "}"], "trimend")
        self._act(m, "Ripple Trim Start", lambda: self.trim_to_playhead("start", True), ["Ctrl+Shift+[", "Ctrl+{"],
                  "rippletrimstart")
        self._act(m, "Ripple Trim End", lambda: self.trim_to_playhead("end", True), ["Ctrl+Shift+]", "Ctrl+}"],
                  "rippletrimend")
        self._act(m, "Fade In to Playhead", lambda: self.fade_to_playhead("in"), None, "fadeinplayhead")
        self._act(m, "Fade Out from Playhead", lambda: self.fade_to_playhead("out"), None, "fadeoutplayhead")
        m.addSeparator()
        self._act(m, "Select Clips Forward", lambda: self.select_from(True, False), "Y", "selectforward")
        self._act(m, "Select Clips at Playhead", self.select_at_playhead, "Shift+V", "selectatplayhead")
        self._act(m, "Select Clips Backward", lambda: self.select_from(False, False), "Ctrl+Y", "selectbackward")
        self._act(m, "Select Clips Forward on This Track", lambda: self.select_from(True, True), "Alt+Y",
                  "selectforwardtrack")
        self._act(m, "Select Clips Backward on This Track", lambda: self.select_from(False, True), "Ctrl+Alt+Y",
                  "selectbackwardtrack")
        m.addSeparator()
        self._act(m, "Select All", self.select_all, "Ctrl+A", "selectall")
        self._act(m, "Deselect All", self.deselect, "Ctrl+Shift+A", "deselect")
        m = mb.addMenu("T&imeline")               # Alt+T is Resolve's Add Video Only Transition
        # the tools on PR7-S's number keys (1 to 4), Resolve's A and B as well
        self._act(m, "Selection Mode", lambda: self.set_tool("select"), ["1", "A"], "tool_select")
        self._act(m, "Range Selection Mode", lambda: self.set_tool("range"), "2", "tool_range")
        self._act(m, "Blade Edit Mode", lambda: self.set_tool("blade"), ["3", "B"], "tool_blade")
        self._act(m, "Glue Mode", lambda: self.set_tool("glue"), "4", "tool_glue")
        self._act(m, "Trim Edit Mode", lambda: self.set_tool("trim"), "T", "tool_trim")
        self._act(m, "Dynamic Trim Mode", self.toggle_dynamic_trim, "W", "dynamictrim", checkable=True)
        self._act(m, "Clear Range", self.clear_range, "Esc", "clearrange")
        m.addSeparator()
        # Resolve's Trim menu: the chosen edit point (or, with none, the chosen clips) a frame or five at a time
        self._act(m, "Nudge One Frame Left", lambda: self.nudge(-1), ",", "nudge_left")
        self._act(m, "Nudge One Frame Right", lambda: self.nudge(1), ".", "nudge_right")
        self._act(m, "Nudge Five Frames Left", lambda: self.nudge(-NUDGE_MANY), ["Shift+,", "<"], "nudge_left_many")
        self._act(m, "Nudge Five Frames Right", lambda: self.nudge(NUDGE_MANY), ["Shift+.", ">"], "nudge_right_many")
        # Resolve's Swap Clips (Ctrl+Shift+, / .); Qt may report the shifted key as < / >, so both are listed
        self._act(m, "Swap Clip Left", lambda: self.swap_clip(-1), ["Ctrl+Shift+,", "Ctrl+<"], "swapleft")
        self._act(m, "Swap Clip Right", lambda: self.swap_clip(1), ["Ctrl+Shift+.", "Ctrl+>"], "swapright")
        self._act(m, "Move Clips Up a Track", lambda: self.move_track(True), "Alt+Up", "trackup")
        self._act(m, "Move Clips Down a Track", lambda: self.move_track(False), "Alt+Down", "trackdown")
        self._act(m, "Extend Edit", self.extend_edit, "E", "extend_edit")
        self._act(m, "Select Nearest Edit Point", self.select_nearest_edit, "V", "nearest_edit")
        self._act(m, "Toggle Edit Side", self.toggle_edit_side, "U", "edit_side")
        m.addSeparator()
        self._act(m, "Split Clip", self.split, ["Ctrl+B", "Ctrl+\\"], "split")
        self._act(m, "Join Clip", self.join_clip, "Alt+\\", "joinclip")
        self._act(m, "Add Transition", self.add_transition, "Ctrl+T", "transition")
        self._act(m, "Add Video Only Transition", lambda: self.add_transition("video"), "Alt+T", "transition_video")
        self._act(m, "Add Audio Only Transition", lambda: self.add_transition("audio"), "Shift+T", "transition_audio")
        self._act(m, "Change Clip Speed…", self.change_speed, "R", "speed")
        self._act(m, "Freeze Frame", self.freeze_frame, "Shift+R", "freezeframe")
        self._act(m, "Change Clip Duration…\tCtrl+D", self.change_duration, None, "clipduration")
        self._act(m, "Insert Gap…", self.insert_gap, None, "insertgap")
        self._act(m, "Retime Controls", self.toggle_retime, "Ctrl+R", "retime")
        self._act(m, "Retime Curve", self.toggle_retime_curve, "Ctrl+Shift+C", "retimecurve")
        tk = m.addMenu("Take Selector")               # Resolve's: alternative takes on one timeline clip
        self._act(tk, "Add Take from Media Pool", self.add_take, None, "addtake")
        self._act(tk, "Next Take", lambda: self.step_take(1), None, "nexttake")
        self._act(tk, "Previous Take", lambda: self.step_take(-1), None, "prevtake")
        self._act(tk, "Finalize Take", self.finalize_takes, None, "finalizetakes")
        m.addSeparator()
        # the media pool's chosen clip at the playhead (or the In / Out marks): Resolve's edit keys
        self._act(m, "Insert Clip", lambda: self.edit_key("insert"), "F9", "insertclip")
        self._act(m, "Overwrite Clip", lambda: self.edit_key("overwrite"), "F10", "overwriteclip")
        self._act(m, "Replace Clip", lambda: self.edit_key("replace"), "F11", "replaceclip")
        self._act(m, "Ripple Overwrite", lambda: self.edit_key("ripple"), "Shift+F10", "rippleoverwrite")
        self._act(m, "Fit to Fill", lambda: self.edit_key("fit"), "Shift+F11", "fittofill")
        self._act(m, "Place on Top", lambda: self.edit_key("top"), "F12", "placeontop")
        self._act(m, "Close Up", lambda: self.edit_key("closeup"), None, "closeup")       # no default key, as Resolve
        self._act(m, "Source Overwrite", lambda: self.edit_key("source"), None, "sourceoverwrite")
        self._act(m, "Append to End of Timeline", self.append_selected, "Shift+F12", "append")
        self._act(m, "Source / Timeline Viewer", self.toggle_viewer, "Q", "toggleviewer")
        self._act(m, "Match Frame", self.match_frame, "F", "matchframe")
        m.addSeparator()
        self._act(m, "Snapping", lambda: self.set_snapping(self.acts["snap"].isChecked()), "N", "snap", True)
        self._act(m, "Audio Scrubbing", lambda: self.set_audio_scrub(self.acts["scrub"].isChecked()), "Shift+S",
                  "scrub", True)
        self._act(m, "Loop Jog", lambda: self.set_loop_jog(self.acts["loopjog"].isChecked()), None, "loopjog", True)
        self._act(m, "Linked Selection", lambda: self.set_linked(self.acts["link"].isChecked()), "Ctrl+Shift+L",
                  "link", True)
        self._act(m, "Position Lock", lambda: self.set_position_lock(self.acts["poslock"].isChecked()), None,
                  "poslock", True)
        self._act(m, "Ripple Timeline Markers",
                  lambda: self.set_ripple_markers(self.acts["ripplemarkers"].isChecked()), None, "ripplemarkers",
                  True)
        self._act(m, "Selection Follows Playhead",
                  lambda: self.set_follow_playhead(self.acts["followsel"].isChecked()), None, "followsel", True)
        self._act(m, "Link Clips", self.link_clips, "Ctrl+Alt+L", "linkclips")
        self._act(m, "Auto Align Clips (Based on Waveform)", self.auto_align, None, "autoalign")
        self._act(m, "Remove Silence…", self.remove_silence, None, "removesilence")
        self._act(m, "Detect Beats", self.detect_beats, None, "detectbeats")      # Resolve 19's beat markers
        self._act(m, "Fit Music to Length…", self.fit_music, None, "fitmusic")      # Resolve 20's Music Editor
        self._act(m, "Smart Reframe", self.smart_reframe, None, "smartreframe")      # Resolve's, onto Position
        self._act(m, "Match Move", self.match_move, None, "matchmove")     # Fusion's Tracker, onto Position
        self._act(m, "Track Shape Mask", self.track_mask, None, "trackmask")
        self._act(m, "Clear Shape Mask Tracking", self.clear_mask_track, None, "clearmasktrack")
        self._act(m, "Find in Media Pool", self.find_in_pool, "Alt+F", "findinpool")
        self._act(m, "Sync Bin", self.sync_bin, None, "syncbin")
        self._act(m, "Link Offline Reference Clip", self.link_offline, None, "linkoffline")
        self._act(m, "Unlink Offline Reference Clip", self.unlink_offline, None, "unlinkoffline")
        a = self._act(m, "Show Offline Reference", lambda: self.set_show_offline(self.acts["showoffline"].isChecked()),
                      None, "showoffline")
        a.setCheckable(True)
        view = m.addMenu("Timeline View Options")
        for key, label in VIDEO_VIEWS:
            self._act(view, label, lambda _=False, k=key: self.set_timeline_view(video=k), None, "tlview_" + key, True)
        view.addSeparator()
        self._act(view, "Stacked Timelines", lambda: self.set_stacked(self.acts["stacked"].isChecked()), None,
                  "stacked", True)
        self._act(view, "Show Audio Waveforms", lambda: self.set_timeline_view(waves=self.acts["tlwaves"].isChecked()),
                  None, "tlwaves", True)
        self._act(view, "Show Duplicate Frames", lambda: self.set_timeline_view(dups=self.acts["tldups"].isChecked()),
                  None, "tldups", True)
        self._act(view, "Boring Detector…", self.boring_detector, None, "boringdetector")
        view.addSeparator()
        for kind, title in (("video", "Video Track Height"), ("audio", "Audio Track Height")):
            sizes = view.addMenu(title)
            for size in TRACK_SIZES:
                self._act(sizes, size.capitalize(), lambda _=False, k=kind, s=size: self.set_timeline_view(**{k: s}),
                          None, f"tlheight_{kind}_{size}", True)
        blank = m.addMenu("Output Blanking")
        self._act(blank, "Off", lambda _=False: self.set_blanking(None), None, "blanking_off", True)
        for r in blanking.RATIOS:
            self._act(blank, blanking.name(r), lambda _=False, r=r: self.set_blanking(r), None,
                      "blanking_" + blanking.name(r), True)
        self._act(m, "Starting Timecode…", self.starting_timecode, None, "starttimecode")
        self._act(m, "Normalize Audio Levels…", self.normalize_audio, None, "normalizeaudio")
        self._act(m, "Noise Reduction…", lambda: self.clean_audio(False), None, "noisereduction")   # Fairlight's
        self._act(m, "Voice Isolation…", lambda: self.clean_audio(True), None, "voiceisolation")
        self._act(m, "De-Hummer…", self.remove_hum, None, "dehummer")
        self._act(m, "Audio Assistant…", self.audio_assistant, None, "audioassistant")
        self._act(m, "Pan Sound with Picture…", self.pan_follow, None, "panfollow")       # Resolve 19's IntelliTrack
        self._act(m, "Restore Original Sound", self.restore_sound, None, "restoresound")
        self._act(m, "Enable / Disable Clip", self.toggle_enabled, "D", "enableclip")
        self._act(m, "Bus Format…", self.bus_format, None, "busformat")     # Resolve's Fairlight > Bus Format
        self._act(m, "Aux Format…", self.aux_format, None, "auxformat")     # Fairlight's aux busses (sends)
        lv = m.addMenu("Audio Level")                 # Resolve's Clip > Audio level keys
        for db, key, name in ((1, "Ctrl+Alt+=", "levelup1"), (-1, "Ctrl+Alt+-", "leveldown1"),
                              (3, "Ctrl+Alt+Shift+=", "levelup3"), (-3, "Ctrl+Alt+Shift+-", "leveldown3")):
            self._act(lv, f"{'Increase' if db > 0 else 'Decrease'} Audio Level {abs(db)} dB",
                      lambda d=db: self.change_level(d), key, name)
        colors = m.addMenu("Clip Color")
        for name in edits.CLIP_COLORS:
            self._act(colors, name.capitalize(), lambda n=name: self.clip_color(n), None, "clipcolor_" + name)
        colors.addSeparator()
        self._act(colors, "Clear Color", lambda: self.clip_color(None), None, "clipcolor_clear")
        pick = m.addMenu("Select Clips with Clip Color")
        for name in edits.CLIP_COLORS:
            self._act(pick, name.capitalize(), lambda n=name: self.select_color(n), None, "selectcolor_" + name)
        pick.addSeparator()
        self._act(pick, "No Color", lambda: self.select_color(None), None, "selectcolor_none")
        m.addSeparator()
        self._act(m, "Add Video Track", lambda: self.edit(lambda p: p.add_track("video"), "Add track"), None,
                  "addvideo")
        self._act(m, "Add Audio Track", lambda: self.edit(lambda p: p.add_track("audio"), "Add track"), None,
                  "addaudio")
        self._act(m, "Add Subtitle Track", lambda: self.edit(lambda p: p.add_track("subtitle"), "Add track"), None,
                  "addsubtitletrack")
        self._act(m, "Add Subtitle", self.add_caption, None, "addsubtitle")
        self._act(m, "Create Subtitles from Audio…", self.create_subtitles, None, "subtitlesfromaudio")
        m.addSeparator()
        self._act(m, "New Compound Clip…", self.new_compound, None, "newcompound")
        self._act(m, "Open in Timeline", self.open_compound, None, "opencompound")
        self._act(m, "Decompose in Place", self.decompose_compound, None, "decompose")
        self._act(m, "Render in Place…", self.render_in_place, None, "renderinplace")
        self._act(m, "Bounce Mix to Track…", self.bounce_mix, None, "bounce")
        self._act(m, "ADR…", self.adr_panel, None, "adr")                 # Fairlight's ADR panel
        self._act(m, "Elastic Wave (In to Playhead)", self.elastic_wave, None, "elasticwave")
        self._act(m, "VCA Masters…", self.vca_masters, None, "vcamasters")
        self._act(m, "Detect Transients", self.detect_transients, None, "transients")
        self._act(m, "Oscillator…", self.oscillator, None, "oscillator")
        self._act(m, "Dialogue Matcher: Learn Reference", self.learn_dialogue, None, "dialoguelearn")
        self._act(m, "Dialogue Matcher: Match to Reference", self.match_dialogue, None, "dialoguematch")
        self._act(m, "Reset Elastic Wave", self.reset_elastic_wave, None, "resetelastic")
        self._act(m, "Render Cache Clip Output", self.toggle_cache_output, None, "cacheclip")
        self._act(m, "Delete Empty Tracks", self.delete_empty_tracks, None, "deleteemptytracks")
        self._act(m, "Decompose to Original", self.decompose_original, None, "decomposeoriginal")
        self._act(m, "Render Optical Flow", self.render_optical_flow, None, "opticalflow")    # Retime Process
        self._act(m, "Restore Original Retime", self.restore_retime, None, "restoreretime")
        self._act(m, "Automatic Dirt Removal…", self.remove_dirt, None, "dirtremoval")       # Resolve FX Revival
        self._act(m, "Temporal Noise Reduction…", self.temporal_nr, None, "temporalnr")
        self._act(m, "Restore Original Footage", self.restore_footage, None, "restorefootage")
        self._act(m, "Dust Buster", lambda: self.dust_buster(), None, "dustbuster")
        self._act(m, "Dust Buster (Auto)", lambda: self.dust_buster(auto=True), None, "dustauto")
        self._act(m, "Clear Dust Buster on This Frame", self.clear_dust, None, "dustclear")
        self._act(m, "Back to Parent Timeline", lambda: self.close_compound(1), None, "closecompound")
        self._act(m, "Flatten Multicam Clip", self.flatten_multicam, None, "flattenmulticam")
        self._act(m, "Smart Switch", self.smart_switch, None, "smartswitch")
        sw = m.addMenu("Switch Multicam Clip Angle")
        for n in range(1, 10):                            # cut at the playhead: picture and sound / picture only
            self._act(sw, f"Angle {n}", lambda _=False, k=n: self.number_key(k, "ctrl"), f"Ctrl+{n}", f"angle{n}")
        sw.addSeparator()
        for n in range(1, 10):
            self._act(sw, f"Angle {n} · Video Only", lambda _=False, k=n: self.number_key(k, "alt"), f"Alt+{n}",
                      f"angle{n}v")
        self._act(m, "Add Marker", lambda: self.audio_key("mute") if self.page == "AUDIO" else self.add_marker(), "M",
                  "marker")
        self._act(m, "Add and Modify Marker…", lambda: self.add_marker(modify=True), "Ctrl+M", "markermodify")
        self._act(m, "Previous Marker", lambda: self.jump_marker(-1), "Shift+Up", "prevmarker")
        self._act(m, "Next Marker", lambda: self.jump_marker(1), "Shift+Down", "nextmarker")
        self._act(m, "Delete Marker", self.delete_marker, None, "deletemarker")
        self._act(m, "Delete All Markers", self.delete_all_markers, None, "deleteallmarkers")
        self._act(m, "Add Flag", lambda: self.flag_clips(), "G", "flag")
        fm = m.addMenu("Flag Color")
        for name in flags.COLORS:
            self._act(fm, name.capitalize(), lambda _=False, n=name: self.flag_clips(n), None, "flag_" + name)
        cm = m.addMenu("Clear Flags")
        for name in flags.COLORS:
            self._act(cm, name.capitalize(), lambda _=False, n=name: self.clear_flags(n), None, "clearflag_" + name)
        cm.addSeparator()
        self._act(cm, "All", lambda: self.clear_flags(None), None, "clearflags")
        sm = m.addMenu("Select Clips with Flag")
        for name in flags.COLORS:
            self._act(sm, name.capitalize(), lambda _=False, n=name: self.select_flagged(n), None, "selectflag_" + name)
        sm.addSeparator()
        self._act(sm, "Any Flag", lambda: self.select_flagged(None), None, "selectflag_any")
        self._act(m, "Solo Track", lambda: self.page == "AUDIO" and self.audio_key("solo"), "S", "solo")
        m.addSeparator()
        self._act(m, "Zoom In", lambda: self.tl.zoom(1.5), ["Ctrl+=", "Ctrl++"], "zoomin")
        self._act(m, "Zoom Out", lambda: self.tl.zoom(1 / 1.5), "Ctrl+-", "zoomout")
        self._act(m, "Zoom to Fit", self.tl.fit, "Shift+Z", "fit")
        self._act(m, "Detail Zoom", self.tl.detail_zoom, None, "detailzoom")
        self._act(m, "Zoom to Selection", self.zoom_to_selection, None, "zoomselection")
        sizes = m.addMenu("Media Pool Thumbnail Size")      # Resolve's pool slider (Ctrl+wheel over the pool too)
        for size in POOL_SIZES:
            self._act(sizes, size.title(), lambda _=False, s=size: self.pool.set_thumb_size(s), None,
                      f"poolthumb_{size}", True)
        self.pool.sized.connect(self._pool_sized)
        self._pool_sized(self.pool.thumb_size)
        m = mb.addMenu("&Playback")
        self._act(m, "Play / Stop", self.player.toggle, "Space", "play")
        self._act(m, "Live Media Preview", lambda: self.pool.set_hover_scrub(self.acts["livepreview"].isChecked()),
                  None, "livepreview", True)               # Resolve's View > Live Media Preview: hover scrub
        self._act(m, "Record", self.toggle_record, "Alt+Shift+R", "record", True)   # Fairlight's record
        self._act(m, "Record Between In and Out", self.set_record_punch, None, "recordpunch", True)
        self.acts["recordpunch"].setChecked(self.record_punch)
        cd = m.addMenu("Record Countdown")
        for secs in self.COUNTDOWNS:
            self._act(cd, "Off" if not secs else f"{secs} Seconds",
                      lambda _=False, s=secs: self.set_record_countdown(s), None, f"countdown{secs}", True)
        self._act(m, "Play Reverse", lambda: self.jkl(-1), "J", "j")
        self._act(m, "Stop", lambda: self.jkl(0), "K", "k")
        self._act(m, "Play Forward", lambda: self.jkl(1), "L", "l")
        m.addSeparator()
        self._act(m, "Previous Frame", lambda: self.step(-1), "Left", "prev")
        self._act(m, "Next Frame", lambda: self.step(1), "Right", "next")
        self._act(m, "Previous Second", lambda: self.step_second(-1), "Shift+Left", "prevsecond")
        self._act(m, "Next Second", lambda: self.step_second(1), "Shift+Right", "nextsecond")
        self._act(m, "Previous Edit", lambda: self.jump_edit(-1), "Up", "prevedit")
        self._act(m, "Next Edit", lambda: self.jump_edit(1), "Down", "nextedit")
        self._act(m, "Previous Keyframe", lambda: self.jump_key(-1), "[", "prevkey")
        self._act(m, "Next Keyframe", lambda: self.jump_key(1), "]", "nextkey")
        self._act(m, "Go to Start", self.go_start, "Home", "start")
        self._act(m, "Go to End", self.go_end, "End", "end")
        m.addSeparator()
        self._act(m, "Make Subclip", self.make_subclip, "Alt+B", "makesubclip")
        self._act(m, "Mark Selection", self.mark_selection, "Shift+A", "markselection")
        self._act(m, "Mark In", lambda: self.mark(0), "I", "markin")
        self._act(m, "Mark Out", lambda: self.mark(1), "O", "markout")
        self._act(m, "Mark Clip", self.mark_clip, "X", "markclip")
        split = m.addMenu("Split Edit")
        self._act(split, "Mark Audio In", lambda: self.mark_audio(0), None, "markaudioin")
        self._act(split, "Mark Audio Out", lambda: self.mark_audio(1), None, "markaudioout")
        self._act(split, "Clear Audio In and Out", self.clear_audio_marks, None, "clearaudiomarks")
        self._act(m, "Go to In", lambda: self.go_mark(0), "Shift+I", "goin")
        self._act(m, "Go to Out", lambda: self.go_mark(1), "Shift+O", "goout")
        self._act(m, "Clear In", lambda: self.clear_mark(0), "Alt+I", "clearin")
        self._act(m, "Clear Out", self.alt_o, "Alt+O", "clearout")
        self._act(m, "Clear In and Out", self.clear_marks, "Alt+X", "clearmarks")
        self._act(m, "Play In to Out", self.play_in_to_out, "Alt+/", "playinout")
        self._act(m, "Go to Timecode…", lambda: self.start_tc_entry(""), None, "gototimecode")
        for ch, name in [(str(d), str(d)) for d in range(10)] + [("+", "+"), ("-", "-"), (".", ".")]:
            a = QAction(self)                          # the number pad starts a timecode (not in a menu: no text)
            a.setShortcut(QKeySequence(f"Num+{name}"))
            a.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
            a.triggered.connect(lambda _=False, c=ch: self.start_tc_entry(c))
            self.addAction(a)
            self.acts["tcnum" + name] = a
        self._act(m, "Play Around Current Frame", self.play_around, "/", "playaround")
        self._act(m, "Play Around Current Clip", self.play_around_clip, None, "playaroundclip")
        self._act(m, "Play Around Current Selection", self.play_around_selection, None, "playaroundselection")
        self._act(m, "Play to Out", self.play_to_out, None, "playtoout")
        self._act(m, "Loop", self.toggle_loop, "Ctrl+/", "loop", True)
        self._act(m, "Play Again", self.play_again, "Alt+L", "playagain")
        self._act(m, "Dim Monitor", lambda: self.set_monitor(dim=self.acts["dimmonitor"].isChecked()), None,
                  "dimmonitor", True)
        self._act(m, "Mute Monitor", lambda: self.set_monitor(mute=self.acts["mutemonitor"].isChecked()), None,
                  "mutemonitor", True)
        mr = m.addMenu("Meter Reference")            # Fairlight's meter alignment
        group = QActionGroup(self)
        for ref in audio_page.REFERENCES:
            key = "meterref_none" if ref is None else f"meterref_{int(-ref)}"
            act = self._act(mr, "None" if ref is None else f"{ref:.0f} dBFS",
                            lambda checked=False, r=ref: self.set_meter_reference(r), None, key, True)
            group.addAction(act)
        self._act(m, "Fast Review", self.fast_review, None, "fastreview")
        m.addSeparator()
        rm = m.addMenu("Timeline Proxy Resolution")   # Resolve's: the viewer's frames at a fraction of the project's
        group = QActionGroup(self)
        for key, name in PLAY_RES.items():
            a = self._act(rm, name, lambda k=key: self.set_play_res(k), None, "playres_" + key, True)
            a.setChecked(key == self.play_res)
            group.addAction(a)
        hm = m.addMenu("Hardware Decoding")           # Resolve's Decode Options: H.264 / H.265 on the NVIDIA card
        group = QActionGroup(self)
        for key, name in hwdecode.MODES.items():
            a = self._act(hm, name, lambda k=key: self.set_hw_decode(k), None, "hwdecode_" + key, True)
            a.setChecked(key == self.hw_mode)
            group.addAction(a)
        pm = m.addMenu("Proxy Handling")              # Resolve's Playback > Proxy Handling
        group = QActionGroup(self)
        self.proxy_acts = {}
        for key, name in proxies.MODES.items():
            a = self._act(pm, name, lambda k=key: self.proxy.set_mode(k), None, "proxy_" + key, True)
            a.setChecked(key == self.proxy.mode)
            group.addAction(a)
            self.proxy_acts[key] = a
        self._act(m, "Proxy Settings…", self.proxy.settings_dialog, None, "proxysettings")
        cm = m.addMenu("Render Cache")                # Resolve's Playback > Render Cache (None / User)
        group = QActionGroup(self)
        for key, name in rendercache.MODES.items():
            a = self._act(cm, name, lambda _=False, k=key: self.set_render_cache(k), None, "rendercache_" + key, True)
            a.setChecked(key == self.render_cache)
            group.addAction(a)
        self._act(m, "Delete Render Cache…", self.delete_render_cache, None, "deletecache")
        m = mb.addMenu("&Color")
        self._act(m, "Copy Grade", lambda: self.page == "COLOR" and self.color.copy_grade(), None, "copygrade")
        self._act(m, "Paste Grade", lambda: self.page == "COLOR" and self.color.paste_grade(), None, "pastegrade")
        self._act(m, "Apply Grade from One Clip Prior", lambda: self.page == "COLOR" and self.color.grade_from_previous(),
                  "=", "previousgrade")
        self._act(m, "Apply Grade from Two Clips Prior",
                  lambda: self.page == "COLOR" and self.color.grade_from_previous(2), "-", "twopriorgrade")
        self._act(m, "Reset Grade", lambda: self.page == "COLOR" and self.color.reset(), "Shift+Home", "resetgrade")
        self._act(m, "Reset Grades and Keep Nodes", lambda: self.page == "COLOR" and self.color.reset_keep_nodes(),
                  None, "resetkeepnodes")
        self._act(m, "Reset Selected Node Grade", lambda: self.page == "COLOR" and self.color.reset_node(), None,
                  "resetnode")
        self._act(m, "Ripple Node Changes to Selected Clips", lambda: self.page == "COLOR" and self.color.ripple_node(),
                  None, "ripplenode")
        self._act(m, "Use Remote Grade", lambda: self.page == "COLOR" and self.color.use_remote_grade(True), None,
                  "remotegrade")
        self._act(m, "Use Local Grade", lambda: self.page == "COLOR" and self.color.use_remote_grade(False), None,
                  "localgrade")
        self._act(m, "ColorTrace from Timeline…", self.color_trace, None, "colortrace")
        self._act(m, "Auto Color", lambda: self.page == "COLOR" and self.color.auto_color(), "Alt+Shift+C",
                  "autocolor")
        mem = m.addMenu("Memories")                   # Resolve's Memories: the keys are Ctrl / Alt + 1..8 (number_key)
        for n, letter in enumerate("ABCDEFGH", 1):
            self._act(mem, f"Load Memory {letter}\tCtrl+{n}",
                      lambda _=False, x=letter: self.page == "COLOR" and self.color.load_memory(x), None,
                      f"loadmemory{letter.lower()}")
        mem.addSeparator()
        for n, letter in enumerate("ABCDEFGH", 1):
            self._act(mem, f"Save Memory {letter}\tAlt+{n}",
                      lambda _=False, x=letter: self.page == "COLOR" and self.color.save_memory(x), None,
                      f"savememory{letter.lower()}")
        pl = m.addMenu("Printer Lights")
        for channel, up, down in (("red", "Ctrl+Num+7", "Ctrl+Num+4"), ("green", "Ctrl+Num+8", "Ctrl+Num+5"),
                                  ("blue", "Ctrl+Num+9", "Ctrl+Num+6"), ("master", "Ctrl+Num++", "Ctrl+Num+-")):
            for sign, key in ((1, up), (-1, down)):
                self._act(pl, f"{channel.title()} {'Up' if sign > 0 else 'Down'}",
                          lambda c=channel, s=sign: self.page == "COLOR" and self.color.printer_light(c, s), key,
                          f"printer_{channel}_{'up' if sign > 0 else 'down'}")
        self._act(m, "Shot Match to This Clip", lambda: self.page == "COLOR" and self.color.shot_match(), None,
                  "shotmatch")
        self._act(m, "Color Match (ColorChecker)…", lambda: self.page == "COLOR" and self.color.start_color_match(),
                  None, "colormatch")
        self._act(m, "Pick Neutral (Gamma)", lambda: self.page == "COLOR" and self.color.start_neutral_pick(), None,
                  "pickneutral")
        self._act(m, "Pick Neutral (Lift)", lambda: self.page == "COLOR" and self.color.start_neutral_pick("lift"),
                  None, "pickneutrallift")
        self._act(m, "Pick Neutral (Gain)", lambda: self.page == "COLOR" and self.color.start_neutral_pick("gain"),
                  None, "pickneutralgain")
        gen = m.addMenu("Generate LUT")
        for size in lutexport.SIZES:
            self._act(gen, f"{size} Point Cube", lambda _=False, s=size: self.generate_lut(s), None, f"genlut{size}")
        m.addSeparator()
        self._act(m, "Add Serial Node", lambda: self.page == "COLOR" and self.color.add_node(), "Alt+S", "addnode")
        self._act(m, "Add Parallel Node", lambda: self.page == "COLOR" and self.color.add_parallel(), "Alt+P",
                  "addparallel")
        self._act(m, "Add Layer Node", lambda: self.page == "COLOR" and self.color.add_layer(), None, "addlayer")
        self._act(m, "Add Splitter / Combiner Nodes", lambda: self.page == "COLOR" and self.color.add_splitter(), None,
                  "addsplitter")
        self._act(m, "Layer Mixer Mode…", lambda: self.page == "COLOR" and self.color.set_mixer(), None, "layermode")
        self._act(m, "Add Outside Node\tAlt+O", lambda: self.page == "COLOR" and self.color.add_outside(), None,
                  "addoutside")
        self._act(m, "Add Shared Node…", lambda: self.page == "COLOR" and self.color.add_shared_node(), None,
                  "addshared")
        self._act(m, "Save Current Node as Shared Node", lambda: self.page == "COLOR" and self.color.share_node(),
                  None, "sharenode")
        self._act(m, "Enable / Disable Current Node", self.ctrl_d, "Ctrl+D", "togglenode")
        self._act(m, "Delete Current Node", lambda: self.page == "COLOR" and self.color.delete_node(), None,
                  "deletenode")
        self._act(m, "Previous Node", lambda: self.page == "COLOR" and self.color.step_node(-1), "Alt+;",
                  "prevnode")
        self._act(m, "Next Node", lambda: self.page == "COLOR" and self.color.step_node(1), "Alt+'", "nextnode")
        self._act(m, "Highlight", lambda: self.page == "COLOR" and self.color.toggle_highlight(), "Shift+H",
                  "highlight")
        hm = m.addMenu("Highlight Mode")
        for key, name in HIGHLIGHT_MODES.items():
            self._act(hm, name, lambda k=key: self.color.set_highlight_mode(k), None, f"highlightmode_{key}", True)
        self._act(m, "Bypass Color Grades", self.toggle_bypass, "Shift+D", "bypassgrades", True)
        m.addSeparator()
        self._act(m, "Split Before / After", lambda: self.page == "COLOR" and self.color.split_key.toggle(),
                  "Shift+W", "split_view")
        m.addSeparator()
        self._act(m, "Grab Still", lambda: self.page == "COLOR" and self.color.grab_still(), "Ctrl+Alt+G",
                  "grabstill")
        gm = m.addMenu("Grab All Stills")             # Resolve's: one still per clip
        self._act(gm, "From First Frame", lambda: self._color_page().grab_all_stills("first"), None, "graballfirst")
        self._act(gm, "From Middle Frame", lambda: self._color_page().grab_all_stills("middle"), None,
                  "graballmiddle")
        self._act(m, "Export Still…", lambda: self.page == "COLOR" and self.color.export_still(), None, "exportstill")
        self._act(m, "Import Stills…", lambda: self.page == "COLOR" and self.color.import_stills(), None,
                  "importstill")
        am = m.addMenu("Gallery Albums")             # albums.py
        self._act(am, "New Album", lambda: self.color.new_album(), None, "newalbum")
        self._act(am, "Rename Album…", lambda: self.color.rename_album(), None, "renamealbum")
        self._act(am, "Delete Album", lambda: self.color.delete_album(), None, "deletealbum")
        self._act(m, "Apply Grade from Still", lambda: self.page == "COLOR" and self.color.apply_still(), None,
                  "applystill")
        self._act(m, "Show Reference Wipe", lambda: self.page == "COLOR" and self.color.toggle_wipe(), "Ctrl+W",
                  "wipe")
        wm = m.addMenu("Wipe Style")                  # Resolve's wipe styles (wipes.py)
        for style, name in wipes.STYLES.items():
            self._act(wm, name, lambda _=False, s=style: self.color.set_wipe_style(s), None, "wipestyle_" + style,
                      True)
        wm.addSeparator()
        self._act(wm, "Invert Wipe", lambda: self.page == "COLOR" and self.color.invert_wipe(), "Alt+W", "invertwipe",
                  True)
        self._act(wm, "Move Wipe Left / Smaller", lambda: self.color.move_wipe(-wipes.STEP), None, "wipeback")
        self._act(wm, "Move Wipe Right / Larger", lambda: self.color.move_wipe(wipes.STEP), None, "wipeon")
        self._act(wm, "Reset Wipe Position", lambda: self.color.move_wipe(None), None, "wipereset")
        self._act(m, "Split Screen", self.toggle_split_screen, "Ctrl+Alt+W", "splitscreen", checkable=True)
        sm = m.addMenu("Split Screen Mode")
        for mode in splitscreen.MODES:
            self._act(sm, splitscreen.MODE_NAMES[mode], lambda _=False, md=mode: self.split_screen_mode(md), None,
                      "splitmode_" + mode, True)
        self._act(m, "Lightbox", self.toggle_lightbox, None, "lightbox",
                  checkable=True)
        self._act(m, "Mini Timeline", lambda: self.color.set_mini_timeline(self.acts["minitimeline"].isChecked()), None,
                  "minitimeline", True)
        self.acts["minitimeline"].setChecked(self.color.mini.isVisibleTo(self.color))
        from . import clipfilter
        cf = m.addMenu("Clip Filter")                  # Resolve's thumbnail timeline filter
        for key, label in clipfilter.FILTERS.items():
            self._act(cf, label, lambda _=False, k=key: self.color.set_clip_filter(k), None, "clipfilter_" + key, True)
            self.acts["clipfilter_" + key].setChecked(key == settings.get("color_clip_filter", "all"))
        self._act(m, "Timeline Grade", self.toggle_timeline_grade, None, "timelinegrade", checkable=True)
        self._act(m, "Output Sizing…", self.output_sizing, None, "outputsizing")
        self._act(m, "Reset Output Sizing", self.reset_output_sizing, None, "resetoutputsizing")
        self._act(m, "Input Sizing…", self.input_sizing, None, "inputsizing")
        self._act(m, "Reset Input Sizing", self.reset_input_sizing, None, "resetinputsizing")
        gm = m.addMenu("Groups")                       # Resolve's colour groups (Pre-Clip / Post-Clip grades)
        self._act(gm, "Add into a New Group…", lambda: self.group_action("new"), None, "groupnew")
        self._act(gm, "Add into a Group…", lambda: self.group_action("add"), None, "groupadd")
        self._act(gm, "Remove from Group", lambda: self.group_action("remove"), None, "groupremove")
        self._act(gm, "Rename Group…", lambda: self.group_action("rename"), None, "grouprename")
        self._act(gm, "Delete Group", lambda: self.group_action("delete"), None, "groupdelete")
        self._act(gm, "Pre-Clip Grade", lambda: self.show_group_grade("pre"), None, "grouppre")
        self._act(gm, "Post-Clip Grade", lambda: self.show_group_grade("post"), None, "grouppost")
        lv = m.addMenu("Local Versions")
        self._act(lv, "Create New Version", lambda: self.page == "COLOR" and self.color.new_version(), None,
                  "newversion")
        self._act(lv, "Create New Clean Version", lambda: self.page == "COLOR" and self.color.new_version(False), None,
                  "cleanversion")
        self._act(lv, "Previous Version", lambda: self.page == "COLOR" and self.color.step_version(-1), None,
                  "prevversion")
        self._act(lv, "Next Version", lambda: self.page == "COLOR" and self.color.step_version(1), None,
                  "nextversion")
        self._act(lv, "Rename Version…", lambda: self.page == "COLOR" and self.color.rename_version(), None,
                  "renameversion")
        self._act(lv, "Delete Version", lambda: self.page == "COLOR" and self.color.delete_version(), None,
                  "deleteversion")
        km = m.addMenu("Keyframes")                    # Resolve's COLOR keyframes on the grade
        self._act(km, "Add Static Keyframe", lambda: self.page == "COLOR" and self.color.add_grade_key(False),
                  "Ctrl+[", "addstatickey")
        self._act(km, "Add Dynamic Keyframe", lambda: self.page == "COLOR" and self.color.add_grade_key(True),
                  "Ctrl+]", "adddynamickey")
        self._act(km, "Delete Keyframe", lambda: self.page == "COLOR" and self.color.delete_grade_key(), None,
                  "deletegradekey")
        self._act(km, "Previous Keyframe", lambda: self.page == "COLOR" and self.color.jump_grade_key(-1), None,
                  "prevgradekey")
        self._act(km, "Next Keyframe", lambda: self.page == "COLOR" and self.color.jump_grade_key(1), None,
                  "nextgradekey")
        self._act(km, "Delete All Keyframes", lambda: self.page == "COLOR" and self.color.clear_grade_keys(), None,
                  "cleargradekeys")
        self._act(m, "Gallery", lambda: self.page == "COLOR" and self.color.show_strip(
            "clips" if self.color.strips.currentWidget() is self.color.gallery else "gallery"), None, "gallery")
        m = mb.addMenu("&Workspace")
        for _icon, name, key, built in PAGES:
            a = self._act(m, f"{name.title()} Page", lambda n=name: self.show_page(n), key, "page_" + name.lower())
            a.setEnabled(built)
        vm = m.addMenu("Viewer Mode")                 # Resolve's Workspace > Viewer Mode
        self._act(vm, "Cinema Viewer", self.toggle_cinema, ["P", "Ctrl+F"], "cinema")
        self.clean_feed_menu = m.addMenu("Video Clean Feed")
        self.clean_feed_menu.aboutToShow.connect(self._fill_clean_feed)
        a = self._act(vm, "Enhanced Viewer", lambda: self.toggle_viewer_mode("enhanced"), None, "enhancedviewer")
        a.setCheckable(True)
        a = self._act(vm, "Full Screen Viewer", lambda: self.toggle_viewer_mode("full"), "Shift+F", "fullviewer")
        a.setCheckable(True)
        a = self._act(m, "Single Viewer Mode", lambda: self.set_dual_viewer(not self.acts["singleviewer"].isChecked()),
                      None, "singleviewer")
        a.setCheckable(True)
        a.setChecked(True)
        self._act(m, "Edit Index", lambda: self.show_left("INDEX"), None, "editindex")
        a = self._act(m, "Video Scopes", self.toggle_scopes, "Ctrl+Shift+W", "videoscopes")
        a.setCheckable(True)
        self._act(m, "Data Burn-In…", self.data_burnin, None, "databurnin")
        a = self._act(m, "Timecode Window", self.toggle_tc_window, None, "tcwindow")
        a.setCheckable(True)
        m.addSeparator()
        self._act(m, "Reset UI Layout", self.reset_layout, None, "resetlayout")
        self.layout_menu = m.addMenu("Layout Presets")             # filled as it opens (_fill_layouts)
        self.layout_menu.aboutToShow.connect(self._fill_layouts)
        self._act(m, "Keyboard Customization…", self.keyboard_customization, "Ctrl+Alt+K", "keyboard")
        m = mb.addMenu("&View")
        self._act(m, "Audio Meters", lambda: self.set_edit_meters(self.acts["editmeters"].isChecked()), None,
                  "editmeters", True)
        self.acts["editmeters"].setChecked(self.edit_meters.isVisibleTo(self))
        self.playhead_shadow = settings.get("playhead_shadow", "0") == "1"
        self._act(m, "Show Playhead Shadow", lambda: self.set_playhead_shadow(self.acts["playheadshadow"].isChecked()),
                  None, "playheadshadow", True)
        self.acts["playheadshadow"].setChecked(self.playhead_shadow)
        wm = m.addMenu("Waveform Zoom")
        self._act(wm, "Zoom In", lambda: self.step_wave_zoom(1), None, "wavezoomin")
        self._act(wm, "Zoom Out", lambda: self.step_wave_zoom(-1), None, "wavezoomout")
        self._act(wm, "Reset", lambda: self.set_wave_zoom(1.0), None, "wavezoomreset")
        self._act(m, "Rectified Waveforms", lambda: self.set_rectified(self.acts["rectified"].isChecked()), None,
                  "rectified", True)
        self.acts["rectified"].setChecked(settings.get_bool("wave_rectified", False))
        fm = m.addMenu("Finish")
        group = QActionGroup(self)
        self.finish_acts = {}
        for name in ("obsidian", "aurora"):
            a = self._act(fm, name.upper(), lambda n=name: self.set_finish(n), checkable=True)
            group.addAction(a)
            self.finish_acts[name] = a
        sm = m.addMenu("Timeline Scroll Mode")
        sgroup = QActionGroup(self)
        for k, label in TimelineView.SCROLL_MODES.items():
            sgroup.addAction(self._act(sm, label, lambda k=k: self.set_scroll_mode(k), None, f"scroll_{k}", True))
        self._act(m, "False Color", lambda: self.set_false_color(self.acts["falsecolor"].isChecked()), None,
                  "falsecolor", True)
        self._act(m, "On-Screen Transform", lambda: self.set_transform_overlay(self.acts["onscreen"].isChecked()),
                  None, "onscreen", True)
        self._act(m, "On-Screen Crop", lambda: self.set_crop_overlay(self.acts["onscreen_crop"].isChecked()),
                  None, "onscreen_crop", True)
        self._act(m, "Annotations", lambda: self.set_annotating(self.acts["annotations"].isChecked()), None,
                  "annotations", True)
        self._act(m, "Clear Annotations", self.clear_annotations, None, "clearannotations")
        sm = m.addMenu("Safe Area")                  # Resolve's View > Safe Area / Grid: guides over the viewer
        for kind, title in guides.KINDS.items():
            self._act(sm, title, lambda k=kind: self.toggle_guide(k), None, "guide_" + kind, True)
        sm = m.addMenu("Guides")                     # Resolve's View > Guides: another frame shape over the picture
        for kind, (title, _a) in guides.ASPECTS.items():
            self._act(sm, title, lambda k=kind: self.toggle_guide(k), None, "guide_" + kind, True)
        m = mb.addMenu("&Help")
        self._act(m, "Check for Updates…", self.check_updates)
        self._act(m, "About PR7-VE", self.about)
        self.acts["snap"].setChecked(True)
        self.acts["link"].setChecked(True)
        self.snap_key.setChecked(True)
        self.link_key.setChecked(True)
        self.set_tool("select")

    # ================================================================ the look
    def stylesheet(self) -> str:
        return theme.stylesheet() + f"""
QWidget#central {{ background: {theme.BACKGROUND}; }}
QSplitter#layout::handle {{ background: transparent; }}
QFrame#pool, QFrame#viewer, QFrame#insp, QFrame#tl, QFrame#settings, QFrame#queue, QFrame#scopes, QFrame#strip,
QFrame#primaries, QFrame#curves, QFrame#eq, QFrame#loud, QFrame#mixer {{ background: {theme.DOCK_TOP};
    border: 1px solid {theme.PANEL_EDGE}; border-radius: 8px; }}
QFrame#foot {{ background: {theme.TAB_FRAME}; border-top: 1px solid {theme.PANEL_EDGE}; }}
QListView {{ background: transparent; border: none; }}
QPushButton#bin {{ background: {theme.BUTTON}; color: {theme.ON_DARK}; border: none; border-radius: 4px;
    padding: 3px 8px; font-size: 10.5px; font-weight: 600; }}
QPushButton#bin:checked {{ background: {theme.qss_gradient()}; color: #FFFFFF; }}
QPushButton#smartbin {{ background: {theme.BUTTON}; color: {theme.ON_DARK}; border: 1px solid #CF5C1C;
    border-radius: 4px; padding: 2px 7px; font-size: 10.5px; font-weight: 600; }}
QPushButton#smartbin:checked {{ background: {theme.qss_gradient()}; color: #FFFFFF; border-color: #CD6619; }}
QPushButton#powerbin {{ background: {theme.BUTTON}; color: {theme.ON_DARK}; border: 1px dashed #DE0639;
    border-radius: 4px; padding: 2px 7px; font-size: 10.5px; font-weight: 600; }}
QPushButton#powerbin:checked {{ background: {theme.qss_gradient()}; color: #FFFFFF; border: 1px solid #DE0639; }}
QPushButton#dragkey {{ background: transparent; color: {theme.TEXT_DIM}; border: 1px dashed {theme.TEXT_DIM};
    border-radius: 4px; padding: 2px 7px; font-size: 10.5px; font-weight: 600; }}
QPushButton#dragkey:hover {{ color: {theme.TEXT}; border-color: #DE0639; }}
QPlainTextEdit#titletext {{ font-family: "Inter"; font-size: 13px; }}
QPushButton#paneltab {{ background: transparent; color: {theme.TEXT_DIM}; border: none; padding: 2px 0;
    font-size: 11px; font-weight: 600; letter-spacing: 0.3px; }}
QPushButton#paneltab:checked {{ color: {theme.TEXT}; border-bottom: 2px solid {theme.ACCENT}; }}
QPlainTextEdit#transcript {{ font-family: "Inter"; font-size: 13px; padding: 10px; }}
QPushButton#preset {{ background: {theme.BUTTON}; color: {theme.ON_DARK}; border: none; border-radius: 6px;
    font-size: 10.5px; font-weight: 600; }}
QPushButton#preset:checked {{ background: {theme.qss_gradient()}; color: #FFFFFF; }}
QPushButton#userpreset {{ background: {theme.BUTTON}; color: {theme.ON_DARK}; border: 1px dashed {theme.ACCENT};
    border-radius: 6px; font-size: 10.5px; font-weight: 600; }}
QPushButton#userpreset:checked {{ background: {theme.qss_gradient()}; color: #FFFFFF; }}
QPushButton#primary {{ background: {theme.qss_gradient()}; color: #FFFFFF; border: none; border-radius: 6px;
    font-weight: 600; }}
QPushButton#tab, QPushButton#split {{ background: transparent; color: {theme.TEXT_DIM}; border: none;
    padding: 2px 6px; font-size: 11px; font-weight: 600; }}
QPushButton#tab:checked, QPushButton#split:checked {{ color: {theme.TEXT}; border-bottom: 2px solid {theme.ACCENT}; }}
QWidget#rows, QScrollArea#jobs, QScrollArea#jobs > QWidget {{ background: transparent; }}
QScrollArea#inspscroll, QScrollArea#inspscroll > QWidget > QWidget {{ background: transparent; }}
"""

    def restyle(self):
        self.setStyleSheet(self.stylesheet())
        self.setPalette(theme.palette())
        self.header.update()
        for name, a in self.finish_acts.items():
            a.setChecked(name == theme.FINISH)
        self.update()

    def set_finish(self, name: str):
        theme.set_finish(name)
        finish.set(theme.FINISH)
        settings.set("finish", theme.FINISH)
        self.restyle()

    # ================================================================ the project
    def _release_files(self):
        """Close every producer reading the project's files (the build, the source viewer, COLOR's before frame).
        Windows won't move, rename or delete a file a program has open: the next `_rebuild` opens them again."""
        self._mc_drop()
        self.player.stop()
        self.player.set_producer(None, 0)
        if hasattr(self, "color"):
            self.color.drop_before()
        if self.timeline is not None:
            self.timeline.close()
            self.timeline = None
        for prod in self.sources.values():
            prod.close()
        self.sources = {}
        if self.source_tl is not None:
            self.source_tl.close()
            self.source_tl = None
        for prod in self.source_sources.values():
            prod.close()
        self.source_sources = {}

    def _load_project(self, p: Project, path: Path | None = None):
        self.open_tabs = []                           # another project's tabs mean nothing here
        self._mc_drop()                               # the multicam grid's builds belong to the old project
        if getattr(self, "timeline", None) is not None:
            self._drop_source()
            self._release_files()                     # the old project's files are free once it's closed
        self.player.stop()
        if hasattr(self, "color"):
            self.color.drop_before()                  # it belongs to the old project's engine
        self.history = History(p)
        self.path = path
        self.saved_at = 0
        self.sources = {}
        if self.loudness_meter is not None:
            self.loudness_meter.close()               # it belongs to the old engine
            self.loudness_meter = None
        self.engine = mlt.Engine(p.width, p.height, p.fps)
        self.player.fps = p.rate
        if hasattr(self, "viewer"):
            self.viewer.project_size = (p.width, p.height)
            self.viewer.set_aspect(p.width / p.height)    # a vertical or square project: a vertical / square viewer
        self.analyser = Analyser(p.width, p.height, p.fps) if not self.analyser.sync else self.analyser
        self.analyser.changed = lambda _id: (self.pool.view.viewport().update(), self.tl.update(), self._wave_follow(_id))
        self.pool.analyser = self.analyser
        for m in p.files():
            if m.id not in self.analyser.thumbs and Path(m.path).exists():
                self.analyser.add(m)
        self.marks = [None, None]
        self._drop_source()
        self.tl.selected.clear()
        self.pool.set_project(p)
        if hasattr(self, "deliver"):
            self.deliver.project_changed()
        self.links_changed = False
        self.proxy.auto_link()                        # proxies already made (Proxy folders): linked quietly
        self._rebuild()
        self._backup_count = self._saved_count = self.change_count     # nothing new to back up / save yet
        self._backup_at = None
        self.player.seek(0)
        self.tl.fit()

    def timeline_ungraded(self):
        """What the viewer's build leaves ungraded: everything while Bypass Color Grades is on (renders never)."""
        return build.ALL if getattr(self, "bypass_grades", False) else ()

    def toggle_bypass(self):
        """Resolve's Bypass Color Grades (Shift+D): the viewer shows every clip without its grade; the project and
        renders are unchanged."""
        self.bypass_grades = not getattr(self, "bypass_grades", False)
        self.acts["bypassgrades"].setChecked(self.bypass_grades)
        pos = self._tl_frame()
        self._rebuild()
        if self.viewing == "timeline":
            self.seek(pos)

    def _rebuild(self):
        """The timeline built again from the project (after every change)."""
        from . import dropframe
        dropframe.use(self.project)                   # every timecode shown follows the project's choice
        playing = self.player.speed if self.player.playing else 0
        self.player.stop()
        old = self.timeline
        if self.loudness_meter is None:
            self.loudness_meter = self.engine.filter("loudness_meter", calc_range=1, calc_true_peak=1)
        self._posters_follow()
        shown, cache_state = self._cached_project()
        self.timeline = build.Timeline(self.engine, shown, self.sources, self.timeline_ungraded(),
                                       meter=self.loudness_meter, proxies=self.proxy.in_use(), burnin=True,
                                       peaks=self.analyser.peaks.get)
        if self.viewing == "timeline":
            self.player.set_producer(self.timeline.producer, self.project.length)
        else:
            self._tl_pos = min(self._tl_pos, self.project.length)
        if hasattr(self, "color"):
            self.color.rebuilt()                      # the real frame replaces the COLOR page's preview
        if old is not None:
            old.close()
        build.prune(self.sources, self.timeline)
        self.tl.set_project(self.project)
        self.tl.cache_state = cache_state
        self.change_count = getattr(self, "change_count", 0) + 1     # Live Save / backups look at this
        timelines.sync(self.project)                  # the open timeline's length, for the pool
        self.pool.follow(self.project)                # compound clips and timelines come and go with edits, Undo
        if self.left.currentWidget() is self.index:
            self.index.set_project(self.project)
        if hasattr(self, "cut") and self.page == "CUT":
            self.cut_page.rebuilt()
        if self.left.currentWidget() is self.transcript:        # Undo / a new transcript
            self.transcript.show_media(self.project, self.transcript.media_id or self._transcript_media())
        if hasattr(self, "audio"):
            self.audio.rebuilt()
        self._history_shown()
        if playing:
            self.player.play(playing)
        else:
            self.player.show_current()
            if self.dual_viewer and self.viewing == "source":   # an edit from the source: the timeline's frame anew
                self._timeline_still()
        self._sync()
        self._cache_next()

    # ------------------------------------------------------------------------------------------------ render cache
    def _cached_project(self):
        """(the project the viewer plays, {clip id: "done" | "wait"}): with Render Cache on User, clips marked
        Render Cache Clip Output play their cache file once it's written (rendercache.swapped)."""
        if self.render_cache == "none":
            return self.project, {}
        marked = rendercache.marked(self.project, self.render_cache == "smart")
        if not marked:
            return self.project, {}
        files = rendercache.cached(self.project, marked)
        state = {i: ("done" if i in files else "wait") for i in marked}
        try:
            return rendercache.swapped(self.project, files), state
        except (EditError, KeyError) as e:          # never let a cache stop the timeline from playing
            self.status_left.setText("Render cache: " + str(e))
            return self.project, {}

    def _cache_next(self):
        """Write the next missing cache file on a thread (inline when `sync`), then rebuild to play it."""
        if self.render_cache == "none" or self._cache_job is not None:
            return
        failed = getattr(self, "_cache_failed", set())
        todo = [i for i in rendercache.missing(self.project, self.render_cache == "smart") if rendercache.key(self.project, i) not in failed]
        if not todo:
            return
        cid = todo[0]
        snap = Project.from_dict(self.project.to_dict())   # what's rendered: the project as it is now
        k = rendercache.key(snap, cid)
        stop = threading.Event()

        def work():
            try:
                return rendercache.render(snap, cid, None, stop)
            except Exception as e:                    # an engine problem: say it once, never crash the window
                return {"error": str(e)}

        def finish(result):
            self._cache_job = None
            if isinstance(result, dict):
                self._cache_failed = failed | {k}
                self._say("warning", "The render cache couldn't be written: " + result["error"])
            elif result is not None and self.render_cache != "none":
                self._rebuild()
        if self.sync:
            self._cache_job = (None, stop, cid)
            return finish(work())
        bridge = _SceneBridge()
        bridge.found.connect(lambda result, _g: finish(result), Qt.ConnectionType.QueuedConnection)
        th = threading.Thread(target=lambda: bridge.found.emit(work(), 0), name="pr7ve-cache", daemon=True)
        self._cache_job = (th, stop, cid, bridge)
        th.start()

    def set_render_cache(self, mode: str):
        """Resolve's Playback > Render Cache: None (everything live), Smart (marked clips and every `rendercache.heavy`
        one play their cache) or User (only marked clips)."""
        self.render_cache = mode if mode in rendercache.MODES else "none"
        settings.set("render_cache", self.render_cache)
        if "rendercache_" + self.render_cache in self.acts:
            self.acts["rendercache_" + self.render_cache].setChecked(True)
        if self.render_cache == "none" and self._cache_job is not None:
            self._cache_job[1].set()                  # stop writing; a finished file is kept for later
        self._rebuild()

    def toggle_cache_output(self):
        """Resolve's Render Cache Clip Output on the chosen video clips (on unless they all have it), one Undo step."""
        p = self.project
        ids = [i for i in self._chosen_clips() if p.find(i)[0].kind == "video"]
        if not ids:
            return self._say("info", "Choose the video clips to cache first.")
        on = not all(p.find(i)[1].props.get(rendercache.PROP) for i in ids)
        if self.edit(lambda q: rendercache.set_marked(q, ids, on), "Render cache clip output") and on \
                and self.render_cache == "none":
            self._say("info", "Marked for the render cache: it's used while Playback > Render Cache is Smart or User.")

    def delete_render_cache(self):
        """Resolve's Playback > Delete Render Cache: every cache file goes (they're made again when needed)."""
        if not self._ask("delete_cache", str(rendercache.folder())):
            return
        if self._cache_job is not None:
            self._cache_job[1].set()
        self._release_files()
        n = rendercache.clear()
        self._rebuild()
        self._say("info", f"Render cache deleted ({n} file{'s' if n != 1 else ''}).")

    def _placements(self) -> dict:
        """Where every clip in the open timeline sits: id -> (track, start, src In, src Out). Position Lock compares it."""
        return {c.id: (t.id, c.start, c.src_in, c.src_out) for t in self.project.tracks for c in t.clips}

    def edit(self, fn, label: str = "Edit"):
        """Change the project as one Undo step. With Position Lock on, an edit that moves, trims or removes a clip
        already on the timeline is refused (adding clips and changing their properties still work), as in Resolve."""
        self.player.stop()
        self.history.before(label)
        before = self._placements() if self.position_lock else None
        self.project.ripple_log = [] if self.ripple_markers else None
        try:
            fn(self.project)
            if self.project.ripple_log:
                markers.ripple(self.project, self.project.ripple_log)
            if before is not None:
                after = self._placements()
                if any(after.get(i) != where for i, where in before.items()):
                    raise EditError("Position Lock is on: clips can't be moved, trimmed or removed. Turn it off in "
                                    "the Timeline menu.")
        except EditError as e:
            self.project.ripple_log = None
            self.history.project = type(self.project).from_dict(self.history.undo_stack.pop())
            self._say("warning", str(e))
            self.tl.set_project(self.project)
            return False
        self.project.ripple_log = None
        self._rebuild()
        self._selection_changed()
        return True

    history_window = None
    scopes_window = None
    false_color = False

    def set_scroll_mode(self, mode: str):
        """Resolve's View > Timeline Scroll Mode: how the EDIT and AUDIO timelines follow the playhead while playing
        (Page / Smooth / No Scroll; remembered as `timeline_scroll`). The CUT page keeps its own centred view."""
        if mode not in TimelineView.SCROLL_MODES:
            mode = "page"
        for tl in (self.tl, self.audio.tl):
            tl.scroll_mode = mode
        for k in TimelineView.SCROLL_MODES:
            self.acts[f"scroll_{k}"].setChecked(k == mode)
        settings.set("timeline_scroll", mode)

    def set_false_color(self, on: bool):
        """View > False Color: the viewer (and the Cinema Viewer) show brightness bands instead of the picture; the
        scopes, renders and the picture itself are untouched."""
        self.false_color = bool(on)
        self.acts["falsecolor"].setChecked(self.false_color)
        self.player.show_current()

    def _viewer_picture(self, img):
        if self.false_color and isinstance(img, QImage) and not img.isNull():
            from . import falsecolor
            from .color_page import as_array, as_image
            return as_image(falsecolor.apply(as_array(img)))
        return img

    def toggle_scopes(self):
        """Workspace > Video Scopes (Ctrl+Shift+W): the scopes in a window of their own, following the viewer on any
        page; again closes it."""
        w = self.scopes_window
        if w is not None and w.isVisible():
            w.close()
            return
        if w is None:
            from .scopes_window import ScopesWindow
            w = self.scopes_window = ScopesWindow(self)
            w.closed.connect(lambda: self.acts["videoscopes"].setChecked(False))
        shown = getattr(self.viewer, "image", None)
        w.set_image(shown if isinstance(shown, QImage) else QImage())
        w.show()
        w.raise_()
        self.acts["videoscopes"].setChecked(True)

    tc_window = None

    def toggle_tc_window(self):
        """Workspace > Timecode Window: the playhead's timecode in large digits in a window of its own (Resolve's),
        following the timeline or the source viewer; again closes it."""
        w = self.tc_window
        if w is not None and w.isVisible():
            w.close()
            return
        if w is None:
            from .tc_window import TimecodeWindow
            w = self.tc_window = TimecodeWindow(self)
            w.closed.connect(lambda: self.acts["tcwindow"].setChecked(False))
        self._tc_follow()
        w.show()
        w.raise_()
        self.acts["tcwindow"].setChecked(True)

    def _tc_follow(self):
        w = self.tc_window
        if w is None or not w.isVisible():
            return
        if self.viewing == "source" and self.source is not None:
            w.show_time(self.tc.text(), "SOURCE", Path(self.source["name"]).name)
        else:
            name = timelines.current(self.project).name if self.project.timeline in self.project.media else ""
            w.show_time(self.tc.text(), "TIMELINE", name)

    def _scopes_follow(self, img):
        w = self.scopes_window
        if w is not None and w.isVisible():
            w.set_image(img, self.player.playing)

    def show_history(self):
        """Edit > Undo History: the steps by name; a click goes back (or forward) to any of them."""
        if self.history_window is None:
            from .history_window import HistoryWindow
            self.history_window = HistoryWindow(self)
            self.history_window.chosen.connect(self.go_history)
        self._history_shown(force=True)
        self.history_window.show()
        self.history_window.raise_()

    def _history_shown(self, force: bool = False):
        w = self.history_window
        if w is not None and (force or w.isVisible()):
            w.set_steps(self.history.steps(), self.history.position())

    def go_history(self, row: int):
        """Undo or redo to the state after step `row` (row 0 = before every step kept) as Undo / Redo would."""
        self.player.stop()
        if self.history.go(row):
            self._rebuild()
            self._selection_changed()
        else:
            self._history_shown()

    def undo(self):
        if self.history.undo():
            self._rebuild()
            self._selection_changed()

    def redo(self):
        if self.history.redo():
            self._rebuild()
            self._selection_changed()

    @property
    def modified(self) -> bool:
        return len(self.history.undo_stack) != self.saved_at or self.links_changed

    # ================================================================ files
    def new_project(self):
        if not self._may_leave():
            return
        self._load_project(Project(1920, 1080, (25, 1)))

    def open_project(self, path=None):
        if not self._may_leave():
            return
        path = path or self._ask("open_path")
        if not path:
            return
        try:
            p = Project.load(path)
        except (OSError, ValueError, KeyError, TypeError) as e:
            self._say("error", f"PR7-VE can't open {Path(path).name}: {e}")
            return
        found, luts = archive.relink_beside(p, path)  # a moved project archive: its Media / LUTs folders
        if found:
            media_manage.relink(p, found)
            for m in p.media.values():
                if subclips.is_subclip(m) and m.parent in found:
                    m.path = str(found[m.parent])
        missing = [m.name for m in p.files() if not Path(m.path).exists()]
        self._load_project(p, Path(path))
        self._remember_project(path)
        self._restore_render_queue(path)
        if found or luts:
            self.links_changed = True                 # the new paths are worth a Save
            self._sync()
        if missing:
            self._say("warning", "These files aren't where the project expects them:\n" + "\n".join(missing))

    def project_manager(self, show: bool = True):
        """Resolve's Project Manager (Shift+1): the projects in the Project Manager's folder (project_manager.py).
        Returns the window (tests drive it without showing it)."""
        from .project_manager import ProjectManager
        pm = ProjectManager(self)
        if show:
            pm.exec()
        return pm

    def _keep_render_queue(self):
        """The render jobs still to do go with the saved project (renderqueue.py), as in Resolve."""
        from . import renderqueue
        try:
            renderqueue.save(self.path, self.deliver.queue.jobs)
        except OSError:
            pass                                      # the project itself is saved; a lost queue is no reason to fail

    def _restore_render_queue(self, path):
        """Opening a project: the earlier project's waiting jobs leave the queue, this one's come back."""
        from . import renderqueue
        q = self.deliver.queue
        for j in [j for j in q.jobs if j.state != "rendering" and j is not q.current]:
            q.remove(j)
        for j in renderqueue.load(path):
            q.add(j)
        self.deliver.refresh()

    def _remember_project(self, path):
        settings.set("recent_projects", recent.add(settings.get_list("recent_projects"), path))

    def _fill_recent(self) -> list:
        """File > Open Recent Project: the projects opened or saved last, newest first; a missing one is greyed (its
        place shown as the tooltip). Returns the actions (tests)."""
        menu = self.recent_menu
        menu.clear()
        made = []
        for path, name, folder, exists in recent.shown(settings.get_list("recent_projects")):
            a = menu.addAction(name)
            a.setToolTip(path if exists else f"{path} (not found)")
            a.setStatusTip(folder)
            a.setEnabled(exists)
            a.triggered.connect(lambda _=False, x=path: self.open_project(x))
            made.append(a)
        if not made:
            none = menu.addAction("No recent projects")
            none.setEnabled(False)
        menu.addSeparator()
        menu.addAction("Clear Recent Projects", self.clear_recent)
        menu.setToolTipsVisible(True)
        return made

    def clear_recent(self):
        settings.set("recent_projects", [])

    def save(self) -> bool:
        if self.path is None:
            return self.save_as()
        try:
            self.project.save(self.path)
        except OSError as e:
            self._say("error", f"PR7-VE couldn't save {self.path.name}: {e}")
            return False
        self.saved_at = len(self.history.undo_stack)
        self.links_changed = False
        self._saved_count = self.change_count
        settings.set("folder", str(self.path.parent))
        self._remember_project(self.path)
        self._keep_render_queue()
        self._sync()
        return True

    def save_as(self) -> bool:
        path = self._ask("save_path")
        if not path:
            return False
        path = Path(path)
        if path.suffix.lower() != SUFFIX:
            path = path.with_name(path.name + SUFFIX)
        self.project.name = path.stem
        self.path = path
        return self.save()

    # ================================================================ project settings, Live Save, backups
    def preferences_now(self) -> dict:
        """The settings the Preferences window shows, as they are now."""
        return {"hw_decode": self.hw_mode if self.hw_mode in hwdecode.MODES else hwdecode.DEFAULT,
                "proxy_handling": self.proxy.mode, "proxy_folder": settings.get("proxy_folder", "") or "",
                "record_folder": settings.get("record_folder", "") or "",
                "audio_scrub": bool(self.player.scrub), "loop_jog": bool(self.player.loop_jog),
                "ripple_markers": bool(self.ripple_markers),
                "record_punch": bool(self.record_punch),
                "pre_roll": self.roll("pre"), "post_roll": self.roll("post"),
                "whisper_model": settings.get("whisper_model", transcribe.DEFAULT_MODEL)}

    def preferences(self):
        """Resolve's Preferences (Ctrl+,): the user's settings for every project in one window. Each changed one goes
        through the setter its menu item uses, so the ticks, the rebuilt timeline and the saved setting agree."""
        now = self.preferences_now()
        a = self._ask("preferences", now)
        if not a:
            return
        changed = {k: v for k, v in a.items() if k in now and v != now[k]}
        if "proxy_folder" in changed:
            settings.set("proxy_folder", changed["proxy_folder"])
        if "record_folder" in changed:
            settings.set("record_folder", changed["record_folder"])
        for which in ("pre", "post"):
            if f"{which}_roll" in changed:
                settings.set(f"{which}_roll", max(0.0, min(self.ROLL_LONGEST, float(changed[f"{which}_roll"]))))
        if "whisper_model" in changed and changed["whisper_model"] in transcribe.MODELS:
            settings.set("whisper_model", changed["whisper_model"])
        if "audio_scrub" in changed:
            self.set_audio_scrub(changed["audio_scrub"])
        if "loop_jog" in changed:
            self.set_loop_jog(changed["loop_jog"])
        if "ripple_markers" in changed:
            self.set_ripple_markers(changed["ripple_markers"])
        if "record_punch" in changed:
            self.set_record_punch(changed["record_punch"])
        if "proxy_handling" in changed and changed["proxy_handling"] in proxies.MODES:
            self.proxy.set_mode(changed["proxy_handling"])
        if "hw_decode" in changed and changed["hw_decode"] in hwdecode.MODES:
            self.set_hw_decode(changed["hw_decode"])
        return changed

    def save_options(self) -> dict:
        return {"live_save": settings.get_bool("live_save", False), "backups": settings.get_bool("backups", True),
                "minutes": settings.get_int("backup_minutes", backups.DEFAULT_MINUTES),
                "keep": settings.get_int("backup_keep", backups.DEFAULT_KEEP)}

    def project_settings(self):
        """Resolve's Project Settings (Shift+9): resolution / frame rate and how the project is saved. A new
        resolution or rate rebuilds the engine; as in Resolve it isn't an Undo step (Undo starts again from here)."""
        p = self.project
        a = self._ask("project_settings", {"project": p, "rate_locked": project_settings.has_clips(p),
                                           "save": self.save_options()})
        if not a:
            return
        settings.set("live_save", bool(a["live_save"]))
        settings.set("backups", bool(a["backups"]))
        settings.set("backup_minutes", int(a["minutes"]))
        settings.set("backup_keep", int(a["keep"]))
        from . import scaling
        mismatch = a.get("mismatch") or p.mismatch
        if mismatch != p.mismatch and mismatch in scaling.MISMATCH:
            self.edit(lambda q: setattr(q, "mismatch", mismatch), "Mismatched resolution")
            p = self.project
        resize = a.get("resize") or p.resize_filter
        if resize != p.resize_filter and resize in project_settings.RESIZE_FILTERS:
            self.edit(lambda q: setattr(q, "resize_filter", resize), "Resize filter")
            p = self.project
        from . import outspace
        space = outspace.normal(a.get("space") or p.output_space)
        if space != p.output_space:
            self.edit(lambda q: setattr(q, "output_space", space), "Output color space")
            p = self.project
        drop = bool(a.get("drop", p.drop_frame))
        if drop != p.drop_frame:
            self.edit(lambda q: setattr(q, "drop_frame", drop), "Drop frame timecode")
            p = self.project
        if (int(a["width"]), int(a["height"]), tuple(a["fps"])) == (p.width, p.height, tuple(p.fps)):
            return
        try:
            q = project_settings.changed(p, a["width"], a["height"], a["fps"])
        except EditError as e:
            self._say("warning", str(e))
            return
        at = self._tl_frame()
        self._load_project(q, self.path)
        self.saved_at = -1                            # changed: Save asks to be pressed
        self._saved_count = -1
        self.seek(min(at, self.project.length))
        self._sync()

    def autosave_tick(self, now: float | None = None):
        """Every few seconds (a QTimer; tests call it with `now`): Live Save, and a backup when one is due."""
        import time
        now = time.time() if now is None else now
        opts = self.save_options()
        if opts["live_save"] and self.path is not None and self.change_count != self._saved_count and self.modified:
            if not self.save():
                settings.set("live_save", False)      # said once by save(); not again every few seconds
        if (opts["backups"] and self.change_count != self._backup_count
                and backups.due(self._backup_at, now, opts["minutes"])):
            try:
                backups.write(self.project, backups.key_for(self.path, self._untitled), now, opts["keep"])
            except OSError as e:
                if not getattr(self, "_backup_warned", False):  # said once, not every few seconds
                    self._backup_warned = True
                    self._say("warning", f"PR7-VE couldn't save a project backup: {e}")
                return
            self._backup_at = now
            self._backup_count = self.change_count

    def project_backups(self):
        """Resolve's Project Backups: the list of this project's backups, newest first; one opens in place of the
        project (with its file kept, so Save writes it there)."""
        found = backups.listing(backups.key_for(self.path, self._untitled))
        if not found:
            self._say("info", "This project has no backups yet. They are saved every "
                              f"{self.save_options()['minutes']} minutes while it changes (File > Project Settings).")
            return
        b = self._ask("backup", found)
        if not b:
            return
        if not self._may_leave():
            return
        try:
            q = Project.load(b.path)
        except (OSError, ValueError, KeyError, TypeError) as e:
            self._say("error", f"PR7-VE can't open that backup: {e}")
            return
        self._load_project(q, self.path)
        self.saved_at = -1
        self._saved_count = -1
        self._say("info", f"Opened the backup from {b.label}. Save to keep it.")

    # ================================================================ relink, media management
    def _repath(self, found: dict):
        """Media now read from new files (relinked, copied or moved). As in Resolve this isn't an Undo step: the new
        paths go into every Undo / Redo snapshot too, so an Undo never points back at a file that moved."""
        if not found:
            return
        self.player.stop()
        media_manage.relink(self.project, found)
        for m in self.project.media.values():         # subclips follow their file (their own names stay)
            if subclips.is_subclip(m) and m.parent in found:
                m.path = str(found[m.parent])
        for stack in (self.history.undo_stack, self.history.redo_stack):
            for d in stack:
                for m in d["media"]:
                    if m["id"] in found:
                        m["path"], m["name"] = str(found[m["id"]]), Path(found[m["id"]]).name
                    elif m.get("parent") in found:
                        m["path"] = str(found[m["parent"]])
        old = [self.sources.pop(k) for k in list(self.sources) if k[0] in found]   # producers of the old files
        self.links_changed = True                     # the project changed: Save
        self._rebuild()
        for s in old:
            s.close()
        for mid in found:
            self.analyser.add(self.project.media[mid])  # thumbnails and peaks from the found file

    def import_timeline(self, path=None):
        """Resolve's File > Import > Timeline: an EDL or FCPXML becomes a new timeline (opened). Its files are imported
        (or the pool's own copies used); files nobody can find come in offline, for Relink Media."""
        path = path or self._ask("timeline_import")
        if not path:
            return
        try:
            parsed = interchange.parse(path, self.project.rate)
        except (EditError, OSError) as e:
            self._say("warning", str(e))
            return
        self.player.stop()
        p = self.project
        known = {os.path.normcase(m.path): m.id for m in p.files()}
        by_name = {m.name: m.id for m in p.files()}
        probed = {}
        for it in parsed.items:
            key = os.path.normcase(it.path) if it.path else ""
            if it.path and key not in known and key not in probed and os.path.isfile(it.path):
                try:
                    probed[key] = (it.path, build.probe(self.engine, it.path))
                except OSError:
                    pass
        made, result = [], []

        def media_for(name, path):
            key = os.path.normcase(path) if path else ""
            if key in known:
                return known[key]
            if key in probed:
                m = self.project.add_media(*probed.pop(key))
                known[key] = m.id
                made.append(m)
                return m.id
            return by_name.get(name)

        at = self.player.position
        if not self.edit(lambda q: result.append(interchange.build(q, parsed, media_for, at)), "Import timeline"):
            return
        self._timeline_changed(0)
        for m in made:
            self.analyser.add(m)
        self.pool.set_project(self.project)
        settings.set("timeline_folder", str(Path(path).parent))
        _tid, offline = result[0]
        text = f"Imported {len(parsed.items)} clips into the timeline \"{timelines.current(self.project).name}\"."
        if offline:
            text += "\n\nThese files couldn't be found and are offline (File > Relink Media finds them):\n"
            text += "\n".join(sorted(set(offline)))
        if parsed.skipped:
            text += "\n\nLeft out:\n" + "\n".join(parsed.skipped)
        self._say("warning" if offline or parsed.skipped else "info", text)

    def export_timeline(self, path=None):
        """Resolve's File > Export > Timeline: the open timeline as an EDL (its V1) or FCPXML (every track)."""
        name = timelines.current(self.project).name
        path = path or self._ask("timeline_export", name)
        if not path:
            return
        q = Project.from_dict(self.project.to_dict())
        while q.stack:                                # inside a compound clip: the whole timeline goes out
            compound.close(q)
        try:
            left = interchange.export(q, path, name)
        except (EditError, OSError) as e:
            self._say("warning", str(e))
            return
        settings.set("timeline_folder", str(Path(path).parent))
        text = f"Exported \"{name}\" to {Path(path).name}."
        if left:
            text += "\n\nThese can't go into that file and were left out:\n" + "\n".join(left)
        self._say("warning" if left else "info", text)

    def relink_media(self):
        """Resolve's Relink Media: search a folder (and every folder in it) for the offline files by name."""
        gone = media_manage.offline(self.project)
        if not gone:
            self._say("info", "Every file in the media pool is where the project expects it.")
            return
        folder = self._ask("relink_folder", [m.name for m in gone])
        if not folder:
            return
        found = media_manage.find_in(folder, gone)
        self._repath(found)
        missing = [m.name for m in gone if m.id not in found]
        text = f"Relinked {len(found)} of {len(gone)} offline files."
        if missing:
            text += " Still offline:\n" + "\n".join(missing)
        self._say("info" if not missing else "warning", text)

    def media_management(self):
        """Resolve's Media Management: copy or move the used (or all) files into one folder, then use the new files."""
        p = self.project
        counts = {}
        for key, ids in (("used", media_manage.used_ids(p)), ("all", {m.id for m in p.files()})):
            files = [m for m in p.files() if m.id in ids]
            counts[key] = (len(files), sum(os.path.getsize(m.path) for m in files if os.path.exists(m.path)))
        a = self._ask("media_management", counts)
        if not a:
            return
        try:
            steps = media_manage.plan(p, a["dest"], a["used_only"])
        except (EditError, OSError) as e:
            self._say("warning", str(e))
            return
        if not steps:
            self._say("info", "Those files are in that folder already.")
            return
        stop = [False]
        progress = None
        if not self.sync:                             # Resolve shows a progress box; Cancel stops between pieces
            from PySide6.QtWidgets import QApplication, QProgressDialog
            box = QProgressDialog("Moving files…" if a["move"] else "Copying files…", "CANCEL", 0, 1000, self)
            box.setWindowTitle("Media Management")
            box.setMinimumDuration(300)

            def progress(done, total):
                box.setValue(int(1000 * done / max(1, total)))
                QApplication.processEvents()
                stop[0] = box.wasCanceled()
        if a["move"]:
            self._drop_source()
            self._release_files()                     # Windows won't move a file PR7-VE has open
        try:
            done = media_manage.run(steps, a["move"], progress, lambda: stop[0])
        except OSError as e:
            self._say("error", f"Media Management stopped: {e}")
            done = None
        if done:
            self._repath(done)
        elif a["move"]:
            self._rebuild()                           # nothing moved: the files are opened again where they were
        if done is None:
            return
        verb = "Moved" if a["move"] else "Copied"
        left = len(steps) - len(done)
        self._say("info", f"{verb} {len(done)} files to {a['dest']}." + (f" {left} weren't (stopped)." if left else ""))

    def export_archive(self):
        """Resolve's Export Project Archive: the project, every file it uses and its LUTs copied into one folder
        ("<name> Archive") that can go to another drive or PC. The open project stays as it is."""
        parent = self._ask("archive_folder")
        if not parent:
            return
        name = self.path.stem if self.path else (self.project.name or "Untitled")
        try:
            pl = archive.plan(self.project, parent, name)
        except (EditError, OSError) as e:
            self._say("warning", str(e))
            return
        stop = [False]
        progress = None
        if not self.sync:
            from PySide6.QtWidgets import QApplication, QProgressDialog
            box = QProgressDialog("Archiving the project…", "CANCEL", 0, 1000, self)
            box.setWindowTitle("Export Project Archive")
            box.setMinimumDuration(300)

            def progress(done, total):
                box.setValue(int(1000 * done / max(1, total)))
                QApplication.processEvents()
                stop[0] = box.wasCanceled()
        try:
            out = archive.run(self.project, pl, progress, lambda: stop[0])
        except OSError as e:
            self._say("error", f"The archive couldn't be written: {e}")
            return
        if out is None:
            self._say("info", "Export Project Archive stopped; nothing was kept.")
            return
        n, k = len(pl.media), len(pl.luts)
        self._say("info", f"Archived the project with {n} file{'s' * (n != 1)}"
                  + (f" and {k} LUT{'s' * (k != 1)}" if k else "") + f" to {pl.folder}.")

    FRAME_FORMATS = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp")

    def set_blanking(self, ratio):
        """Resolve's Timeline > Output Blanking: black bars outside a picture shape (2.35 : 1 ...) over the whole open
        timeline, in the viewer and in renders; one Undo step."""
        def fn(p):
            p.blanking = ratio
        if self.project.blanking == ratio:
            return self._sync()
        self.edit(fn, "Output Blanking")

    def clone_tool(self, source: str | None = None, destinations=None):
        """Resolve's Clone Tool: a card or folder copied to one or more destinations at once, every copy checked
        against the original by checksum. On a thread (the status line shows the progress); nothing is deleted."""
        if source is None:
            got = self._ask("clone", None)
            if not got:
                return
            source, destinations = got["source"], got["destinations"]
        try:
            pl = clonetool.plan(source, destinations)
        except EditError as e:
            return self._say("info", str(e))

        def work(_eng, progress, stop):
            def tick(k, n):
                if progress is not None:
                    progress(int(k * 1000 // n), 1000)
            return clonetool.run(pl, tick, stop.is_set)

        def done(res):
            if res is None or isinstance(res, dict):
                return self._say("warning", "The clone stopped: " + (res or {}).get("error", "it was stopped."))
            self._say("info" if res.ok else "warning", clonetool.report(pl, res))
        if not self.run_job("CLONING", work, done):
            self._say("info", "Wait for the job that's running to finish first.")

    def generate_lut(self, size: int = 33, path: str | None = None):
        """Resolve's Generate LUT: the current COLOR clip's grade (every switched-on node) as a .cube file, added to
        the LUT list so it can go on other clips. Windows, qualifiers and blur can't be in a LUT: said when left out."""
        if self.page != "COLOR":
            self.show_page("COLOR")
        clip = self.color.current()
        if clip is None:
            return self._say("info", "Choose a video clip on the COLOR page first.")
        name = self.project.media[clip.media].name if clip.media in self.project.media else "Grade"
        if path is None:
            path = self._ask("lut_path", f"{os.path.splitext(name)[0]} {size}.cube")
            if not path:
                return
        try:
            missing = lutexport.write(clip, path, size, os.path.splitext(os.path.basename(path))[0])
        except EditError as e:
            return self._say("info", str(e))
        except OSError as e:
            return self._say("warning", f"The LUT wasn't saved: {e}")
        recent = [path] + [x for x in settings.get_list("luts") if x and x != path]
        settings.set("luts", recent[:RECENT_LUTS])
        self.color.fill()
        if missing:
            self._say("info", "Saved. A LUT holds colour only, so these were left out: " + "; ".join(missing) + ".")

    def starting_timecode(self, value: str | None = None):
        """Resolve's timeline Starting Timecode (Timeline Settings): the timecode the open timeline's first frame shows;
        the viewer, ruler, marks, Edit Index, markers and data burn-in count from it. One Undo step."""
        p = self.project
        if value is None:
            value = self._ask("start_timecode", starttc.text(p.start_tc, p.rate))
            if value is None:
                return
        try:
            frames = starttc.frames_of(value, p.rate)
        except EditError as e:
            return self._say("warning", str(e))
        if frames == p.start_tc:
            return

        def fn(q):
            q.start_tc = frames
        self.edit(fn, "Starting Timecode")

    def data_burnin(self):
        """Resolve's Workspace > Data Burn-In: timecodes, frame numbers and names over the picture, in the viewer and
        in renders (DELIVER's "Data burn-in"); one Undo step."""
        from . import burnin
        got = self._ask("data_burnin", burnin.normal(self.project.burnin))
        if got is None:
            return
        got = burnin.normal(got)
        if got == burnin.normal(self.project.burnin):
            return
        def fn(p):
            p.burnin = got
        self.edit(fn, "Data Burn-In")

    def quick_export(self):
        """Resolve's File > Quick Export…: a recipe (H.264, H.265, ProRes, YouTube) and a file name, then the open
        timeline (In to Out when both are set) renders straight away through the DELIVER queue."""
        p = self.project
        marks = tuple(self.marks)
        folder = settings.get("quick_folder") or self.deliver.settings.folder or str(Path.home())
        preset = settings.get("quick_preset", "H.264")
        if preset not in deliver.QUICK:
            preset = "H.264"
        a = self._ask("quick_export", {"presets": list(deliver.QUICK), "preset": preset,
                                       "path": str(Path(folder) / compound.path(p)[0])})
        if not a:
            return
        s = deliver.quick_settings(a["preset"], a["path"], marks)
        why = deliver.problem(s, p, marks)
        if why:
            return self._say("warning", why)
        if any(j.settings.path == s.path and j.state in ("waiting", "rendering") for j in self.deliver.queue.jobs):
            return self._say("warning", f"{s.path.name} is already in the render queue.")
        if s.path.exists() and self._ask("replace_render", str(s.path)) != "replace":
            return
        settings.set("quick_preset", a["preset"])
        settings.set("quick_folder", s.folder)
        job = deliver.make_job(p, s, marks)
        job.quick = True
        self.deliver.render_now(job)

    def export_frame(self, path=None):
        """Resolve's File > Export > Current Frame as Still: the frame in the viewer (the timeline's, or the source
        viewer's file) at the project's full size, graded as shown, as PNG / JPEG / TIFF / BMP (by the name's ending;
        PNG when it has none of them)."""
        p = self.project
        if self.viewing == "source" and self.source is not None and self.source_tl is not None:
            producer, at, length, name = self.source_tl.producer, self.source["pos"], self.source["length"], \
                Path(self.source["name"]).stem
        else:
            producer, at, length, name = self.timeline.producer, self._tl_frame(), p.length, \
                timelines.current(p).name
        if length <= 0:
            self._say("info", "There's no picture to export: the timeline is empty.")
            return None
        at = max(0, min(at, length - 1))              # the playhead after the last frame shows the last one
        if path is None:
            stamp = timecode(at, p.rate).replace(":", "_").replace(";", "_")
            path = self._ask("frame_path", f"{name or 'Frame'} {stamp}.png")
            if not path:
                return None
        path = Path(path)
        if path.suffix.lower() not in self.FRAME_FORMATS:
            path = path.with_name(path.name + ".png")
        self.player.stop()
        pic = producer.picture(at, p.width, p.height)
        img = QImage(pic.rgba, pic.width, pic.height, QImage.Format.Format_RGBA8888)
        if path.suffix.lower() in (".jpg", ".jpeg", ".bmp"):
            img = img.convertToFormat(QImage.Format.Format_RGB888)   # no alpha in those
        part = path.with_name(path.stem + ".part" + path.suffix)    # Qt picks the format by the ending
        if not img.save(str(part), None, 95):
            part.unlink(missing_ok=True)
            self._say("error", f"PR7-VE couldn't write {path.name}.")
            return None
        os.replace(part, path)
        self.player.show_current()
        return path

    def restore_archive(self, folder=None):
        """Resolve's Restore Project Archive: open the project in an archive folder, its media and LUTs read from the
        folder wherever it is now."""
        folder = folder or self._ask("archive_open")
        if not folder:
            return
        found = sorted(Path(folder).glob("*" + SUFFIX))
        if len(found) != 1:
            self._say("warning", "That folder isn't a PR7-VE project archive (it should hold one .pr7ve project).")
            return
        self.open_project(str(found[0]))

    def _may_leave(self) -> bool:
        if not self.modified or (len(self.history.undo_stack) == 0 and self.path is None):
            return True
        a = self._ask("unsaved")
        if a == "save":
            return self.save()
        return a == "discard"

    def import_media(self, paths=None):
        paths = paths if paths is not None else self._ask("media_paths")
        if not paths:
            return []
        self.player.stop()
        added = []
        info, refused = self._probe_media(paths)
        if info:
            def add(p):
                for path, i in info.items():
                    added.append(p.add_media(path, i))
            self.edit(add, "Import media")
            if self.proxy.auto_link():
                self.links_changed = True
                self._rebuild()
            for m in added:
                self.analyser.add(m)
            self.pool.set_project(self.project)
            settings.set("media_folder", str(Path(paths[0]).parent))
        if refused:
            self._say("warning", "PR7-VE can't read:\n" + "\n".join(refused))
        return added

    def _probe_media(self, paths):
        """What each file holds ({path: build.probe info}) and the names PR7-VE can't read. Numbered pictures in an
        unbroken run come as one image sequence (imgseq.py), keyed by the run's first file."""
        info, refused = {}, []
        for path, seq in imgseq.group(paths):
            try:
                info[path] = imgseq.probe(self.engine, path, seq) if seq else build.probe(self.engine, path)
            except OSError:
                refused.append(Path(path).name)
        return info, refused

    def import_folder(self, folder=None):
        """Resolve's Import Folders and Subfolders into Bins: every media file under a folder, each folder's files in
        a bin of its own (folderimport.py), one Undo step; the pool then shows the first new bin."""
        from . import folderimport
        folder = folder if folder is not None else self._ask("media_folder_bins")
        if not folder:
            return []
        try:
            groups = folderimport.plan(folder)
        except EditError as e:
            self._say("warning", str(e))
            return []
        self.player.stop()
        groups = [(b, [path for path, _seq in imgseq.group(paths)]) for b, paths in groups]
        info, refused = self._probe_media([path for _, paths in groups for path in paths])
        added = []
        if info:
            self.edit(lambda p: added.extend(folderimport.add(p, groups, info)), "Import folder")
            if self.proxy.auto_link():
                self.links_changed = True
                self._rebuild()
            for m in added:
                self.analyser.add(m)
            self.pool.set_project(self.project)
            if added:
                self.pool.show_bin(added[0].bin)
            settings.set("media_folder", str(Path(folder).parent))
        if refused:
            self._say("warning", "PR7-VE can't read:\n" + "\n".join(refused))
        return added

    def append_media(self, media_id: str, source=(None, None)):
        """Append at the end of the timeline (Resolve's Append to End of Timeline, Shift+F12); `source` = the source
        viewer's In / Out, which say how much of the clip goes in (a still: STILL_SECONDS without them)."""
        end = self.project.length
        made = []

        def job(p):                                     # onto the destination tracks (Resolve's patch controls)
            v, a = edits._destinations(p, media_id)
            _at, s_in, s_out = edits.source_range(p, media_id, end, (None, None), source)
            made.extend(p.place(media_id, v, a, end, s_in, s_out))
        if self.edit(job, "Append"):
            self.tl.selected = {c.id for c in made}
            end = max(c.end for c in made) if made else end
            if self.viewing == "source":                  # the viewer stays on the source
                self._tl_pos = end
                self.tl.playhead = end
                self.tl.update()
            else:
                self.seek(end)
            self._selection_changed()

    def append_selected(self, pool_only: bool = False):
        """Shift+F12: the source viewer's clip (its In / Out), else every clip chosen in the media pool."""
        if self.source is not None and not pool_only:
            picked = self._source_pick()
            if picked is None:
                return
            mid = self.take_power(picked[0])
            if mid is not None:
                self.append_media(mid, picked[1])
            return
        for m in self.pool.selected():
            mid, source = subclips.resolve(self.project, m.id)
            mid = self.take_power(mid)
            if mid is not None:
                self.append_media(mid, source)

    # ================================================================ timeline edits
    def audio_key(self, what: str):
        """M / S on the AUDIO page: mute / solo the chosen track."""
        if self.audio.chosen != "main":
            self.audio.toggle(self.audio.chosen, what)

    def set_tool(self, tool: str):
        self.tl.tool = tool
        self.audio.tl.tool = tool
        if tool != "range":
            self.clear_range()
        for t, k in self.tool_keys.items():
            k.setChecked(t == tool)
        self._sync()                                      # the status line says what the tool does (trim mode)

    def set_snapping(self, on: bool):
        self.tl.snapping = on
        self.audio.tl.snapping = on
        self.snap_key.setChecked(on)
        self.acts["snap"].setChecked(on)

    def set_timeline_view(self, video: str | None = None, waves: bool | None = None, dups: bool | None = None,
                          **heights):
        """Timeline > Timeline View Options (Resolve's): how video clips show their picture (filmstrip, a thumbnail at
        each end, or names only), whether audio clips draw their waveforms (both timelines) and the EDIT timeline's
        video / audio track heights (`video=` takes a view; heights come as video_height / audio_height through the
        menu: set_timeline_view(audio="large")); all remembered."""
        if video in TRACK_SIZES:                                   # the Video Track Height menu
            heights["video_height"], video = video, None
        for kind in ("video", "audio"):
            if heights.get(kind) in TRACK_SIZES:
                heights[kind + "_height"] = heights.pop(kind)
            if heights.get(kind + "_height") in TRACK_SIZES:
                settings.set(f"track_height_{kind}", heights[kind + "_height"])
        if video is not None:
            settings.set("timeline_video", video)
        if waves is not None:
            settings.set("timeline_waves", "1" if waves else "0")
        if dups is not None:
            settings.set("timeline_dups", "1" if dups else "0")
        sizes = {}
        for kind in ("video", "audio"):
            s = settings.get(f"track_height_{kind}", "medium")
            sizes[kind] = s if s in TRACK_SIZES else "medium"
            for size in TRACK_SIZES:
                self.acts[f"tlheight_{kind}_{size}"].setChecked(size == sizes[kind])
        self.tl.track_heights = sizes
        video = settings.get("timeline_video", "filmstrip")
        video = video if video in dict(VIDEO_VIEWS) else "filmstrip"
        waves = settings.get("timeline_waves", "1") != "0"
        for tl in (self.tl, self.audio.tl) + (self.cut_page.timelines() if hasattr(self, "cut_page") else ()):
            tl.video_view, tl.show_waves = video, waves
            tl.update()
        for key, _label in VIDEO_VIEWS:
            self.acts["tlview_" + key].setChecked(key == video)
        self.acts["tlwaves"].setChecked(waves)
        dups = settings.get("timeline_dups", "0") == "1"
        self.acts["tldups"].setChecked(dups)
        if self.tl.show_dups != dups:
            self.tl.show_dups = dups
            self.tl.refresh_dups()

    def boring_detector(self, values=None):
        """Resolve's Boring Detector: mark clips longer than one limit (boring) and shorter than another (jump cuts)
        on the EDIT and CUT timelines, or switch the marks off; the limits are remembered."""
        values = values if values is not None else self._ask("boring", {
            "on": settings.get("boring_on", "0") == "1",
            "long": settings.get_float("boring_long", boring.LONG_SECONDS),
            "short": settings.get_float("boring_short", boring.SHORT_SECONDS)})
        if not values:
            return
        try:
            long_s, short_s = boring.check(values["long"], values["short"])
        except ValueError as e:
            return self._say("warning", str(e))
        settings.set("boring_on", "1" if values.get("on") else "0")
        settings.set("boring_long", str(long_s))
        settings.set("boring_short", str(short_s))
        self._apply_boring()

    def _apply_boring(self):
        limits = None
        if settings.get("boring_on", "0") == "1":
            limits = (settings.get_float("boring_long", boring.LONG_SECONDS),
                      settings.get_float("boring_short", boring.SHORT_SECONDS))
        for tl in (self.tl,) + (self.cut_page.timelines() if hasattr(self, "cut_page") else ()):
            tl.boring_limits = limits
            tl.refresh_dups()

    def set_monitor(self, dim: bool | None = None, mute: bool | None = None):
        """Fairlight's Control Room DIM (player.DIM_DB) / MUTE: only what you hear changes; the meters, renders and
        bounces keep the mix as it is. Not remembered (a new session starts at full level), shown on the status line."""
        self.player.set_monitor(dim=dim, mute=mute)
        self.acts["dimmonitor"].setChecked(self.player.dim)
        self.acts["mutemonitor"].setChecked(self.player.mute)
        self._sync()

    def monitor_note(self) -> str:
        if self.player.mute:
            return "MONITOR MUTED"
        return f"MONITOR DIM {self.player.dim_db:+.0f} dB" if self.player.dim else ""

    def set_audio_scrub(self, on: bool):
        """Resolve's Audio Scrubbing (Shift+S): every seek (a click or drag on the ruler, the arrow keys) plays the
        sound of the frame it lands on; off, moving the playhead is silent. Remembered."""
        self.player.scrub = bool(on)
        self.acts["scrub"].setChecked(self.player.scrub)
        settings.set("audio_scrub", "1" if on else "0")

    def set_loop_jog(self, on: bool):
        """Resolve's Loop Jog: with Audio Scrubbing on, a seek plays a short loop of the sound from the frame it lands
        on (Player.LOOP_FRAMES frames, LOOP_REPEATS times), so a word under the playhead can be heard. Remembered."""
        self.player.loop_jog = bool(on)
        self.acts["loopjog"].setChecked(self.player.loop_jog)
        settings.set("loop_jog", "1" if on else "0")

    def set_guides(self, shown, save: bool = True):
        """View > Safe Area (Resolve's): action / title safe boxes, a centre cross and a thirds grid over the viewer
        (and the Cinema Viewer); only drawn on screen, never rendered. Remembered as the `viewer_guides` setting."""
        shown = guides.normal(shown)
        self.viewer.guides = set(shown)
        self.viewer.update()
        if self.cinema is not None:
            self.cinema.viewer.guides = set(shown)
            self.cinema.viewer.update()
        for kind in (*guides.KINDS, *guides.ASPECTS):
            self.acts["guide_" + kind].setChecked(kind in shown)
        if save:
            settings.set("viewer_guides", guides.text(shown))

    def set_transform_overlay(self, on: bool, save: bool = True):
        """Resolve's on-screen Transform control in the viewer (remembered as `onscreen_transform`)."""
        self.transform_overlay = bool(on)
        self.acts["onscreen"].setChecked(self.transform_overlay)
        if on and self.crop_overlay:
            self.set_crop_overlay(False, save=save)
        self._xform_box()
        if save:
            settings.set("onscreen_transform", "1" if on else "0")

    def set_annotating(self, on: bool):
        """Resolve's viewer Annotations (View > Annotations): a left drag on the timeline's picture draws a line in the
        marker colour, kept with the marker over the playhead (a new marker when there's none); the lines show while
        that marker's frames play. Off again, the viewer's other drags work as before."""
        self.annotating = bool(on)
        self.viewer.annotating = self.annotating
        self.viewer.annotation_color = markers.COLORS.get(settings.get("marker_color", markers.DEFAULT_COLOR),
                                                          markers.COLORS[markers.DEFAULT_COLOR])
        self.acts["annotations"].setChecked(self.annotating)
        if self.annotating and self.viewing == "source":
            self.show_viewer("timeline")

    def add_annotation(self, pts: list):
        if self._dust_drawing:                     # Dust Buster's box: the drag's bounds
            self._dust_drawing = False
            self.viewer.annotating = self.annotating
            xs, ys = [float(q[0]) for q in pts], [float(q[1]) for q in pts]
            if xs:
                self.dust_buster(box=(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)))
            return
        if self.viewing == "source":
            self._say("warning", "Annotations go on the timeline's markers: switch the viewer to the timeline (Q).")
            return
        colour = settings.get("marker_color", markers.DEFAULT_COLOR)
        frame = self._tl_frame()
        if self.edit(lambda p: markers.add_stroke(p, frame, pts, colour), "Annotate"):
            self.player.show_current()

    def clear_annotations(self):
        frame = self._tl_frame()
        if self.edit(lambda p: markers.clear_strokes(p, frame), "Clear annotations"):
            self.player.show_current()

    def set_crop_overlay(self, on: bool, save: bool = True):
        """Resolve's on-screen Crop control: drag an edge of the chosen clip to crop it (remembered as
        `onscreen_crop`); Transform's overlay goes off while it's on."""
        self.crop_overlay = bool(on)
        self.acts["onscreen_crop"].setChecked(self.crop_overlay)
        if on and self.transform_overlay:
            self.set_transform_overlay(False, save=save)
        self._xform_box()
        if save:
            settings.set("onscreen_crop", "1" if on else "0")

    def _xform_clip(self):
        """The clip the on-screen Transform shows: the chosen video clip under the playhead on EDIT (not a title,
        which has its own box, nor an adjustment clip or one Dynamic Zoom drives)."""
        if (not (self.transform_overlay or self.crop_overlay) or getattr(self, "page", None) != "EDIT"
                or getattr(self, "viewing", "timeline") != "timeline" or not hasattr(self, "tl")):
            return None
        video, _audio = self._selected_pair()
        if (video is None or video is self.selected_title() or self.project.is_adjustment(video)
                or not onscreen.shown(video)):
            return None
        pos = self._tl_frame()
        return video if video.start <= pos < video.end else None

    def _xform_box(self):
        clip = self._xform_clip()
        p = self.project
        kind = "crop" if self.crop_overlay else "transform"
        corners = None
        if clip is not None:
            corners = (onscreen.crop_box if kind == "crop" else
                       lambda *a: onscreen.box(*a)[0])(clip, self._tl_frame(), p.width, p.height)
        self.viewer.set_xform(corners, (p.width, p.height), kind)

    def _xform_begin(self, part: str, x: float, y: float):
        clip = self._xform_clip()
        if clip is None:
            return
        crop = part in onscreen.CROP_KEYS
        self._knob_begin("Crop" if crop else "Transform")
        f = max(0, min(clip.frames - 1, self._tl_frame() - clip.start))
        p = self.project
        start = {k: keyframes.value_at(clip, k, f) for k in ("zoom", "x", "y", "rotation")}
        if clip.get("zoom_unlinked"):
            start["zoom_y"] = keyframes.value_at(clip, "zoom_y", f)
        start.update({k: float(clip.get(k)) for k in onscreen.CROP_KEYS.values()})
        self._xform_from = {"id": clip.id, "part": part, "press": (x, y),
                            "centre": onscreen.box(clip, self._tl_frame(), p.width, p.height)[1], "start": start}

    def _xform_moved(self, dx: float, dy: float):
        d = getattr(self, "_xform_from", None)
        if not d or self.project.find(d["id"]) is None:
            return
        s, p = d["start"], self.project
        if d["part"] in onscreen.CROP_KEYS:              # crops aren't keyframed: the whole clip changes
            p.set_props([d["id"]], **onscreen.crop_dragged(s, d["part"], (dx, dy), s["zoom"], s["rotation"],
                                                           p.width, p.height))
        else:
            for key, v in onscreen.dragged(s, d["part"], d["press"], (dx, dy), d["centre"]).items():
                p.set_value([d["id"]], key, v, self._tl_frame())
        self.inspector.update_values(self._tl_frame())
        self._motion_path()
        self._xform_box()
        self._knob_timer.start()

    def toggle_guide(self, kind: str):
        self.set_guides(guides.toggle(self.viewer.guides, kind))

    def set_follow_playhead(self, on: bool):
        """Resolve's Selection Follows Playhead: the clip under the playhead is chosen as it moves (remembered)."""
        self.follow_playhead = bool(on)
        self.acts["followsel"].setChecked(self.follow_playhead)
        settings.set("follow_playhead", "1" if on else "0")
        if on:
            self._follow_selection(self._tl_frame())

    def _follow_selection(self, position):
        """Choose the clip under the playhead (the topmost visible video track's, else audio; its linked clips with
        linked selection), only when that changes, so a hand-made choice on the same clip stays."""
        c = edits.clip_under(self.project, position)
        ids = set(self.project.linked([c.id]) if c is not None and self.tl.linked else [c.id] if c else [])
        tl = self.shown_tl()
        if ids == getattr(self, "_followed", None):
            return
        self._followed = ids
        if ids != tl.selected:
            tl.selected = ids
            tl.update()
            self._selection_changed()

    def set_position_lock(self, on: bool):
        """Resolve's Position Lock: clips on the timeline stay where they are (see `edit`)."""
        self.position_lock = bool(on)
        self.acts["poslock"].setChecked(self.position_lock)
        self.tl.update()

    def set_ripple_markers(self, on: bool):
        """Resolve's Timeline > Ripple Timeline Markers: markers after an insert, ripple delete or ripple trim move
        with the clips, so they stay on the moment they mark (remembered as the `ripple_markers` setting)."""
        self.ripple_markers = bool(on)
        settings.set("ripple_markers", "1" if on else "0")
        self.acts["ripplemarkers"].setChecked(self.ripple_markers)

    def set_linked(self, on: bool):
        self.tl.linked = on
        self.audio.tl.linked = on
        self.link_key.setChecked(on)
        self.acts["link"].setChecked(on)

    def toggle_enabled(self):
        """Resolve's D: switch the chosen clips off, or on again when they're all off."""
        ids = self._chosen_clips()
        if not ids:
            return self._say("info", "Choose the clips to switch on or off first.")
        self.edit(lambda p: edits.toggle_enabled(p, ids), "Enable / disable clip")

    def change_level(self, db: float):
        """Resolve's Ctrl+Alt+= / Ctrl+Alt+- (Shift: 3 dB): the chosen clips' sound up or down, one Undo step."""
        ids = self._chosen_clips()
        if not ids:
            return self._say("info", "Choose the clips to change the level of first.")
        self.edit(lambda p: edits.change_level(p, ids, db), f"Audio level {db:+g} dB")

    def link_clips(self):
        """Resolve's Link Clips (Ctrl+Alt+L): tie the chosen clips together, or untie them when they already are."""
        ids = self._chosen_clips()
        if not ids:
            return self._say("info", "Choose the clips to link or unlink first.")
        self.edit(lambda p: edits.link_clips(p, ids), "Link clips")

    transcriber = None       # stands in for the speech model in tests (transcribe.transcribe's `backend`)

    def create_subtitles(self):
        """Resolve's Timeline > Create Subtitles from Audio: the timeline's sound as it plays (In to Out when both
        are set) through Whisper on a thread, cut into captions on a new subtitle track (one Undo step)."""
        p = self.project
        if not any(c for t in p.audio_tracks() for c in t.clips):
            self._say("subtitles", "There's no sound on this timeline to make subtitles from.")
            return
        if self.transcriber is None and not transcribe.available():
            self._say("subtitles", "The speech engine isn't in this build of PR7-VE.")
            return
        fps = p.fps[0] / p.fps[1]
        a = self._ask("create_subtitles", {
            "language": settings.get("transcribe_language", "auto"),
            "model": settings.get("whisper_model", transcribe.DEFAULT_MODEL),
            "chars": int(settings.get("subtitle_chars", transcribe.CHARS)),
            "lines": int(settings.get("subtitle_lines", transcribe.LINES)),
            "gap": int(settings.get("subtitle_gap", 0)),
            "downloaded": {m: transcribe.downloaded(m) for m in transcribe.MODELS}})
        if not a:
            return
        for key, name in (("language", "transcribe_language"), ("model", "whisper_model"),
                          ("chars", "subtitle_chars"), ("lines", "subtitle_lines"), ("gap", "subtitle_gap")):
            settings.set(name, a[key])
        a_in, a_out = self.marks                  # the timeline's In / Out (the source viewer keeps its own)
        first, last = (a_in, a_out) if a_in is not None and a_out is not None and a_out >= a_in else (0, p.length - 1)
        snapshot = p.to_dict()
        backend = self.transcriber

        def work(eng, progress, stop):
            q = Project.from_dict(snapshot)
            tl = build.Timeline(eng, q, subtitles=False)
            try:
                samples = transcribe.read_sound(tl.producer, first, last, progress, stop)
            finally:
                tl.close()
                for s in tl.sources.values():
                    s.close()
            if samples is None:
                return None
            segs = transcribe.transcribe(samples, a["model"], a["language"], progress, stop, backend=backend)
            if segs is None:
                return None
            cues, starts = transcribe.timed_captions(segs, a["chars"], a["lines"], a["gap"] / fps, offset=first / fps)
            return {"cues": cues, "starts": starts}

        def done(result):
            if result is None:
                return
            if "error" in result:
                self._say("subtitles", f"Subtitles couldn't be made: {result['error']}")
                return
            if not result["cues"]:
                self._say("subtitles", "No speech was found.")
                return
            text = subtitles.to_srt(result["cues"])
            self.edit(lambda q: subtitles.import_srt(q, text, word_starts=result.get("starts")),
                      "Create subtitles from audio")
            self._say("subtitles", f"{len(result['cues'])} subtitles made from the audio.")
        self.run_job("Creating subtitles", work, done)

    # ------------------------------------------------------------------ Audio Transcription (text-based editing)
    def _transcript_media(self):
        """What the TRANSCRIPT panel shows: the source viewer's file, else the media pool's first chosen file."""
        if self.source is not None and self.source["media"] in self.project.media:
            return self.source["media"]
        for m in self.pool.selected():
            if m.id in self.project.media:
                return m.id
        return None

    def show_transcript(self, media_id: str):
        self.show_left("TRANSCRIPT")
        self.transcript.show_media(self.project, media_id)

    def _transcript_source(self) -> bool:
        """The panel's file in the source viewer (loaded when another one, or nothing, is there)."""
        mid = self.transcript.media_id
        if mid is None:
            return False
        if self.source is None or self.source["media"] != mid:
            if not self.load_source(mid):
                return False
        elif self.viewing != "source":
            self.show_viewer("source")
        return True

    def _transcript_seek(self, word: int):
        """A click on a word: the source viewer at its first frame."""
        if not self._transcript_source():
            return
        m = self.project.media[self.transcript.media_id]
        first, _last = transcripts.frames(self.transcript.words, word, word, self.project.rate, m.frames)
        self.player.seek(first)

    def _transcript_chosen(self, first: int, last: int):
        """Words chosen: the source's In / Out over them (the edit keys and APPEND then use them)."""
        if not self._transcript_source():
            return
        m = self.project.media[self.transcript.media_id]
        a, b = transcripts.frames(self.transcript.words, first, last, self.project.rate, m.frames)
        self.source["marks"] = [a, b]
        self.player.seek(a)
        self._sync()
        self.scrubber.set(self.player.position, self.source["length"], (a, b))

    def transcribe_media(self, ids=None):
        """Resolve's Audio Transcription > Transcribe: each file's sound through Whisper on a thread, kept in the project
        (one Undo step); the TRANSCRIPT panel then shows the first one."""
        p = self.project
        ids = list(ids) if ids else ([self.transcript.media_id] if self.transcript.media_id else [])
        ids = [i for i in ids if i in p.media and transcripts.can_transcribe(p.media[i])]
        if not ids:
            self._say("transcribe", "Choose a clip with sound in the media pool to transcribe.")
            return
        if self.transcriber is None and not transcribe.available():
            self._say("transcribe", "The speech engine isn't in this build of PR7-VE.")
            return
        a = self._ask("transcribe", {
            "language": settings.get("transcribe_language", "auto"),
            "model": settings.get("whisper_model", transcribe.DEFAULT_MODEL),
            "downloaded": {m: transcribe.downloaded(m) for m in transcribe.MODELS}})
        if not a:
            return
        settings.set("transcribe_language", a["language"])
        settings.set("whisper_model", a["model"])
        files = [(i, p.media[i].path, p.media[i].frames) for i in ids]
        backend = self.transcriber

        def work(eng, progress, stop):
            out = {}
            def part(base):                       # each file: reading its sound, then Whisper (half the bar each)
                def report(done, total):
                    if progress is not None:
                        progress(int((base + done / max(total, 1)) * 1000), len(files) * 2000)
                return report
            for n, (mid, path, frames) in enumerate(files):
                prod = eng.media(path)
                try:
                    samples = transcribe.read_sound(prod, 0, max(0, frames - 1), part(2 * n), stop)
                finally:
                    prod.close()
                if samples is None:
                    return None
                segs = transcribe.transcribe(samples, a["model"], a["language"], part(2 * n + 1), stop,
                                             backend=backend)
                if segs is None:
                    return None
                out[mid] = segs
            return {"segments": out}

        def done(result):
            if result is None:
                return
            if "error" in result:
                self._say("transcribe", f"The clip couldn't be transcribed: {result['error']}")
                return
            got = {mid: segs for mid, segs in result["segments"].items() if mid in self.project.media}
            if not got:
                return

            def keep(q):
                for mid, segs in got.items():
                    transcripts.store(q, mid, segs, a["model"], a["language"])
            self.edit(keep, "Transcribe")
            self.show_transcript(ids[0])
        self.run_job("Transcribing", work, done)

    def clear_transcripts(self, ids):
        ids = [i for i in ids if transcripts.has(self.project, i)]
        if ids:
            self.edit(lambda q: [transcripts.clear(q, i) for i in ids], "Clear transcription")

    def run_job(self, label: str, work, done):
        """A long reading job on a thread: `work(engine, progress, stop)` gets its own small engine at the project's
        rate (MLT: one thread per engine) and returns a result; `done(result)` runs in the window (None = stopped,
        {"error": text} = an engine problem). Progress goes to the status line; asking again stops it. Inline when
        `sync` (tests). Returns False when another job is still running."""
        if getattr(self, "_job", None) is not None:
            return False
        fps = self.project.fps
        stop = threading.Event()

        def run(progress=None):
            eng = mlt.Engine(64, 36, fps)
            try:
                return work(eng, progress, stop)
            except Exception as e:                 # an engine problem: say it, never crash the window
                return {"error": str(e)}
            finally:
                eng.close()

        def finish(result):
            self._job = None
            self._sync()
            done(result)

        if self.sync:
            self._job = (None, stop, label)
            finish(run())
            return True
        bridge = _SceneBridge()
        bridge.found.connect(lambda result, _g: finish(result), Qt.ConnectionType.QueuedConnection)
        bridge.progress.connect(lambda k, n: self.status_left.setText(
            f"{label} · {100 * k // max(1, n)}%"), Qt.ConnectionType.QueuedConnection)
        th = threading.Thread(target=lambda: bridge.found.emit(run(bridge.progress.emit), 0), name="pr7ve-job",
                              daemon=True)
        self._job = (th, stop, label, bridge)
        self.status_left.setText(label + "…")
        th.start()
        return True

    def smart_reframe(self):
        """Resolve's Smart Reframe: the chosen clip's picture, bigger than the frame (Scaling Fill, or zoomed), pans
        to follow what matters in it (reframe.py: motion and detail, smoothed), as Position X / Y keys through the
        whole clip. Its other keys stay; one Undo step."""
        p = self.project
        chosen = [p.find(i) for i in self._chosen_clips()]
        clips = [c for t, c in (f for f in chosen if f) if t.kind == "video"]
        if not clips:
            under = edits.clip_under(p, self._tl_frame())
            clips = [under] if under is not None else []
        if not clips:
            return self._say("info", "Choose a video clip to reframe.")
        clip = clips[0]
        why = reframe.check(p, clip)
        if why:
            return self._say("info", why)
        m = p.media[clip.media]
        mw, mh = clipattrs.oriented(m)
        tw = 160
        th = max(2, int(round(tw * mh / mw / 2)) * 2)
        snap = p.to_dict()
        cid, start, frames, fps = clip.id, clip.start, clip.frames, p.fps
        box = reframe.picture_box(p, clip)
        W, H = p.width, p.height
        self.player.stop()

        def work(eng, progress, stop):
            e2 = mlt.Engine(tw, th, fps)
            tl = None
            try:
                p2 = Project.from_dict(snap)
                p2.width, p2.height = mw, mh                 # the source's own shape: the whole picture, no bars
                for t in p2.tracks:
                    t.clips = [c for c in t.clips if c.id == cid]
                c2 = p2.find(cid)[1]
                c2.props = {k: v for k, v in c2.props.items() if k in ("retime", "retime_process")}
                tl = build.Timeline(e2, p2, ungraded=build.ALL)

                def read(f):
                    pic = tl.producer.picture(start + f, tw, th)
                    return tracker.grey(pic.rgba, pic.width, pic.height)
                return {"centres": reframe.analyse(read, frames, fps[0] / fps[1], stop, progress)}
            finally:
                if tl is not None:
                    tl.close()
                e2.close()

        def done(result):
            if result is None:
                return
            if "error" in result:
                return self._say("warning", "Smart Reframe stopped: " + result["error"])
            new = reframe.keys_from(result["centres"], *box, W, H)

            def change(q):
                c = q.find(cid)[1]
                ks = dict(c.props.get("keys") or {})
                for param in ("x", "y"):
                    ks.pop(param, None)
                ks.update(new)
                q.set_props([cid], keys=ks, **{param: 0.0 for param in ("x", "y") if param not in new})
            try:
                self.edit(change, "Smart reframe")
            except EditError as e:
                return self._say("warning", str(e))
            self.status_right.setText(f"Smart Reframe: {sum(len(v) for v in new.values())} Position keys")
        if not self.run_job("Smart reframe", work, done):
            self._say("info", "Another job is still running.")

    def match_move(self):
        """Fusion's Tracker as a match move: the chosen clip (a title or picture placed over a spot at the playhead)
        follows that spot through the footage under it, from the playhead to both ends of where they overlap; its
        Position X / Y get a key per frame tracked (matchmove.py), one Undo step."""
        p, frame = self.project, self._tl_frame()
        try:
            follower, under = matchmove.pick(p, self._chosen_clips(), frame)
            first, last = matchmove.overlap(p, follower, under)
        except EditError as e:
            return self._say("info", str(e))
        fid, W, H = follower.id, p.width, p.height
        spot = matchmove.spot(follower, frame - follower.start, W, H)
        snap = p.to_dict()
        tw = tracker.WIDTH
        th = max(2, int(round(tw * H / W / 2)) * 2)
        fps = p.fps
        self.player.stop()

        def work(eng, progress, stop):
            e2 = mlt.Engine(tw, th, fps)
            tl = None
            try:
                p2 = Project.from_dict(snap)
                _t, c2 = p2.find(fid)
                c2.props["disabled"] = True          # the tracker sees the picture under the follower, not it
                tl = build.Timeline(e2, p2, ungraded=build.ALL)

                def read(f):
                    pic = tl.producer.picture(f, tw, th)
                    return tracker.grey(pic.rgba, pic.width, pic.height)
                win = matchmove.window(*spot)
                total = max(1, last - first)
                ahead = tracker.track(read, win, frame, last, (0.0, 0.0), stop,
                                      (lambda n, _t: progress(n, total)) if progress else None)
                back = tracker.track(read, win, frame, first, (0.0, 0.0), stop,
                                     (lambda n, _t: progress(last - frame + n, total)) if progress else None)
                return {"track": {**back, **ahead}}
            finally:
                if tl is not None:
                    tl.close()
                e2.close()

        def done(result):
            if result is None:
                return
            if "error" in result:
                return self._say("warning", "Match Move stopped: " + result["error"])
            track = result["track"]
            if len(track) < 2:
                return self._say("info", "The tracker lost the spot straight away: place the clip over something "
                                         "with detail, away from the picture's edge.")

            def change(q):
                c = q.find(fid)[1]
                ks = dict(c.props.get("keys") or {})
                ks.update(matchmove.keys_from(c, track, frame, W, H))
                q.set_props([fid], keys=ks)
            try:
                self.edit(change, "Match move")
            except EditError as e:
                return self._say("warning", str(e))
            if min(track) > first or max(track) < last:
                self._say("info", f"The tracker followed the spot over {len(track)} of {last - first + 1} frames; "
                                  "the clip holds still where it lost it.")
        if not self.run_job("Match move", work, done):
            self._say("info", "Another job is still running.")

    def _mask_clip(self):
        """The chosen video clip with a Shape Mask (the first chosen one that has one), else None."""
        p = self.project
        for i in self._chosen_clips():
            found = p.find(i)
            if found and found[0].kind == "video" and fx.first_mask(found[1]) >= 0:
                return found[1]
        return None

    def track_mask(self):
        """Fusion's tracker on a mask: the chosen clip's first Shape Mask follows what's inside it through the clip,
        from the playhead to the clip's end and back to its start, read from the clip's own picture (no effects or
        transform, nothing else on the timeline: the mask sits on that picture). One Undo step."""
        p, frame = self.project, self._tl_frame()
        clip = self._mask_clip()
        if clip is None:
            return self._say("info", "Choose a clip with a Shape Mask effect, then track it.")
        if not clip.start <= frame < clip.end:
            return self._say("info", "Move the playhead into the clip, over what the mask should follow.")
        index, cid, start, frames = fx.first_mask(clip), clip.id, clip.start, clip.frames
        W, H = p.width, p.height
        w = nodes.window_of(fx.mask_window(fx.of(clip)[index], W / H))
        at = frame - start
        snap = p.to_dict()
        tw = tracker.WIDTH
        th = max(2, int(round(tw * H / W / 2)) * 2)
        fps = p.fps
        self.player.stop()

        def work(eng, progress, stop):
            e2 = mlt.Engine(tw, th, fps)
            tl = None
            try:
                p2 = Project.from_dict(snap)
                for t in p2.tracks:
                    t.clips = [c for c in t.clips if c.id == cid]
                c2 = p2.find(cid)[1]
                c2.props = {k: v for k, v in c2.props.items() if k in ("retime", "retime_process", "scaling")}
                tl = build.Timeline(e2, p2, ungraded=build.ALL)

                def read(f):
                    pic = tl.producer.picture(start + f, tw, th)
                    return tracker.grey(pic.rgba, pic.width, pic.height)
                base = nodes.track_offset(w, at)
                total = max(1, frames - 1)
                ahead = tracker.track(read, w, at, frames - 1, base, stop,
                                      (lambda n, _t: progress(n, total)) if progress else None)
                back = tracker.track(read, w, at, 0, base, stop,
                                     (lambda n, _t: progress(frames - 1 - at + n, total)) if progress else None)
                return {"points": {**back, **ahead}}
            finally:
                if tl is not None:
                    tl.close()
                e2.close()

        def done(result):
            if result is None:
                return
            if "error" in result:
                return self._say("warning", "Tracking stopped: " + result["error"])
            pts = result["points"]
            if len(pts) < 2:
                return self._say("info", "The tracker lost the mask straight away: put it over something with "
                                         "detail, away from the picture's edge.")
            span = (min(pts), max(pts))
            try:
                self.edit(lambda q: fx.set_mask_track(q, cid, index, pts, span), "Track mask")
            except EditError as e:
                return self._say("warning", str(e))
            if span != (0, frames - 1):
                self._say("info", f"The tracker followed the mask over {len(pts)} of {frames} frames; it stays "
                                  "where tracking stopped.")
        if not self.run_job("Tracking mask", work, done):
            self._say("info", "Another job is still running.")

    def clear_mask_track(self):
        clip = self._mask_clip()
        if clip is None:
            return self._say("info", "Choose a clip with a Shape Mask effect.")
        cid, index = clip.id, fx.first_mask(clip)
        try:
            self.edit(lambda q: fx.clear_mask_track(q, cid, index), "Clear mask tracking")
        except EditError as e:
            self._say("info", str(e))

    def _render_folder(self, ids) -> Path:
        """Where Render in Place writes: the folder chosen before, else the first clip's media folder when it can take
        files (Resolve's default is beside the media), else the local data folder."""
        chosen = settings.get("render_place_folder", "")
        if chosen:
            return Path(chosen)
        p = self.project
        for i in ids:
            m = p.media[p.find(i)[1].media]
            if m.path and Path(m.path).is_file() and proxies.writable(Path(m.path).parent):
                return Path(m.path).parent
        return proxies.fallback_dir().parent / "Render in Place"

    def make_subclip(self):
        """Alt+B (Resolve's Make Subclip): the source viewer's file between its In and Out (In to the end, the start to
        Out) becomes a subclip in the media pool, in the file's bin. One Undo step."""
        if self.source is None or self.viewing != "source":
            return self._say("info", "Open a clip in the source viewer and mark its In and Out first.")
        mid = self.take_power(self.source["media"])
        if mid is None:
            return
        m = self.project.media[mid]
        a, b = self.source["marks"]
        a = 0 if a is None else a
        b = m.frames - 1 if b is None else b
        made = []
        if self.edit(lambda q: made.append(subclips.make(q, mid, a, b)), "Make subclip"):
            self._say("info", f"{made[0].name} is in the media pool ({timecode(made[0].frames, self.project.rate)}).")

    def render_in_place(self):
        """Resolve's Render in Place: each chosen video clip baked (grade, effects, speed, transform) into a new file
        on a thread, then swapped in as one Undo step."""
        p = self.project
        ids = [i for i in self._chosen_clips() if p.find(i)[0].kind == "video"]
        if not ids:
            return self._say("info", "Choose the video clips to render in place first.")
        for i in ids:
            try:
                render_place.check(p, i)
            except EditError as e:
                return self._say("warning", str(e))
        a = self._ask("render_in_place", {"folder": str(self._render_folder(ids)),
                                          "format": settings.get("render_place_format", render_place.DEFAULT_FORMAT)})
        if not a:
            return
        settings.set("render_place_format", a["format"])
        folder = Path(a["folder"])
        snap = Project.from_dict(p.to_dict())        # what's rendered: the project as it is now
        jobs = []
        for i in ids:
            c = p.find(i)[1]
            m = p.media[c.media]
            name = m.name if m.path else (TITLE_NAMES.get(c.props.get("kind"), "") or m.name or "Clip")
            jobs.append((i, repr(c), render_place.out_path(folder, name, a["format"])))
        taken = set()
        for k, (i, r, out) in enumerate(jobs):         # two clips of one file: two names
            while str(out) in taken:
                out = out.with_name(out.stem + " b" + out.suffix)
            taken.add(str(out))
            jobs[k] = (i, r, out)

        def work(eng, progress, stop):
            got = {}
            total = sum(snap.find(i)[1].frames for i, _r, _o in jobs)
            done = 0
            for i, _r, out in jobs:
                step = (lambda k, n, d=done: progress(d + k, total)) if progress else None
                if not render_place.render(snap, i, out, a["format"], step, stop):
                    return None
                got[i] = (str(out), build.probe(eng, str(out)))
                done += snap.find(i)[1].frames
            return got

        def done(got):
            if got is None:
                return self._say("info", "Render in Place stopped: nothing was changed.")
            if "error" in got:
                return self._say("warning", "Render in Place couldn't render: " + got["error"])
            states = {i: r for i, r, _o in jobs}
            keep = {i: v for i, v in got.items() if self._clip_state(i) == states[i]}

            def apply(q):
                for i, (path, info) in keep.items():
                    render_place.swap(q, i, q.add_media(path, info).id)
            if keep and self.edit(apply, "Render in place"):
                n = len(keep)
                self._say("info", f"Rendered {n} clip{'s' if n != 1 else ''} in place to {folder}."
                          + (" Clips edited during the render were left as they were." if len(keep) < len(got)
                             else ""))
            elif not keep:
                self._say("info", "The clips were edited during the render, so they were left as they were.")

        self.run_job("RENDERING IN PLACE", work, done)

    def bounce_mix(self):
        """Resolve's Bounce Mix to Track: the chosen audio tracks' mix (In..Out when both are set) rendered to a WAV on
        a thread, then laid on a new audio track where the render began, the bounced tracks muted if asked; one Undo
        step."""
        p = self.project
        tracks = bounce.candidates(p)
        if not tracks:
            return self._say("info", "There's no sound on the timeline to bounce.")
        chosen = {p.find(i)[0].id for i in self._chosen_clips() if p.find(i)[0].kind == "audio"}
        a = self._ask("bounce", {"tracks": [(tid, name, not chosen or tid in chosen) for tid, name in tracks],
                                 "folder": str(self._bounce_folder()),
                                 "mute": settings.get_bool("bounce_mute", True)})
        if not a or not a.get("tracks"):
            return
        settings.set("bounce_mute", bool(a["mute"]))
        folder = Path(a["folder"])
        try:
            folder.mkdir(parents=True, exist_ok=True)
            job = bounce.job(p, a["tracks"], folder, tuple(self.marks))
        except (EditError, OSError) as e:
            return self._say("warning", str(e))
        before = {t.id: repr(t.clips) for t in p.audio_tracks()}

        def work(eng, progress, stop):
            deliver.render(job, stop, (lambda j: progress(j.done, j.frames)) if progress else None)
            if job.state == "stopped":
                return None
            if job.state != "done":
                return {"error": job.note or "the render failed"}
            return {"path": str(job.settings.path), "info": build.probe(eng, str(job.settings.path))}

        def done(got):
            if got is None:
                return self._say("info", "Bounce stopped: nothing was changed.")
            if "error" in got:
                return self._say("warning", "Couldn't bounce the mix: " + got["error"])
            if {t.id: repr(t.clips) for t in self.project.audio_tracks()} != before:
                self._say("info", "The sound was edited during the bounce; the bounced file is in the media pool "
                                  "only.")
                return self.edit(lambda q: q.add_media(got["path"], got["info"]), "Bounce mix")
            if self.edit(lambda q: bounce.place(q, got["path"], got["info"], job.first, a["tracks"], a["mute"]),
                         "Bounce mix to track"):
                self._say("info", f"Bounced the mix to {Path(got['path']).name}.")

        self.run_job("BOUNCING THE MIX", work, done)

    def _bounce_folder(self) -> Path:
        """Where bounces go: the folder chosen before, else "Bounces" beside the saved project, else the data folder."""
        chosen = settings.get("bounce_folder", "")
        if chosen:
            return Path(chosen)
        if self.path is not None and proxies.writable(Path(self.path).parent):
            return Path(self.path).parent / "Bounces"
        return proxies.fallback_dir().parent / "Bounces"

    def render_optical_flow(self):
        """Resolve's Retime Process > Optical Flow: each chosen retimed video clip's in-between frames drawn from the
        measured motion (optflow.py) on a thread, encoded beside the media (Render in Place's folder) and swapped in
        as one Undo step; Restore Original Retime goes back. Asked again while working: stop."""
        if getattr(self, "_job", None) is not None:
            self._job[1].set()
            return
        p = self.project
        ids = [i for i in self._chosen_clips() if p.find(i)[0].kind == "video"]
        if not ids:
            return self._say("info", "Choose the retimed video clips to render with Optical Flow first.")
        try:
            plans = {i: optflow.plan(p, i) for i in ids}
        except EditError as e:
            return self._say("warning", str(e))
        folder = self._render_folder(ids)
        jobs, taken = [], set()
        for i in ids:
            c = p.find(i)[1]
            m = p.media[c.media]
            out = optflow.out_path(folder, m.name or "Clip")
            while str(out) in taken:
                out = out.with_name(out.stem + " b" + out.suffix)
            taken.add(str(out))
            first, _last, sources = plans[i]
            jobs.append((i, m.path, m.width or p.width, m.height or p.height, first, sources, out, repr(c)))
        fps = p.fps

        def work(eng, progress, stop):
            import numpy as np
            import tempfile
            total = sum(len(j[5]) for j in jobs)
            done_n, got = 0, {}
            for i, path, w, h, first, sources, out, _r in jobs:
                w, h = max(2, w // 2 * 2), max(2, h // 2 * 2)
                e2 = mlt.Engine(w, h, fps)
                try:
                    src = e2.media(path)

                    def read(k, src=src, w=w, h=h):
                        pic = src.picture(k, w, h)
                        return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4).copy()
                    with tempfile.TemporaryDirectory(prefix="pr7ve-flow-") as tmp:
                        def write(n, frame, tmp=tmp):
                            img = QImage(frame.data, frame.shape[1], frame.shape[0], frame.shape[1] * 4,
                                         QImage.Format.Format_RGBA8888)
                            img.save(f"{tmp}/f_{n:05d}.png")
                        step = (lambda k, n, d=done_n: progress(d + k, total * 2)) if progress else None
                        if not optflow.render(read, sources, write, step, stop):
                            return None
                        seq = e2.media(f"avformat:{tmp}/f_%05d.png")   # FFmpeg's image2: frame n = file n
                        seq.set_range(0, len(sources) - 1)
                        out.parent.mkdir(parents=True, exist_ok=True)
                        part = out.with_name(out.stem + ".part" + out.suffix)
                        enc = (lambda k, n, d=done_n + len(sources): progress(d + k * len(sources) // max(1, n),
                                                                                total * 2)) if progress else None
                        if not seq.render(str(part), enc, stop, crf=optflow.CRF, an=1):
                            part.unlink(missing_ok=True)
                            return None
                        part.replace(out)
                    got[i] = (str(out), build.probe(e2, str(out)), first)
                finally:
                    e2.close()
                done_n += len(sources)
            return got

        def done(got):
            if got is None:
                return self._say("info", "Optical Flow stopped: nothing was changed.")
            if "error" in got:
                return self._say("warning", "Optical Flow couldn't render: " + got["error"])
            states = {j[0]: j[7] for j in jobs}
            keep = {i: v for i, v in got.items() if self._clip_state(i) == states[i]}

            def apply(q):
                for i, (path, info, first) in keep.items():
                    optflow.swap(q, i, q.add_media(path, info).id, first)
            if keep:
                try:
                    if self.edit(apply, "Optical flow"):
                        n = len(keep)
                        self._say("info", f"Rendered {n} clip{'s' if n != 1 else ''} with Optical Flow to {folder}. "
                                          "Restore Original Retime goes back.")
                except EditError as e:
                    self._say("warning", str(e))
        if not self.run_job("Optical flow", work, done):
            self._say("info", "Another job is still running.")

    _dust_drawing = False

    def _dust_target(self):
        """(clip, file media, source frame) for Dust Buster at the timeline's playhead, else says why: None."""
        p, frame = self.project, self._tl_frame()
        c = edits.clip_under(p, frame, self.tl.selected)
        if c is None or p.find(c.id)[0].kind != "video":
            self._say("info", "Put the playhead on a video clip first.")
            return None
        m = p.media.get(c.media)
        root = p.media.get(m.parent, m) if m is not None and m.kind == "subclip" else m
        if c.props.get("retime"):
            self._say("warning", "Dust Buster can't repair a clip with its own speed.")
            return None
        try:
            dustbuster.check(p, root.id if root else "")
        except EditError as e:
            self._say("warning", str(e))
            return None
        src = c.src_in + (frame - c.start) + (m.sub_in if m.kind == "subclip" else 0)
        return c, root, src

    def dust_buster(self, box=None, auto: bool = False):
        """Resolve's Dust Buster: the speck in a box drawn on the viewer (asked for with a drag when no box is given)
        is covered with the same patch of the frame before or after, whichever fits better; Auto finds the one-frame
        specks itself (Automatic Dirt Removal's rule, on this frame only). One Undo step; Clear Dust Buster undoes a
        frame's repairs."""
        target = self._dust_target()
        if target is None:
            return False
        _c, m, src = target
        if box is None and not auto:
            if self.viewing == "source":
                self.show_viewer("timeline")
            self._dust_drawing = True
            self.viewer.annotating = True
            self._say("info", "Drag round the speck in the viewer.")
            return None
        import numpy as np
        w, h = max(2, (m.width or self.project.width) // 2 * 2), max(2, (m.height or self.project.height) // 2 * 2)
        eng = mlt.Engine(w, h, self.project.fps)
        try:
            prod = eng.media(m.path)

            def read(k):
                if not 0 <= k < m.frames:
                    return None
                pic = prod.picture(k, w, h)
                return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4).copy()
            prev, cur, nxt = read(src - 1), read(src), read(src + 1)
        finally:
            eng.close()
        if auto:
            if prev is None or nxt is None:
                return self._say("info", "Auto needs a frame on each side of this one.")
            out, _n = dirt.clean(prev, cur, nxt, float(settings.get("dirt_strength", 50)))
            mask = (out[..., :3] != cur[..., :3]).any(axis=2)
            if not mask.any():
                return self._say("info", "No dust found on this frame.")
            ys, xs = np.nonzero(mask)
            box = (xs.min() / w, ys.min() / h, (xs.max() + 1 - xs.min()) / w, (ys.max() + 1 - ys.min()) / h)
            rgba = out.copy()
            rgba[..., 3] = np.where(mask, 255, 0).astype(np.uint8)
            way = 0
        else:
            try:
                way = dustbuster.best_source(prev, cur, nxt, box)
            except EditError as e:
                return self._say("warning", str(e))
            rgba = dustbuster.patch(prev if way < 0 else nxt, box)
        path = dustbuster.write(rgba)
        if self.edit(lambda p: dustbuster.add(p, m.id, src, box, way, path), "Dust Buster"):
            self.player.show_current()
            return True
        return False

    def clear_dust(self):
        target = self._dust_target()
        if target is None:
            return False
        _c, m, src = target
        if not dustbuster.at(m, src):
            return self._say("info", "This frame has no Dust Buster repairs.")
        if self.edit(lambda p: dustbuster.clear(p, m.id, src), "Clear Dust Buster"):
            self.player.show_current()
            return True
        return False

    def temporal_nr(self):
        """Resolve's Temporal Noise Reduction: each chosen video clip averaged with its neighbours moved onto it where
        they agree (tempnr.py), rendered like Dirt Removal; Restore Original Footage goes back."""
        self.remove_dirt(nr=True)

    def remove_dirt(self, nr: bool = False):
        """Resolve's Automatic Dirt Removal: each chosen video clip's one-frame specks replaced from the frames either
        side (dirt.py), rendered on a thread beside the media and swapped in as one Undo step; Restore Original
        Footage goes back. Asked again while working: stop. `nr`: Temporal Noise Reduction (tempnr.py) instead."""
        from . import tempnr
        title = "Noise reduction" if nr else "Dirt removal"
        if getattr(self, "_job", None) is not None:
            self._job[1].set()
            return
        p = self.project
        ids = [i for i in self._chosen_clips() if p.find(i)[0].kind == "video"]
        if not ids:
            return self._say("info", "Choose the video clips to clean first.")
        try:
            plans = {i: dirt.plan(p, i) for i in ids}
        except EditError as e:
            return self._say("warning", str(e).replace("Dirt Removal", title.title()))
        if nr:
            strength = self._ask("temporal_nr", {"frames": int(settings.get("nr_frames", 2)),
                                                 "threshold": float(settings.get("nr_threshold", 30)),
                                                 "blend": float(settings.get("nr_blend", 0))})
            if strength is None:
                return
            for k in ("frames", "threshold", "blend"):
                settings.set("nr_" + k, strength[k])
        else:
            strength = self._ask("dirt_removal", float(settings.get("dirt_strength", 50)))
            if strength is None:
                return
            settings.set("dirt_strength", strength)
        folder = self._render_folder(ids)
        jobs, taken = [], set()
        for i in ids:
            c = p.find(i)[1]
            m = p.media[c.media]
            out = (tempnr if nr else dirt).out_path(folder, m.name or "Clip")
            while str(out) in taken:
                out = out.with_name(out.stem + " b" + out.suffix)
            taken.add(str(out))
            first, last = plans[i]
            jobs.append((i, m.path, m.width or p.width, m.height or p.height, first, last, m.frames - 1, out,
                         repr(c)))
        fps = p.fps

        def work(eng, progress, stop):
            import numpy as np
            import tempfile
            total = sum(j[5] - j[4] + 1 for j in jobs)
            done_n, got = 0, {}
            for i, path, w, h, first, last, top, out, _r in jobs:
                w, h = max(2, w // 2 * 2), max(2, h // 2 * 2)
                e2 = mlt.Engine(w, h, fps)
                try:
                    src = e2.media(path)

                    def read(k, src=src, w=w, h=h):
                        pic = src.picture(k, w, h)
                        return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4).copy()
                    with tempfile.TemporaryDirectory(prefix="pr7ve-nr-" if nr else "pr7ve-dirt-") as tmp:
                        def write(n, frame, tmp=tmp):
                            img = QImage(frame.data, frame.shape[1], frame.shape[0], frame.shape[1] * 4,
                                         QImage.Format.Format_RGBA8888)
                            img.save(f"{tmp}/f_{n:05d}.png")
                        step = (lambda k, n, d=done_n: progress(d + k, total * 2)) if progress else None
                        run = tempnr.render if nr else dirt.render
                        if run(read, first, last, top, write, strength, step, stop) is None:
                            return None
                        n = last - first + 1
                        seq = e2.media(f"avformat:{tmp}/f_%05d.png")
                        seq.set_range(0, n - 1)
                        out.parent.mkdir(parents=True, exist_ok=True)
                        part = out.with_name(out.stem + ".part" + out.suffix)
                        enc = (lambda k, m, d=done_n + n: progress(d + k * n // max(1, m), total * 2)) if progress \
                            else None
                        if not seq.render(str(part), enc, stop, crf=dirt.CRF, an=1):
                            part.unlink(missing_ok=True)
                            return None
                        part.replace(out)
                    got[i] = (str(out), build.probe(e2, str(out)), first)
                finally:
                    e2.close()
                done_n += last - first + 1
            return got

        def done(got):
            if got is None:
                return self._say("info", f"{title.title()} stopped: nothing was changed.")
            if "error" in got:
                return self._say("warning", f"{title.title()} couldn't render: " + got["error"])
            states = {j[0]: j[8] for j in jobs}
            keep = {i: v for i, v in got.items() if self._clip_state(i) == states[i]}

            def apply(q):
                for i, (path, info, first) in keep.items():
                    dirt.swap(q, i, q.add_media(path, info).id, first)
            if keep:
                try:
                    if self.edit(apply, title):
                        n = len(keep)
                        self._say("info", f"Cleaned {n} clip{'s' if n != 1 else ''} to {folder}. "
                                          "Restore Original Footage goes back.")
                except EditError as e:
                    self._say("warning", str(e))
        if not self.run_job(title, work, done):
            self._say("info", "Another job is still running.")

    def restore_footage(self):
        """Undoes Automatic Dirt Removal on the chosen clips."""
        p = self.project
        ids = [i for i in self._chosen_clips() if "dirt_from" in p.find(i)[1].props]
        if not ids:
            return self._say("info", "Choose clips cleaned with Automatic Dirt Removal or Temporal Noise Reduction "
                                     "first.")
        try:
            self.edit(lambda q: [dirt.restore(q, i) for i in ids], "Restore original footage")
        except EditError as e:
            self._say("warning", str(e))

    def restore_retime(self):
        """Undoes Render Optical Flow on the chosen clips (they play their retimed original again)."""
        p = self.project
        ids = [i for i in self._chosen_clips() if "flow_from" in p.find(i)[1].props]
        if not ids:
            return self._say("info", "Choose clips rendered with Optical Flow first.")
        try:
            self.edit(lambda q: [optflow.restore(q, i) for i in ids], "Restore original retime")
        except EditError as e:
            self._say("warning", str(e))

    def decompose_original(self):
        p = self.project
        ids = [i for i in self._chosen_clips() if "rendered_from" in p.find(i)[1].props]
        if not ids:
            return self._say("info", "Choose clips that were rendered in place first.")

        def apply(q):
            for i in ids:
                render_place.decompose(q, i)
        self.edit(apply, "Decompose to original")

    def alt_o(self):
        """Resolve's Alt+O: Clear Out on EDIT, Add Outside Node on COLOR (one QAction, as Ctrl+D)."""
        if self.page == "COLOR":
            self.color.add_outside()
        else:
            self.clear_mark(1)

    def number_key(self, n: int, mod: str):
        """Ctrl / Alt + 1..9 (one QAction each, as Ctrl+D): on the COLOR page Resolve's Load / Save Memory A..H,
        elsewhere the multicam cut to angle n (picture and sound / picture only)."""
        from . import memories
        if self.page == "COLOR":
            if n <= len(memories.LETTERS):
                letter = memories.letter_of(n)
                (self.color.load_memory if mod == "ctrl" else self.color.save_memory)(letter)
            return
        self.cut_angle(n - 1, "both" if mod == "ctrl" else "video")

    def ctrl_d(self):
        """Resolve's Ctrl+D: Change Clip Duration on the EDIT page, Enable / Disable Current Node on COLOR (one QAction:
        two actions with one key and Qt fires neither)."""
        if self.page == "COLOR":
            self.color.toggle_node()
        elif self.page in ("EDIT", "CUT"):
            self.change_duration()

    def change_duration(self):
        ids = [i for i in self._chosen_clips()]
        if not ids:
            return self._say("info", "Choose the clips whose duration you want to change first.")
        p = self.project
        first = p.find(ids[0])[1]
        a = self._ask("clip_duration", {"frames": first.frames, "fps": p.fps,
                                        "ripple": bool(settings.get("duration_ripple", False))})
        if not a:
            return
        settings.set("duration_ripple", bool(a["ripple"]))
        got = {}

        def apply(q):
            got.update(edits.change_duration(q, ids, int(a["frames"]), bool(a["ripple"])))
        if not self.edit(apply, "Change clip duration"):
            return
        short = [i for i, n in got.items() if n != int(a["frames"])]
        if short:
            self._say("info", f"{len(short)} clip{'s' if len(short) != 1 else ''} couldn't reach that length: "
                              + ("the source ends sooner." if a["ripple"] else
                                 "the next clip or the source's end is in the way (tick Ripple Sequence to push "
                                 "later clips along)."))

    def insert_gap(self):
        """Resolve's Insert Gap: asks how long (remembered as `gap_frames`, a second at first) and inserts that much
        empty time at the timeline's playhead on every track that ripples. One Undo step."""
        p = self.project
        frames = self._ask("gap_duration", {"frames": int(settings.get("gap_frames", 0) or round(p.fps[0] / p.fps[1])),
                                            "fps": p.fps})
        if not frames:
            return
        settings.set("gap_frames", int(frames))
        at = self._tl_frame()
        self.edit(lambda q: edits.insert_gap(q, at, int(frames)), "Insert gap")

    def _sound_clips(self) -> list[str]:
        """The chosen audio clips of files with sound on unlocked tracks (a chosen picture brings its linked sound)."""
        p = self.project
        ids = []
        for i in p.linked(self._chosen_clips()):
            found = p.find(i)
            if not found:
                continue
            t, c = found
            m = p.media.get(c.media)
            if t.kind == "audio" and m is not None and m.kind == "file" and m.audio and not t.locked and i not in ids:
                ids.append(i)
        return ids

    def clean_audio(self, isolate: bool):
        """Fairlight's Noise Reduction / Voice Isolation (denoise.py): the chosen audio clips' sound is cleaned on a
        thread and written as new WAVs beside the media (Render in Place's folder), which the clips then play; their
        volume, EQ and effects stay. One Undo step; Restore Original Sound goes back. Asked again while working: stop."""
        if getattr(self, "_job", None) is not None:
            self._job[1].set()
            return
        p = self.project
        ids = self._sound_clips()
        if not ids:
            return self._say("info", "Choose the audio clips to clean first.")
        a = self._ask("clean_audio", {"isolate": isolate, "reduction": 18.0, "amount": 60.0})
        if not a:
            return
        folder = self._render_folder(ids)
        jobs, taken = [], set()
        for i in ids:
            c = p.find(i)[1]
            m = p.media[c.media]
            out = denoise.out_path(folder, m.name or "Sound", isolate)
            while str(out) in taken:
                out = out.with_name(out.stem + " b" + out.suffix)
            taken.add(str(out))
            jobs.append((i, m.path, c.src_in, c.src_out, out, repr(c)))
        share = a["amount"] / 100 if isolate else 0.0
        reduction = a["reduction"]

        def work(eng, progress, stop):
            total = len(jobs) * 2
            got = {}
            for n, (i, path, s, b, out, _r) in enumerate(jobs):
                x = denoise.read(eng, path, s, b, (lambda d, t, n=n: progress(2 * n * t + d, total * t)) if progress
                                 else None, stop)
                if x is None:
                    return None
                y = denoise.clean_stereo(x, reduction, share, (lambda d, t, n=n: progress((2 * n + 1) * t + d,
                                                                                            total * t))
                                         if progress else None, stop)
                if y is None:
                    return None
                denoise.write_wav(out, y)
                got[i] = (str(out), build.probe(eng, str(out)))
            return got

        def done(got):
            if got is None:
                return
            if "error" in got:
                return self._say("warning", "The sound couldn't be cleaned: " + got["error"])
            states = {i: r for i, _p, _s, _b, _o, r in jobs}
            got = {i: v for i, v in got.items() if self._clip_state(i) == states[i]}   # edited meanwhile: left alone

            def apply(q):
                for i, (path, info) in got.items():
                    denoise.swap(q, i, q.add_media(path, info).id, info["frames"])
            if got and self.edit(apply, "Voice isolation" if isolate else "Noise reduction"):
                n = len(got)
                self._say("info", f"Cleaned {n} clip{'s' if n != 1 else ''}; the new sound is in {folder}. "
                                  "Restore Original Sound goes back.")
        if not self.run_job("Voice isolation" if isolate else "Noise reduction", work, done):
            self._say("info", "Another job is still running.")

    def remove_hum(self):
        """Fairlight's De-Hummer (hum.py): mains hum (50 / 60 Hz and its harmonics, AUTO = measured) notched out of the
        chosen audio clips on a thread, written beside the media and swapped in as one Undo step (Restore Original
        Sound goes back). Asked again while working: stop."""
        if getattr(self, "_job", None) is not None:
            self._job[1].set()
            return
        p = self.project
        ids = self._sound_clips()
        if not ids:
            return self._say("info", "Choose the audio clips to take the hum out of first.")
        a = self._ask("dehum", {"base": settings.get("hum_base", "auto"),
                                "harmonics": int(settings.get("hum_harmonics", 6)),
                                "amount": float(settings.get("hum_amount", 30))})
        if not a:
            return
        for k in ("base", "harmonics", "amount"):
            settings.set("hum_" + k, a[k])
        folder = self._render_folder(ids)
        jobs, taken = [], set()
        for i in ids:
            c = p.find(i)[1]
            m = p.media[c.media]
            out = hum.out_path(folder, m.name or "Sound")
            while str(out) in taken:
                out = out.with_name(out.stem + " b" + out.suffix)
            taken.add(str(out))
            jobs.append((i, m.path, c.src_in, c.src_out, out, repr(c)))

        def work(eng, progress, stop):
            total = len(jobs) * 2
            got = {}
            for n, (i, path, s, b, out, _r) in enumerate(jobs):
                x = denoise.read(eng, path, s, b, (lambda d, t, n=n: progress(2 * n * t + d, total * t)) if progress
                                 else None, stop)
                if x is None:
                    return None
                base = hum.detect(x) if a["base"] == "auto" else float(a["base"])
                y = hum.remove_stereo(x, base, int(a["harmonics"]), float(a["amount"]),
                                      (lambda d, t, n=n: progress((2 * n + 1) * t + d, total * t)) if progress
                                      else None, stop)
                if y is None:
                    return None
                denoise.write_wav(out, y)
                got[i] = (str(out), build.probe(eng, str(out)), base)
            return got

        def done(got):
            if got is None:
                return
            if "error" in got:
                return self._say("warning", "The hum couldn't be taken out: " + got["error"])
            states = {i: r for i, _p, _s, _b, _o, r in jobs}
            got = {i: v for i, v in got.items() if self._clip_state(i) == states[i]}

            def apply(q):
                for i, (path, info, _base) in got.items():
                    denoise.swap(q, i, q.add_media(path, info).id, info["frames"])
            if got and self.edit(apply, "De-hummer"):
                bases = sorted({f"{v[2]:g} Hz" for v in got.values()})
                n = len(got)
                self._say("info", f"Took the {' / '.join(bases)} hum out of {n} clip{'s' if n != 1 else ''}; the new "
                                  f"sound is in {folder}. Restore Original Sound goes back.")
        if not self.run_job("De-hummer", work, done):
            self._say("info", "Another job is still running.")

    def pan_follow(self):
        """Resolve 19's IntelliTrack panning (panfollow.py): each chosen video clip's linked sound gets Pan keys
        following where its picture (or its tracked power window) is across the frame; WIDTH % scales how far.
        One Undo step."""
        p = self.project
        ids = [i for i in self._chosen_clips() if p.find(i)[0].kind == "video"]
        if not ids:
            return self._say("info", "Choose the video clips whose sound should follow the picture first.")
        width = self._ask("pan_follow", float(settings.get("pan_follow_width", 100)))
        if width is None:
            return
        settings.set("pan_follow_width", width)
        try:
            done = []
            self.edit(lambda q: done.extend(i for v in ids for i in panfollow.apply(q, v, width)),
                      "Pan sound with picture")
        except EditError as e:
            return self._say("warning", str(e))
        n = len(done)
        self.status_right.setText(f"Pan follows the picture on {n} sound clip{'s' if n != 1 else ''}")

    def restore_sound(self):
        """Undoes Noise Reduction / Voice Isolation on the chosen clips (they play their original sound again)."""
        p = self.project
        ids = [i for i in self._sound_clips() if p.find(i)[1].props.get("cleaned_from")]
        if not ids:
            return self._say("info", "Choose audio clips cleaned with Noise Reduction or Voice Isolation.")
        try:
            self.edit(lambda q: [denoise.restore(q, i) for i in ids], "Restore original sound")
        except EditError as e:
            self._say("warning", str(e))

    def normalize_audio(self):
        """Resolve's Normalize Audio Levels (sample peak): the chosen audio clips' sound is measured (the part each
        shows, on a thread), then their volume set so the peaks reach the target: each its own, or relative = one
        gain for all. One Undo step. Asked again while measuring: stop."""
        if getattr(self, "_job", None) is not None:
            self._job[1].set()
            return
        p = self.project
        ids = []
        for i in self._chosen_clips():
            t, c = p.find(i)
            m = p.media.get(c.media)
            if t.kind == "audio" and m is not None and m.kind == "file" and m.audio and not t.locked:
                ids.append(i)
        if not ids:
            return self._say("info", "Choose the audio clips to normalize first.")
        a = self._ask("normalize_audio", len(ids))
        if not a:
            return
        jobs = []
        for i in ids:
            c = p.find(i)[1]
            jobs.append((i, p.media[c.media].path, c.src_in, c.src_out, repr(c)))

        standard = a.get("standard", "peak")
        measure = audio.peak_db if standard == "peak" else audio.loudness_db
        unit = audio.NORMALIZE_STANDARDS.get(standard, audio.NORMALIZE_STANDARDS["peak"])[2]

        def work(eng, progress, stop):
            total = sum(b - s + 1 for _i, _p, s, b, _r in jobs)
            out, done = {}, 0
            for i, path, s, b, _r in jobs:
                step = (lambda k, n, d=done: progress(d + k, total)) if progress else None
                got = measure(eng, path, s, b, step, stop)
                if got is None:
                    return None
                out[i] = got
                done += b - s + 1
            return out

        def done(got):
            if got is None:
                return
            if "error" in got:
                return self._say("warning", "Normalize Audio Levels couldn't read the sound: " + got["error"])
            states = {i: r for i, _p, _s, _b, r in jobs}
            got = {i: v for i, v in got.items() if self._clip_state(i) == states[i]}   # edited meanwhile: left alone
            gains = audio.normalize_gains({i: v[0] for i, v in got.items()}, a["target"], a["mode"])
            if not gains:
                return self._say("info", "Those clips are silent: there's nothing to normalize.")

            def apply(q):
                for i, g in gains.items():
                    q.set_props([i], **audio.normalized(q.find(i)[1], g, got[i][1]))
            if self.edit(apply, "Normalize audio levels"):
                held = [i for i, g in gains.items() if g in audio.CLIP_DB]
                n = len(gains)
                self._say("info", f"Normalized {n} clip{'s' if n != 1 else ''} to {a['target']:g} {unit}"
                                  + (" (some couldn't go that far: the volume stops at +12 / -60 dB)." if held else "."))

        self.run_job("MEASURING AUDIO LEVELS", work, done)

    def detect_scene_cuts(self):
        """Resolve's Timeline > Detect Scene Cuts: the chosen video clips (each from a file) are read on a thread
        with their own engine and bladed where their picture changes shot (linked sound too). Asked again while
        reading: stop."""
        if getattr(self, "_scene_run", None) is not None:
            self._scene_run[1].set()
            return
        p = self.project
        ids = [i for i in self._chosen_clips() if p.find(i)[0].kind == "video"]
        if not ids:
            return self._say("info", "Choose the video clips to look for scene cuts in first.")
        try:
            for i in ids:
                scenecuts.check(p, i)
        except EditError as e:
            return self._say("warning", f"Detect Scene Cuts: {e}.")
        jobs = []
        for i in ids:
            c = p.find(i)[1]
            jobs.append((i, p.media[c.media].path, c.src_in, c.src_out, repr(c)))
        fps = p.fps
        stop = threading.Event()
        self._scene_gen = getattr(self, "_scene_gen", 0) + 1
        gen = self._scene_gen
        if not hasattr(self, "_scene_bridge"):
            self._scene_bridge = _SceneBridge()
            self._scene_bridge.found.connect(self._scene_found, Qt.ConnectionType.QueuedConnection)
            self._scene_bridge.progress.connect(self._scene_progress, Qt.ConnectionType.QueuedConnection)
        self._scene_jobs = {i: state for i, _p, _a, _b, state in jobs}

        def run(progress=None):
            eng = mlt.Engine(scenecuts.SIZE[0], scenecuts.SIZE[1], fps)
            try:
                out = {}
                total = sum(b - a + 1 for _i, _p, a, b, _s in jobs)
                done = 0
                for i, path, a, b, _s in jobs:
                    step = (lambda k, n, d=done: progress(d + k, total)) if progress else None
                    got = scenecuts.detect(eng, path, a, b, progress=step, stop=stop)
                    if got is None:
                        return None
                    out[i] = got
                    done += b - a + 1
                return out
            except Exception as e:                 # an engine problem: say it, never crash the window
                return {"error": str(e)}
            finally:
                eng.close()

        if self.sync:                             # tests: inline
            self._scene_run = (None, stop)
            self._scene_found(run(), gen)
            return
        th = threading.Thread(target=lambda: self._scene_bridge.found.emit(
            run(lambda k, n: self._scene_bridge.progress.emit(k, n)), gen), name="pr7ve-scenecuts", daemon=True)
        self._scene_run = (th, stop)
        self.status_left.setText("DETECTING SCENE CUTS…")
        th.start()

    def _scene_progress(self, k: int, n: int):
        if getattr(self, "_scene_run", None) is not None:
            self.status_left.setText(f"DETECTING SCENE CUTS · {100 * k // max(1, n)}% · AGAIN TO STOP")

    def _scene_found(self, got, gen: int):
        if gen != getattr(self, "_scene_gen", 0):
            return
        self._scene_run = None
        self._sync_after_scene()
        if got is None:
            return                                   # stopped
        if "error" in got:
            return self._say("warning", "Detect Scene Cuts couldn't read the clip: " + got["error"])
        p = self.project
        # a clip edited (or gone) while it was being read is left alone: its frames no longer match
        ready = {i: f for i, f in got.items() if self._clip_state(i) == self._scene_jobs.get(i)}
        made = []
        if any(ready.values()):
            self.edit(lambda q: made.extend(scenecuts.blade_at(q, i, f) for i, f in ready.items()),
                      "Detect scene cuts")
        n = sum(made)
        skipped = len(got) - len(ready)
        note = f" {skipped} clip{'s' if skipped > 1 else ''} changed while being read and {'were' if skipped > 1 else 'was'} left alone." if skipped else ""
        self._say("info", (f"Found {n} scene cut{'s' if n != 1 else ''}." if n else "No scene cuts found.") + note)

    def _sync_after_scene(self):
        self._sync()

    def _clip_state(self, clip_id: str):
        try:
            return repr(self.project.find(clip_id)[1])
        except KeyError:
            return None

    def auto_align(self):
        """Resolve's Clip > Auto Align Clips > Based on Waveform: the chosen clips (each with what's linked to it)
        slide until their sound matches the reference's (the one with a picture, else the earliest)."""
        ids = self._chosen_clips()
        if len(ids) < 2:
            return self._say("info", "Choose the clips to align first: a camera clip and the sound recorded with it.")
        p = self.project
        wanted = {p.find(i)[1].media for i in ids}
        self.player.stop()
        envs = {}
        try:
            for mid in wanted:
                m = p.media[mid]
                if m.kind == "file" and m.audio:
                    envs[mid] = self.analyser.peaks.get(mid) or build.envelope(self.engine, m.path)
        except OSError as e:
            return self._say("warning", f"PR7-VE couldn't read the sound to align by: {e}")
        moved = {}
        if self.edit(lambda q: moved.update(edits.auto_align(q, ids, envs)), "Auto align clips"):
            n = sum(1 for d in moved.values() if d)
            self._say("info", "The clips already line up." if not n else
                      f"Aligned {n} clip{'s' if n > 1 else ''} to the reference's sound.")

    def remove_silence(self, values=None):
        """Resolve 20's silence detection on the timeline: pauses in the chosen clips' sound (below the threshold for at
        least the shortest pause, less a little kept at each side) are cut out of every rippling track and the gaps
        closed, in one Undo step."""
        from . import silence
        ids = self._chosen_clips()
        p = self.project
        try:
            clips = silence.check(p, ids)
        except EditError as e:
            return self._say("info", str(e))
        if values is None:
            values = self._ask("remove_silence", {
                "threshold": settings.get_float("silence_threshold", silence.THRESHOLD_DB),
                "min": settings.get_float("silence_min", silence.MIN_SECONDS),
                "pad": settings.get_float("silence_pad", silence.PAD_SECONDS)})
            if not values:
                return None
        for k in ("threshold", "min", "pad"):
            settings.set("silence_" + k, str(values[k]))
        self.player.stop()
        envs = {}
        try:
            for c in clips:
                m = p.media[c.media]
                mid = m.parent if m.kind == "subclip" else m.id
                if mid not in envs:
                    path = p.media[mid].path
                    envs[mid] = self.analyser.peaks.get(mid) or build.envelope(self.engine, path)
        except OSError as e:
            return self._say("warning", f"PR7-VE couldn't read the sound: {e}")
        rate = p.rate
        cut = silence.spans(p, ids, envs, float(values["threshold"]),
                            max(1, int(round(float(values["min"]) * rate))), max(0, int(round(float(values["pad"]) * rate))))
        if not cut:
            return self._say("info", "There's no pause long enough to remove in the chosen clips.")
        removed = [0]
        if self.edit(lambda q: removed.__setitem__(0, silence.remove(q, ids, cut)), "Remove silence"):
            n = len(cut)
            self._say("info", f"Removed {n} pause{'s' if n > 1 else ''}, {removed[0] / rate:.1f} s in all.")
        return cut

    def audio_assistant(self, standard: str | None = None):
        """Resolve 20's Audio Assistant: the open timeline's sound clips classified (where they aren't yet), measured
        (LUFS of the part each plays) and set to their class's level for a delivery standard; music tracks duck under
        the main dialogue track (mixassist.py). One Undo step."""
        from . import mixassist
        p = self.project
        try:
            work_clips = mixassist.clips(p)
        except EditError as e:
            return self._say("info", str(e))
        if standard is None:
            standard = self._ask("audio_assistant", settings.get("assistant_standard", "youtube"))
            if not standard:
                return
        settings.set("assistant_standard", standard)
        todo = [(mid, p.media[mid].path, (p.media[mid].sub_in, p.media[mid].sub_in + p.media[mid].frames - 1)
                 if p.media[mid].kind == "subclip" else (0, p.media[mid].frames - 1))
                for mid in mixassist.unclassified(p)]
        jobs = [(c.id, m.path, c.src_in + (m.sub_in if m.kind == "subclip" else 0),
                 c.src_out + (m.sub_in if m.kind == "subclip" else 0), repr(c)) for _t, c, m in work_clips]

        def work(eng, progress, stop):
            found, loud = {}, {}
            steps = len(todo) + len(jobs)
            for k, (mid, path, (first, last)) in enumerate(todo):
                if stop.is_set():
                    return None
                prod = eng.media(path)
                prod["video_index"] = -1
                try:
                    samples = transcribe.read_sound(prod, first, last, None, stop)
                finally:
                    prod.close()
                if samples is None:
                    return None
                try:
                    found[mid] = audioclass.classify(samples)
                except EditError:
                    found[mid] = None
                if progress is not None:
                    progress((k + 1) / steps)
            for k, (cid, path, first, last, _r) in enumerate(jobs):
                got = audio.loudness_db(eng, path, first, last, None, stop)
                if got is None:
                    return None
                loud[cid] = got
                if progress is not None:
                    progress((len(todo) + k + 1) / steps)
            return found, loud

        def done(result):
            if result is None:
                return
            found, loud = result
            states = {i: r for i, _p, _a, _b, r in jobs}
            loud = {i: v for i, v in loud.items() if self._clip_state(i) == states[i]}
            n = [0, 0]

            def apply(q):
                audioclass.store(q, {k: v for k, v in found.items() if v})
                n[0], n[1] = mixassist.apply(q, loud, standard)
            self.edit(apply, "Audio Assistant")
            self.assistant_result = tuple(n)
            name = mixassist.STANDARDS[standard][0]
            text = f"Audio Assistant set {n[0]} clip{'s' if n[0] != 1 else ''} for {name}"
            text += f" and ducked {n[1]} music track{'s' if n[1] != 1 else ''} under the dialogue." if n[1] else "."
            self._say("info", text)
        self.player.stop()
        if not self.run_job("AUDIO ASSISTANT", work, done):
            self._say("info", "Another job is still running.")

    def classify_audio(self, ids=None):
        """Resolve 20's audio classification: each chosen sound file (pool) read and called dialogue, music or effects
        (audioclass.py: measured, no trained model), kept in its metadata; the pool's AUDIO TYPE column and smart bins'
        Audio Type rule show it. One Undo step; silence clears a class."""
        p = self.project
        try:
            ms = audioclass.candidates(p, ids if ids is not None else [m.id for m in self.pool.selected()])
        except EditError as e:
            return self._say("info", str(e))
        jobs = [(m.id, m.path, (m.sub_in, m.sub_in + m.frames - 1) if m.kind == "subclip" else (0, m.frames - 1))
                for m in ms]

        def work(eng, progress, stop):
            found, errors = {}, []
            for i, (mid, path, (first, last)) in enumerate(jobs):
                if stop.is_set():
                    return None
                prod = eng.media(path)
                prod["video_index"] = -1
                try:
                    samples = transcribe.read_sound(prod, first, last, None, stop)
                finally:
                    prod.close()
                if samples is None:
                    return None
                try:
                    found[mid] = audioclass.classify(samples)
                except EditError as e:
                    errors.append(f"{p.media[mid].name}: {e}")
                if progress is not None:
                    progress((i + 1) / len(jobs))
            return found, errors

        def done(result):
            if result is None:
                return
            found, errors = result
            if found:
                self.edit(lambda q: audioclass.store(q, found), "Classify audio")
            counts = {c: sum(1 for v in found.values() if v == c) for c in audioclass.CLASSES}
            parts = [f"{n} {audioclass.CLASSES[c].lower()}" for c, n in counts.items() if n]
            silent = sum(1 for v in found.values() if v is None)
            text = "Classified: " + (", ".join(parts) or "nothing") + (f"; {silent} silent" if silent else "") + "."
            if errors:
                text += " " + " ".join(errors)
            self.audio_classes = dict(found)
            self._say("info", text)
        self.player.stop()
        if not self.run_job("CLASSIFYING AUDIO", work, done):
            self._say("info", "Another job is still running.")

    def detect_beats(self):
        """Resolve 19's beat detection: the chosen music clip's beats marked on it (clip markers Beat 1, Beat 2 ...,
        amber), so cuts can be lined up with the music. Run again, it replaces its own markers."""
        from . import beats
        p = self.project
        try:
            c = beats.music_clip(p, self._chosen_clips())
        except EditError as e:
            return self._say("info", str(e))
        path, first, last = beats.file_range(p, c)
        clip_id, start, rate = c.id, c.start, p.rate

        def work(eng, progress, stop):
            prod = eng.media(path)
            prod["video_index"] = -1
            try:
                samples = transcribe.read_sound(prod, first, last, progress, stop)
            finally:
                prod.close()
            if samples is None:
                return None
            try:
                return beats.detect(samples, beats.RATE)
            except EditError as e:
                return {"error": str(e)}

        def done(result):
            if result is None:
                return
            if isinstance(result, dict):
                return self._say("warning", result["error"])
            bpm, times = result
            found = beats.frames(times, rate, start, last - first + 1)
            n = [0]
            if self.edit(lambda q: n.__setitem__(0, beats.mark(q, clip_id, found)), "Detect beats"):
                self.beats_found = (bpm, n[0])
                self._say("info", f"{n[0]} beats marked, about {bpm:.0f} beats a minute.")
        self.player.stop()
        if not self.run_job("DETECTING BEATS", work, done):
            self._say("info", "Another job is still running.")

    def fit_music(self, seconds: float | None = None):
        """Resolve 20's Music Editor: the chosen music clip made `seconds` long (asked; In to Out when both are set)
        by taking out a stretch between beats (musicedit.best_cut), the joint cross-faded. One Undo step."""
        from . import beats, musicedit
        p = self.project
        try:
            c = beats.music_clip(p, self._chosen_clips())
        except EditError as e:
            return self._say("info", str(e))
        rate = p.rate
        if seconds is None:
            a, b = self.marks
            now = (b - a + 1) / rate if a is not None and b is not None and b > a else c.frames / rate * 0.75
            seconds = self._ask("music_length", (round(min(now, c.frames / rate), 2), c.frames / rate))
            if not seconds:
                return
        target = int(round(float(seconds) * rate))
        path, first, last = beats.file_range(p, c)
        clip_id, length = c.id, c.frames

        def work(eng, progress, stop):
            prod = eng.media(path)
            prod["video_index"] = -1
            try:
                samples = transcribe.read_sound(prod, first, last, progress, stop)
            finally:
                prod.close()
            if samples is None:
                return None
            try:
                return beats.detect(samples, beats.RATE)
            except EditError as e:
                return {"error": str(e)}

        def done(result):
            if result is None:
                return
            if isinstance(result, dict):
                return self._say("warning", result["error"])
            _bpm, times = result
            found = beats.frames(times, rate, 0, length)
            try:
                cut, remove = musicedit.best_cut(found, length, target)
            except EditError as e:
                return self._say("info", str(e))
            fade = int(round(musicedit.FADE_SECONDS * rate))
            if self.edit(lambda q: musicedit.apply(q, clip_id, cut, remove, fade), "Fit music"):
                self.music_cut = (cut, remove)
                self._say("info", f"The music now runs {timecode(target, rate)}: "
                                  f"{timecode(remove, rate)} taken out on the beat.")
        self.player.stop()
        if not self.run_job("FITTING THE MUSIC", work, done):
            self._say("info", "Another job is still running.")

    def clip_color(self, color):
        ids = self._chosen_clips()
        if not ids:
            return self._say("info", "Choose the clips to colour first.")
        self.edit(lambda p: edits.set_clip_color(p, ids, color), "Clip colour")

    def swap_clip(self, direction: int):
        """Swap the chosen clip with its neighbour (its linked sound comes along). With a linked pair chosen, the
        picture is the one that swaps."""
        ids = self._chosen_clips()
        if not ids:
            return self._say("info", "Choose the clip to swap first.")
        found = [self.project.find(i) for i in ids]
        lead = next((c for t, c in found if t.kind == "video"), found[0][1])
        if self.edit(lambda p: edits.swap_clips(p, lead.id, direction), "Swap clips"):
            self.shown_tl().selected = set(ids)

    def move_track(self, up: bool):
        """Alt+Up / Alt+Down: the chosen clips one track up or down the screen, keeping their time."""
        ids = self._chosen_clips()
        if not ids:
            return self._say("info", "Choose the clips to move first.")
        if self.edit(lambda p: edits.move_track(p, ids, up), "Move clips up" if up else "Move clips down"):
            self.shown_tl().selected = set(ids)

    def delete_gaps(self):
        if self.edit(lambda p: edits.delete_gaps(p), "Delete gaps"):
            self.shown_tl().update()

    def _tl_frame(self) -> int:
        """The timeline's playhead, also while the source viewer shows."""
        return self._tl_pos if self.viewing == "source" else self.player.position

    def trim_to_playhead(self, side: str, ripple: bool):
        at, ids = self._tl_frame(), self._chosen_clips() or None
        self.edit(lambda p: edits.trim_to_playhead(p, at, side, ripple, ids),
                  ("Ripple trim " if ripple else "Trim ") + side)

    def fade_to_playhead(self, side: str):
        at, ids = self._tl_frame(), self._chosen_clips() or None
        self.edit(lambda p: edits.fade_to_playhead(p, at, side, ids),
                  "Fade in to playhead" if side == "in" else "Fade out from playhead")

    def select_from(self, forward: bool, this_track: bool):
        """Y / Ctrl+Y / Alt+Y / Ctrl+Alt+Y: choose the clips from the playhead on, or up to it. "This track" is the
        chosen clip's track, else the video destination."""
        track = None
        if this_track:
            chosen = self._chosen_clips()
            if chosen:
                track = self.project.find(chosen[0])[0].id
            else:
                dest = edits.destination(self.project, "video")
                if dest is None:
                    return self._say("info", "Choose a clip on the track first.")
                track = dest.id
        tl = self.shown_tl()
        tl.selected = set(edits.clips_from(self.project, self._tl_frame(), forward, track))
        tl.update()
        self._sync()

    def index_chosen(self, row):
        """A row of the Edit Index: the playhead to its frame, and an edit's clip (with its linked ones) chosen."""
        if self.page != "EDIT":
            self.show_page("EDIT")
        self._timeline_seek(row.frame)
        if row.clip is not None and any(c.id == row.clip for t in self.project.tracks for c in t.clips):
            ids = [row.clip]
            if self.tl.linked:
                ids = self.project.linked(ids)
            self.tl.selected = set(ids)
            self.tl.update()
            self._selection_changed()

    def flag_clips(self, color=None):
        """G / Mark > Flag Color: put a flag on the chosen clips (else the clip under the playhead), or take it off
        when they all carry it. G uses the colour picked last (the `flag_color` setting), as Resolve's Add Flag."""
        if color is None:
            color = settings.get("flag_color", flags.DEFAULT)
            if color not in flags.COLORS:
                color = flags.DEFAULT
        else:
            settings.set("flag_color", color)
        ids = self._chosen_clips()
        if not ids:
            c = edits.clip_under(self.project, self._tl_frame(), self.shown_tl().selected)
            ids = [c.id] if c else []
        if not ids:
            return self._say("info", "Choose the clips to flag first.")
        self.edit(lambda p: flags.toggle(p, ids, color), "Flag")

    def clear_flags(self, color):
        ids = self._chosen_clips()
        if not ids:
            return self._say("info", "Choose the clips whose flags to clear first.")
        self.edit(lambda p: flags.clear(p, ids, color), "Clear flags")

    def select_flagged(self, color):
        """Mark > Select Clips with Flag: choose every clip carrying that flag (None = any)."""
        ids = flags.flagged(self.project, color)
        if not ids:
            return self._say("info", f"No clip on this timeline has a {color + ' ' if color else ''}flag.")
        tl = self.shown_tl()
        tl.selected = set(ids)
        tl.update()
        self._selection_changed()

    def select_color(self, color):
        """Timeline > Select Clips with Clip Color: choose every clip with that colour (the earlier choice goes)."""
        ids = edits.clips_with_color(self.project, color)
        if not ids:
            return self._say("info", f"No clip on this timeline is {color or 'without a colour'}.")
        tl = self.shown_tl()
        tl.selected = set(ids)
        tl.update()
        self._selection_changed()

    def select_at_playhead(self):
        """Shift+V: choose the clips under the playhead (with their linked ones while linked selection is on)."""
        ids = edits.clips_at(self.project, self._tl_frame())
        if self.tl.linked:
            ids = self.project.linked(ids)
        tl = self.shown_tl()
        tl.selected = set(ids)
        tl.update()
        self._selection_changed()

    def shown_tl(self):
        """The timeline the user sees (the AUDIO page has its own view of the same tracks)."""
        return self.audio.tl if self.page == "AUDIO" else self.tl

    def clear_range(self):
        self.tl.clear_range()
        self.audio.tl.clear_range()
        if self.tl.trim_sel is not None or self.audio.tl.trim_sel is not None:     # Esc lets the edit point go too
            self.tl.trim_sel = self.audio.tl.trim_sel = None
            self.tl.update()
            self.audio.tl.update()
            self._sync()

    # ---------------------------------------------------------------- Trim Edit mode
    def trim_sel(self) -> dict | None:
        tl = self.shown_tl()
        return tl.trim_sel if trims.still_there(self.project, tl.trim_sel) else None

    def set_trim_sel(self, sel: dict | None):
        tl = self.shown_tl()
        tl.trim_sel = sel
        tl.update()
        self._sync()

    def trim_by(self, sel: dict, n: int) -> int:
        """Apply a chosen edit `n` frames to the right as one Undo step; nothing (and no Undo step) at a limit."""
        trial = type(self.project).from_dict(self.project.to_dict())       # the Undo snapshot's copy
        try:
            done = trims.apply(trial, sel, n)
        except EditError as e:
            self._say("warning", str(e))
            return 0
        if not done:
            self._say("info", "That edit can't go any further: the clip has no more frames there.")
            return 0
        self.edit(lambda p: trims.apply(p, sel, n), trims.LABELS[sel["mode"]])
        self.shown_tl().update()
        return done

    def nudge(self, n: int):
        """, and . (Shift: five frames): the chosen edit point, else the chosen clips (Resolve's nudge)."""
        sel = self.trim_sel()
        if sel is not None:
            self.trim_by(sel, n)
            return
        ids = sorted(self.shown_tl().selected)
        if not ids:
            return
        first = min(self.project.find(i)[1].start for i in ids)
        n = max(n, -first)
        if n:
            self.edit(lambda p: p.move(ids, n, 0), "Nudge")

    def extend_edit(self):
        """E: the chosen edit point to the playhead."""
        sel = self.trim_sel()
        at = None if sel is None else trims.edit_frame(self.project, sel)
        if at is None:
            self._say("info", "Choose an edit point first (Trim Edit mode, T; or V for the nearest one).")
            return
        if self.player.position != at:
            self.trim_by(sel, self.player.position - at)

    def select_nearest_edit(self):
        """V: the edit point nearest the playhead."""
        sel = trims.nearest(self.project, self.player.position)
        if sel is not None:
            self.set_trim_sel(sel)
            at = trims.edit_frame(self.project, sel)
            if at is not None:
                self.seek(at)

    # ---------------------------------------------------------------- Dynamic Trim (W)
    def toggle_dynamic_trim(self):
        """W: Resolve's Dynamic Trim mode. With an edit point chosen, J / L play from it and K applies what was
        played as the trim; without one, J / K / L play as usual."""
        self.dynamic_trim = not getattr(self, "dynamic_trim", False)
        self.acts["dynamictrim"].setChecked(self.dynamic_trim)
        self._dyn_from = None
        self._sync()

    def play_again(self):
        """Alt+L: Resolve's Play Again (from where the last playback started, the same way)."""
        if not self.player.play_again():
            self.player.play(1.0)

    def jkl(self, direction: int):
        """J (-1) / K (0) / L (1); in Dynamic Trim mode with an edit point chosen they trim it."""
        sel = self.trim_sel() if getattr(self, "dynamic_trim", False) and self.page in ("EDIT", "AUDIO") else None
        if sel is None:
            self._dyn_from = None
            if direction:
                self.player.shuttle(direction)
            else:
                self.stop()
            return
        if direction:
            if getattr(self, "_dyn_from", None) is None:           # the first J / L: from the edit point
                at = trims.edit_frame(self.project, sel)
                self.player.stop()
                if at is None:                                     # slip / slide: from the playhead
                    at = self.player.position
                self.seek(at)
                self._dyn_from = at
            self.player.shuttle(direction)
            return
        self.stop()                                                # K: what was played is the trim
        start, self._dyn_from = getattr(self, "_dyn_from", None), None
        if start is None:
            return
        n = self.player.position - start
        if n and self.trim_by(sel, n):
            at = trims.edit_frame(self.project, sel)
            if at is not None:
                self.seek(at)
        self._sync()

    def toggle_edit_side(self):
        """U at a cut: the left clip's tail, both (roll), the right clip's head."""
        sel = self.trim_sel()
        if sel is not None:
            self.set_trim_sel(trims.toggle_side(self.project, sel))

    def trim_status(self) -> str:
        sel = self.trim_sel()
        if sel is None:
            return "TRIM · CLICK AN EDGE (RIPPLE), A CUT (ROLL), A CLIP (SLIP) OR ITS NAME (SLIDE) · CTRL+CLICK FOR MORE"
        what = {"ripple": "RIPPLE " + ("HEAD" if sel.get("edge") == "in" else "TAIL"), "roll": "ROLL",
                "slip": "SLIP", "slide": "SLIDE", "multi": f"{len(trims.parts(sel))} EDIT POINTS"}[sel["mode"]]
        return f"{what} · NUDGE , . · SHIFT ×5 · E EXTEND · U SIDE · ESC"

    def delete(self, ripple: bool):
        if self.pool.view.hasFocus() and self.pool.selected():          # Delete in the media pool: Remove Clips
            self.remove_media()
            return
        if self.shown_tl() is self.tl and self.tl.tr_selected is not None:     # the chosen transition
            cid, self.tl.tr_selected = self.tl.tr_selected, None
            self.edit(lambda p: p.remove_transition(cid), "Delete transition")
            return
        rng = self.shown_tl().range
        if rng is not None:                            # RANGE: empty it (Backspace) or take the time out (Delete)
            a, b, ids = rng
            self.clear_range()
            if ripple:
                self.edit(lambda p: p.delete_range(a, b, ids), "Delete time")
            else:
                self.edit(lambda p: p.lift_range(a, b, ids), "Delete range")
            return
        if self.shown_tl() is self.tl and self.tl.gap is not None and not self.tl.selected:
            gap, self.tl.gap = self.tl.gap, None         # a chosen gap: Backspace and Delete both close it (Resolve)
            self.edit(lambda p: edits.close_gap(p, *gap), "Delete gap")
            return
        ids = sorted(self.tl.selected)
        if ids:
            self.tl.selected.clear()
            self.edit(lambda p: p.delete(ids, ripple), "Ripple delete" if ripple else "Delete")
            return
        a, b = self.marks
        if a is not None and b is not None and b >= a and self.viewing == "timeline":
            # Resolve: nothing chosen, the timeline's In and Out set: Delete (Backspace) leaves a gap (Lift), Ripple
            # Delete (Delete) takes the time out (Extract), on the tracks that ripple
            tracks = self.project.ripple_ids()
            self.marks = [None, None]
            if ripple:
                self.edit(lambda p: p.delete_range(a, b + 1, tracks), "Extract")
                self._timeline_seek(a)
            else:
                self.edit(lambda p: p.lift_range(a, b + 1, tracks), "Lift")
            self._sync()

    # ================================================================ the clipboard and the edit keys (edits.py)
    def find_in_pool(self):
        """Resolve's Find in Media Pool (Alt+F): the chosen clips' media (else the clip under the playhead's) chosen
        in the media pool, in their bin. Titles, captions and generators have no pool item."""
        clips = [self.project.find(i)[1] for i in self._chosen_clips()]
        if not clips:
            c = edits.clip_under(self.project, self._tl_frame(), self.shown_tl().selected)
            clips = [c] if c is not None else []
        if not clips:
            self._say("info", "Choose a clip on the timeline, or move the playhead onto one.")
            return
        if not self.pool.reveal([c.media for c in clips]):
            self._say("info", "That clip has no item in the media pool (titles, captions and generators don't).")
            return
        self.show_left("MEDIA POOL")

    def find_in_timeline(self, media_ids) -> list:
        """The media pool's Find in Timeline: every clip of the open timeline that uses the chosen media (a file's
        subclips count) becomes the timeline's choice, and the playhead goes to the next one after it (from the start
        again past the last). Returns the clip ids, in timeline order."""
        p = self.project
        wanted = set(media_ids)
        wanted |= {m.id for m in p.media.values() if getattr(m, "parent", "") in wanted}
        found = sorted(((c.start, t.id, c.id) for t in p.tracks for c in t.clips if c.media in wanted),
                       key=lambda x: (x[0], [t.id for t in p.tracks].index(x[1])))
        if not found:
            self._say("info", "The open timeline doesn't use that clip.")
            return []
        if self.page not in ("EDIT", "CUT"):
            self.show_page("EDIT")
        tl = self.shown_tl()
        tl.selected = {cid for _s, _t, cid in found}
        at = self._tl_frame()
        nxt = next((s for s, _t, _c in found if s > at), found[0][0])
        self._timeline_seek(nxt)
        tl.update()
        self._sync()
        self.status_left.setText(f"{len(found)} {'USE' if len(found) == 1 else 'USES'} IN THIS TIMELINE")
        return [cid for _s, _t, cid in found]

    def sync_bin(self) -> list:
        """Resolve's Sync Bin: the other files rolling at the moment under the timeline's playhead (by source
        timecode, syncbin.matches) chosen in the media pool, and the first opened in the source viewer on that same
        moment. Returns the matches."""
        try:
            found = syncbin.matches(self.project, self._tl_frame(), self.shown_tl().selected)
        except EditError as e:
            self._say("info", str(e))
            return []
        if not found:
            self._say("info", "No other file in the media pool was recording at this moment (by source timecode).")
            return []
        self.pool.reveal([i for i, _ in found])
        self.show_left("MEDIA POOL")
        first, at = found[0]
        if self.load_source(first):
            self.source["pos"] = at
            if self.viewing == "source":
                self.player.seek(at)
        return found

    def _chosen_clips(self) -> list[str]:
        """The clips chosen on the timeline the user sees, with their linked ones while linked selection is on."""
        sel = self.shown_tl().selected
        return sorted(self.project.linked(sel) if self.tl.linked else sel)

    def copy(self):
        """Ctrl+C: the selected clips (with their linked ones); on the COLOR page the grade."""
        if self.page == "COLOR":
            self.color.copy_grade()
            return
        ids = self._chosen_clips()
        if ids:
            self.clipboard = edits.copy_clips(self.project, ids)
            self._sync()

    def cut(self, ripple: bool = False):
        """Ctrl+X: copy, then delete (leaving the gap); Ctrl+Shift+X closes it (Resolve's Ripple Cut)."""
        ids = self._chosen_clips()
        if self.page == "COLOR" or not ids:
            return
        self.clipboard = edits.copy_clips(self.project, ids)
        self.shown_tl().selected = set(ids)
        self.tl.selected = set(ids)
        self.delete(ripple)

    def paste(self, insert: bool = False):
        """Ctrl+V: the copied clips at the playhead, over what's there; Ctrl+Shift+V pushes it later. The playhead
        moves to the end of what was pasted (Resolve's)."""
        if self.page == "COLOR":
            if not insert:
                self.color.paste_grade()
            return
        if not self.clipboard:
            self._say("info", "Copy clips first (Ctrl+C).")
            return
        at, made = self.player.position, []
        if self.edit(lambda p: made.extend(edits.paste(p, self.clipboard, at, insert)),
                     "Paste insert" if insert else "Paste"):
            self.tl.selected = set(made)
            self.seek(at + self.clipboard.length)
            self._selection_changed()

    def paste_attributes(self):
        """Alt+V: chosen settings of the copied clip onto the selected clips."""
        ids = self._chosen_clips()
        if not self.clipboard or not ids:
            self._say("info", "Copy a clip (Ctrl+C), select the clips to change, then Paste Attributes (Alt+V).")
            return
        first = self.clipboard.first("video") or self.clipboard.first("audio")
        info = {"name": self.clip_name(first) if first.media in self.project.media else "the copied clip", "video": self.clipboard.first("video") is not None,
                "audio": self.clipboard.first("audio") is not None}
        answer = self._ask("paste_attributes", info)
        if not answer or not answer[0]:
            return
        groups, stretch = answer
        self.edit(lambda p: edits.paste_attributes(p, self.clipboard, ids, groups, stretch), "Paste attributes")

    def remove_attributes(self):
        """Edit > Remove Attributes: chosen settings of the chosen clips back to their standard values."""
        ids = self._chosen_clips()
        if not ids:
            return self._say("info", "Choose the clips whose attributes to remove first.")
        kinds = {self.project.find(i)[0].kind for i in ids}
        n = len(ids)
        info = {"name": f"{n} clip{'s' if n != 1 else ''} chosen", "video": "video" in kinds, "audio": "audio" in kinds,
                "remove": True}
        answer = self._ask("remove_attributes", info)
        if not answer or not answer[0]:
            return
        self.edit(lambda p: edits.remove_attributes(p, ids, answer[0]), "Remove attributes")

    EDIT_KEYS = {"insert": (edits.insert, "Insert"), "overwrite": (edits.overwrite, "Overwrite"),
                 "replace": (edits.replace, "Replace"), "top": (edits.place_on_top, "Place on top"),
                 "ripple": (edits.ripple_overwrite, "Ripple Overwrite"), "fit": (edits.fit_to_fill, "Fit to Fill"),
                 "closeup": (edits.close_up, "Close Up"), "source": (edits.source_overwrite, "Source Overwrite")}

    def project_notes(self, text=None) -> bool:
        """Resolve's File > Project Notes: free text saved with the project (shown in the Project Manager too). One
        Undo step; True when the notes changed."""
        if text is None:
            text = self._ask("project_notes", self.project.notes)
            if text is None:
                return False
        text = str(text).replace("\r\n", "\n").rstrip()
        if text == self.project.notes:
            return False
        return bool(self.edit(lambda p: setattr(p, "notes", text), "Project notes"))

    def viewer_edit(self, how: str, from_source: bool):
        """Resolve's edit overlay: a clip dropped on one of the timeline viewer's zones. From the source viewer it's the
        source and its marks; from the media pool its chosen clips (the source viewer left alone)."""
        if how == "append":
            return self.append_selected(pool_only=not from_source)
        self.edit_key(how, pool_only=not from_source)

    def _overlay_wanted(self) -> bool:
        return self.page in ("EDIT", "CUT") and (self.dual_viewer or self.viewing == "timeline")

    def edit_key(self, how: str, pool_only: bool = False):
        """F9 / F10 / F11 / F12 with the media pool's chosen clip (Resolve's edit keys): at the playhead, or by the
        timeline's In / Out (In = where, In and Out = how long). Afterwards the playhead goes to the end of the edit and
        the marks are cleared."""
        source = (None, None)
        if self.source is not None and not pool_only:     # the source viewer's clip and its In / Out (Resolve's)
            picked = self._source_pick()
            if picked is None:
                return
            chosen_id, source = picked
        else:
            chosen = self.pool.selected()
            if not chosen:
                self._say("info", "Choose a clip in the media pool (double-click it for the source viewer) first.")
                return
            chosen_id = chosen[0].id
            chosen_id, source = subclips.resolve(self.project, chosen_id)
        mid = self.take_power(chosen_id)
        if mid is None:
            return
        m = self.project.media[mid]
        fn, label = self.EDIT_KEYS[how]
        at = self._tl_pos if self.viewing == "source" else self.player.position
        marks, made = tuple(self.marks), []
        amarks = (None, None)
        if (self.source is not None and not pool_only and self.source.get("tape") is None
                and how in self.SPLIT_KEYS):
            amarks = tuple(self.source.get("amarks") or (None, None))
        if how == "replace":
            s_in = source[0] or 0
            job = lambda p: made.extend(fn(p, m.id, at, s_in))           # noqa: E731
        else:
            def job(p):
                made.extend(fn(p, m.id, at, marks, source))
                edits.split_sound(p, made, amarks)
        if not self.edit(job, label):
            return
        self.tl.selected = set(made)
        if how != "replace":
            self.marks = [None, None]
            end = max(self.project.find(i)[1].end for i in made)
            if self.viewing == "source":                  # the viewer stays on the source; the timeline's playhead moves
                self._tl_pos = end
                self.tl.playhead = end
                self.tl.update()
                if self.dual_viewer:
                    self._timeline_still()
            else:
                self.seek(end)
        self._selection_changed()

    def split(self):
        """Cut at the playhead: the selected clips (and their linked ones), else every unlocked track."""
        at = self.player.position
        tracks = None
        if self.tl.selected:
            ids = self.project.linked(self.tl.selected) if self.tl.linked else self.tl.selected
            tracks = {self.project.find(i)[0].id for i in ids}
        self.edit(lambda p: p.blade(at, tracks), "Split")

    def join_clip(self):
        """Resolve's Join Clip (Alt+\\): put back the through edits at the playhead, on the chosen clips' tracks
        (with their linked ones), else on every unlocked track."""
        at = self._tl_frame()
        tracks = None
        if self.tl.selected:
            ids = self.project.linked(self.tl.selected) if self.tl.linked else self.tl.selected
            tracks = {self.project.find(i)[0].id for i in ids}
        self.edit(lambda p: edits.join_at(p, at, tracks), "Join clip")

    # ================================================================ transitions
    def _cut_clips(self, ids, kinds) -> list[str]:
        """Of `ids`, the clips on `kinds` tracks that have a clip right before them (a cut to put a transition on)."""
        out = []
        for i in ids:
            t, c = self.project.find(i)
            if t.kind in kinds and not t.locked and any(x.end == c.start for x in t.clips):
                out.append(i)
        return sorted(out)

    def add_transition(self, which: str = "both", kind: str | None = None):
        """Resolve's Ctrl+T (video and audio) / Alt+T (video only) / Shift+T (audio only): the standard transition,
        one second, into each selected clip (with its linked one for Ctrl+T), else on the cut nearest the playhead. A
        tile double-clicked in the Effects library (`kind`) goes on in the same way, on tracks of its kind."""
        p = self.project
        kinds = {"both": ("video", "audio"), "video": ("video",), "audio": ("audio",)}[which]
        if kind is not None:
            kinds = ("audio",) if kind in transitions.AUDIO_KINDS else ("video",)
        sel = set(self.tl.selected) | ({self.tl.tr_selected} if self.tl.tr_selected else set())
        if sel and len(kinds) == 2:
            sel = set(p.linked(sel))
        targets = self._cut_clips(sel, kinds)
        if not targets:
            cuts = [(abs(c.start - self.player.position), c.id) for t in p.tracks if t.kind in kinds
                    for c in t.clips if any(x.end == c.start for x in t.clips) and not t.locked]
            if not cuts:
                self._say("warning", "There's no cut between two clips to put a transition on.")
                return
            near = min(cuts)[1]
            targets = self._cut_clips(p.linked([near]), kinds) if len(kinds) == 2 else [near]
        length = int(round(p.rate))
        made = []

        def put(p):
            for i in targets:
                k = kind or self.standard[p.find(i)[0].kind]
                made.append((i, p.set_transition(i, length, **{**transitions.DEFAULTS, "tr_kind": k})))
        if not self.edit(put, "Add transition"):
            return
        if made and not any(n for _i, n in made):
            self._say("warning", "The clips have no spare frames past the cut for a transition (handles). Trim them "
                                 "shorter first.")
            return
        shown = [i for i, n in made if n]
        if shown:
            self.choose_transition(shown[0])

    def choose_transition(self, clip_id: str | None):
        """Make the transition into this clip the chosen one (the inspector shows it)."""
        self.tl.tr_selected = clip_id
        if clip_id is not None:
            self.tl.selected.clear()
        self.tl.update()
        self._selection_changed()

    def chosen_transition(self):
        """(track, clip) of the chosen transition, or None (also when it has gone)."""
        cid = self.tl.tr_selected
        if cid is None:
            return None
        try:
            t, c = self.project.find(cid)
        except KeyError:
            t = c = None
        if c is None or not self.project.dissolve_frames(t, c):
            self.tl.tr_selected = None
            return None
        return t, c

    def drop_transition(self, clip_id: str, kind: str):
        """A transition tile dropped on a cut: that kind there (a transition already there keeps its length)."""
        t, c = self.project.find(clip_id)
        frames = self.project.dissolve_frames(t, c) or int(round(self.project.rate))
        made = []
        if not self.edit(lambda p: made.append(p.set_transition(clip_id, frames, **{**transitions.DEFAULTS,
                                                                                     "tr_kind": kind})),
                         "Add transition"):
            return
        if not made[0]:
            self._say("warning", "The clips have no spare frames past the cut for a transition (handles). Trim them "
                                 "shorter first.")
            return
        self.choose_transition(clip_id)

    def set_transition(self, frames: int | None = None, **opts):
        """The chosen transition's length and / or settings (the inspector's TRANSITION section)."""
        chosen = self.chosen_transition()
        if chosen is None:
            return
        cid = chosen[1].id
        self.edit(lambda p: p.set_transition(cid, frames, **opts), "Transition")

    def _pick_transition_colour(self):
        chosen = self.chosen_transition()
        if chosen is None:
            return
        colour = self._ask("colour", chosen[1].get("tr_color"))
        if colour:
            self.set_transition(tr_color=str(colour).upper())

    def transition_menu(self, clip_id: str, where):
        """Right-click on a transition: Resolve's menu."""
        t, c = self.project.find(clip_id)
        audio = t.kind == "audio"
        kind = transitions.kind_of(c, audio)
        info = {"kind": kind, "audio": audio, "align": c.get("tr_align"), "standard": self.standard[t.kind] == kind,
                "paste": self.tr_clipboard is not None and self.tr_clipboard[0] == t.kind, "where": where,
                "frames": self.project.dissolve_frames(t, c)}
        choice = self._ask("transition_menu", info)
        if not choice:
            return
        if choice == "duration":
            n = self._ask("transition_duration", info["frames"])
            if n:
                self.edit(lambda p: p.set_transition(clip_id, int(n)), "Transition length")
        elif isinstance(choice, tuple) and choice[0] == "align":
            self.edit(lambda p: p.set_transition(clip_id, align=choice[1]), "Transition alignment")
        elif choice == "standard":
            self.standard[t.kind] = kind
            settings.set("standard_audio_transition" if audio else "standard_transition", kind)
            self.effects.set_standard(self.standard["video"], self.standard["audio"])
            self._say("info", f"{transitions.name(kind)} is now the standard transition.")
        elif choice == "copy":
            self.tr_clipboard = (t.kind, {k: c.get(k) for k in transitions.DEFAULTS}, info["frames"])
        elif choice == "paste" and info["paste"]:
            _k, opts, n = self.tr_clipboard
            self.edit(lambda p: p.set_transition(clip_id, n, **opts), "Paste transition")
        elif choice == "delete":
            self.tl.tr_selected = None
            self.edit(lambda p: p.remove_transition(clip_id), "Delete transition")

    def _transition_info(self):
        """The inspector's TRANSITION section for the chosen transition."""
        chosen = self.chosen_transition()
        if chosen is None:
            return
        t, c = chosen
        a = next(x for x in t.clips if x.end == c.start)
        self.inspector.show_transition({
            "audio": t.kind == "audio", "kind": transitions.kind_of(c, t.kind == "audio"),
            "frames": self.project.dissolve_frames(t, c), "align": c.get("tr_align"), "ease": c.get("tr_ease"),
            "angle": c.get("tr_angle"), "feather": c.get("tr_feather"), "color": c.get("tr_color"),
            "reverse": c.get("tr_reverse"), "rate": self.project.rate,
            "between": f"{self.clip_name(a)} → {self.clip_name(c)}"})
        self.insp_name.setText(transitions.name(transitions.kind_of(c, t.kind == "audio")).upper())

    def transition_status(self):
        """(left, right, viewer) status texts while a transition is chosen, else None."""
        chosen = self.chosen_transition()
        if chosen is None:
            return None
        t, c = chosen
        name = transitions.name(transitions.kind_of(c, t.kind == "audio")).upper()
        secs = f"{self.project.dissolve_frames(t, c) / self.project.rate:.1f} S"
        align = transitions.ALIGN_NAMES[c.get("tr_align")].upper()
        return (f"{name} {secs}", "CTRL+T STANDARD TRANSITION · ALT+T VIDEO ONLY · SHIFT+T AUDIO ONLY",
                f"{name} · {secs} · {align}")

    # ================================================================ markers (markers.py)
    def add_marker(self, modify: bool = False):
        """M: a marker at the playhead in the last colour used; M on a marker opens it (Resolve's). With clips chosen
        under the playhead the marker goes on those clips (clip markers travel with the clip), else on the timeline.
        Ctrl+M (`modify`) opens the new marker's dialog at once; cancelling it takes the marker away again."""
        at = self.player.position
        if self.viewing == "source" and self.source is not None:   # the source viewer marks the file itself
            return self.add_source_marker(at, modify)
        under = [i for i in self._chosen_clips()
                 if (f := self.project.find(i)) is not None and f[1].start <= at < f[1].end]
        if self.viewing == "timeline" and under:
            marked = next((i for i in under if clipmarkers.at(self.project.find(i)[1], at) is not None), None)
            if marked is not None:
                self.edit_clip_marker(marked, at)
                return
            colour = settings.get("marker_color", markers.DEFAULT_COLOR)
            if self.edit(lambda p: clipmarkers.add(p, under, at, color=colour), "Add clip marker") and modify:
                self.edit_clip_marker(under[0], at, fresh=True)
            return
        if at in self.project.markers:
            self.edit_marker(at)
            return
        colour = settings.get("marker_color", markers.DEFAULT_COLOR)
        if self.edit(lambda p: markers.add(p, at, color=colour), "Add marker") and modify:
            self.edit_marker(at, fresh=True)

    def edit_marker(self, frame: int, fresh: bool = False):
        """The marker dialog. `fresh` = the marker was just added (Ctrl+M): Cancel or Delete undoes the add."""
        m = markers.of(self.project, frame)
        if m is None:
            return
        self.seek(frame)
        answer = self._ask("marker", {"marker": m, "where": starttc.at(self.project, frame),
                                      "rate": self.project.rate})
        if fresh and (not answer or answer == "delete"):
            self.undo()
        elif answer == "delete":
            self.edit(lambda p: markers.delete(p, frame), "Delete marker")
        elif answer:
            settings.set("marker_color", answer["color"])
            self.edit(lambda p: markers.update(p, frame, **answer), "Marker")

    def add_source_marker(self, frame: int, modify: bool = False):
        """M in the source viewer (Resolve's source clip marker): on the media pool file shown, at its frame; M on one
        opens it. Clips edited in from the file afterwards carry the markers inside their range."""
        from . import srcmarkers
        mid = self.source.get("media") if self.source else None
        if self.source.get("tape") is not None or mid not in self.project.media:
            self._say("info", "Import the file into the media pool to mark it (or mark the clip on the timeline).")
            return
        if srcmarkers.at(self.project.media[mid], frame) is not None:
            self.edit_source_marker(mid, frame)
            return
        colour = settings.get("marker_color", markers.DEFAULT_COLOR)
        if self.edit(lambda p: srcmarkers.add(p, mid, frame, color=colour), "Add source marker") and modify:
            self.edit_source_marker(mid, frame, fresh=True)
        self._sync()

    def edit_source_marker(self, media_id: str, frame: int, fresh: bool = False):
        from . import srcmarkers
        m = srcmarkers.at(self.project.media[media_id], frame)
        if m is None:
            return
        answer = self._ask("marker", {"marker": m, "where": timecode(frame, self.project.rate),
                                      "rate": self.project.rate, "clip": True})
        if fresh and (not answer or answer == "delete"):
            self.undo()
        elif answer == "delete":
            self.edit(lambda p: srcmarkers.delete(p, media_id, frame), "Delete source marker")
        elif answer:
            settings.set("marker_color", answer["color"])
            self.edit(lambda p: srcmarkers.update(p, media_id, frame, **answer), "Source marker")
        self._sync()

    def edit_clip_marker(self, clip_id: str, frame: int, fresh: bool = False):
        """The marker dialog for a clip marker (the same as a timeline marker's); delete removes it from the clip."""
        found = self.project.find(clip_id)
        m = None if found is None else clipmarkers.at(found[1], frame)
        if m is None:
            return
        self.seek(frame)
        answer = self._ask("marker", {"marker": m, "where": starttc.at(self.project, frame),
                                      "rate": self.project.rate, "clip": True})
        if fresh and (not answer or answer == "delete"):
            self.undo()
        elif answer == "delete":
            self.edit(lambda p: clipmarkers.delete(p, clip_id, frame), "Delete clip marker")
        elif answer:
            settings.set("marker_color", answer["color"])
            self.edit(lambda p: clipmarkers.update(p, clip_id, frame, **answer), "Clip marker")

    def marker_menu(self, frame: int, where=None):
        m = markers.of(self.project, frame)
        if m is None:
            return
        choice = self._ask("marker_menu", {"frame": frame, "marker": m, "where": where})
        if choice == "edit":
            self.edit_marker(frame)
        elif isinstance(choice, tuple) and choice[0] == "color":
            settings.set("marker_color", choice[1])
            self.edit(lambda p: markers.update(p, frame, color=choice[1]), "Marker colour")
        elif choice == "delete":
            self.edit(lambda p: markers.delete(p, frame), "Delete marker")
        elif choice == "delete_all":
            self.delete_all_markers()

    def jump_marker(self, direction: int):
        """Shift+Up / Shift+Down: the previous / next marker, timeline or clip marker."""
        here = self.player.position
        frames = sorted(set(self.project.markers) | set(clipmarkers.all_frames(self.project)))
        if self.viewing == "source" and self.source is not None:   # the source viewer: the file's own markers
            from . import srcmarkers
            m = self.project.media.get(self.source.get("media"))
            frames = [d["frame"] for d in srcmarkers.of(m)] if m is not None and not self.source.get("tape") else []
        f = next((x for x in frames if x > here), None) if direction > 0 else \
            next((x for x in reversed(frames) if x < here), None)
        if f is not None:
            self.seek(f)

    def delete_marker(self):
        f = markers.at_or_over(self.project, self.player.position)
        if f is not None:
            self.edit(lambda p: markers.delete(p, f), "Delete marker")

    def delete_all_markers(self):
        if self.project.markers and self._ask("delete_markers", len(self.project.markers)):
            self.edit(markers.clear, "Delete all markers")

    def export_markers(self, kind: str):
        """File > Export Markers: YouTube chapters (a description's "0:00 Intro" lines) or Resolve's Edit Index CSV."""
        if not self.project.markers:
            self._say("info", "There are no markers on the timeline (M adds one).")
            return
        path = self._ask("markers_path", kind)
        if not path:
            return
        path = Path(path)
        try:
            if kind == "youtube":
                path.write_text(markers.chapters(self.project), encoding="utf-8", newline="\r\n")
            elif kind == "edl":
                path.write_text(markeredl.export(self.project, self._timeline_name()), encoding="utf-8",
                                newline="\r\n")
            else:
                path.write_bytes(markers.index_csv(self.project, timecode).encode("utf-8-sig"))
        except OSError as e:
            self._say("error", f"PR7-VE couldn't write {path.name}: {e}")
            return
        problems = markers.chapter_problems(self.project) if kind == "youtube" else []
        if problems:
            self._say("warning", f"{path.name} is written. " + " ".join(problems))

    def import_markers_edl(self, path: str | None = None):
        """Resolve's Import > Timeline Markers from EDL: each event's |C: |M: |D: comment becomes a marker."""
        path = path or self._ask("markers_edl_open", None)
        if not path:
            return
        try:
            text = Path(path).read_text(encoding="utf-8-sig", errors="replace")
            found = markeredl.parse(text, self.project)
        except (OSError, EditError) as e:
            return self._say("info", f"PR7-VE couldn't read markers from {Path(path).name}: {e}")
        n = []
        if self.edit(lambda p: n.append(markeredl.import_into(p, found)), "Import markers"):
            self._say("info", f"{n[0]} marker{'s' if n[0] != 1 else ''} imported from {Path(path).name}.")

    def export_metadata(self, path: str | None = None):
        """Resolve's Export > Metadata From > Media Pool Clips: the chosen clips' metadata (every file's when none is
        chosen) as a CSV (metacsv.py)."""
        ids = [i for i in self.pool.selected() if i in self.project.media] or list(self.project.media)
        path = path or self._ask("metadata_csv_save", self.project.name + " - metadata.csv")
        if not path:
            return
        try:
            metacsv.write(self.project, ids, path)
        except (OSError, EditError) as e:
            return self._say("warning", f"PR7-VE couldn't write the metadata: {e}")
        self._say("info", f"Metadata written to {Path(path).name}.")

    def import_metadata(self, path: str | None = None):
        """Resolve's Import > Metadata To > Media Pool: a CSV's rows matched to the project's files by name (and
        folder); one Undo step; says which rows matched no clip."""
        path = path or self._ask("metadata_csv_open")
        if not path:
            return
        try:
            raw = Path(path).read_bytes()
            try:
                data = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                data = raw.decode("cp1252", errors="replace")
            rows = metacsv.parse(data)
        except (OSError, EditError) as e:
            return self._say("warning", f"PR7-VE couldn't read metadata from {Path(path).name}: {e}")
        result = []
        if not self.edit(lambda p: result.append(metacsv.apply(p, rows)), "Import metadata"):
            return
        changed, missing = result[0]
        self.pool.set_project(self.project)
        text = f"Metadata imported for {changed} clip{'s' if changed != 1 else ''}."
        if missing:
            text += "\nNo clip matched: " + ", ".join(missing[:10]) + (" ..." if len(missing) > 10 else "")
        self._say("info", text)

    def _pool_sized(self, size: str):
        """The View menu's thumbnail sizes follow the pool (a menu pick or Ctrl+wheel)."""
        for s in POOL_SIZES:
            self.acts[f"poolthumb_{s}"].setChecked(s == size)

    def _layout_moved(self, *_):
        """A panel border dragged: remembered (Resolve keeps the layout between sessions)."""
        settings.set("edit_layout", uilayout.dump(self.edit_top.sizes(), self.edit_main.sizes()))

    def reset_layout(self):
        """Workspace > Reset UI Layout: the panels back at their default sizes, the saved layout forgotten."""
        top, main = self.edit_top, self.edit_main
        top.setSizes(uilayout.default_top(sum(top.sizes()) or top.width()))
        main.setSizes(uilayout.default_main(sum(main.sizes()) or main.height()))
        settings.set("edit_layout", "")

    def _fill_layouts(self) -> list:
        """Workspace > Layout Presets (Resolve's): Save Layout as Preset…, then each preset to load, then a Delete
        submenu. Returns the load actions (tests)."""
        menu = self.layout_menu
        menu.clear()
        menu.addAction("Save Layout as Preset…", self.save_layout_preset)
        menu.addSeparator()
        made = []
        found = uilayout.presets(settings.get("layout_presets", ""))
        for name in found:
            a = menu.addAction(name)
            a.triggered.connect(lambda _=False, x=name: self.load_layout_preset(x))
            made.append(a)
        if found:
            menu.addSeparator()
            gone = menu.addMenu("Delete Preset")
            for name in found:
                gone.addAction(name, lambda x=name: self.delete_layout_preset(x))
        else:
            none = menu.addAction("No saved layouts")
            none.setEnabled(False)
        return made

    def save_layout_preset(self, name: str | None = None):
        """The panels' sizes now, saved under a name (a name already used is replaced)."""
        if name is None:
            name = self._ask("layout_name", "")
            if name is None:
                return
        problem = uilayout.name_problem(name)
        if problem:
            return self._say("info", problem)
        settings.set("layout_presets", uilayout.save_preset(settings.get("layout_presets", ""), name,
                                                            self.edit_top.sizes(), self.edit_main.sizes()))

    def load_layout_preset(self, name: str):
        lay = uilayout.presets(settings.get("layout_presets", "")).get(name)
        if lay is None:
            return self._say("info", f"There's no saved layout called {name}.")
        self.edit_top.setSizes(lay["top"])
        self.edit_main.setSizes(lay["main"])
        self._layout_moved()

    def delete_layout_preset(self, name: str):
        settings.set("layout_presets", uilayout.delete_preset(settings.get("layout_presets", ""), name))

    # ================================================================ timelines (timelines.py)
    def pool_open(self, media_id: str):
        """A double-click in the media pool (Resolve's): a file goes into the source viewer, a timeline opens, a
        compound clip goes at the timeline's end. A subclip opens as its file with its In / Out set."""
        m = self.project.media.get(media_id)
        if subclips.is_subclip(m):
            parent, (a, b) = subclips.resolve(self.project, media_id)
            if parent in self.project.media and self.load_source(parent):
                self.source["marks"] = [a, b]
                self.source["pos"] = a
                self.player.seek(a)
                self._sync()
            elif parent not in self.project.media:
                self._say("warning", f"The file {m.name} was made from isn't in the project any more.")
            return
        if self.load_source(media_id):
            return
        media_id = self.take_power(media_id)
        if media_id is None:
            return
        if self.project.media[media_id].kind == timelines.KIND:
            self.open_timeline(media_id)
        else:
            self.append_media(media_id)

    def _chosen_timeline(self):
        """The timeline chosen in the media pool, else the open one."""
        chosen = [m for m in self.pool.selected() if m.kind == timelines.KIND]
        return chosen[0] if chosen else timelines.current(self.project)

    def _timeline_changed(self, at):
        self._entered()
        self.seek(at or 0)

    def new_timeline(self):
        """File > New Timeline (Ctrl+N): an empty timeline, named, opened."""
        name = self._ask("timeline_name", timelines._new_name(self.project))
        if name is None:
            return
        at = self.player.position
        if self.edit(lambda p: timelines.new(p, str(name), at), "New timeline"):
            self._timeline_changed(0)

    def timeline_from_clips(self, media_ids: list[str]):
        """The media pool's Create New Timeline Using Selected Clips (Resolve's): the chosen clips end to end in the
        order the pool shows them (a subclip by its own In / Out), in a new timeline that opens; one Undo step."""
        shown = {m.id: n for n, m in enumerate(self.pool._shown())}
        ids = sorted(media_ids, key=lambda i: shown.get(i, len(shown)))
        name = self._ask("timeline_name", timelines._new_name(self.project))
        if name is None:
            return
        at = self.player.position
        items = [subclips.resolve(self.project, i) for i in ids]
        if self.edit(lambda p: timelines.from_clips(p, items, str(name), at), "New timeline from clips"):
            self._timeline_changed(0)

    def script_timeline(self, script: str | None = None):
        """Resolve 20's IntelliScript: a script (typed or pasted) matched against the transcribed clips and built into
        a new timeline in the script's order (intelliscript.py): the best take of each line on V1 / A1, other takes
        above it switched off. Lines nobody says are listed. One Undo step."""
        from . import intelliscript
        p = self.project
        if not p.transcripts:
            return self._say("info", "Transcribe the clips first (media pool > Audio Transcription): IntelliScript "
                                     "matches the script against what they say.")
        if script is None:
            script = self._ask("intelliscript", "")
            if not script:
                return
        try:
            intelliscript.plan(Project.from_dict(p.to_dict()), script)
        except EditError as e:
            return self._say("info", str(e))
        at = self.player.position
        got = []
        if self.edit(lambda q: got.append(intelliscript.build(q, script, timelines._new_name(q), at)),
                     "Timeline from script"):
            self._timeline_changed(0)
            missing = got[0][1]
            n = len(intelliscript.lines(script)) - len(missing)
            text = f"{n} line{'s' if n != 1 else ''} of the script placed."
            if missing:
                text += f" Not found ({len(missing)}): " + " / ".join(missing[:4]) + ("…" if len(missing) > 4 else "")
            self._say("info", text)

    def open_timeline(self, media_id: str):
        at = self.player.position
        if media_id == self.project.timeline and not self.project.stack:
            return
        back = []
        if self.edit(lambda p: back.append(timelines.switch(p, media_id, at)), "Open timeline"):
            self._timeline_changed(back[0])

    # ---------------------------------------------------------------- stacked timelines (the tabs)
    def set_stacked(self, on: bool):
        self.stacked = bool(on)
        settings.set("stacked_timelines", "1" if self.stacked else "0")
        self.acts["stacked"].setChecked(self.stacked)
        self.tl_tabs.setVisible(self.stacked)
        self._sync_tabs()

    def _sync_tabs(self):
        """Keep the tabs in step with the project: deleted timelines lose their tab, the open one always has one,
        and a renamed one shows its new name."""
        p = self.project
        ids = {m.id for m in timelines.all_of(p)}
        self.open_tabs = [mid for mid in self.open_tabs if mid in ids]
        if p.timeline not in self.open_tabs:
            self.open_tabs.append(p.timeline)
        if self.stacked:
            self.tl_tabs.show_tabs([(mid, p.media[mid].name) for mid in self.open_tabs], p.timeline)

    def add_timeline_tab(self):
        """+: a timeline that has no tab yet, opened in a new one."""
        p = self.project
        offer = [(m.id, m.name) for m in timelines.all_of(p) if m.id not in self.open_tabs]
        if not offer:
            self._say("info", "Every timeline in the project already has a tab. File > New Timeline makes another.")
            return
        mid = self._ask("timeline_tab", offer)
        if mid:
            self.open_timeline(str(mid))

    def close_timeline_tab(self, mid: str):
        """✕: the tab goes (the timeline stays in the project); closing the open one opens its neighbour."""
        if mid not in self.open_tabs or len(self.open_tabs) < 2:
            return
        i = self.open_tabs.index(mid)
        if mid == self.project.timeline:
            neighbour = self.open_tabs[i + 1] if i + 1 < len(self.open_tabs) else self.open_tabs[i - 1]
            self.open_timeline(neighbour)
            if self.project.timeline == mid:              # it couldn't be left (a refusal said why)
                return
        self.open_tabs.remove(mid)
        self._sync_tabs()

    def duplicate_timeline(self):
        m = self._chosen_timeline()
        self.edit(lambda p: timelines.duplicate(p, m.id), "Duplicate timeline")

    def remove_media(self, media_ids=None) -> bool:
        """Resolve's Remove Clips: the chosen pool media leave the project (never the files on disk); clips that use
        them leave the timelines too, after asking."""
        if media_ids is None:
            media_ids = [m.id for m in self.pool.selected() if hasattr(m, "id")]
        media_ids = [i for i in media_ids if i in self.project.media]       # power bin / storage items aren't the project's
        try:
            ids = poolclean.check(self.project, media_ids)
        except EditError as e:
            self._say("warning", str(e))
            return False
        n = poolclean.clips_using(self.project, ids)
        if n and not self._ask("remove_used", ([self.project.media[i].name for i in ids], n)):
            return False
        return self._remove(ids, "Remove clips")

    def remove_unused(self) -> bool:
        """Resolve's Remove Unused Clips: every pool clip no timeline uses."""
        ids = poolclean.unused(self.project)
        if not ids:
            self._say("info", "Every clip in the media pool is used in a timeline.")
            return False
        if not self._ask("remove_unused", [self.project.media[i].name for i in ids]):
            return False
        return self._remove(ids, "Remove unused clips")

    def _remove(self, ids, label: str) -> bool:
        ids = poolclean.check(self.project, ids)
        if self.source is not None and (self.source.get("media") in ids or any(
                e[0] in ids for e in self.source.get("tape") or ())):
            self._drop_source()
        done = self.edit(lambda p: poolclean.remove(p, ids), label)
        return done is not False

    def poster_frame(self, media_id: str) -> int | None:
        """The frame Set Poster Frame takes: where the pointer scrubs the thumbnail (Live Media Preview), else the
        source viewer's playhead on that clip; None when neither points at it."""
        m = self.project.media.get(media_id)
        if m is None:
            return None
        lo = m.sub_in if m.kind == "subclip" else 0
        hover = self.pool.hover
        if hover and hover[0] == media_id:
            return lo + min(m.frames - 1, int(hover[1] * m.frames))
        if self.source is not None and self.source["media"] == media_id:
            pos = self.player.position if self.viewing == "source" else self.source["pos"]
            return lo + max(0, min(m.frames - 1, int(pos)))
        return None

    def set_poster(self, media_id: str, frame: int | None = None):
        """Resolve's Set Poster Frame: the pool's thumbnail shows this frame of the clip from now on (one Undo step)."""
        if frame is None:
            frame = self.poster_frame(media_id)
        if frame is None:
            self._say("info", "Scrub the clip's thumbnail to the frame you want (or open it in the source viewer "
                              "and move there), then choose Set Poster Frame.")
            return
        self.edit(lambda p: edits.set_poster(p, [media_id], frame), "Set poster frame")

    def clear_poster(self, media_ids):
        self.edit(lambda p: edits.set_poster(p, media_ids, None), "Clear poster frame")

    def _posters_follow(self):
        """Thumbnails read again where a poster frame changed (an edit, Undo or Redo), or a replaced clip's file did."""
        replaced = getattr(self, "_analysed_paths", {})
        for m in self.project.media.values():
            if m.id in replaced and replaced[m.id] != m.path:
                replaced[m.id] = m.path
                self.analyser.add(m)
            elif m.id in self.analyser.posters and self.analyser.posters[m.id] != m.poster:
                self.analyser.add(m)

    def replace_clip(self, media_id: str, path: str | None = None) -> bool:
        """The pool's Replace Selected Clip… (Resolve's): another file for this clip; every edit made with it stays.
        Refused (and said why) when the new file can't play what the timelines use."""
        m = self.project.media.get(media_id)
        if m is None:
            return False
        path = path or self._ask("replace_clip", m.name)
        if not path:
            return False
        try:
            info = build.probe(self.engine, path)
        except OSError:
            self._say("warning", f"PR7-VE can't read {Path(path).name}.")
            return False
        old = m.path
        if self.source is not None and (self.source.get("media") == media_id or any(
                e[0] == media_id for e in self.source.get("tape") or ())):
            self._drop_source()
        done = self.edit(lambda p: replaceclip.replace(p, media_id, path, info), "Replace clip")
        if done is False or self.project.media[media_id].path == old:
            return False
        if not hasattr(self, "_analysed_paths"):
            self._analysed_paths = {}
        self._analysed_paths[media_id] = path
        self.analyser.add(self.project.media[media_id])
        self.pool.view.viewport().update()
        return True

    def reveal_media(self, media_id: str) -> bool:
        """Reveal in File Explorer: the clip's file chosen in Explorer (another system: its folder opened)."""
        m = self.project.media.get(media_id)
        if m is None or not m.path:
            return False
        if not os.path.exists(m.path):
            self._say("warning", f"PR7-VE can't find {m.name}:\n{m.path}")
            return False
        return bool(self._ask("reveal", m.path))

    def media_color(self, media_ids, color: str | None):
        """Resolve's media pool Clip Color (None clears it): one Undo step; timeline clips without their own colour
        take it."""
        ids = list(media_ids)
        self.edit(lambda p: edits.set_media_color(p, ids, color), "Clip Color")
        self.pool.view.viewport().update()

    def duplicate_media(self, media_ids) -> list[str]:
        """The pool's Duplicate Clip (Resolve's): a copy of each chosen file / subclip item, chosen afterwards."""
        made = []
        if not self.edit(lambda p: made.extend(edits.duplicate_media(p, media_ids)), "Duplicate clip"):
            return []
        self.pool.reveal(made)
        self._sync()
        return made

    def rename_media(self, media_id: str):
        """The pool's Rename Clip: the name shown in the pool and on the timeline (the file isn't renamed)."""
        m = self.project.media[media_id]
        name = self._ask("clip_name", m.name)
        if name is None or str(name).strip() == m.name:
            return
        self.edit(lambda p: edits.rename_media(p, media_id, str(name)), "Rename clip")
        self.pool.view.viewport().update()
        self._sync()

    def edit_metadata(self, media_ids=None):
        """Resolve's Metadata panel for the pool's chosen media: Scene, Shot, Take, Keywords, Comments, Good Take ..."""
        ids = media_ids or [m.id for m in self.pool.selected()]
        ms = [self.project.media[i] for i in ids if i in self.project.media
              and self.project.media[i].kind not in metadata.NO_META]
        if not ms:
            self._say("info", "Choose clips in the media pool first.")
            return
        values = self._ask("clip_metadata", ([m.name for m in ms], metadata.common(ms)))
        if not values:
            return
        ids = [m.id for m in ms]
        test = Project.from_dict(self.project.to_dict())
        if not metadata.set_values(test, ids, values):
            return
        self.edit(lambda p: metadata.set_values(p, ids, values), "Clip metadata")
        self.pool.view.viewport().update()
        self._sync()

    def clip_attributes(self, media_ids=None):
        """Resolve's Clip Attributes for the pool's chosen video files: Data Levels, Image Orientation and Enable
        Deinterlacing, i.e. how the file's picture is read (clipattrs.py). One Undo step; every clip of those files follows."""
        ids = media_ids or [m.id for m in self.pool.selected()]
        ms = [self.project.media[i] for i in ids if i in self.project.media
              and self.project.media[i].kind in clipattrs.KINDS and not self.project.media[i].still
              and (self.project.media[i].video or self.project.media[i].audio)]
        if not ms:
            self._say("info", "Choose video or sound files in the media pool first.")
            return
        shared = clipattrs.common(ms)
        shared["has_video"] = any(m.video for m in ms)
        shared["has_audio"] = any(m.audio for m in ms)
        shared["streams"] = max((clipattrs.streams_of(self.project, m) for m in ms if m.audio), default=1)
        values = self._ask("clip_attributes", ([m.name for m in ms], shared))
        if not values:
            return
        values = dict(values)
        channels = values.pop("channels", None)
        stream = values.pop("stream", None)
        fps = values.pop("fps", None)
        native = {}
        if fps:                                          # the recorded rate, read from each file once
            for m in ms:
                if m.video and not clipattrs.of(m)["native"]:
                    native[m.id] = build.native_rate(self.engine, m.path)
        vids = [m.id for m in ms if m.video]
        sids = [m.id for m in ms if m.audio]

        def apply(p):
            n = clipattrs.set_attrs(p, vids, **values) if vids else 0
            if channels is not None and sids:
                n += clipattrs.set_channels(p, sids, channels)
            if stream is not None and sids:
                n += clipattrs.set_stream(p, [i for i in sids if clipattrs.streams_of(p, p.media[i]) >= stream]
                                          or sids, stream)
            if fps is not None and vids:
                n += clipattrs.set_fps(p, vids, fps, native)
            return n
        try:
            if not apply(Project.from_dict(self.project.to_dict())):
                return
        except EditError as e:
            self._say("info", str(e))
            return
        self.edit(apply, "Clip attributes")

    # ------------------------------------------------------------------ Keyboard Customization
    def custom_keys(self) -> dict:
        return shortcuts.load(settings.get("shortcuts", "{}"))

    def apply_shortcuts(self):
        """Every command gets its key(s): the user's where changed, else Resolve's."""
        for k, keys in shortcuts.effective(self.default_keys, self.custom_keys()).items():
            a = self.acts[k]
            a.setShortcuts([QKeySequence(s) for s in keys])
            if keys:
                a.setShortcutContext(Qt.ShortcutContext.WindowShortcut)

    def commands(self) -> list[tuple[str, str, str]]:
        """(command key, menu path, name) for every command with a name, in menu order (the dialog's list)."""
        names = {id(a): k for k, a in self.acts.items()}
        out = []

        def walk(menu, path):
            for a in menu.actions():
                if a.menu():
                    walk(a.menu(), path + [a.menu().title().replace("&", "")])
                elif id(a) in names and a.text():
                    out.append((names[id(a)], " > ".join(path), a.text().split("\t")[0]))
        for top in self.menuBar().actions():
            if top.menu():
                walk(top.menu(), [top.menu().title().replace("&", "")])
        return out

    def set_shortcut(self, command: str, keys: list[str]) -> bool:
        """Give `command` exactly `keys` (Resolve asks before taking a key from another command)."""
        now = shortcuts.effective(self.default_keys, self.custom_keys())
        for k in keys:
            other = shortcuts.taken_by(now, k, but=command)
            if other and not self._ask("shortcut_taken", (k, self.acts[other].text().split("\t")[0])):
                return False
        custom = shortcuts.change(self.default_keys, self.custom_keys(), command, keys)
        settings.set("shortcuts", shortcuts.dump(custom))
        self.apply_shortcuts()
        return True

    def reset_shortcuts(self, command: str | None = None):
        """Back to Resolve's keys: one command, or every one."""
        if command is None:
            settings.set("shortcuts", "{}")
        else:
            self.set_shortcut(command, self.default_keys[command])
            return
        self.apply_shortcuts()

    def keyboard_customization(self):
        self._ask("keyboard")

    def rename_timeline(self):
        m = self._chosen_timeline()
        name = self._ask("timeline_name", m.name)
        if name is None or str(name).strip() == m.name:
            return
        self.edit(lambda p: timelines.rename(p, m.id, str(name)), "Rename timeline")
        self._sync()

    def delete_timeline(self):
        m = self._chosen_timeline()
        at = self.player.position
        was_open = m.id == self.project.timeline
        back = []
        if self.edit(lambda p: back.append(timelines.delete(p, m.id, at)), "Delete timeline") and was_open:
            self._timeline_changed(back[0])

    # ================================================================ bins (bins.py)
    def _plain_bin(self, name: str | None) -> str | None:
        """The bin a command acts on: `name`, else the plain bin the pool shows (None, said, for MASTER / others)."""
        name = name if name is not None else (self.pool.bin if self.pool.power is None and not self.pool.smart()
                                              else None)
        if name is None or name == bins.MASTER or name not in self.project.bins:
            self._say("info", "Show a bin of your own in the media pool first (MASTER can't be renamed or deleted).")
            return None
        return name

    def new_bin(self, name: str | None = None):
        """File > New Bin (Ctrl+Shift+N, Resolve's): an empty bin, named, shown."""
        name = name if name is not None else self._ask("bin_name", bins.new_name(self.project))
        if name is None:
            return
        made = []
        if self.edit(lambda p: made.append(bins.add(p, name)), "New bin"):
            self.pool.show_bin(made[0])

    def bin_with_clips(self, media_ids: list[str]):
        """The media pool's Create Bin With Selected Clips (Resolve's): a new bin holding the chosen items."""
        name = self._ask("bin_name", bins.new_name(self.project))
        if name is None:
            return
        made = []
        if self.edit(lambda p: made.append(bins.with_clips(p, media_ids, name)), "New bin with clips"):
            self.pool.show_bin(made[0])

    def move_to_bin(self, media_ids: list[str], name: str):
        """The chosen pool items into another bin (Resolve drags them onto it)."""
        self.edit(lambda p: bins.move(p, media_ids, name), "Move to bin")

    def rename_bin(self, name: str | None = None):
        name = self._plain_bin(name)
        if name is None:
            return
        new = self._ask("bin_name", name)
        if new is None or str(new).strip() == name:
            return
        made = []
        showing = self.pool.bin == name
        if self.edit(lambda p: made.append(bins.rename(p, name, new)), "Rename bin") and showing:
            self.pool.show_bin(made[0])

    def delete_bin(self, name: str | None = None):
        """Delete Bin: what it held goes back to MASTER (PR7-VE never deletes media with a bin)."""
        name = self._plain_bin(name)
        if name is None:
            return
        if self.edit(lambda p: bins.remove(p, name), "Delete bin") and self.pool.bin not in self.project.bins:
            self.pool.show_bin(bins.MASTER)

    def bin_menu(self, name: str, where):
        choice = self._ask("bin_menu", {"name": name, "where": where, "master": name == bins.MASTER,
                                        "color": bins.color_of(self.project, name)})
        if isinstance(choice, tuple) and choice[0] == "color":
            try:
                test = Project.from_dict(self.project.to_dict())
                if not bins.set_color(test, name, choice[1]):
                    return
            except EditError as e:
                return self._say("info", str(e))
            self.edit(lambda p: bins.set_color(p, name, choice[1]), "Bin color")
            return
        if choice == "new":
            self.new_bin()
        elif choice == "rename":
            self.rename_bin(name)
        elif choice == "delete":
            self.delete_bin(name)

    def color_trace(self, source: str | None = None):
        """Resolve's ColorTrace: the grades of another timeline (the one chosen in the media pool, else asked for)
        copied onto the same shots here, matched by media and source frames (colortrace.py). One Undo step."""
        p = self.project
        if source is None:
            chosen = self._chosen_timeline()
            if chosen.id != p.timeline:
                source = chosen.id
            else:
                others = [(m.id, m.name) for m in timelines.all_of(p) if m.id != p.timeline]
                if not others:
                    self._say("info", "ColorTrace copies grades from another timeline: this project has only one.")
                    return
                source = others[0][0] if len(others) == 1 else self._ask("colortrace_from", others)
                if not source:
                    return
        try:
            changed, missing = colortrace.trace(Project.from_dict(p.to_dict()), source)
        except EditError as e:
            self._say("warning", str(e))
            return
        if changed:
            self.edit(lambda q: colortrace.trace(q, source), "ColorTrace")
        name = p.media[source].name
        text = f"{changed} clip{'s' if changed != 1 else ''} graded from {name}."
        if missing:
            text += f" No match for {len(missing)}: {', '.join(sorted(set(missing))[:5])}" + (
                "…" if len(set(missing)) > 5 else ".")
        self._say("info", text)

    def compare_timeline(self, other: str | None = None):
        """Resolve's Compare with Current Timeline: the timeline chosen in the media pool (else asked for) against
        the open one; the differences are listed and, if wanted, marked with timeline markers (one Undo step)."""
        p = self.project
        if other is None:
            chosen = self._chosen_timeline()
            if chosen.id != p.timeline:
                other = chosen.id
            else:
                others = [(m.id, m.name) for m in timelines.all_of(p) if m.id != p.timeline]
                if not others:
                    self._say("info", "There's no other timeline to compare with.")
                    return
                other = others[0][0] if len(others) == 1 else self._ask("compare_with", others)
                if not other:
                    return
        try:
            diffs = timelinecompare.differences(p, other)
        except EditError as e:
            self._say("warning", str(e))
            return
        name = p.media[other].name
        said = f"COMPARED WITH {name.upper()} · {timelinecompare.summary(diffs).upper()}"
        if not diffs:
            self.status_right.setText(said)
            self._say("info", f"{timelines.current(p).name} and {name} match.")
            return diffs
        if self._ask("timeline_compare", (name, diffs)):
            count = []
            self.edit(lambda q: count.append(timelinecompare.mark(q, diffs, name)), "Compare timelines")
        self.status_right.setText(said)          # after the edit: its _sync shows the playback line
        return diffs

    # ================================================================ smart bins (smartbins.py)
    def new_smart_bin(self):
        """File > New Smart Bin: its rules asked, then it's shown."""
        sb = self._ask("smart_bin", None)
        if sb is None:
            return
        made = []
        if self.edit(lambda p: made.append(smartbins.add(p, sb)), "New smart bin"):
            self.pool.show_bin(made[0]["name"])

    def edit_smart_bin(self, name: str | None = None):
        sb = smartbins.find(self.project, name) if name else self.pool.smart()
        if sb is None:
            self._say("info", "Show a smart bin in the media pool first.")
            return
        new = self._ask("smart_bin", sb)
        if new is None:
            return
        made = []
        if self.edit(lambda p: made.append(smartbins.change(p, sb["name"], new)), "Edit smart bin"):
            self.pool.show_bin(made[0]["name"])

    def delete_smart_bin(self, name: str | None = None):
        """A smart bin goes; its media stay where they were (it never held any)."""
        sb = smartbins.find(self.project, name) if name else self.pool.smart()
        if sb is None:
            self._say("info", "Show a smart bin in the media pool first.")
            return
        if self.edit(lambda p: smartbins.remove(p, sb["name"]), "Delete smart bin"):
            self.pool.show_bin("MASTER")

    def smart_bin_menu(self, name: str, where):
        choice = self._ask("smart_bin_menu", where)
        if choice == "edit":
            self.edit_smart_bin(name)
        elif choice == "delete":
            self.delete_smart_bin(name)

    # ================================================================ power bins (powerbins.py)
    def _power_media(self, media_id: str):
        """A power bin item as the timeline's drop box needs it (None for anything else)."""
        if not powerbins.is_power(media_id):
            return None
        i = powerbins.Store().item(media_id)
        return powerbins.as_media(i, "", self.project.rate) if i else None

    def take_power(self, media_id: str) -> str | None:
        """The project's media id for something chosen in the pool: a power bin's file, or a file only previewed from
        MEDIA STORAGE, is imported first (Resolve adds it to the project's media), unless the project has that file
        already. None when it can't be read."""
        if storage.is_storage(media_id):
            m = self.storage_media.get(media_id)
            if m is None:
                return None
            have = powerbins.in_project(self.project, m.path)
            if have is not None:
                return have.id
            added = self.import_media([m.path])
            return added[0].id if added else None
        if not powerbins.is_power(media_id):
            return media_id
        i = powerbins.Store().item(media_id)
        if i is None:
            self._say("info", "That item isn't in the power bin any more.")
            return None
        have = powerbins.in_project(self.project, i["path"])
        if have is not None:
            return have.id
        if not Path(i["path"]).exists():
            self._say("warning", f"PR7-VE can't find {i['name']}:\n{i['path']}")
            return None
        added = self.import_media([i["path"]])
        return added[0].id if added else None

    def new_power_bin(self):
        """File > New Power Bin: a bin every project shows (kept outside the project, so not part of Undo)."""
        store = powerbins.Store()
        name = self._ask("power_bin_name", store.new_name())
        if name is None:
            return
        try:
            name = store.new(name)
        except EditError as e:
            self._say("info", str(e))
            return
        self.pool.show_power(name)

    def add_to_power_bin(self, name: str | None = None):
        """The pool's chosen files into a power bin (asked which when there are several)."""
        chosen = [m for m in self.pool.selected() if not powerbins.is_power(m.id)]
        if not chosen:
            self._say("info", "Choose media files in the media pool first.")
            return
        store = powerbins.Store()
        names = store.names()
        if name is None:
            if not names:
                self._say("info", "Make a power bin first (File > New Power Bin).")
                return
            name = names[0] if len(names) == 1 else self._ask("power_bin_choice", names)
            if name is None:
                return
        try:
            n = store.add(name, chosen, self.project.rate)
        except EditError as e:
            self._say("info", str(e))
            return
        if self.pool.power == name:
            self.pool.refresh()
        # a quiet note, as Resolve gives none (the next change of the status line replaces it)
        self.status_left.setText(f"{n} ADDED TO {name.upper()}" if n else f"ALREADY IN {name.upper()}")

    def _power_named(self, name: str | None) -> str | None:
        name = name or self.pool.power
        if name is None:
            self._say("info", "Show a power bin in the media pool first.")
        return name

    def rename_power_bin(self, name: str | None = None):
        name = self._power_named(name)
        if name is None:
            return
        new = self._ask("power_bin_name", name)
        if new is None:
            return
        try:
            new = powerbins.Store().rename(name, new)
        except EditError as e:
            self._say("info", str(e))
            return
        self.pool.show_power(new)

    def delete_power_bin(self, name: str | None = None):
        """The power bin goes from every project; its files stay on disk and in projects that imported them."""
        name = self._power_named(name)
        if name is None:
            return
        if not self._ask("power_bin_delete", name):
            return
        powerbins.Store().delete(name)
        self.pool.show_bin("MASTER")

    def remove_from_power_bin(self):
        ids = [m.id for m in self.pool.selected() if powerbins.is_power(m.id)]
        if ids and self.pool.power:
            powerbins.Store().remove(self.pool.power, ids)
            self.pool.refresh()

    def power_bin_menu(self, name: str, where):
        choice = self._ask("power_bin_menu", where)
        if choice == "rename":
            self.rename_power_bin(name)
        elif choice == "delete":
            self.delete_power_bin(name)

    def power_item_menu(self, where):
        """Right-click on items shown from a power bin."""
        choice = self._ask("power_item_menu", where)
        if choice == "append":
            self.append_selected()
        elif choice == "remove":
            self.remove_from_power_bin()

    # ================================================================ compound clips (compound.py)
    def breadcrumb(self) -> str:
        """TIMELINE 1 › COMPOUND CLIP 1 (the open timeline's name first): every name but the last is a link back."""
        names = [n.upper() for n in compound.path(self.project)]
        if len(names) == 1:
            return names[0]
        dim_colour = theme.TEXT_DIM
        parts = [f'<a href="{i}" style="color:{dim_colour}; text-decoration:none">{n}</a>'
                 for i, n in enumerate(names[:-1])]
        return f' <span style="color:{dim_colour}">›</span> '.join(parts + [names[-1]])

    def _chosen_compound(self):
        for cid in sorted(self.tl.selected):
            try:
                _t, c = self.project.find(cid)
            except KeyError:
                continue
            if compound.is_compound(self.project, c.media):
                return c
        return None

    def new_compound(self):
        """Timeline > New Compound Clip: the chosen clips (and their linked ones) become one clip; asks its name."""
        ids = sorted(self.tl.selected)
        if not ids:
            self._say("info", "Choose the clips to put in the compound clip first.")
            return
        name = self._ask("compound_name", compound._new_name(self.project))
        if name is None:
            return
        made = []
        if self.edit(lambda p: made.extend(compound.make(p, ids, str(name).strip() or None)), "New compound clip"):
            self.tl.selected = {c.id for c in made}
            self._selection_changed()
            self.tl.update()

    # ================================================================ multicam clips (multicam.py)
    def new_multicam(self, ids=None):
        """Resolve's Create New Multicam Clip Using Selected Clips: one angle per chosen file, synced by In point or
        by sound; the new clip goes to the media pool."""
        p = self.project
        ids = [i for i in (ids if ids is not None else [m.id for m in self.pool.selected()]) if i in p.media]
        names = [p.media[i].name for i in ids]
        a = self._ask("multicam", names)
        if not a:
            return
        envs = None
        if a.get("sync") == "sound":
            self.player.stop()
            try:
                envs = [self.analyser.peaks.get(i) or build.envelope(self.engine, p.media[i].path) for i in ids]
            except OSError as e:
                self._say("warning", f"PR7-VE couldn't read the sound to sync by: {e}")
                return
        made = []
        if self.edit(lambda q: made.append(multicam.make(q, ids, a.get("sync", "in"), a.get("name") or None, envs)),
                     "New multicam clip"):
            self._say("info", f"{made[0].name} is in the media pool: {len(ids)} angles, synced by "
                              f"{multicam.SYNCS[a.get('sync', 'in')].lower()}.")

    def auto_sync_audio(self, ids=None, keep_camera: bool = False, timecode: bool = False):
        """Resolve's Auto Sync Audio > Based on Waveform (or Based on Timecode): a camera clip and a sound recording
        lined up by their sound (or start timecodes) into a new synced clip in the media pool (the camera's own sound
        kept, hidden, with `keep_camera`)."""
        p = self.project
        ids = [i for i in (ids if ids is not None else [m.id for m in self.pool.selected()]) if i in p.media]
        try:
            audiosync.pair(p, ids, timecode)
        except EditError as e:
            return self._say("info", str(e))
        self.player.stop()
        envs = None
        if not timecode:
            try:
                envs = {i: self.analyser.peaks.get(i) or build.envelope(self.engine, p.media[i].path) for i in ids}
            except OSError as e:
                return self._say("warning", f"PR7-VE couldn't read the sound to sync by: {e}")
        made = []
        if self.edit(lambda q: made.append(audiosync.make(q, ids, envs, keep_camera, timecode=timecode)),
                     "Auto sync audio"):
            at = p.compounds[made[0].id]["synced"][2]
            when = "started with the camera" if at == 0 else (
                f"started {abs(at)} frames {'after' if at > 0 else 'before'} the camera")
            self._say("info", f"{made[0].name} is in the media pool: the recording {when}.")

    def show_multicam(self, on: bool):
        self.mc_key.setChecked(on)
        self.angle_grid.setVisible(on)
        if on:
            self._mc_stamp = None
            self._multicam_refresh(self._tl_frame(), force=True)

    def _mc_timeline(self, mid: str, angle: int):
        """One small build per angle shown in the grid, on its own engine (the player owns the window's)."""
        stamp = getattr(self, "change_count", 0)
        if getattr(self, "_mc_stamp", None) != stamp:
            self._mc_close()
            self._mc_stamp = stamp
        key = (mid, angle)
        if key not in self._mc_cache:
            p = self.project
            if getattr(self, "_mc_engine", None) is None:
                w = 320
                h = max(16, int(round(w * p.height / p.width / 2)) * 2)
                self._mc_engine = mlt.Engine(w, h, p.fps)
            q = multicam.angle_project(p, mid, angle)
            self._mc_cache[key] = build.Timeline(self._mc_engine, q, self._mc_sources, length=p.media[mid].frames,
                                                 proxies=self.proxy.in_use())
        return self._mc_cache[key]

    def _mc_close(self):
        for tl in getattr(self, "_mc_cache", {}).values():
            tl.close()
        self._mc_cache = {}
        if not hasattr(self, "_mc_sources"):
            self._mc_sources = {}

    def _mc_drop(self):
        """Let go of the grid's builds, producers and engine (a new project, a move of files)."""
        self._mc_close()
        for prod in getattr(self, "_mc_sources", {}).values():
            prod.close()
        self._mc_sources = {}
        if getattr(self, "_mc_engine", None) is not None:
            self._mc_engine.close()
            self._mc_engine = None
        self._mc_stamp = None

    def _multicam_refresh(self, position: int, force: bool = False):
        if not self.angle_grid.isVisible():
            return
        import time
        now = time.monotonic()
        if self.player.playing and not force and now - getattr(self, "_mc_last", 0.0) < 0.2:
            return                                    # while playing: the grid follows five times a second
        self._mc_last = now
        p = self.project
        c = multicam.clip_under(p, position, "video") or multicam.clip_under(p, position, "audio")
        if c is None:
            self.angle_grid.clear()
            return
        names = multicam.angles(p, c.media)
        inner = c.src_in + position - c.start
        images = []
        for n in range(len(names)):
            try:
                images.append(to_image(self._mc_timeline(c.media, n).producer.picture(inner)))
            except OSError:
                images.append(QImage())
        group = [p.find(i) for i in p.linked([c.id])]
        video = next((multicam.angle_of(x) for t, x in group if t.kind == "video" and x.media == c.media), -1)
        audio = next((multicam.angle_of(x) for t, x in group if t.kind == "audio" and x.media == c.media), -1)
        self.angle_grid.aspect = p.width / p.height
        self.angle_grid.show_angles(names, images, video, audio)

    def cut_angle(self, angle: int, which: str = "both"):
        """Cut the multicam clip under the playhead to `angle` there (Resolve's multicam viewer click / Ctrl+number):
        picture and sound, or only the picture ("video") or the sound ("audio")."""
        at = self._tl_frame()
        p = self.project
        c = multicam.clip_under(p, at, "audio" if which == "audio" else "video") or \
            multicam.clip_under(p, at, "video" if which == "audio" else "audio")
        if c is None:
            self._say("info", "Put the playhead over a multicam clip first.")
            return
        names = multicam.angles(p, c.media)
        if angle >= len(names):
            self._say("info", f"{p.media[c.media].name} has {len(names)} angles.")
            return
        self.edit(lambda q: multicam.switch(q, c.id, angle, at, which), f"Switch to {names[angle]}")
        self._multicam_refresh(at, force=True)

    def smart_switch(self):
        """Resolve 20's multicam Smart Switch: the chosen multicam clip (else the one under the playhead) cut to the
        angle whose own mic is loudest (smartswitch.py: sound only, no face detection). Picture only; one Undo step."""
        from . import smartswitch
        p = self.project
        chosen = [p.find(i) for i in self.tl.selected if p.find(i)[0] is not None]
        c = next((x for t, x in chosen if t.kind == "video" and multicam.is_multicam(p, x.media)), None)
        c = c or multicam.clip_under(p, self._tl_frame())
        if c is None:
            return self._say("info", "Choose a multicam clip (or put the playhead over one) for Smart Switch.")
        clip_id, paths = c.id, smartswitch.files(p, c.media)
        if not paths:
            return self._say("info", "Smart Switch listens to each angle's own sound: these angles have none.")

        def work(eng, progress, stop):
            out = {}
            for i, (mid, path) in enumerate(paths.items()):
                if stop.is_set():
                    return None
                out[mid] = build.envelope(eng, path)
                if progress is not None:
                    progress((i + 1) / len(paths))
            return out

        def done(envelopes):
            if envelopes is None:
                return
            try:
                smartswitch.apply(Project.from_dict(self.project.to_dict()), clip_id, envelopes)
            except EditError as e:
                return self._say("info", str(e))
            n = [0]
            self.edit(lambda q: n.__setitem__(0, smartswitch.apply(q, clip_id, envelopes)), "Smart Switch")
            self.smart_cuts = n[0]
            self._say("info", f"Smart Switch made {n[0]} cut{'s' if n[0] != 1 else ''} to the angle that's talking.")
        self.player.stop()
        if not self.run_job("LISTENING TO THE ANGLES", work, done):
            self._say("info", "Another job is still running.")

    def flatten_multicam(self):
        """Resolve's Flatten Multicam Clip: the chosen multicam clips become the clips of the angles they show."""
        ids = [i for i in self._chosen_clips() if multicam.is_multicam(self.project, self.project.find(i)[1].media)]
        if not ids:
            self._say("info", "Choose a multicam clip on the timeline first.")
            return
        out = []
        if self.edit(lambda p: out.extend(multicam.flatten(p, ids)), "Flatten multicam clip"):
            self.tl.selected = set(out)
            self._selection_changed()

    def decompose_compound(self):
        c = self._chosen_compound()
        if c is None:
            self._say("info", "Choose a compound clip on the timeline first.")
            return
        out = []
        if self.edit(lambda p: out.extend(compound.decompose(p, c.id)), "Decompose in place"):
            self.tl.selected = set(out)
            self._selection_changed()
            self.tl.update()

    def open_compound(self, clip_id: str | None = None):
        """Open in Timeline (or a double-click on a compound clip): edit its inside; the playhead keeps its picture."""
        c = self.project.find(clip_id)[1] if clip_id else self._chosen_compound()
        if c is None or not compound.is_compound(self.project, c.media):
            self._say("info", "Choose a compound clip on the timeline first.")
            return
        at = self.player.position
        inner = c.src_in + min(max(0, at - c.start), c.frames - 1)
        if self.edit(lambda p: compound.open_inside(p, c.media, at), "Open compound clip"):
            self._entered()
            self.seek(inner)

    def close_compound(self, levels: int = 1):
        """Back out of `levels` open compound clips (the breadcrumb's links go further)."""
        if not self.project.stack or levels < 1:
            return
        back = []

        def out(p):
            for _ in range(min(levels, len(p.stack))):
                back.append(compound.close(p))
        if self.edit(out, "Close compound clip"):
            self._entered()
            self.seek(back[-1] or 0)

    def _entered(self):
        """Another timeline is shown: what was chosen, marked or being trimmed belongs to the one left."""
        self.tl.selected.clear()
        self.tl.trim_sel = None
        self.marks = [None, None]
        self._selection_changed()
        self.tl.update()
        self._sync()

    # ================================================================ subtitles (subtitles.py)
    def _caption_track(self):
        """Where a new caption goes: the chosen caption's track, else the first unlocked subtitle track (None: make one)."""
        for cid in self.tl.selected:
            t, _c = self.project.find(cid)
            if t.kind == "subtitle" and not t.locked:
                return t.id
        return next((t.id for t in subtitles.tracks(self.project) if not t.locked), None)

    def add_caption(self):
        """Timeline > Add Subtitle: a three-second caption at the playhead, then its words to type (Resolve's)."""
        at, tid, made = self.player.position, self._caption_track(), []

        def add(p):
            made.append(subtitles.add(p, tid or subtitles.add_track(p).id, at))
        if self.edit(add, "Add subtitle") and made:
            self.tl.selected = {made[0].id}
            self._selection_changed()
            self.edit_caption(made[0].id, new=True)

    def edit_caption(self, clip_id: str, new: bool = False):
        """Double-click on a caption: its words (a line break starts its second line)."""
        try:
            _t, c = self.project.find(clip_id)
        except KeyError:
            return
        words = self._ask("caption", {"text": subtitles.text(c), "where": starttc.at(self.project, c.start)})
        if words is None:
            if new:                                       # cancelled straight after adding: no empty caption left
                self.undo()
            return
        words = "\n".join(x.strip() for x in str(words).strip().split("\n"))
        if words and words != subtitles.text(c):
            self.edit(lambda p: subtitles.set_text(p, clip_id, words), "Subtitle text")
        elif not words and new:
            self.undo()

    def import_subtitle(self, path=None):
        """File > Import Subtitle: an .srt's or .vtt's captions on a new subtitle track, from the timeline's start."""
        path = path or self._ask("subtitle_open_path")
        if not path:
            return None
        try:
            text = subtitles.read_srt(path)
        except OSError as e:
            self._say("error", f"PR7-VE couldn't read {Path(path).name}: {e}")
            return None
        if subtitles.is_vtt(text, path):                 # WebVTT: its cues, as SubRip for the importer
            text = subtitles.to_srt(subtitles.parse_vtt(text))
        elif subtitles.is_ttml(text, path):              # TTML / DFXP likewise
            try:
                text = subtitles.to_srt(subtitles.parse_ttml(text))
            except (EditError, ValueError) as e:
                self._say("error", f"PR7-VE couldn't read {Path(path).name}: {e}")
                return None
        got = []
        if not self.edit(lambda p: got.append(subtitles.import_srt(p, text)), "Import subtitle"):
            return None
        track, n = got[0]
        problems = subtitles.problems(self.project, track.id)
        if problems:
            self._say("warning", f"{n} subtitles are on {track.name}. " + "; ".join(problems[:3]).capitalize()
                      + (f" (and {len(problems) - 3} more)." if len(problems) > 3 else "."))
        return track.id

    def export_subtitle(self):
        """File > Export Subtitle: one subtitle track (the chosen caption's, else the first with captions) as SubRip
        or WebVTT (by the file name's ending)."""
        tracks = [t for t in subtitles.tracks(self.project) if t.clips]
        if not tracks:
            self._say("info", "There are no subtitles on the timeline (Timeline > Add Subtitle adds one).")
            return
        chosen = {self.project.find(i)[0].id for i in self.tl.selected}
        t = next((x for x in tracks if x.id in chosen), tracks[0])
        path = self._ask("subtitle_save_path", t.name)
        if not path:
            return
        path = Path(path)
        try:
            subtitles.write_file(self.project, t.id, path)
        except OSError as e:
            self._say("error", f"PR7-VE couldn't write {path.name}: {e}")

    def select_all(self):
        self.tl.selected = {c.id for t in self.project.tracks for c in t.clips}
        self._selection_changed()
        self.tl.update()

    def select_track(self, track_id: str) -> set:
        ids = edits.on_track(self.project, track_id)
        self._choose(ids)
        return ids

    def _choose(self, ids):
        tl = self.shown_tl()
        tl.selected = set(ids)
        self._selection_changed()
        tl.update()

    def deselect(self):
        self.tl.selected.clear()
        self._selection_changed()
        self.tl.update()

    # ================================================================ the inspector
    def _selected_pair(self):
        p = self.project
        sel = [p.find(i) for i in sorted(self.tl.selected)]
        video = next((c for t, c in sel if t.kind == "video"), None)
        audio = next((c for t, c in sel if t.kind == "audio"), None)
        return video, audio

    def _selection_changed(self):
        video, audio = self._selected_pair()
        title = self.selected_title()
        self.inspector.show_clips(video, audio, self.project.width, self.project.height,
                                  title=titles.values(title) if title is not None and title is video else None,
                                  at=self.player.position)
        self._motion_path()
        clip = video or audio
        self.insp_name.setText(self.clip_name(clip) if clip else "")
        self._title_box()
        self._xform_box()
        self._speed_info()
        if self.tl.tr_selected is not None:
            self._transition_info()
        if hasattr(self, "audio"):
            self.audio.refresh()
        self._sync()

    # ================================================================ video effects
    def _fx_clip(self, side: str = "video"):
        """The clip the inspector's EFFECTS ("video") or AUDIO EFFECTS ("audio") section shows."""
        video, audio = self._selected_pair()
        return audio if side == "audio" else video

    def add_effect(self, kind: str, clip_id: str | None = None):
        """An effect from the Effects library: on `clip_id` (a drop), else on every chosen clip of its kind (video
        effects on pictures, audio effects on sound; double-click, as Resolve applies a double-clicked effect to the
        selected clips)."""
        on_sound = fx.is_audio(kind)
        if clip_id is not None:
            ids = [clip_id]
        else:
            tracks = self.project.audio_tracks() if on_sound else self.project.video_tracks()
            ids = [c.id for t in tracks if not t.locked for c in t.clips if c.id in self.tl.selected]
        if not ids:
            self._say("info", "Choose a sound clip on the timeline first, or drag the effect onto one." if on_sound
                      else "Choose a video clip on the timeline first, or drag the effect onto one.")
            return
        if self.edit(lambda p: [fx.add(p, cid, kind) for cid in ids], f"Add {fx.name(kind)}"):
            if clip_id is not None:
                self.tl.selected = {clip_id}
                self.tl.update()
            self._selection_changed()

    def _dynzoom_ids(self) -> list[str]:
        clip = self._fx_clip()
        if clip is None:
            return []
        return [c.id for t in self.project.video_tracks() for c in t.clips if c.id in self.tl.selected] or [clip.id]

    def _dynzoom_edit(self, fn, label: str):
        """ON / ease / SWAP on the chosen video clips (fn(clip) -> props), one Undo step."""
        ids = self._dynzoom_ids()

        def apply(p):
            for cid in ids:
                _t, c = p.find(cid)
                c.props.update(fn(c))
        if ids and self.edit(apply, label):
            self._selection_changed()

    def _dynzoom_change(self, which: str, index: int, value: float):
        """A START / END slider drag (one Undo step from `_knob_begin`), rebuilt after the last change."""
        for cid in self._dynzoom_ids():
            _t, c = self.project.find(cid)
            box = list(dynzoom.settings(c)[which])
            box[index] = value
            c.props.update(dynzoom.change(c, **{which: tuple(box)}))
        self.tl.update()
        self._knob_timer.start()

    def _fx_edit(self, fn, label: str, side: str = "video"):
        clip = self._fx_clip(side)
        if clip is not None and self.edit(lambda p: fn(p, clip.id), label):
            self._selection_changed()

    def _fx_change(self, index: int, key: str, value: float, side: str = "video"):
        """A slider drag: applied at once (one Undo step from `_knob_begin`), rebuilt after the last change."""
        clip = self._fx_clip(side)
        if clip is None:
            return
        name = keyframes.effect_name(index, key)
        try:
            if side == "video" and keyframes.animated(clip, name):
                # an animated setting gets a key at the playhead (made, or moved to the new value: Resolve's)
                lo, hi = fx.params(fx.of(clip)[index]["kind"])[key][1:3]
                self.project.set_value([clip.id], name, max(lo, min(hi, float(value))), self._tl_frame())
            else:
                fx.change(self.project, clip.id, index, **{key: value})
        except (EditError, IndexError, KeyError) as e:
            self._say("warning", str(e))
            return
        self.tl.update()
        self._knob_timer.start()

    def fx_key(self, index: int, key: str):
        """◆ on an effect setting: a key at the playhead (the value playing there), or take the one there away."""
        clip = self._fx_clip("video")
        if clip is None:
            return
        at = self._tl_frame()
        if not clip.start <= at < clip.end:
            return self._say("warning", "Move the playhead onto the clip to add a keyframe.")
        self.edit(lambda p: p.toggle_key(clip.id, keyframes.effect_name(index, key), at), "Keyframe")

    def _fx_color(self, index: int):
        clip = self._fx_clip()
        if clip is None:
            return
        effects = fx.of(clip)
        if not 0 <= index < len(effects):
            return
        colour = self._ask("colour", str(effects[index].get("color") or "#00FF00"))
        if colour:
            self._fx_edit(lambda p, cid: fx.change(p, cid, index, color=str(colour).upper()), "Change key colour")

    def clip_name(self, clip) -> str:
        if self.project.is_title(clip):
            return TITLE_NAMES.get(str(clip.get("kind")), "Title").upper()
        return self.project.media[clip.media].name

    # ================================================================ titles
    def selected_title(self):
        """The one selected title clip (None unless exactly one video clip, a title, is selected)."""
        video, _audio = self._selected_pair()
        return (video if video is not None and self.project.is_title(video)
                and not self.project.is_adjustment(video) else None)     # an adjustment clip has no TITLE tab

    def title_track(self) -> str | None:
        """Where a double-clicked title goes: the top unlocked video track."""
        tracks = [t for t in self.project.video_tracks() if not t.locked]
        return tracks[-1].id if tracks else None

    def place_title(self, kind: str):
        """A title from the Effects library at the playhead (double-click), on the top video track."""
        t = self.title_track()
        if t is None:
            self._say("warning", "Every video track is locked.")
            return
        self.tl.place_title(kind, t, self.player.position)

    def edit_title(self, clip_id: str):
        """Double-click on a title: the inspector's TITLE tab, its text ready to type over."""
        self.inspector.show_tab("TITLE")
        self.inspector.title.focus_text()

    def _title_change(self, key: str, value):
        clip = self.selected_title()
        if clip is None:
            return
        try:
            self.project.set_props([clip.id], **{key: value})
        except EditError as e:
            self._say("warning", str(e))
            return
        self._title_box()
        self.tl.update()
        self._knob_timer.start()

    def _pick_colour(self, key: str):
        clip = self.selected_title()
        if clip is None:
            return
        colour = self._ask("colour", str(clip.get(key) or "#FFFFFF") if key != "span" else "#FF7A1A")
        if colour and key == "span":                  # Text+ character level styling: the selected letters
            self.inspector.title.style_letters(str(colour).upper())
        elif colour:
            self.inspector.title._set(key, str(colour).upper())

    def _title_box(self):
        """The viewer's dashed box around the selected title while the playhead is on it (not for a roll)."""
        clip = self.selected_title()
        p = self.project
        show = (clip is not None and self.page == "EDIT" and not clip.get("scroll")
                and clip.start <= self.player.position < clip.end)
        self.viewer.set_box(titles.box(clip, p.width, p.height) if show else None, (p.width, p.height))

    def _box_begin(self):
        clip = self.selected_title()
        if clip is None:
            return
        self._knob_begin()
        self._box_from = (float(clip.get("tx")), float(clip.get("ty")))

    def _box_moved(self, dx: float, dy: float):
        clip = self.selected_title()
        if clip is None:
            return
        tx, ty = self._box_from
        self.project.set_props([clip.id], tx=round(tx + dx), ty=round(ty - dy))     # the title's Y goes up
        self.inspector.title.set_clip(titles.values(clip), clip.frames, self.project.width, self.project.height)
        self._title_box()
        self._knob_timer.start()

    def _knob_begin(self, label: str = "Adjust"):
        self.player.stop()
        self.history.before(label if isinstance(label, str) else "Adjust")

    def _knob_change(self, kind: str, key: str, value: float):
        video, audio = self._selected_pair()
        clip = video if kind == "video" else audio
        if clip is None:
            return
        ids = [c.id for t in self.project.tracks for c in t.clips
               if c.id in self.tl.selected and t.kind == kind] or [clip.id]
        try:
            self.project.set_value(ids, key, value, self.player.position)
        except EditError as e:
            self._say("warning", str(e))
            return
        self.inspector.update_values(self.player.position)
        self._motion_path()
        self.tl.update()
        self._knob_timer.start()

    def set_composite(self, mode: str):
        """Resolve's Composite Mode: on every chosen video clip (one Undo step)."""
        ids = [c.id for t in self.project.video_tracks() for c in t.clips if c.id in self.tl.selected]
        video, _audio = self._selected_pair()
        if not ids and video is not None:
            ids = [video.id]
        if not ids:
            return
        name = COMPOSITE_MODES.get(mode, mode)
        self.edit(lambda p: p.set_props(ids, composite=mode), f"Composite mode {name}")

    def set_scaling(self, mode: str):
        """Resolve's Retime and Scaling > Scaling: on every chosen video clip (one Undo step); "" = Project Settings."""
        from . import scaling
        ids = [c.id for t in self.project.video_tracks() for c in t.clips if c.id in self.tl.selected]
        video, _audio = self._selected_pair()
        if not ids and video is not None:
            ids = [video.id]
        if not ids:
            return
        self.edit(lambda p: p.set_props(ids, scaling=mode), f"Scaling {scaling.MODES.get(mode, mode)}")

    def set_zoom_link(self, linked: bool):
        """Resolve's chain between Zoom X and Zoom Y, on every chosen video clip (one Undo step)."""
        ids = [c.id for t in self.project.video_tracks() for c in t.clips if c.id in self.tl.selected]
        video, _audio = self._selected_pair()
        if not ids and video is not None:
            ids = [video.id]
        if not ids:
            return
        self.edit(lambda p: edits.set_zoom_link(p, set(ids), linked), "Link Zoom" if linked else "Unlink Zoom")

    def set_flip(self, key: str, on: bool):
        """Resolve's Transform > Flip Horizontal / Vertical on every chosen video clip (one Undo step)."""
        ids = [c.id for t in self.project.video_tracks() for c in t.clips if c.id in self.tl.selected]
        video, _audio = self._selected_pair()
        if not ids and video is not None:
            ids = [video.id]
        if not ids or key not in ("flip_h", "flip_v"):
            return
        name = "Flip Horizontal" if key == "flip_h" else "Flip Vertical"
        self.edit(lambda p: p.set_props(ids, **{key: bool(on)}), name if on else f"{name} off")

    def set_channels(self, mode: str):
        """Resolve's Clip Attributes > Audio: which channels every chosen audio clip plays (one Undo step)."""
        from .project import CHANNELS
        ids = [c.id for t in self.project.audio_tracks() for c in t.clips if c.id in self.tl.selected]
        _video, audio = self._selected_pair()
        if not ids and audio is not None:
            ids = [audio.id]
        if not ids:
            return
        self.edit(lambda p: p.set_props(ids, channels=mode), f"Audio channels {CHANNELS.get(mode, mode)}")

    # ================================================================ keyframes
    def _kind_clip(self, kind: str):
        video, audio = self._selected_pair()
        return video if kind == "video" else audio

    def toggle_key(self, kind: str, key: str):
        """◆: a key at the playhead, or take the one there away (Resolve's)."""
        clip = self._kind_clip(kind)
        if clip is None:
            return
        at = self.player.position
        if not clip.start <= at < clip.end:
            self._say("warning", "Move the playhead onto the clip to add a keyframe.")
            return
        self.edit(lambda p: p.toggle_key(clip.id, key, at), "Keyframe")

    def jump_key(self, step: int, params=None, kind=None):
        """[ / ]: the previous / next keyframe of the selected clip(s) (or of `params` only)."""
        here = self.player.position
        found = []
        for k, clip in zip(("video", "audio"), self._selected_pair()):
            if clip is None or (kind is not None and k != kind):
                continue
            n = keyframes.neighbour(clip, params or keyframes.all_params(clip, k), here - clip.start, step)
            if n is not None:
                found.append(clip.start + n)
        if found:
            self.seek(min(found) if step > 0 else max(found))

    def key_menu(self, kind: str, key: str, where):
        """Right-click on a key: its easing, or delete it."""
        clip = self._kind_clip(kind)
        if clip is None:
            return
        rel = self.player.position - clip.start
        k = keyframes.key_at(clip, key, rel)
        if k is None:
            return
        self.ease_menu(clip.id, [key], rel, where)

    def ease_menu(self, clip_id: str, params, rel: int, where):
        """The easing menu for the key(s) at `rel` (the clip's frame) of `params` (POSITION's row is X and Y)."""
        c = self.project.find(clip_id)[1]
        params = [x for x in params if keyframes.key_at(c, x, rel)]
        if not params:
            return
        ease = keyframes.key_at(c, params[0], rel)[2]
        choice = self._ask("key_menu", (params[0], ease, where))
        if choice == "delete":
            self.edit(lambda p: [p.remove_key(clip_id, x, rel) for x in params], "Delete keyframe")
        elif choice in keyframes.KEY_EASES and choice != ease:
            self.edit(lambda p: [p.set_key_ease(clip_id, x, rel, choice) for x in params],
                      keyframes.EASE_NAMES[choice])

    # ================================================================ speed
    def speed_clip(self):
        """The selected clip whose speed the controls change: the video one, else the sound (never a still or title)."""
        for clip in self._selected_pair():
            if clip is not None and not self.project.media[clip.media].still:
                return clip
        return None

    def toggle_retime(self):
        """Ctrl+R: the retime controls (speed bar, points, chevrons) on the selected clips and their linked ones."""
        clip = self.speed_clip()
        if clip is None:
            self._say("warning", "Select a video or sound clip first.")
            return
        ids = set(self.project.linked([clip.id]))
        if ids <= self.tl.retime_ids:
            self.tl.retime_ids -= ids
        else:
            self.tl.retime_ids |= ids
        self.tl.update()
        self._sync()

    def toggle_retime_curve(self):
        """Ctrl+Shift+C: Resolve's Retime Curve over the selected clip (and its linked ones): the source frame each frame
        shows, with dots at the speed points to drag up or down. With no speed points yet, the retime controls open
        too, where points are added."""
        clip = self.speed_clip()
        if clip is None:
            self._say("warning", "Select a video or sound clip first.")
            return
        ids = set(self.project.linked([clip.id]))
        if ids <= self.tl.curve_ids:
            self.tl.curve_ids -= ids
        else:
            self.tl.curve_ids |= ids
            if not speed.points(clip):
                self.tl.retime_ids |= ids
        self.tl.update()
        self._sync()

    def change_speed(self):
        """R: Change Clip Speed for the whole selected clip."""
        clip = self.speed_clip()
        if clip is None:
            self._say("warning", "Select a video or sound clip first.")
            return
        at = self.player.position
        rel = max(0, min(clip.frames - 1, at - clip.start))
        segs = speed.clip_segments(clip)
        pct = speed.speed_at(clip, rel)
        m = self.project.media[clip.media]
        lo, hi = speed.source_at(clip, clip.src_in), speed.source_at(clip, clip.src_out)
        info = {"name": self.clip_name(clip), "pct": pct if len(segs) == 1 else 100.0,
                "source_frames": int(round(abs(hi - lo))) + 1 if pct else m.frames, "rate": self.project.rate,
                "reverse": pct < 0, "ripple": self.ripple_speed, "pitch": bool(clip.get("pitch")),
                "segments": len(segs)}
        got = self._ask("change_speed", info)
        if not got:
            return
        self.ripple_speed = bool(got["ripple"])
        settings.set("speed_ripple", self.ripple_speed)
        freeze = (at if clip.start <= at < clip.end else clip.start) if got["freeze"] else None
        self.edit(lambda p: p.change_speed(clip.id, got["pct"], got["reverse"], freeze, got["ripple"],
                                           got["pitch"]), "Change clip speed")

    def freeze_frame(self):
        """Shift+R (Resolve's Freeze Frame): the frame under the playhead held for the whole clip's length, in one
        step without the dialog. The clip is the chosen one under the playhead, else the one Match Frame would use;
        its linked sound goes silent for the same length (as Change Clip Speed's freeze)."""
        at = self._tl_frame()
        chosen = set(self._chosen_clips())
        clip = edits.clip_under(self.project, at, chosen)
        if clip is None:
            self._say("warning", "Put the playhead over a clip to freeze its frame.")
            return
        if self.project.media[clip.media].still or self.project.media[clip.media].kind != "file":
            self._say("warning", "Freeze Frame works on video clips, not stills, titles or compound clips.")
            return
        self.edit(lambda p: p.change_speed(clip.id, 0.0, False, at, False), "Freeze frame")

    def retime(self, op: str, frame=None, *args):
        """A retime control on the selected clip at `frame` (the playhead by default). The SPEED knob with the
        playhead off the clip changes the whole clip (Change Clip Speed, its direction kept)."""
        clip = self.speed_clip()
        if clip is None:
            return
        at = self.player.position if frame is None else frame
        if not clip.start <= at < clip.end:
            if op != "segment":
                self._say("warning", "Move the playhead onto the clip first.")
                return
            reverse = speed.speed_at(clip, 0) < 0
            self.edit(lambda p: p.change_speed(clip.id, args[0], reverse, ripple=self.ripple_speed),
                      "Change clip speed")
            return
        self._retime(clip.id, op, at, *args)

    RETIME_LABELS = {"segment": "Change speed", "reverse": "Reverse segment", "freeze": "Freeze frame",
                     "add_point": "Add speed point", "remove_point": "Remove speed point", "ramp": "Speed ramp"}

    def _retime(self, clip_id: str, op: str, at: int, *args):
        ripple = self.ripple_speed
        self.edit(lambda p: p.retime(clip_id, op, at, *args, ripple=ripple), self.RETIME_LABELS.get(op, "Retime"))

    def set_pitch(self, on: bool):
        """PITCH CORRECTION: the selected clip's sound keeps its pitch at other speeds (rubberband)."""
        clip = self.speed_clip()
        if clip is not None:
            ids = self.project.linked([clip.id])
            self.edit(lambda p: p.set_props(ids, pitch=bool(on)), "Pitch correction")

    def set_retime_process(self, process: str):
        """Retime Process (retime.py): Nearest or Frame Blend for the selected clip's picture (the linked sound has
        none of its own: the prop goes on the video clips of the link only)."""
        clip = self.speed_clip()
        if clip is None or process not in retime.PROCESSES:
            return
        ids = [i for i in self.project.linked([clip.id])
               if self.project.find(i)[0].kind == "video"]
        if not ids:
            self._say("warning", "Retime Process acts on a clip's picture: choose a video clip.")
            self._speed_info()
            return
        if all(retime.of(self.project.find(i)[1]) == process for i in ids):
            return
        self.edit(lambda p: p.set_props(ids, retime_process=process), "Retime process")

    def set_ripple(self, on: bool):
        self.ripple_speed = bool(on)
        settings.set("speed_ripple", self.ripple_speed)
        self._speed_info()

    def speed_menu(self, clip_id: str, frame: int, where):
        """A click on a speed segment's ▾ (or a right-click on a speed point): Resolve's retime menu."""
        c = self.project.find(clip_id)[1]
        rel = frame - c.start
        start = max([0] + [x for x in speed.points(c) if x <= rel])      # the segment's own speed point
        here = self.player.position - c.start
        info = {"pct": speed.speed_at(c, rel), "point": start or None, "ripple": self.ripple_speed,
                "pitch": bool(c.get("pitch")),
                "add": 0 < here < c.frames and here not in speed.points(c), "where": where,
                "ramp_in": bool(start), "ramp_out": any(x > rel for x in speed.points(c))}
        choice = self._ask("speed_menu", info)
        if not choice:
            return
        if isinstance(choice, tuple) and choice[0] == "speed":
            pct = choice[1]
            if pct is None:
                pct = self._ask("speed_value", abs(info["pct"]) or 100.0)
                if not pct:
                    return
            self._retime(clip_id, "segment", frame, float(pct))
        elif choice == "reset":
            self._retime(clip_id, "segment", frame, 100.0)
            if speed.speed_at(self.project.find(clip_id)[1], rel) < 0:
                self._retime(clip_id, "reverse", frame)
        elif choice in ("reverse", "freeze"):
            self._retime(clip_id, choice, frame)
        elif choice in ("ramp_in", "ramp_out"):
            self._retime(clip_id, "ramp", frame, choice[5:])
        elif choice == "add_point":
            self._retime(clip_id, "add_point", self.player.position)
        elif choice == "remove_point" and start:
            self._retime(clip_id, "remove_point", c.start + start)
        elif choice == "ripple":
            self.set_ripple(not self.ripple_speed)
        elif choice == "pitch":
            ids = self.project.linked([clip_id])
            self.edit(lambda p: p.set_props(ids, pitch=not info["pitch"]), "Pitch correction")

    def _speed_info(self):
        """The inspector's SPEED section for the selected clip: the segment under the playhead (else the first)."""
        clip = self.speed_clip()
        panel = self.inspector.speed
        panel.setVisible(clip is not None)
        if clip is None:
            return
        rel = max(0, min(clip.frames - 1, self.player.position - clip.start))
        pct = speed.speed_at(clip, rel)
        panel.show_info({"pct": pct, "fps": self.project.rate * abs(pct) / 100,
                         "duration": timecode(clip.frames, self.project.rate),
                         "segments": len(speed.clip_segments(clip)), "retimed": speed.retimed(clip),
                         "pitch": bool(clip.get("pitch")), "ripple": self.ripple_speed,
                         "process": retime.of(clip),
                         "video": self.project.find(clip.id)[0].kind == "video"})

    def speed_status(self):
        """(left, right, viewer) status texts while the selected clip is retimed or shows its controls, else None."""
        clip = self.speed_clip()
        if clip is None or not (speed.retimed(clip) or clip.id in self.tl.retime_ids):
            return None
        segs = speed.clip_segments(clip)
        name = self.clip_name(clip)
        left = (f"{name} AT {speed.label(segs[0][2])}" if len(segs) == 1
                else f"{name} RETIMED · {len(segs)} SEGMENTS")
        at = self.player.position
        viewer = ""
        if clip.start <= at < clip.end:
            pct = speed.speed_at(clip, at - clip.start)
            viewer = f"{name} · {speed.label(pct)}" + (f" · {self.project.rate * abs(pct) / 100:.3g} FPS" if pct
                                                       else "")
        return left, "R CHANGE CLIP SPEED · CTRL+R RETIME CONTROLS", viewer

    def key_count(self, clip) -> int:
        return sum(len(keyframes.of(clip, p)) for kind in keyframes.PARAMS for p in keyframes.PARAMS[kind]
                   if p != "volume" or self.project.find(clip.id)[0].kind == "audio")

    def _motion_path(self):
        """The viewer's motion path: where the selected clip's centre goes between its first and last position key."""
        video, _audio = self._selected_pair()
        p = self.project
        if (video is None or self.page != "EDIT" or self.project.is_title(video)
                or not (keyframes.animated(video, "x") or keyframes.animated(video, "y"))):
            self.viewer.set_path(None)
            return
        fs = keyframes.frames(video, ["x", "y"])
        pts = [(p.width / 2 + keyframes.value_at(video, "x", f), p.height / 2 - keyframes.value_at(video, "y", f))
               for f in range(fs[0], fs[-1] + 1)]
        knots = [i - fs[0] for i in fs]
        rel = self.player.position - video.start
        self.viewer.set_path(pts, knots, max(0, min(len(pts) - 1, rel - fs[0])), (p.width, p.height),
                             rel in fs and fs.index(rel), len(fs))

    # ================================================================ playback
    def toggle_cinema(self):
        """P / Ctrl+F: Resolve's Cinema Viewer, the viewer's picture alone over the whole screen (Esc or P leaves).
        While it's open the player makes frames at its size, and every key of the window works there too."""
        if self.cinema is not None:
            self.cinema.close()
            return
        from .cinema import CinemaViewer
        self.cinema = CinemaViewer(list(self.acts.values()), self.viewer.aspect)
        self.cinema.resized.connect(self._cinema_resized)
        self.cinema.closed.connect(self._cinema_closed)
        self.cinema.set_image(self.viewer.image)
        self.cinema.viewer.guides = set(self.viewer.guides)
        self.cinema.open()

    viewer_mode = "normal"                            # Resolve's Viewer Mode on the EDIT page

    def toggle_viewer_mode(self, mode: str):
        """Workspace > Viewer Mode: Enhanced Viewer hides the media pool and inspector so the viewer grows across the
        page; Full Screen Viewer (Shift+F) also hides the timeline, leaving the viewer and its transport. Choosing the
        mode that's on goes back to normal, as Resolve's toggles do."""
        self.set_viewer_mode("normal" if self.viewer_mode == mode else mode)

    def set_viewer_mode(self, mode: str):
        if mode not in VIEWER_MODES:
            mode = "normal"
        self.viewer_mode = mode
        if mode != "normal" and self.page != "EDIT":
            self.show_page("EDIT")
        self.pool_frame.setVisible(mode == "normal")
        self.insp_frame.setVisible(mode == "normal")
        self.tl_frame.setVisible(mode != "full")
        self.acts["enhancedviewer"].setChecked(mode == "enhanced")
        self.acts["fullviewer"].setChecked(mode == "full")

    def set_hw_decode(self, mode: str, wait: bool = False):
        """Playback > Hardware Decoding: which decoder reads video files for the viewer and DELIVER's renders.
        Each method is tried once in a separate process (hwdecode.works); a slow first answer runs on a thread
        (inline when `sync` or `wait`) and the viewer switches when it comes."""
        self.hw_mode = hwdecode.normal(mode)
        settings.set("hw_decode", self.hw_mode)
        if "hwdecode_" + self.hw_mode in self.acts:
            self.acts["hwdecode_" + self.hw_mode].setChecked(True)
        asked = self.hw_mode

        def find():
            chosen = hwdecode.method(asked)
            if self.sync or wait:
                self._hw_found(asked, chosen)
            else:
                try:
                    self._hw_news.emit(asked, chosen)
                except RuntimeError:          # the window closed meanwhile
                    pass
        if self.sync or wait:
            find()
        else:
            threading.Thread(target=find, daemon=True).start()

    def _hw_found(self, mode: str, chosen):
        if mode != self.hw_mode:          # asked again meanwhile
            return
        self.deliver.queue.hwaccel = chosen or ""
        if chosen == self.hw_method:
            return
        self.hw_method = chosen
        self.engine.hwaccel = chosen
        self._release_files()             # producers opened with the old decoder
        self._rebuild()

    def set_play_res(self, key: str):
        """Resolve's Timeline Proxy Resolution: frames read for the viewer (and the cinema viewer) at most this
        fraction of the project's size, so heavy timelines play smoothly; DELIVER always renders full size."""
        self.play_res = key if key in PLAY_RES else "full"
        settings.set("play_res", self.play_res)
        if "playres_" + self.play_res in self.acts:
            self.acts["playres_" + self.play_res].setChecked(True)
        if self.cinema is not None:
            self.cinema.viewer._emit_size()
        else:
            self.viewer._emit_size()

    def _frame_size(self, w, h):
        """The viewer's size, capped at the project's size divided by the playback resolution."""
        div = PLAY_DIVISOR[self.play_res]
        if div > 1:
            top = self.project.width / div
            if w > top:
                h, w = h * top / w, top
        self.player.frame_size(int(w), int(h))

    def _cinema_resized(self, w, h):
        self._frame_size(w, h)
        if not self.player.playing and self.timeline is not None:
            self.player.show_current()

    def screens(self):
        """The displays a clean feed can go to (tests may replace this)."""
        from PySide6.QtGui import QGuiApplication
        return list(QGuiApplication.screens())

    def set_clean_feed(self, index: int):
        """Workspace > Video Clean Feed: the timeline's picture full screen on display `index` (-1 = Off), as
        Resolve sends it to a second monitor; editing goes on in the main window. Never remembered: a display may be
        gone next time."""
        if self.clean_feed is not None:
            feed, self.clean_feed = self.clean_feed, None
            feed.close()
        screens = self.screens()
        if 0 <= index < len(screens):
            from .cinema import CleanFeed
            self.clean_feed = CleanFeed(self.viewer.aspect, screens[index])
            self.clean_feed.closed.connect(self._clean_feed_closed)
            self.clean_feed.set_image(self.viewer.image)
            self.clean_feed.open()
            self.activateWindow()

    def _clean_feed_closed(self):
        self.clean_feed = None

    def _fill_clean_feed(self):
        m = self.clean_feed_menu
        m.clear()
        shown = self.clean_feed.target if self.clean_feed is not None else None
        a = m.addAction("Off", lambda: self.set_clean_feed(-1))
        a.setCheckable(True)
        a.setChecked(shown is None)
        for i, sc in enumerate(self.screens()):
            g = sc.geometry()
            a = m.addAction(f"{sc.name() or 'Display'} {i + 1} ({g.width()} × {g.height()})",
                            lambda i=i: self.set_clean_feed(i))
            a.setCheckable(True)
            a.setChecked(sc is shown)
        return m.actions()

    def _cinema_closed(self):
        self.cinema = None
        self.viewer._emit_size()                      # frames at the viewer's own size again
        self.activateWindow()

    def _viewer_resized(self, w, h):
        if self.cinema is not None:                   # the cinema window decides the frame size while it's open
            return
        self._frame_size(w, h)
        if not self.player.playing and self.timeline is not None:
            self.player.show_current()

    # ------------------------------------------------------------------ recording (Fairlight)
    def arm_track(self, track_id: str | None):
        """Arm one audio track for recording (None disarms); a take always goes onto the armed track."""
        if self._rec is not None:
            self._say("info", "Stop recording first.")
            return
        if track_id is not None:
            try:
                recording.check(self.project, track_id)
            except EditError as e:
                self._say("warning", str(e))
                return
        self.armed = track_id
        self.tl.update()
        self._sync()

    def set_record_punch(self, on: bool):
        """Fairlight's punch-in: with In and Out both set, Record starts at In and stops itself at Out (remembered)."""
        self.record_punch = bool(on)
        if "recordpunch" in self.acts:
            self.acts["recordpunch"].setChecked(self.record_punch)
        settings.set("record_punch", "1" if on else "0")

    def set_record_countdown(self, seconds: int):
        """Playback > Record Countdown: Record waits this many seconds, counting down in the status line (remembered;
        0 = off)."""
        self.record_countdown = int(seconds)
        for secs in self.COUNTDOWNS:
            if f"countdown{secs}" in self.acts:
                self.acts[f"countdown{secs}"].setChecked(secs == self.record_countdown)
        settings.set("record_countdown", str(self.record_countdown))

    def toggle_record(self):
        if self._counting is not None:                 # Record again during the countdown: cancelled
            self.cancel_countdown()
        elif self._rec is None:
            if self.record_countdown:
                self.start_countdown()
            else:
                self.start_recording()
        else:
            self.stop_recording()
        self.acts["record"].setChecked(self._rec is not None or self._counting is not None)

    def start_countdown(self) -> bool:
        try:
            recording.check(self.project, self.armed)   # say what's missing now, not after the count
        except EditError as e:
            self._say("warning", str(e))
            return False
        self._counting = self.record_countdown
        self.status_left.setText(f"RECORDING IN {self._counting}")
        self._count_timer.start()
        return True

    def cancel_countdown(self):
        self._count_timer.stop()
        self._counting = None
        self.status_left.setText("RECORDING CANCELLED")
        self.acts["record"].setChecked(self._rec is not None)

    def _countdown_tick(self):
        if self._counting is None:
            self._count_timer.stop()
            return
        self._counting -= 1
        if self._counting > 0:
            self.status_left.setText(f"RECORDING IN {self._counting}")
            return
        self._count_timer.stop()
        self._counting = None
        self.start_recording()
        self.acts["record"].setChecked(self._rec is not None)

    def start_recording(self) -> bool:
        """Record from the playhead: the timeline plays (so you hear what you record against) while the sound
        input is written to "<track> Take <n>.wav" in the Recordings folder."""
        try:
            t = recording.check(self.project, self.armed)
        except EditError as e:
            self._say("warning", str(e))
            return False
        self.show_viewer("timeline")
        adr_cue, self.adr_next = self.adr_next, None    # an ADR take: always between the cue's In and Out
        punch = recording.punch(self.marks) if self.record_punch or adr_cue else None
        try:
            if self.recording_input is not None:
                inp = self.recording_input
            else:
                from . import mic
                inp = mic.MicInput(self)
            where = recording.folder(self.path, settings.get("record_folder", "") or None)
            writer = recording.Writer(recording.take_path(where, t.name), inp.rate, inp.channels)
        except (OSError, ValueError) as e:
            self._say("warning", f"PR7-VE can't record: {e}")
            return False
        if punch is not None:                           # punch-in: from In, so the take lines up with it
            self.player.stop()
            self.seek(punch[0])
        self._rec = {"writer": writer, "input": inp, "track": t.id, "frame": self._tl_frame(),
                     "out": punch[1] if punch is not None else None, "adr": adr_cue}
        try:
            inp.start(writer.write)
        except OSError as e:
            writer.close()
            self._rec = None
            self._say("warning", f"PR7-VE can't record: {e}")
            return False
        self.player.play(1)
        self.status_left.setText(f"RECORDING ON {t.name.upper()} · {writer.path.name}")
        return True

    def stop_recording(self):
        """Stop, keep the take and put it on the armed track where recording started (one Undo step)."""
        rec, self._rec = self._rec, None
        if rec is None:
            return None
        self.player.stop()
        rec["input"].stop()
        path = rec["writer"].close()
        if "record" in self.acts:
            self.acts["record"].setChecked(False)
        if path is None:
            self._say("info", "Nothing was recorded.")
            return None
        try:
            info = build.probe(self.engine, str(path))
        except OSError as e:
            self._say("warning", f"PR7-VE can't read the take {path.name}: {e}")
            return None
        made = []

        def job(p):
            m = p.add_media(str(path), info)
            made.append(m)
            recording.place(p, rec["track"], rec["frame"], m.id, rec.get("out"))
            if rec.get("adr"):                       # an ADR take joins its cue in the same Undo step
                try:
                    adr.add_take(p, rec["adr"], m.id)
                except EditError:
                    pass                             # the cue went while recording: the take stays on the track
        if not self.edit(job, "Record"):
            return None
        self.analyser.add(made[0])
        self.pool.set_project(self.project)
        self.status_left.setText(f"{path.name} recorded: {rec['writer'].seconds():.1f} s")
        if self._adr is not None:
            self._adr.refresh(rec.get("adr"))
        return made[0]

    def elastic_wave(self):
        """Fairlight's Elastic Wave (elastic.py): the sound at the In moves to the playhead inside its audio clip, the
        clip's ends staying put, pitch kept. Rendered on a thread as a WAV beside the media (Render in Place's folder),
        then swapped in as one Undo step; Reset Elastic Wave goes back to the recording."""
        from . import elastic
        if getattr(self, "_job", None) is not None:
            return self._say("info", "Another job is still running.")
        at, to = self.marks[0], self._tl_frame()
        if at is None:
            return self._say("info", "Set an In on the sound to move, then put the playhead where it should be.")
        p = self.project
        try:
            cid = elastic.clip_at(p, at, self.tl.selected)
            _t, c, _m = elastic.audio_clip(p, cid)
            marks = elastic.add_anchor(c, p.rate, at - c.start, to - c.start)
        except EditError as e:
            return self._say("info", str(e))
        mid, first, last = elastic.original(p, c)
        path = p.media[mid].path
        out = denoise.out_path(self._render_folder([cid]), p.media[mid].name or "Sound", False)
        out = out.with_name(out.name.replace("(noise reduced)", "(elastic)"))
        state = self._clip_state(cid)

        def work(eng, progress, stop):
            x = denoise.read(eng, path, first, last, progress, stop)
            if x is None:
                return None
            denoise.write_wav(out, elastic.render(x, [tuple(m) for m in marks]))
            return {"path": str(out), "info": build.probe(eng, str(out))}

        def done(got):
            if got is None:
                return
            if "error" in got:
                return self._say("warning", "Elastic Wave couldn't render the sound: " + got["error"])
            if self._clip_state(cid) != state:
                return self._say("info", "The clip changed while Elastic Wave worked: try again.")
            self.edit(lambda q: elastic.apply(q, cid, q.add_media(got["path"], got["info"]).id,
                                              got["info"]["frames"], marks), "Elastic Wave")
        if not self.run_job("Elastic Wave", work, done):
            self._say("info", "Another job is still running.")

    def detect_transients(self):
        """Fairlight's transient detection (transients.py) on the chosen audio clips, else the one under the playhead:
        read on a thread, then orange "Transient" clip markers in one Undo step (Shift+Up / Shift+Down go to them)."""
        from . import elastic, transients
        if getattr(self, "_job", None) is not None:
            return self._say("info", "Another job is still running.")
        p = self.project
        ids = [i for i in self._sound_clips() if p.find(i)[0].kind == "audio"]
        if not ids:
            try:
                ids = [elastic.clip_at(p, self._tl_frame() + 1, self.tl.selected)]
            except EditError:
                return self._say("info", "Choose an audio clip, or put the playhead on one.")
        jobs = []
        for i in ids:
            c = p.find(i)[1]
            m = p.media[c.media]
            if m.still or m.kind in ("compound", "timeline", "multicam") or c.get("retime"):
                continue
            jobs.append((i, m.path, c.src_in, c.src_out, self._clip_state(i)))
        if not jobs:
            return self._say("info", "Transients are found in sound files' clips at 100 % speed.")
        fps = p.rate

        def work(eng, progress, stop):
            got = {}
            for i, path, a, b, _s in jobs:
                x = denoise.read(eng, path, a, b, None, stop)
                if x is None:
                    return None
                got[i] = transients.frames(x, fps)
            return got

        def done(got):
            if got is None or "error" in got:
                return self._say("warning", "Transients couldn't be read: " + got["error"]) if got else None
            ok = {i: f for i, f in got.items() if any(j[0] == i and j[4] == self._clip_state(i) for j in jobs)}
            n = []
            if ok and self.edit(lambda q: n.extend(transients.mark(q, i, f) for i, f in ok.items()),
                                "Detect Transients"):
                self.status_left.setText(f"{sum(n)} TRANSIENT{'S' if sum(n) != 1 else ''} MARKED")
        if not self.run_job("Detect Transients", work, done):
            self._say("info", "Another job is still running.")

    def oscillator(self):
        """Fairlight's Oscillator: a tone, noise or beep (oscillator.py) written as a WAV in the data folder and edited
        onto the armed audio track (else the first unlocked one) from the playhead, In to Out when both are set, else
        10 s. One Undo step; the file joins the media pool."""
        from . import oscillator
        p = self.project
        tracks = [t for t in p.tracks if t.kind == "audio" and not t.locked]
        track = next((t for t in tracks if t.id == self.armed), tracks[0] if tracks else None)
        if track is None:
            return self._say("info", "Add an unlocked audio track for the oscillator.")
        a, b = self.marks
        start, frames = (a, b - a + 1) if a is not None and b is not None and b >= a else \
            (self._tl_frame(), int(round(10 * p.rate)))
        got = self._ask("oscillator", {"kind": "tone", "freq": 1000.0, "level": -18.0})
        if not got:
            return
        try:
            x = oscillator.signal(got["kind"], frames / p.rate, float(got["freq"]), float(got["level"]))
        except ValueError as e:
            return self._say("info", str(e))
        folder = proxies.fallback_dir().parent / "Oscillator"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / oscillator.name(got["kind"], float(got["freq"]), float(got["level"]))
        k = 2
        while path.exists():
            path = path.with_name(f"{path.stem.rsplit(' (', 1)[0]} ({k}).wav")
            k += 1
        denoise.write_wav(path, x)
        info = build.probe(self.engine, str(path))

        def apply(q):
            m = q.add_media(str(path), info)
            q.place(m.id, None, track.id, start, 0, min(m.frames, frames) - 1)
        if self.edit(apply, "Oscillator"):
            self.status_left.setText(f"{oscillator.KINDS[got['kind']].upper()} ON {track.name.upper()}")

    dialogue_ref = None      # Dialogue Matcher's learned reference: {"name", "profile"} (matcher.profile), this session

    def _one_sound_clip(self):
        ids = [i for i in self._sound_clips() if self.project.find(i)[0].kind == "audio"]
        return ids[0] if ids else None

    def learn_dialogue(self):
        """Fairlight's Dialogue Matcher, step one: learn the chosen audio clip's tone and level (matcher.profile)."""
        from . import matcher
        cid = self._one_sound_clip()
        if cid is None:
            return self._say("info", "Choose the audio clip whose sound the others should match.")
        c = self.project.find(cid)[1]
        m = self.project.media[c.media]
        path, a, b, name = m.path, c.src_in, c.src_out, m.name

        def work(eng, progress, stop):
            x = denoise.read(eng, path, a, b, progress, stop)
            return None if x is None else {"profile": matcher.profile(x)}

        def done(got):
            if got is None or "error" in got:
                return self._say("warning", "The reference couldn't be read: " + got["error"]) if got else None
            self.dialogue_ref = {"name": name, "profile": got["profile"]}
            self.status_left.setText(f"DIALOGUE REFERENCE LEARNED FROM {name.upper()}")
        if not self.run_job("Dialogue Matcher", work, done):
            self._say("info", "Another job is still running.")

    def match_dialogue(self):
        """Step two: the chosen audio clips take the reference's tone and level (matcher.match), written beside the
        media and swapped in as one Undo step; Restore Original Sound goes back."""
        from . import matcher
        if self.dialogue_ref is None:
            return self._say("info", "Learn a reference first: choose a clip, then Dialogue Matcher: Learn Reference.")
        p = self.project
        ids = [i for i in self._sound_clips() if p.find(i)[0].kind == "audio"]
        if not ids:
            return self._say("info", "Choose the audio clips to match.")
        ref = self.dialogue_ref["profile"]
        folder = self._render_folder(ids)
        jobs = []
        for i in ids:
            c = p.find(i)[1]
            m = p.media[c.media]
            out = denoise.out_path(folder, m.name or "Sound", False)
            out = out.with_name(out.name.replace("(noise reduced)", "(matched)"))
            while any(str(out) == str(j[4]) for j in jobs):
                out = out.with_name(out.stem + " b" + out.suffix)
            jobs.append((i, m.path, c.src_in, c.src_out, out, self._clip_state(i)))

        def work(eng, progress, stop):
            got = {}
            for i, path, a, b, out, _s in jobs:
                x = denoise.read(eng, path, a, b, None, stop)
                if x is None:
                    return None
                denoise.write_wav(out, matcher.match(x, ref))
                got[i] = (str(out), build.probe(eng, str(out)))
            return got

        def done(got):
            if got is None or "error" in got:
                return self._say("warning", "The dialogue couldn't be matched: " + got["error"]) if got else None
            states = {j[0]: j[5] for j in jobs}
            got = {i: v for i, v in got.items() if self._clip_state(i) == states[i]}

            def apply(q):
                for i, (path, info) in got.items():
                    denoise.swap(q, i, q.add_media(path, info).id, info["frames"])
            if got and self.edit(apply, "Dialogue Matcher"):
                self.status_left.setText(f"{len(got)} CLIP{'S' if len(got) != 1 else ''} MATCHED TO "
                                         f"{self.dialogue_ref['name'].upper()}")
        if not self.run_job("Dialogue Matcher", work, done):
            self._say("info", "Another job is still running.")

    def vca_masters(self, show: bool = True):
        """Fairlight's VCA masters: four faders, each turning its tracks up or down on top of their own faders. A drag is
        one Undo step (from press to release). Returns the window (tests)."""
        from .vca_panel import VcaPanel
        if getattr(self, "_vca", None) is None:
            self._vca = VcaPanel(self)
        self._vca.refresh()
        if show:
            self._vca.show()
            self._vca.raise_()
        return self._vca

    def reset_elastic_wave(self):
        from . import elastic
        try:
            cid = elastic.clip_at(self.project, self._tl_frame(), self.tl.selected)
        except EditError as e:
            return self._say("info", str(e).replace("at the In to stretch", "under the playhead"))
        if self.project.find(cid)[1].props.get("elastic"):
            self.edit(lambda p: elastic.reset(p, cid), "Reset Elastic Wave")

    def adr_panel(self, show: bool = True):
        """Fairlight's ADR panel (adr_panel.py), one per window, following the open timeline. Returns it (tests)."""
        from .adr_panel import AdrPanel
        if self._adr is None:
            self._adr = AdrPanel(self)
        else:
            self._adr.refresh()
        if show:
            self._adr.show()
            self._adr.raise_()
        return self._adr

    def set_dual_viewer(self, on: bool):
        """Workspace > Single Viewer Mode (Resolve's): off = two viewers side by side, the source on the left and the
        timeline on the right. One player plays the live side (the one last clicked, or Q); the other viewer keeps
        the last frame it showed, so a source frame and the timeline's frame can be seen together (remembered)."""
        on = bool(on)
        if on == self.dual_viewer:
            self.acts["singleviewer"].setChecked(not on)
            return
        self.dual_viewer = on
        self.acts["singleviewer"].setChecked(not on)
        settings.set("single_viewer", "0" if on else "1")
        self.source_box.setVisible(on)
        if on:
            if self.viewing == "source":               # the source moves to its own viewer; the timeline's frame back
                self.source_viewer.set_image(self.viewer.image)
                self._timeline_still()
            else:
                self._source_still()
        else:
            self.source_viewer.set_image(QImage())
        self._viewer_titles()
        if self.timeline is not None:
            self.player.show_current()

    def _viewer_titles(self):
        side = self.viewing
        if self.dual_viewer:                          # both titles stay; the live side's is the bright one
            self.viewer_title.setText("TIMELINE VIEWER")
            self.source_label.setText(self._source_title())
            self.source_label.setEnabled(side == "source")
            self.viewer_title.setEnabled(side != "source")
        else:
            self.viewer_title.setText(self._source_title() if side == "source" else "TIMELINE VIEWER")
            self.viewer_title.setEnabled(True)

    def _still(self, producer, at, length):
        """A frame of a side that isn't playing, read while the player is stopped (MLT: one thread at a time)."""
        if producer is None or length <= 0 or self.player.playing:
            return None
        p = self.project
        w = max(2, self.viewer.width() // 2 * 2) or 640
        h = max(2, int(round(w / max(0.05, p.width / p.height))) // 2 * 2)
        pic = producer.picture(max(0, min(at, length - 1)), w, h)
        return QImage(pic.rgba, pic.width, pic.height, QImage.Format.Format_RGBA8888).copy()

    def _timeline_still(self):
        if self.timeline is not None:
            img = self._still(self.timeline.producer, self._tl_pos, self.project.length)
            if img is not None:
                self.viewer.set_image(img)

    def _source_still(self):
        if self.source is not None and self.source_tl is not None:
            img = self._still(self.source_tl.producer, self.source["pos"], self.source["length"])
            if img is not None:
                self.source_viewer.set_image(img)
        else:
            self.source_viewer.set_image(QImage())

    def _shown(self, img, position):
        if self.viewing == "source":                  # a media file: only the viewer, its timecode and marks follow
            self.source["pos"] = position
            self.viewer.set_strokes([])                # annotations belong to the timeline's markers
            self._scopes_follow(img)
            img = self._viewer_picture(img)
            (self.source_viewer if self.dual_viewer else self.viewer).set_image(img)
            self._source_wave(position)
            if self.cinema is not None:
                self.cinema.set_image(img)
            if self.clean_feed is not None:
                self.clean_feed.set_image(img)
            self.tc.setText(timecode(position, self.project.rate))
            self._tc_follow()
            self.scrubber.set(position, self.source["length"], tuple(self.source["marks"]))
            if self.transcript.media_id == self.source["media"] and self.transcript.words:
                self.transcript.follow(transcripts.word_at_frame(self.transcript.words, position, self.project.rate))
            return
        rec = self._rec
        if rec is not None and rec.get("out") is not None and position > rec["out"] and not rec.get("ending"):
            rec["ending"] = True                        # punch-out: past Out the take ends by itself
            QTimer.singleShot(0, self.stop_recording)
        if self.follow_playhead and self.page in ("EDIT", "COLOR", "AUDIO"):
            self._follow_selection(position)
        if self.selected_title() is not None:
            self._title_box()
        if self.transform_overlay:
            self._xform_box()
        if self.tl.selected and not self.player.playing:
            self.inspector.update_values(position)
            self._motion_path()
            self._speed_info()
        elif self.tl.selected:
            self.inspector.update_values(position)
        if self.page == "COLOR":
            img = self.color.shown(img, position)
        self._scopes_follow(img)
        img = self._viewer_picture(img)
        self.viewer.set_wave(None)
        self.viewer.set_image(img)
        if self.cinema is not None:
            self.cinema.set_image(img)
        if self.clean_feed is not None:
            self.clean_feed.set_image(img)
        self.tc.setText(starttc.at(self.project, position))
        self._tc_follow()
        self.audio.shown(position)
        self.scrubber.set(position, self.project.length, tuple(self.marks))
        under = markers.at_or_over(self.project, position)
        self.viewer.set_strokes(markers.strokes_of(self.project.markers[under]) if under is not None else [])
        if under != getattr(self, "_marker_under", None):
            self._marker_under = under                  # the viewer names the marker under the playhead
            self._sync()
        if self.player.playing:
            self.tl.follow(position)
        else:
            self.tl.playhead = position
            self.tl.update()
        if self.page == "CUT":
            self.cut_page.shown(position)
        self._multicam_refresh(position)
        if self.show_offline:
            self._offline_follow(position)

    def _source_wave(self, position: int):
        """A sound-only file in the source viewer shows its waveform (the pool's peaks), played part, In / Out."""
        s = self.source
        target = self.source_viewer if self.dual_viewer else self.viewer
        m = self._wave_media()
        if m is None:
            target.set_wave(None)
            return
        asked = self.__dict__.setdefault("_wave_asked", set())
        if m.id not in self.analyser.peaks and m.id not in asked:
            asked.add(m.id)                             # a file from Media Storage: read its peaks now
            self.analyser.add(m)
        target.set_wave({"peaks": list(self.analyser.peaks.get(m.id, ())), "pos": position, "length": s["length"],
                         "marks": tuple(s["marks"])})

    def _wave_follow(self, media_id: str):
        m = self._wave_media()
        if m is not None and m.id == media_id:
            self._source_wave(self.source["pos"])

    def _wave_media(self):
        s = self.source
        if not s or self.viewing != "source" or s.get("tape"):
            return None
        mid = s.get("media")
        m = self.project.media.get(mid) or (self._source_media(mid) if hasattr(self, "_source_media") else None)
        return m if m is not None and getattr(m, "audio", False) and not getattr(m, "video", True) else None

    def _edit_metered(self, _meters):
        """The EDIT page's meters follow each played frame (the AUDIO page's `Meters` has the levels already)."""
        if self.edit_meters.isVisibleTo(self) and self.page in ("EDIT", "CUT"):
            self.edit_meters.refresh()

    def set_edit_meters(self, on: bool):
        """View > Audio Meters: the meters beside the EDIT timeline (remembered)."""
        settings.set("edit_meters", "1" if on else "0")
        self.edit_meters.setVisible(on)
        if self.acts["editmeters"].isChecked() != on:
            self.acts["editmeters"].setChecked(on)
        if on:
            self.edit_meters.refresh()

    def _probe(self, producer):
        """The player's thread, after each frame played with sound: the meters (the timeline is the player's then)."""
        tl = self.timeline
        out = {"levels": tl.levels() if tl is not None and tl.producer is producer else {}}
        if self.loudness_meter is not None:
            out["loudness"] = audio.read_loudness(self.loudness_meter)
        return out

    playhead_shadow = False     # View > Show Playhead Shadow; read from the setting when the menus are made

    def _timeline_views(self):
        return (self.tl, self.audio.tl) + (self.cut_page.timelines() if hasattr(self, "cut_page") else ())

    def set_playhead_shadow(self, on: bool):
        """View > Show Playhead Shadow (Resolve's): a faint line where timeline playback last started (remembered)."""
        self.playhead_shadow = bool(on)
        settings.set("playhead_shadow", "1" if on else "0")
        if self.acts["playheadshadow"].isChecked() != self.playhead_shadow:
            self.acts["playheadshadow"].setChecked(self.playhead_shadow)
        for tl in self._timeline_views():
            if not on:
                tl.shadow = None
            tl.update()

    WAVE_ZOOMS = (1.0, 2.0, 4.0, 8.0, 16.0)       # Fairlight's waveform zoom steps (Alt+Shift+wheel, View menu)
    wave_zoom = 1.0

    def set_wave_zoom(self, zoom: float, save: bool = True):
        """Draw every timeline's waveforms `zoom` times taller (clipped at the lane), so quiet sound can be seen.
        Only the drawing: the sound is unchanged. Remembered."""
        zoom = min(self.WAVE_ZOOMS, key=lambda z: abs(z - float(zoom)))
        self.wave_zoom = zoom
        if save:
            settings.set("wave_zoom", zoom)
        for tl in self._timeline_views():
            tl.wave_zoom = zoom
            tl.update()

    def set_meter_reference(self, db, save: bool = True):
        """Fairlight's meter alignment: a pink mark at `db` dBFS (None = no mark) on every meter (AUDIO page,
        strips, EDIT meters), so levels can be set against a house reference. Drawing only. Remembered."""
        if db not in (None, ""):
            db = min((r for r in audio_page.REFERENCES if r is not None), key=lambda r: abs(r - float(db)))
        else:
            db = None
        audio_page.REFERENCE = db
        if save:
            settings.set("meter_reference", "" if db is None else db)
        key = "meterref_none" if db is None else f"meterref_{int(-db)}"
        if key in getattr(self, "acts", {}):
            self.acts[key].setChecked(True)
        self.audio.update()
        for w in self.audio.findChildren(QWidget):
            w.update()
        self.edit_meters.update()

    def set_rectified(self, on: bool, save: bool = True):
        """Resolve's rectified waveforms: every timeline draws each peak up from the clip's foot over the whole
        height, instead of centred. Drawing only. Remembered."""
        on = bool(on)
        if save:
            settings.set("wave_rectified", "1" if on else "0")
        if "rectified" in getattr(self, "acts", {}):
            self.acts["rectified"].setChecked(on)
        for tl in self._timeline_views():
            tl.rectified = on
            tl.update()

    def step_wave_zoom(self, direction: int):
        i = self.WAVE_ZOOMS.index(self.wave_zoom) if self.wave_zoom in self.WAVE_ZOOMS else 0
        self.set_wave_zoom(self.WAVE_ZOOMS[max(0, min(len(self.WAVE_ZOOMS) - 1, i + direction))])

    def _play_state(self, speed):
        self.transport["play"].setChecked(speed > 0)
        if speed and self.playhead_shadow and self.viewing == "timeline" and getattr(self.player, "started", None):
            for tl in self._timeline_views():
                tl.shadow = int(self.player.started[0])
                tl.update()
        self._sync()

    def seek(self, frame: int):
        self.player.seek(frame)

    def stop(self):
        self.player.stop()
        self.player.show_current()

    def step(self, n: int):
        self.seek(self.player.position + n)

    def step_second(self, direction: int):
        """Shift+Left / Shift+Right (Resolve's): the playhead a second back / on, in whichever viewer shows."""
        self.step(direction * max(1, int(round(self.project.rate))))

    def go_start(self):
        self.seek(0)

    def go_end(self):
        self.seek(self._side_length())                  # the end: after the last frame (Resolve's End)

    def jump_edit(self, direction: int):
        """Up / Down: the previous / next edit point (any clip's start or end, or the end); on the COLOR page the
        previous / next clip in the clip strip (Resolve's)."""
        if self.page == "COLOR" and self.viewing == "timeline":
            self.color.step_clip(direction)
            return
        if self.viewing == "source":
            pts = [0, self.source["length"]]
        else:
            pts = sorted({0, self.project.length} | {x for t in self.project.tracks for c in t.clips
                                                     for x in (c.start, c.end)})
        here = self.player.position
        nxt = [x for x in pts if (x > here if direction > 0 else x < here)]
        if nxt:
            self.seek(min(nxt) if direction > 0 else max(nxt))

    def _side_marks(self) -> list:
        """The In / Out of what the viewer shows: the source's (frames of the media) or the timeline's."""
        return self.source["marks"] if self.viewing == "source" else self.marks

    def _side_length(self) -> int:
        return self.source["length"] if self.viewing == "source" else self.project.length

    def mark(self, which: int):
        marks = self._side_marks()
        pos = self.player.position
        if self.viewing == "source":
            pos = min(pos, self.source["length"] - 1)   # a source mark is a frame of the media
        marks[which] = pos
        if marks[0] is not None and marks[1] is not None and marks[0] > marks[1]:
            marks[1 - which] = None
        self._sync()
        self.scrubber.set(self.player.position, self._side_length(), tuple(marks))

    def clear_mark(self, which: int):
        """Alt+I / Alt+O: clear the In or the Out alone (of the side the viewer shows)."""
        marks = self._side_marks()
        marks[which] = None
        self._sync()
        self.scrubber.set(self.player.position, self._side_length(), tuple(marks))

    def go_mark(self, which: int):
        """Shift+I / Shift+O: the playhead to the In / Out."""
        at = self._side_marks()[which]
        if at is None:
            self._say("info", f"There's no {'In' if which == 0 else 'Out'} to go to.")
            return
        self.seek(at)

    def mark_clip(self):
        """X: In and Out around the clip under the playhead; in the source viewer, around the whole file."""
        if self.viewing == "source":
            self.source["marks"][:] = [0, self.source["length"] - 1]
        else:
            try:
                self.marks[:] = list(edits.clip_marks(self.project, self.player.position, self.tl.selected))
            except EditError as e:
                self._say("info", str(e))
                return
        self._sync()
        self.scrubber.set(self.player.position, self._side_length(), tuple(self._side_marks()))

    def mark_selection(self):
        """Shift+A (Resolve's Mark Selection): the timeline's In and Out around the chosen clips."""
        try:
            a, b = edits.selection_marks(self.project, self._chosen_clips())
        except EditError as e:
            return self._say("info", str(e))
        if self.viewing == "source":
            self.show_viewer("timeline")
        self.marks[:] = [a, b]
        self._sync()
        self.scrubber.set(self.player.position, self._side_length(), tuple(self._side_marks()))

    def delete_tracks(self, ids, label="Delete track"):
        if not ids:
            return self._say("info", "There are no empty tracks to delete.")
        n = []
        if self.edit(lambda q: n.append(edits.delete_tracks(q, ids)), label):
            alive = {c.id for t in self.project.tracks for c in t.clips}
            self.tl.selected = self.tl.selected & alive        # clips on a deleted track aren't chosen any more
            self._selection_changed()

    def delete_empty_tracks(self):
        self.delete_tracks(edits.empty_tracks(self.project), "Delete empty tracks")

    def track_menu(self, track_id: str, at):
        """Right-click on a track's head (Resolve's): Add Track above / below, Move Track Up / Down, Change Track Name,
        Change Track Color, Delete Track, Delete Empty Tracks."""
        t = self.project.track(track_id)
        what = self._ask("track_menu", (t, at))
        if what:
            self.track_action(track_id, what)

    def track_action(self, track_id: str, what: str):
        """One of the track menu's choices (each one Undo step): "add_above" / "add_below", "up" / "down", "rename",
        "color_<name>" / "color_none", "delete", "delete_empty"."""
        t = self.project.track(track_id)
        if what == "delete":
            self.delete_tracks([track_id])
        elif what == "delete_empty":
            self.delete_empty_tracks()
        elif what in ("add_above", "add_below"):
            self.edit(lambda p: edits.add_track_next_to(p, track_id, what == "add_above"), "Add Track")
        elif what == "duplicate":
            self.edit(lambda p: edits.duplicate_track(p, track_id), "Duplicate Track")
        elif what == "select_all":
            self.select_track(track_id)
        elif what in ("up", "down"):
            self.edit(lambda p: edits.move_track_order(p, track_id, what == "up"),
                      "Move Track Up" if what == "up" else "Move Track Down")
        elif what in ("all_lock", "all_unlock", "all_hide", "all_show"):
            flag = "locked" if what in ("all_lock", "all_unlock") else "hidden"
            on = what in ("all_lock", "all_hide")
            kind = t.kind
            self.edit(lambda p: edits.set_all_tracks(p, kind, flag, on),
                      {"all_lock": "Lock tracks", "all_unlock": "Unlock tracks", "all_hide": "Hide tracks",
                       "all_show": "Show tracks"}[what])
        elif what == "rename":
            name = self._ask("track_name", t.name)
            if name is not None and name != t.name:
                self.edit(lambda p: edits.rename_track(p, track_id, name), "Rename Track")
        elif what == "caption_style":
            values = self._ask("caption_style", (t.name, subtitles.style(t)))
            if values and values != subtitles.style(t):
                self.edit(lambda p: subtitles.set_style(p, track_id, **values), "Caption Style")
        elif what == "language":                       # Resolve's subtitle track language
            code = self._ask("subtitle_language", (t.name, subtitles.language(t)))
            if code is not None and code != subtitles.language(t):
                self.edit(lambda p: subtitles.set_language(p, track_id, code), "Subtitle Language")
        elif what == "clear_automation":
            from . import automation
            if automation.active(t):
                self.edit(lambda p: p.track(track_id).props.pop(automation.KEY, None), "Clear Fader Automation")
        elif what == "arm":
            self.arm_track(None if self.armed == track_id else track_id)
        elif what == "invert":
            self.edit(lambda p: p.set_track_props(track_id, invert=not p.track(track_id).get("invert")),
                      "Invert Polarity")
        elif what.startswith("format_"):
            kind = what[7:]
            if kind in ("mono", "stereo") and (t.get("format") or "stereo") != kind:
                self.edit(lambda p: p.set_track_props(track_id, format=kind), "Track type")
        elif what.startswith("vca_"):
            from . import vca
            g = what[4:].replace("none", "")
            if g != vca.of(t):
                self.edit(lambda p: vca.assign(p, track_id, g), "VCA Master")
        elif what == "solo_safe":
            self.edit(lambda p: p.set_track_props(track_id, solo_safe=not p.track(track_id).get("solo_safe")),
                      "Solo Safe")
        elif what == "clear_pan_automation":
            from . import automation
            if automation.active(t, "pan"):
                self.edit(lambda p: p.track(track_id).props.pop(automation.KEYS["pan"], None), "Clear Pan Automation")
        elif what == "track_fx":
            effects = self._ask("track_fx", (t.name, fx.of(t)))
            if effects is not None and effects != fx.of(t):
                self.edit(lambda p: fx.set_all(p, track_id, effects), "Track FX")
        elif what == "ducking":
            from . import ducking
            others = [(x.id, x.name) for x in self.project.audio_tracks() if x.id != track_id]
            values = self._ask("ducking", (t.name, others, ducking.settings(t)))
            if values is None:
                return
            try:
                values = ducking.check(self.project, track_id, values)
            except ValueError as e:
                self._say("info", str(e))
                return
            if values != ducking.settings(t):
                self.edit(lambda p: p.track(track_id).props.update(values), "Ducking")
        elif what.startswith("bus_"):
            self.route_to_bus(track_id, what[len("bus_"):])
        elif what.startswith("send_"):
            self.track_send(track_id, what[len("send_"):])
        elif what.startswith("gang_"):
            from . import gangs
            group = what[len("gang_"):]
            if group != gangs.of(t):
                self.edit(lambda p: gangs.set_group(p, track_id, group), "Fader Group")
        elif what.startswith("color_"):
            color = what[len("color_"):]
            color = None if color == "none" else color
            if color != t.get("track_color"):
                self.edit(lambda p: edits.set_track_color(p, track_id, color), "Track Color")

    def route_to_bus(self, track_id: str, bus: str):
        """Send an audio track to MAIN ("main"), a bus (its id) or a new one ("new": asks for its name)."""
        from . import busses
        t = self.project.track(track_id)
        if bus == "new":
            name = self._ask("bus_name", f"Bus {len(self.project.busses) + 1}")
            if not name:
                return

            def made(p):
                b = busses.add(p, name)
                busses.route(p, track_id, b["id"])
            self.edit(made, "New Bus")
            return
        bus = "" if bus == "main" else bus
        if bus != busses.of(self.project, t):
            self.edit(lambda p: busses.route(p, track_id, bus), "Bus Assign")

    def track_send(self, track_id: str, aux_id: str):
        """A track's send to an aux (Fairlight's Sends): asks its level (dB), or to remove it; "new" makes an aux
        (asking its name, with a reverb on it) and sends to it at 0 dB."""
        from . import auxsends
        t = self.project.track(track_id)
        if aux_id == "new":
            name = self._ask("aux_name", f"Aux {len(self.project.auxes) + 1}")
            if not name:
                return

            def made(p):
                aux = auxsends.add(p, name)
                aux["fx"] = [fx.new("reverb")]
                auxsends.set_send(p, track_id, aux["id"], 0.0)
            self.edit(made, "New Aux")
            return
        aux = auxsends.find(self.project, aux_id)
        if aux is None:
            return
        now = auxsends.sends_of(t).get(aux_id)
        got = self._ask("send_level", (t.name, aux["name"], now))
        if got is None:
            return
        level = None if got == "remove" else float(got)
        if level != now:
            self.edit(lambda p: auxsends.set_send(p, track_id, aux_id, level), "Send")

    def aux_format(self):
        """Fairlight's aux busses: name, level, mute and effect of each aux; add and remove them (sends go with)."""
        from . import auxsends
        rows = self._ask("aux_format", [dict(a, effect=auxsends.effect_kind(a)) for a in self.project.auxes])
        if rows is None:
            return
        clean = [{"id": r.get("id"), "name": r.get("name", ""), "level": float(r.get("level", 0.0)),
                  "mute": bool(r.get("mute")), "effect": r.get("effect", "")} for r in rows]
        if [(r["id"], r["name"], r["level"], r["mute"], r["effect"]) for r in clean] == \
                [(a["id"], a["name"], a["level"], a["mute"], auxsends.effect_kind(a)) for a in self.project.auxes]:
            return
        self.edit(lambda p: auxsends.replace(p, clean), "Aux Format")

    def bus_format(self):
        """Resolve's Fairlight Bus Format: name, level and mute of every submix bus; add and remove them."""
        from . import busses
        rows = self._ask("bus_format", [dict(b) for b in self.project.busses])
        if rows is None:
            return
        clean = [{"id": r.get("id"), "name": r.get("name", ""), "level": float(r.get("level", 0.0)),
                  "mute": bool(r.get("mute"))} for r in rows]
        if [(r["id"], r["name"], r["level"], r["mute"]) for r in clean] == \
                [(b["id"], b["name"], b["level"], b["mute"]) for b in self.project.busses]:
            return
        self.edit(lambda p: busses.replace(p, clean), "Bus Format")

    def match_frame(self):
        """F (Resolve's Match Frame): on the timeline, the clip's file into the source viewer at the frame shown; in
        the source viewer, the timeline at the first place showing this frame."""
        if self.viewing == "source":
            mid, at = self.source["media"], self.player.position
            if self.source.get("tape") is not None:            # the source tape: the file under the playhead
                hit = sourcetape.at(self.source["tape"], at)
                if hit is None:
                    return
                mid, at = hit[0], hit[1]
            found = edits.matching_frames(self.project, mid, at)
            if not found:
                self._say("info", f"This frame of {self.source['name']} isn't in {self._timeline_name()}.")
                return
            to = found[0]
            self._tl_pos = to
            self.show_viewer("timeline")
            self.seek(to)
            return
        try:
            mid, frame = edits.match_frame(self.project, self.player.position, self.tl.selected)
        except EditError as e:
            self._say("info", str(e))
            return
        if self.load_source(mid):
            self.source["pos"] = frame
            self.player.seek(frame)

    def _timeline_name(self) -> str:
        m = self.project.media.get(self.project.timeline)
        return m.name if m else "the timeline"

    SPLIT_KEYS = ("insert", "overwrite", "place_on_top")

    def mark_audio(self, which: int):
        """Mark > Split Edit (Resolve's): the source's Audio In / Out at the playhead. The next insert, overwrite or
        place on top puts the picture by the In / Out and the sound by these (edits.split_sound): a J or L cut."""
        if self.source is None or self.viewing != "source" or self.source.get("tape") is not None:
            self._say("info", "Split edits are marked on a file in the source viewer (double-click it in the media "
                              "pool).")
            return
        marks = self.source.setdefault("amarks", [None, None])
        marks[which] = min(self.player.position, self.source["length"] - 1)
        if marks[0] is not None and marks[1] is not None and marks[0] > marks[1]:
            marks[1 - which] = None
        self._sync()

    def clear_audio_marks(self):
        if self.source is not None:
            self.source["amarks"] = [None, None]
        self._sync()

    def clear_marks(self):
        marks = self._side_marks()
        marks[:] = [None, None]
        self._sync()
        self.scrubber.set(self.player.position, self._side_length(), tuple(marks))

    # ================================================================ the source viewer
    def preview_storage(self, path: str) -> bool:
        """A double-click in MEDIA STORAGE: the file in the source viewer, not imported (Resolve's Media page
        viewer); marking it and editing it in imports it."""
        try:
            info = build.probe(self.engine, path)
        except OSError:
            self._say("warning", f"PR7-VE can't read {Path(path).name}.")
            return False
        m = storage.media_for(path, info, self.project.rate)
        self.storage_media[m.id] = m
        return self.load_source(m.id)

    def add_sound_library(self, folder: str | None = None):
        """The Sound Library's ADD FOLDER…: a folder of sounds indexed (sub folders too), shown in SOUNDS."""
        folder = folder or self._ask("sound_folder")
        if not folder:
            return None
        n = self.storage.add_library(folder)
        if n is None:
            self._say("warning", f"PR7-VE can't read {folder}.")
        elif n == 0:
            self._say("info", "That folder holds no sound files.")
        self.storage.set_mode("sounds")
        self.show_left("STORAGE")
        return n

    def add_from_storage(self, paths) -> list:
        """MEDIA STORAGE's ADD TO MEDIA POOL: the files the project doesn't have yet are imported (one Undo step)."""
        new = [p for p in paths if powerbins.in_project(self.project, p) is None]
        if not new:
            self._say("info", "The media pool has those files already.")
            return []
        return self.import_media(new)

    def _source_media(self, media_id: str):
        if storage.is_storage(media_id):
            return self.storage_media.get(media_id)
        if powerbins.is_power(media_id):
            i = powerbins.Store().item(media_id)
            return powerbins.as_media(i, "", self.project.rate) if i else None
        return self.project.media.get(media_id)

    def load_source(self, media_id: str) -> bool:
        """A media file into the source viewer (Resolve's double-click in the media pool): played on its own, with its
        own playhead and In / Out, for F9 ... F12. Only files: compound clips and timelines open in the timeline."""
        m = self._source_media(media_id)
        if m is None or m.kind != "file":
            return False
        if self.show_offline:                          # the left viewer goes back to being the source viewer
            self.set_show_offline(False)
        if not Path(m.path).exists():
            self._say("warning", f"PR7-VE can't find {m.name}:\n{m.path}")
            return False
        p = self.project
        one = Project(p.width, p.height, p.fps)
        one.media[m.id] = copy.copy(m)
        out = int(round(edits.STILL_SECONDS * p.rate)) - 1 if m.still else m.frames - 1
        one.place(m.id, "v1" if m.video else None, "a1" if m.audio else None, 0, 0, out)
        self.player.stop()
        old = self.source_tl
        self.source_tl = build.Timeline(self.engine, one, self.source_sources, proxies=self.proxy.in_use())
        if old is not None:
            old.close()
        build.prune(self.source_sources, self.source_tl)
        same = self.source is not None and self.source["media"] == m.id
        self.source = {"media": m.id, "name": m.name, "length": one.length,
                       "pos": self.source["pos"] if same else 0,
                       "marks": self.source["marks"] if same else [None, None],
                       "amarks": self.source.get("amarks", [None, None]) if same else [None, None]}
        if self.viewing == "source":                    # another file in the source viewer: swap it in place
            self.player.set_producer(self.source_tl.producer, self.source["length"])
            self.player.seek(self.source["pos"])
            self.viewer_title.setText(self._source_title())
            self._part_keys()
            self._sync()
        else:
            self.show_viewer("source")
        return True

    def _source_pick(self):
        """(media id, (In, Out) in its own frames) the edit keys, append and drags take from the source viewer: its file
        and marks, or on the source tape the file under the In mark / playhead (sourcetape.pick). None: nothing there."""
        s = self.source
        if s is None:
            return None
        if s.get("tape") is None:
            return s["media"], tuple(s["marks"])
        pos = self.player.position if self.viewing == "source" else s["pos"]
        picked = sourcetape.pick(s["tape"], s["marks"], pos)
        if picked is None:
            self._say("info", "The source tape's playhead is past its last clip.")
        return picked

    def load_tape(self) -> bool:
        """The CUT page's SOURCE TAPE (Resolve's): every file in the media pool's bin end to end in the source viewer,
        one playhead and one In / Out for the lot; an edit takes the file under the In mark (else the playhead)."""
        media = [m for m in self.pool._shown() if m.id in self.project.media and os.path.exists(m.path)]
        try:
            one, lay = sourcetape.project(self.project, media)
        except EditError as e:
            self._say("info", str(e))
            return False
        self.player.stop()
        old = self.source_tl
        self.source_tl = build.Timeline(self.engine, one, self.source_sources, proxies=self.proxy.in_use())
        if old is not None:
            old.close()
        build.prune(self.source_sources, self.source_tl)
        same = self.source is not None and self.source.get("tape") == lay
        self.source = {"media": sourcetape.TAPE, "name": "Source tape", "length": one.length, "tape": lay,
                       "pos": self.source["pos"] if same else 0,
                       "marks": self.source["marks"] if same else [None, None]}
        if self.viewing == "source":
            self.player.set_producer(self.source_tl.producer, self.source["length"])
            self.player.seek(self.source["pos"])
            self.viewer_title.setText(self._source_title())
            self._part_keys()
            self._sync()
        else:
            self.show_viewer("source")
        return True

    def _source_title(self) -> str:
        if self.show_offline and offline.of(self.project) is not None:
            return "OFFLINE · " + self.project.media[offline.of(self.project)["media"]].name.upper()
        return "SOURCE TAPE" if self.source is not None and self.source.get("tape") is not None else "SOURCE VIEWER"

    # ------------------------------------------------------------------ Offline reference clip
    def link_offline(self, media_id: str | None = None):
        """Resolve's Link Offline Reference Clip: the media pool's chosen video file becomes the open timeline's
        reference (offline.py), shown at once beside the timeline. One Undo step."""
        if media_id is None:
            ids = [m.id for m in self.pool.selected()]
            media_id = ids[0] if ids else None
        if media_id is None:
            self._say("info", "Choose the reference movie in the media pool first.")
            return
        try:
            offline.link(Project.from_dict(self.project.to_dict()), media_id)
        except EditError as e:
            self._say("info", str(e))
            return
        self.edit(lambda p: offline.link(p, media_id), "Link offline reference")
        self.set_show_offline(True)

    def unlink_offline(self):
        if offline.of(self.project) is None:
            self._say("info", "This timeline has no offline reference clip.")
            return
        self.set_show_offline(False)
        self.edit(lambda p: offline.unlink(p), "Unlink offline reference")

    def set_show_offline(self, on: bool):
        """The left viewer shows the timeline's offline reference at the timeline's playhead (dual viewers; the
        source viewer gives way). It follows the playhead whenever playback stops, and moves frame by frame while
        you step or scrub: MLT reads one thing at a time, so it waits while the timeline plays."""
        on = bool(on) and offline.of(self.project) is not None
        if on and not self.show_offline and offline.of(self.project) is None:
            return
        self.show_offline = on
        self.acts["showoffline"].setChecked(on)
        if on:
            if self.viewing == "source":
                self.show_viewer("timeline")
            self.set_dual_viewer(True)
            self._offline_follow(self._tl_frame())
        elif self.dual_viewer:
            self.source_viewer.set_image(QImage())
            self._source_still()
        self._viewer_titles()

    def _offline_producer(self, path: str):
        held = self._offline_src
        if held is None or held[0] is not self.engine or held[1] != path:
            if held is not None:
                held[2].close()
            self._offline_src = (self.engine, path, self.engine.media(path))
        return self._offline_src[2]

    def _offline_follow(self, position: int):
        """The reference's frame for timeline frame `position` into the left viewer (black where it has none)."""
        ref = offline.of(self.project)
        if ref is None and self.show_offline:            # unlinked (Undo, another timeline opened)
            QTimer.singleShot(0, lambda: self.set_show_offline(False))
            return
        if not (self.show_offline and self.dual_viewer) or self.player.playing:
            return
        at = offline.frame_for(self.project, position)
        m = self.project.media[ref["media"]]
        img = None
        if at is not None and Path(m.path).exists():
            try:
                src = self._offline_producer(m.path)
                img = self._still(src, at, src.length)
            except OSError:
                img = None
        if img is None:
            img = QImage(max(2, self.viewer.width()), max(2, self.viewer.height()), QImage.Format.Format_RGB32)
            img.fill(QColor("#000000"))
        self.source_viewer.set_image(img)

    def _drop_source(self):
        if self.viewing == "source":
            self.show_viewer("timeline")
        self.source_viewer.set_image(QImage())
        if self.source_tl is not None:
            self.source_tl.close()
        self.source_tl, self.source = None, None
        for prod in self.source_sources.values():
            prod.close()
        self.source_sources = {}

    def show_viewer(self, side: str):
        """SOURCE / TIMELINE (Q): the one viewer shows the source viewer's file or the timeline; each keeps its own
        playhead and marks."""
        if side == "source" and self.source is None:
            self.side_keys["source"].setChecked(False)
            self._say("info", "Double-click a clip in the media pool to see it in the source viewer.")
            return
        if side != self.viewing:
            self.player.stop()
            if side == "source":
                self._tl_pos = self.player.position
            pos = self.source["pos"] if side == "source" else self._tl_pos
            self.viewing = side                         # first: the frames shown from here on belong to this side
            if side == "source":
                self.player.set_producer(self.source_tl.producer, self.source["length"])
            else:
                self.player.set_producer(self.timeline.producer, self.project.length)
            self.player.seek(pos)
        else:
            self.player.show_current()
        for s, k in self.side_keys.items():
            k.setChecked(s == side)
        self._viewer_titles()
        self._part_keys()
        self._sync()

    def _part_keys(self):
        m = self._source_media(self.source["media"]) if self.viewing == "source" and self.source else None
        for part, k in self.part_keys.items():
            k.setVisible(m is not None and bool(m.video if part == "video" else m.audio))

    def source_mime(self, part: str = "all"):
        """What a drag out of the source viewer carries: the file (MEDIA_MIME, a power item's id as is) and its In /
        Out and part (SOURCE_MIME). None while the viewer shows the timeline."""
        if self.viewing != "source" or self.source is None:
            return None
        import json
        from PySide6.QtCore import QMimeData
        from .timeline_view import MEDIA_MIME, SOURCE_MIME
        md = QMimeData()
        picked = self._source_pick()
        if picked is None:
            return None
        md.setData(MEDIA_MIME, picked[0].encode())
        a, b = picked[1]
        md.setData(SOURCE_MIME, json.dumps({"in": a, "out": b, "part": part}).encode())
        return md

    def toggle_viewer(self):
        self.show_viewer("timeline" if self.viewing == "source" else "source")

    def cut_edit(self, how: str):
        """The CUT page's keys: SMART INSERT (an insert at the edit nearest the timeline's playhead, which moves there
        first), APPEND, RIPPLE OVERWRITE, CLOSE UP, PLACE ON TOP: the source viewer's clip and marks, else the media
        pool's chosen clip, as the EDIT page's keys."""
        if how == "tape":
            self.load_tape()
            return
        if how == "review":
            self.fast_review()
            return
        if how == "append":
            self.append_selected()
            return
        if how == "smart":
            to = edits.nearest_edit(self.project, self._tl_frame())
            if self.viewing == "source":
                self._tl_pos = to
                self.tl.playhead = to
            else:
                self.seek(to)
            how = "insert"
        self.edit_key(how)

    def _timeline_seek(self, frame: int):
        """A click on the timeline: the viewer shows the timeline again (Resolve's single viewer does)."""
        if self.viewing == "source":
            self._tl_pos = frame
            self.show_viewer("timeline")
        self.seek(frame)

    PRE_ROLL = POST_ROLL = 2.0          # seconds: Resolve's default pre- and post-roll for Play Around
    ROLL_LONGEST = 30.0                 # the most either can be set to (Preferences)

    def roll(self, which: str) -> float:
        """Pre-roll ("pre") or post-roll ("post") in seconds: the pre_roll / post_roll setting (Preferences), else
        Resolve's 2 s."""
        default = self.PRE_ROLL if which == "pre" else self.POST_ROLL
        v = settings.get_float(f"{which}_roll", default)
        return max(0.0, min(self.ROLL_LONGEST, v))

    def _tc_press(self, e):
        if e.button() == Qt.MouseButton.RightButton:
            what = self._ask("tc_menu", bool(self._clipboard_timecode()))
            if what == "copy":
                self.copy_timecode()
            elif what == "paste":
                self.paste_timecode()
            return
        self.start_tc_entry("")

    def copy_timecode(self) -> str:
        """Resolve's Copy Timecode (the viewer's timecode, right-click): the playhead's timecode as shown, on the
        clipboard as text."""
        from PySide6.QtWidgets import QApplication
        text = self.tc.text()
        QApplication.clipboard().setText(text)
        return text

    def _clipboard_timecode(self) -> str:
        from PySide6.QtWidgets import QApplication
        text = (QApplication.clipboard().text() or "").strip()
        st = self.project.start_tc if self.viewing == "timeline" else 0
        if not text or len(text) > 32 or tcentry.parse(text, self.project.rate, self.player.position + st) is None:
            return ""
        return text

    def paste_timecode(self) -> bool:
        """Resolve's Paste Timecode: the playhead goes to the timecode on the clipboard (as typed into the readout)."""
        text = self._clipboard_timecode()
        if not text:
            self._say("info", "The clipboard doesn't hold a timecode.")
            return False
        self.goto_timecode(text)
        return True

    def start_tc_entry(self, first: str = ""):
        """The number pad's digits, + / - (or a click on the timecode): type a timecode, Enter goes there."""
        if self.page not in ("EDIT", "COLOR", "AUDIO"):
            return
        self.tc.hide()
        self.tc_entry.setText(first)
        self.tc_entry.show()
        self.tc_entry.setFocus()
        self.tc_entry.end(False)

    def _end_tc_entry(self):
        if self.tc_entry.isVisible():
            self.tc_entry.hide()
            self.tc.show()
            self.tl.setFocus()

    def goto_timecode(self, text: str):
        """Absolute: seek there; relative (+ / -): with clips chosen on the timeline, move them (Resolve's), else move
        the playhead that far."""
        self._end_tc_entry()
        st = self.project.start_tc if self.viewing == "timeline" else 0     # typed in the timeline's own timecode
        got = tcentry.parse(text, self.project.rate, self.player.position + st)
        if got is None:
            return self._say("info", "Type a timecode such as 01:00:10:00 or 1000, or +15 / -1. to move by.")
        what, n = got
        if what == "move" and self.viewing == "timeline" and self.tl.selected and self.page == "EDIT":
            ids = sorted(self.tl.selected)
            n = max(n, -min(self.project.find(i)[1].start for i in ids))
            if n:
                self.edit(lambda p: p.move(ids, n, 0), "Move clips")
            return
        to = self.player.position + n if what == "move" else n - st
        self.seek(max(0, min(to, self._side_length())))

    def play_in_to_out(self):
        """Alt+/ (Resolve's Play In to Out): from the In to the Out of the side the viewer shows; Loop plays it round."""
        a, b = self._side_marks()
        if a is None or b is None:
            return self._say("info", "Mark an In and an Out first (I and O).")
        self.player.play_range(a, b)

    def selection_span(self) -> tuple[int, int] | None:
        """Frames first..last of the chosen clips on the timeline shown, else its In..Out marks, else None."""
        tl = self.shown_tl()
        p = self.project
        chosen = [c for t in p.tracks for c in t.clips if c.id in tl.selected]
        if chosen:
            return min(c.start for c in chosen), max(c.end for c in chosen) - 1
        marks = self.marks
        if marks[0] is not None and marks[1] is not None and marks[1] >= marks[0]:
            return marks[0], marks[1]
        return None

    def zoom_to_selection(self):
        """Fairlight's Zoom to Selection: the chosen clips, else the In..Out range, fill the timeline's width."""
        span = self.selection_span()
        if span is None:
            self._say("info", "Choose clips or mark In and Out to zoom to.")
            return False
        return self.shown_tl().zoom_to(*span)

    def play_around(self):
        """/ (Resolve's Play Around Current Frame): from PRE_ROLL seconds before the playhead to POST_ROLL after it,
        then back to where it was."""
        here = self.player.position
        rate = self.project.rate
        last = self._side_length() - 1
        if last < 0:
            return
        self.player.play_range(max(0, here - round(self.roll("pre") * rate)), min(last, here + round(self.roll("post") * rate)),
                               back_to=here)

    def fast_review(self):
        """Resolve's Fast Review: what the viewer shows (In to Out when marked, else all of it) played from its start
        at `fastreview.speed`, stopping at its end; silent unless it plays at 1x."""
        from_to = fastreview.span(self._side_length(), self._side_marks(), self.player.position)
        if from_to is None:
            return self._say("info", "There's nothing to review.")
        first, last = from_to
        self.player.stop()
        self.player.position = first
        self.player.loop_from = first
        self.player.play(fastreview.speed(last - first + 1, self.project.rate), last)

    def play_to_out(self):
        """Resolve's Play to Out: from the playhead to the Out of the side the viewer shows, stopping there."""
        b = self._side_marks()[1]
        if b is None:
            return self._say("info", "Mark an Out first (O).")
        here = self.player.position
        if b <= here:
            return self._say("info", "The Out is not after the playhead.")
        self.player.play_range(here, b)

    def _play_around_span(self, first: int, last: int):
        """first..last with PRE_ROLL before and POST_ROLL after (inside the timeline), then back to the playhead."""
        here = self.player.position
        rate = self.project.rate
        end = self._side_length() - 1
        if end < 0:
            return
        self.player.play_range(max(0, first - round(self.roll("pre") * rate)),
                               min(end, last + round(self.roll("post") * rate)), back_to=here)

    def play_around_clip(self):
        """Resolve's Play Around Current Clip: the clip under the playhead (a chosen one first, else the topmost
        visible video track's) with the pre- and post-roll; the timeline's only."""
        if self.viewing == "source":
            self.show_viewer("timeline")
        c = edits.clip_under(self.project, self.player.position, self.tl.selected)
        if c is None:
            return self._say("info", "There's no clip under the playhead.")
        self._play_around_span(c.start, c.end - 1)

    def play_around_selection(self):
        """Resolve's Play Around Current Selection: from the first chosen clip's start to the last one's end, with the
        pre- and post-roll."""
        if self.viewing == "source":
            self.show_viewer("timeline")
        ids = set(self._chosen_clips())
        clips = [c for t in self.project.tracks for c in t.clips if c.id in ids]
        if not clips:
            return self._say("info", "Choose clips on the timeline first.")
        self._play_around_span(min(c.start for c in clips), max(c.end for c in clips) - 1)

    def _color_page(self):
        """The COLOR page, shown first when another page is up (a Color menu command from elsewhere)."""
        if self.page != "COLOR":
            self.show_page("COLOR")
        return self.color

    def _take_clip(self):
        c = edits.clip_under(self.project, self._tl_frame(), self.tl.selected)
        if c is None:
            self._say("info", "Choose the timeline clip (or put the playhead over it) first.")
        return c

    def add_take(self):
        """Resolve's Take Selector: the media pool's chosen file becomes another take of the clip; the clip goes on
        showing what it showed."""
        from . import takes
        c = self._take_clip()
        if c is None:
            return
        chosen = [m for m in self.pool.selected() if m.kind in takes.KINDS]
        if not chosen:
            return self._say("info", "Choose the file to add as a take in the media pool.")
        cid, mid = c.id, chosen[0].id
        if self.edit(lambda p: takes.add(p, cid, mid), "Add take"):
            self._say("info", takes.label(self.project, self.project.find(cid)[1]))

    def step_take(self, delta: int):
        from . import takes
        c = self._take_clip()
        if c is not None:
            cid = c.id
            self.edit(lambda p: takes.step(p, cid, delta), "Switch take")

    def finalize_takes(self):
        from . import takes
        c = self._take_clip()
        if c is not None:
            cid = c.id
            self.edit(lambda p: takes.finalize(p, cid), "Finalize take")

    def toggle_loop(self):
        self.player.loop = not self.player.loop
        self.acts["loop"].setChecked(self.player.loop)
        self.transport["loop"].setChecked(self.player.loop)

    # ================================================================ the timeline's zoom and scroll
    def _zoom_slid(self, v: int):
        # 0..100 -> 0.05..40 pixels per frame, logarithmic
        ppf = 0.05 * (800 ** (v / 100))
        if abs(ppf - self.tl.ppf) / self.tl.ppf > 0.01:
            self.tl.zoom(ppf / self.tl.ppf)

    def _sync_scroll(self):
        import math
        v = int(round(100 * math.log(self.tl.ppf / 0.05) / math.log(800)))
        if v != self.zoom_slider.value():
            self.zoom_slider.blockSignals(True)
            self.zoom_slider.setValue(v)
            self.zoom_slider.blockSignals(False)
        total = max(self.project.length + self.tl.visible_frames() // 2, self.tl.visible_frames())
        self.hbar.blockSignals(True)
        self.hbar.setRange(0, max(0, total - self.tl.visible_frames()))
        self.hbar.setPageStep(self.tl.visible_frames())
        self.hbar.setValue(self.tl.first)
        self.hbar.blockSignals(False)

    def _scrolled(self, v: int):
        self.tl.first = v
        self.tl.update()

    # ================================================================ pages
    def show_page(self, name: str):
        """EDIT / COLOR / AUDIO / DELIVER: the one viewer moves into the page shown."""
        built = {n for _i, n, _k, b in PAGES if b}
        if name not in built:
            return
        if name not in ("EDIT", "CUT") and self.viewing == "source":
            self.show_viewer("timeline")              # COLOR, AUDIO, DELIVER work on the timeline
        self.page = name
        slots = {"EDIT": self.edit_viewer_slot, "DELIVER": self.deliver.viewer_slot, "COLOR": self.color.viewer_slot,
                 "AUDIO": self.audio.viewer_slot, "CUT": self.cut_page.viewer_slot}
        slots[name].addWidget(self.viewer_panel)      # adding it elsewhere takes it out of the old slot
        if name == "CUT":                             # the media pool too (the Cut page's is the same one)
            sizes = self.edit_top.sizes()
            if self.edit_top.indexOf(self.pool_frame) == 0:
                self._edit_sizes = sizes                  # its EDIT width comes back with it
            self.pool_frame.setFixedWidth(uilayout.POOL_W)
            self.cut_page.pool_slot.addWidget(self.pool_frame)
            self.cut_page.rebuilt()
        elif name == "EDIT":
            self.pool_frame.setMinimumWidth(uilayout.POOL_MIN)
            self.pool_frame.setMaximumWidth(16777215)
            if self.edit_top.indexOf(self.pool_frame) != 0:
                self.edit_top.insertWidget(0, self.pool_frame)
                sizes = getattr(self, "_edit_sizes", None)
                if sizes and len(sizes) == 3:
                    self.edit_top.setSizes(sizes)
        self.pages.setCurrentIndex({"EDIT": 0, "DELIVER": 1, "COLOR": 2, "AUDIO": 3, "CUT": 4}[name])
        self.color.split_key.setVisible(name == "COLOR")
        self._xform_box()
        if name != "COLOR":
            self.viewer.split = None
            self.viewer.set_window(None)
            self.color.qual_keys["pick"].setChecked(False)
            self.color.drop_before()
        else:
            self.color.fill()
        if not self.player.playing:
            self.player.show_current()
        for k in self.page_keys:
            k.on = k.name == name
            k.update()
        if name == "DELIVER":
            self.deliver.fill()
        if name == "AUDIO":
            self.audio.fill()
        self._sync()

    # ================================================================ status
    def _sync(self):
        p = self.project
        name = self.path.stem if self.path else "Untitled"
        self.header.subtitle = f"VIDEO EDITOR  ·  {name.upper()}"
        self.header.update()
        self.setWindowTitle(f"{name}{' *' if self.modified else ''}  ·  Paragon PR7-VE")
        self.tl_info.setText(f"  {p.width} × {p.height} · {p.rate:g} FPS · {timecode(p.length, p.rate)}")
        self.tl_name.setText(self.breadcrumb())
        self._sync_tabs()
        for key in HIGHLIGHT_MODES:
            self.acts["highlightmode_" + key].setChecked(key == self.color.highlight_mode())
        for key in ["blanking_off"] + ["blanking_" + blanking.name(r) for r in blanking.RATIOS]:
            self.acts[key].setChecked(key == "blanking_" + (blanking.name(p.blanking) if p.blanking else "off"))
        a, b = self._side_marks()
        st = p.start_tc if self.viewing == "timeline" else 0
        self.marks_label.setText(("IN " + timecode(a + st, p.rate) if a is not None else "") +
                                 ("   OUT " + timecode(b + st, p.rate) if b is not None else ""))
        clips = sum(1 for t in p.tracks for c in t.clips if not p.is_title(c))
        n_titles = sum(1 for t in p.tracks for c in t.clips if p.is_title(c))
        rendering = self.deliver.status() or self.proxy.status()
        count = f"{len(p.files())} MEDIA · {clips} CLIP{'S' if clips != 1 else ''}"
        if n_titles:
            count += f" · {n_titles} TITLE{'S' if n_titles != 1 else ''}"
        self.status_left.setText(rendering or f"{count} · {len(p.tracks)} TRACKS")
        if self.page == "COLOR":
            self.status_left.setText(rendering or self.color.status())
            self.status_right.setText("GRADES BYPASSED · SHIFT+D" if getattr(self, "bypass_grades", False)
                                      else "COPY GRADE · CTRL+C / CTRL+V")
            missing = self.timeline.problems if self.timeline is not None else []
            self.viewer_info.setText("LUT NOT FOUND: " + os.path.basename(missing[0].split(": ")[0])
                                     if missing else "")
        elif self.page == "AUDIO":
            self.status_left.setText(rendering or self.audio.status())
            self.status_right.setText(" · ".join(x for x in (self.monitor_note(), "M MUTE · S SOLO · ALT+DRAG A FADE")
                                                 if x))
            self.viewer_info.setText("")
        elif self.page == "DELIVER":
            self.status_right.setText(self.deliver.settings.folder)
            self.viewer_info.setText(("RENDERING · " if rendering else "") +
                                     "{} × {}".format(*deliver_size(self.deliver.settings, p)))
        else:
            title = self.selected_title()
            retimed = None if self.player.playing else self.speed_status()
            chosen = None if self.player.playing else self.transition_status()
            if chosen is not None:
                left, right, viewer = chosen
                self.status_left.setText(rendering or f"{count} · {left}")
                self.status_right.setText(right)
                self.viewer_info.setText(viewer)
            elif retimed is not None:
                left, right, viewer = retimed
                self.status_left.setText(rendering or f"{count} · {left}")
                self.status_right.setText(right)
                self.viewer_info.setText(viewer)
            elif title is not None and not self.player.playing:
                self.status_right.setText("DOUBLE-CLICK A TITLE TO EDIT ITS TEXT")
                self.viewer_info.setText(self.clip_name(title) + " · FIT")
            elif any(c is not None and keyframes.any_keys(c) for c in self._selected_pair()) and not self.player.playing:
                video, aud = self._selected_pair()
                clip = video if video is not None and keyframes.any_keys(video) else aud
                n = self.key_count(clip)
                self.status_left.setText(rendering or f"{count} · {n} KEYFRAME{'S' if n != 1 else ''} ON "
                                         f"{self.clip_name(clip)}")
                self.status_right.setText("[ / ] PREVIOUS / NEXT KEYFRAME")
                self.viewer_info.setText("")
            else:
                self.status_right.setText(f"PLAYBACK {p.rate:g} FPS" + (f" · {self.player.speed:+g}×"
                                                                         if self.player.speed else ""))
                self.viewer_info.setText("")
            if self.page in ("EDIT", "AUDIO") and not self.player.playing and (
                    self.shown_tl().tool == "trim" or self.trim_sel() is not None):
                self.status_right.setText(self.trim_status())
            if self.page in ("EDIT", "AUDIO") and getattr(self, "dynamic_trim", False):
                said = self.status_right.text()
                self.status_right.setText("DYNAMIC TRIM · J / L PLAY · K TRIMS" + (f" · {said}" if said else ""))
            if getattr(self, "bypass_grades", False):
                said = self.status_right.text()
                self.status_right.setText("GRADES BYPASSED" + (f" · {said}" if said else ""))
            notes = [self.proxy.viewer_note(self.player.position)]   # what plays from a proxy, whatever else is said
            mk = markers.at_or_over(p, self.player.position)
            if mk is not None:
                notes.insert(0, "MARKER · " + (markers.of(p, mk)["name"].upper() or starttc.at(p, mk)))
            for note in filter(None, notes):
                said = self.viewer_info.text()
                self.viewer_info.setText(f"{said} · {note}" if said else note)
        if self.viewing == "source" and self.source is not None:     # the source viewer names its file and the edit
            s = self.source
            sa, sb = s["marks"]
            n = (sb if sb is not None else s["length"] - 1) - (sa or 0) + 1
            self.viewer_info.setText(f"{s['name']} · {timecode(n, p.rate)}")
            from . import srcmarkers
            sm = p.media.get(s.get("media")) if not s.get("tape") else None
            d = srcmarkers.at(sm, self.player.position) if sm is not None else None
            if d is not None:
                self.viewer_info.setText(self.viewer_info.text() + " · MARKER · "
                                         + (d["name"].upper() or timecode(self.player.position, p.rate)))
            self.status_right.setText("F9 INSERT · F10 OVERWRITE · F12 PLACE ON TOP · Q TIMELINE")

    # ================================================================ asking
    def _ask(self, kind: str, payload=None):
        if kind in self.answers:
            a = self.answers[kind]
            return a(payload) if callable(a) else a
        folder = settings.get("folder", str(Path.home()))
        if kind == "open_path":
            return QFileDialog.getOpenFileName(self, "Open project", folder, f"PR7-VE projects (*{SUFFIX})")[0]
        if kind == "save_path":
            return QFileDialog.getSaveFileName(self, "Save project", os.path.join(folder, self.project.name + SUFFIX),
                                               f"PR7-VE projects (*{SUFFIX})")[0]
        if kind == "media_folder_bins":
            return QFileDialog.getExistingDirectory(self, "Import folders and subfolders into bins",
                                                    settings.get("media_folder", folder))
        if kind == "media_paths":
            return QFileDialog.getOpenFileNames(self, "Import media", settings.get("media_folder", folder),
                                                MEDIA_FILTER)[0]
        if kind == "still_menu":                     # the gallery's right-click (payload: the still's id)
            from PySide6.QtGui import QCursor
            from PySide6.QtWidgets import QMenu
            menu = QMenu(self)
            acts = {menu.addAction("APPLY GRADE"): "apply", menu.addAction("APPEND NODE GRAPH"): "append",
                    menu.addAction("SHOW REFERENCE WIPE"): "wipe",
                    menu.addAction("RENAME…"): "rename"}
            if not powergrades.is_power(payload):
                acts[menu.addAction("COPY TO POWERGRADE")] = "powergrade"
                acts[menu.addAction("MOVE TO ALBUM…")] = "move"
            acts[menu.addAction("EXPORT…")] = "export"
            acts[menu.addAction("IMPORT…")] = "import"
            menu.addSeparator()
            acts[menu.addAction("DELETE STILL")] = "delete"
            return acts.get(menu.exec(QCursor.pos()))
        if kind == "adr_csv_open":
            return QFileDialog.getOpenFileName(self, "Import ADR cue list", folder, "Cue lists (*.csv)")[0]
        if kind == "adr_csv_save":
            return QFileDialog.getSaveFileName(self, "Export ADR cue list", str(Path(folder) / "ADR cues.csv"),
                                               "Cue lists (*.csv)")[0]
        if kind == "project_name":                   # payload: the name to start from
            from PySide6.QtWidgets import QInputDialog
            value, ok = QInputDialog.getText(self, "Project", "PROJECT NAME", text=payload)
            return value if ok else None
        if kind == "delete_project":                 # payload: the project's name -> bool
            box = QMessageBox(QMessageBox.Icon.Warning, "Delete Project",
                              f"Move the project {payload} to the Recycle Bin? Its media files aren't touched.",
                              QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, self)
            return box.exec() == QMessageBox.StandardButton.Yes
        if kind == "projects_folder":
            return QFileDialog.getExistingDirectory(self, "Project Manager folder", payload)
        if kind == "album_name":
            from PySide6.QtWidgets import QInputDialog
            value, ok = QInputDialog.getText(self, "Album", "ALBUM NAME", text=payload)
            return value if ok else None
        if kind == "album_choice":                   # payload [(id, name)] -> id
            from PySide6.QtWidgets import QInputDialog
            names = [n for _, n in payload]
            value, ok = QInputDialog.getItem(self, "Move to Album", "ALBUM", names, 0, False)
            return payload[names.index(value)][0] if ok and value in names else None
        if kind == "delete_album":                   # payload (name, stills) -> bool
            name, n = payload
            box = QMessageBox(QMessageBox.Icon.Warning, "Delete Album",
                              f"Delete the album {name} and its {n} still{'s' if n != 1 else ''}?",
                              QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, self)
            return box.exec() == QMessageBox.StandardButton.Yes
        if kind == "tc_menu":                        # the timecode's right-click (payload: a timecode to paste)
            from PySide6.QtGui import QCursor
            from PySide6.QtWidgets import QMenu
            menu = QMenu(self)
            acts = {menu.addAction("COPY TIMECODE"): "copy"}
            pa = menu.addAction("PASTE TIMECODE")
            pa.setEnabled(bool(payload))
            acts[pa] = "paste"
            return acts.get(menu.exec(QCursor.pos()))
        if kind == "node_label":
            from PySide6.QtWidgets import QInputDialog
            value, ok = QInputDialog.getText(self, "Node", "NODE LABEL", text=payload)
            return value if ok else None
        if kind == "still_label":
            from PySide6.QtWidgets import QInputDialog
            value, ok = QInputDialog.getText(self, "Still", "STILL LABEL", text=payload)
            return value if ok else None
        if kind == "shared_node":                    # Add Shared Node (payload: [(sid, label)]) -> sid
            from PySide6.QtWidgets import QInputDialog
            names = [label for _, label in payload]
            value, ok = QInputDialog.getItem(self, "Add Shared Node", "SHARED NODE", names, 0, False)
            return payload[names.index(value)][0] if ok and value in names else None
        if kind == "layer_mode":                     # the group's mixer: "" parallel, else a Layer Mixer mode
            from PySide6.QtWidgets import QInputDialog
            keys = [""] + list(grade.LAYER_MODES) + [grade.SPLIT]
            names = (["Parallel Mixer (changes added up)"] + [f"Layer Mixer: {v}" for v in grade.LAYER_MODES.values()]
                     + ["Splitter / Combiner (red, green, blue: three nodes)"])
            at = keys.index(payload) if payload in keys else 0
            value, ok = QInputDialog.getItem(self, "Mixer", "MIXER", names, at, False)
            return keys[names.index(value)] if ok and value in names else None
        if kind == "node_menu":                      # the node graph's right-click (payload: the node's index)
            from PySide6.QtGui import QCursor
            from PySide6.QtWidgets import QMenu
            menu = QMenu(self)
            acts = {menu.addAction("ADD SERIAL NODE"): "add", menu.addAction("ADD PARALLEL NODE"): "parallel",
                    menu.addAction("ADD LAYER NODE"): "layer", menu.addAction("ADD OUTSIDE NODE"): "outside",
                    menu.addAction("ADD SPLITTER / COMBINER"): "splitter"}
            clip = self.color.current()
            lm = menu.addAction("LAYER MIXER MODE…")
            lm.setEnabled(bool(clip is not None and nodes.in_parallel(clip, payload)))
            acts[lm] = "layermode"
            s = menu.addAction("MAKE NODE SERIAL")
            s.setEnabled(bool(clip is not None and payload and nodes.chain(clip)[payload].get("parallel")))
            acts[s] = "serial"
            t = menu.addAction("ENABLE / DISABLE NODE")
            t.setEnabled(payload != 0)
            acts[t] = "toggle"
            acts[menu.addAction("RESET NODE GRADE")] = "reset"
            acts[menu.addAction("NODE LABEL…")] = "label"
            k = menu.addAction("KEY INPUT…")
            k.setEnabled(bool(clip is not None and payload))
            acts[k] = "keyinput"
            menu.addSeparator()
            is_shared = bool(clip is not None and payload and payload < len(nodes.chain(clip))
                             and (clip.get("nodes") or [{}])[payload - 1].get("shared"))
            sh = menu.addAction("UNLOCK NODE" if is_shared else "SAVE AS SHARED NODE")
            sh.setEnabled(payload != 0)
            acts[sh] = "unshare" if is_shared else "share"
            menu.addSeparator()
            acts[menu.addAction("DELETE NODE")] = "delete"
            return acts.get(menu.exec(QCursor.pos()))
        if kind == "key_input":                      # (node index, possible sources, current source, inverted)
            from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox
            index, sources, now, inverted = payload
            d = QDialog(self)
            d.setWindowTitle(f"KEY INPUT · NODE {index + 1:02d}")
            v = QVBoxLayout(d)
            box = QComboBox()
            box.addItem("Its own key", None)
            for s in sources:
                box.addItem(f"Node {s + 1:02d}'s key", s)
            box.setCurrentIndex(max(0, box.findData(now)) if now is not None else 0)
            inv = QCheckBox("Inverted (what that key leaves out)")
            inv.setChecked(bool(inverted))
            v.addWidget(box)
            v.addWidget(inv)
            bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
            bb.accepted.connect(d.accept)
            bb.rejected.connect(d.reject)
            v.addWidget(bb)
            if d.exec() != QDialog.DialogCode.Accepted:
                return None
            return "off" if box.currentData() is None else (box.currentData(), inv.isChecked())
        if kind == "key_menu":                       # (param, its ease, a global QPoint)
            from PySide6.QtWidgets import QMenu
            param, ease, where = payload
            menu = QMenu(self)
            acts = {}
            for e in keyframes.KEY_EASES:
                a = menu.addAction(keyframes.EASE_NAMES[e].upper())
                a.setCheckable(True)
                a.setChecked(e == ease)
                a.setEnabled(param != "volume")      # volume keys are straight lines in dB
                acts[a] = e
            menu.addSeparator()
            acts[menu.addAction("DELETE KEYFRAME")] = "delete"
            return acts.get(menu.exec(where))
        if kind == "speed_menu":                     # Resolve's retime menu on a segment
            from PySide6.QtWidgets import QMenu
            menu = QMenu(self)
            acts = {}
            sub = menu.addMenu("CHANGE SPEED")
            for pct in speed.PRESETS:
                a = sub.addAction(f"{pct} %")
                a.setCheckable(True)
                a.setChecked(abs(payload["pct"]) == pct)
                acts[a] = ("speed", float(pct))
            acts[sub.addAction("OTHER…")] = ("speed", None)
            acts[menu.addAction("REVERSE SEGMENT")] = "reverse"
            acts[menu.addAction("FREEZE FRAME")] = "freeze"
            acts[menu.addAction("RESET TO 100 %")] = "reset"
            ramp = menu.addMenu("SPEED RAMP")
            a = ramp.addAction("EASE IN FROM THE SPEED BEFORE")
            a.setEnabled(payload.get("ramp_in", False))
            acts[a] = "ramp_in"
            a = ramp.addAction("EASE OUT TO THE SPEED AFTER")
            a.setEnabled(payload.get("ramp_out", False))
            acts[a] = "ramp_out"
            menu.addSeparator()
            a = menu.addAction("ADD SPEED POINT")
            a.setEnabled(payload["add"])
            acts[a] = "add_point"
            a = menu.addAction("REMOVE SPEED POINT")
            a.setEnabled(payload["point"] is not None)
            acts[a] = "remove_point"
            menu.addSeparator()
            for key, label in (("ripple", "RIPPLE SEQUENCE"), ("pitch", "PITCH CORRECTION")):
                a = menu.addAction(label)
                a.setCheckable(True)
                a.setChecked(payload[key])
                acts[a] = key
            return acts.get(menu.exec(payload["where"]))
        if kind == "transition_menu":                # Resolve's menu on a transition
            from PySide6.QtWidgets import QMenu
            menu = QMenu(self)
            acts = {menu.addAction("CHANGE DURATION…"): "duration"}
            sub = menu.addMenu("ALIGNMENT")
            for a in transitions.ALIGNS:
                act = sub.addAction(transitions.ALIGN_NAMES[a].upper())
                act.setCheckable(True)
                act.setChecked(a == payload["align"])
                acts[act] = ("align", a)
            act = menu.addAction("SET AS STANDARD TRANSITION")
            act.setEnabled(not payload["standard"])
            acts[act] = "standard"
            menu.addSeparator()
            acts[menu.addAction("COPY")] = "copy"
            act = menu.addAction("PASTE")
            act.setEnabled(payload["paste"])
            acts[act] = "paste"
            menu.addSeparator()
            acts[menu.addAction("DELETE")] = "delete"
            return acts.get(menu.exec(payload["where"]))
        if kind == "multicam":                       # Resolve's New Multicam Clip: name and angle sync
            from PySide6.QtWidgets import QDialog, QDialogButtonBox
            d = QDialog(self)
            d.setWindowTitle("New multicam clip")
            lay = QVBoxLayout(d)
            name = QLineEdit()
            name.setPlaceholderText("Multicam Clip")
            sync = QComboBox()
            for key, label in multicam.SYNCS.items():
                sync.addItem(label.upper(), key)
            for label, w in (("MULTICAM CLIP NAME", name), ("ANGLE SYNC", sync)):
                lab = QLabel(label)
                lab.setProperty("role", "field")
                lay.addWidget(lab)
                lay.addWidget(w)
            lay.addWidget(dim(f"{len(payload)} angles: " + ", ".join(payload[:6]) + ("…" if len(payload) > 6 else "")))
            keys = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
            keys.accepted.connect(d.accept)
            keys.rejected.connect(d.reject)
            lay.addWidget(keys)
            if d.exec() != QDialog.DialogCode.Accepted:
                return None
            return {"name": name.text().strip(), "sync": sync.currentData()}
        if kind == "pool_menu":                      # the media pool's right-click menu (Resolve's)
            from PySide6.QtWidgets import QMenu
            menu = QMenu(self)
            acts = {menu.addAction("APPEND TO END OF TIMELINE"): "append"}
            rn = menu.addAction("RENAME CLIP…")
            rn.setEnabled(payload.get("rename", False))
            acts[rn] = "rename"
            du = menu.addAction("DUPLICATE CLIP")
            du.setEnabled(payload.get("duplicate", False))
            acts[du] = "duplicate"
            rp = menu.addAction("REPLACE SELECTED CLIP…")
            rp.setEnabled(payload.get("replace", False))
            acts[rp] = "replace"
            ft = menu.addAction("FIND IN TIMELINE")
            ft.setEnabled(payload.get("findtimeline", False))
            acts[ft] = "findtimeline"
            rv = menu.addAction("REVEAL IN FILE EXPLORER")
            rv.setEnabled(payload.get("reveal", False))
            acts[rv] = "reveal"
            md = menu.addAction("CLIP METADATA…")
            md.setEnabled(payload.get("metadata", False))
            acts[md] = "metadata"
            ca = menu.addAction("CLIP ATTRIBUTES…")
            ca.setEnabled(payload.get("attributes", False))
            acts[ca] = "attributes"
            sp = menu.addAction("SET POSTER FRAME")
            sp.setEnabled(payload.get("poster", False))
            acts[sp] = "poster"
            cp = menu.addAction("CLEAR POSTER FRAME")
            cp.setEnabled(payload.get("clear_poster", False))
            acts[cp] = "clear_poster"
            cc = menu.addMenu("CLIP COLOR")                  # Resolve's media pool Clip Color
            shown = payload.get("colors", [])
            for name in edits.CLIP_COLORS:
                ca = cc.addAction(name.upper())
                ca.setCheckable(True)
                ca.setChecked(shown == [name])
                acts[ca] = ("color", name)
            cc.addSeparator()
            acts[cc.addAction("CLEAR COLOR")] = ("color", None)
            rm = menu.addAction("REMOVE SELECTED CLIPS")
            rm.setEnabled(payload.get("remove", False))
            acts[rm] = "remove"
            acts[menu.addAction("REMOVE UNUSED CLIPS…")] = "remove_unused"
            nt = menu.addAction("CREATE NEW TIMELINE USING SELECTED CLIPS…")
            nt.setEnabled(payload.get("newtimeline", False))
            acts[nt] = "newtimeline"
            acts[menu.addAction("CREATE BIN WITH SELECTED CLIPS…")] = "binwith"
            if payload.get("bins"):
                mv = menu.addMenu("MOVE TO BIN")
                for name in payload["bins"]:
                    acts[mv.addAction(name.upper())] = ("bin", name)
            mc = menu.addAction("CREATE NEW MULTICAM CLIP USING SELECTED CLIPS…")
            mc.setEnabled(payload.get("multicam", False))
            acts[mc] = "multicam"
            tr = menu.addMenu("AUDIO TRANSCRIPTION")
            tr.setEnabled(payload.get("transcribe", False))
            acts[tr.addAction("TRANSCRIBE…")] = "transcribe"
            sh = tr.addAction("SHOW TRANSCRIPT")
            sh.setEnabled(payload.get("transcribed", False))
            acts[sh] = "show_transcript"
            cl = tr.addAction("CLEAR TRANSCRIPTION")
            cl.setEnabled(payload.get("transcribed", False))
            acts[cl] = "clear_transcript"
            ca = menu.addAction("CLASSIFY AUDIO")                 # Resolve 20: dialogue / music / effects
            ca.setEnabled(payload.get("classify", False))
            acts[ca] = "classify"
            sync = menu.addMenu("AUTO SYNC AUDIO")
            sync.setEnabled(payload.get("audiosync", False))
            acts[sync.addAction("BASED ON WAVEFORM")] = "audiosync"
            acts[sync.addAction("BASED ON WAVEFORM AND APPEND TRACKS")] = "audiosync_append"
            acts[sync.addAction("BASED ON TIMECODE")] = "audiosync_tc"
            acts[sync.addAction("BASED ON TIMECODE AND APPEND TRACKS")] = "audiosync_tc_append"
            menu.addSeparator()
            for key, label, on in (("generate", "GENERATE PROXY MEDIA", payload["usable"]),
                                   ("link", "LINK PROXY MEDIA…", payload["one"]),
                                   ("unlink", "UNLINK PROXY MEDIA", payload["linked"]),
                                   ("delete", "DELETE PROXY MEDIA", payload["linked"]),
                                   ("stop", "STOP PROXY GENERATION", payload["busy"])):
                a = menu.addAction(label)
                a.setEnabled(on)
                acts[a] = key
            menu.addSeparator()
            acts[menu.addAction("PROXY SETTINGS…")] = "settings"
            if payload.get("power_bins"):            # Resolve's drag into a power bin, as a menu too
                menu.addSeparator()
                sub = menu.addMenu("ADD TO POWER BIN")
                for name in payload["power_bins"]:
                    acts[sub.addAction(name.upper())] = ("power", name)
            return acts.get(menu.exec(payload["where"]))
        if kind == "delete_cache":
            box = QMessageBox(QMessageBox.Icon.Question, "PR7-VE",
                              "Delete every render cache file? Clips marked for the cache are rendered again when "
                              f"they're needed.\n\n{payload}",
                              QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, self)
            return box.exec() == QMessageBox.StandardButton.Yes
        if kind in ("remove_used", "remove_unused"):
            names = payload[0] if kind == "remove_used" else payload
            shown = "\n".join(names[:12]) + ("\n…" if len(names) > 12 else "")
            text = (f"These clips are used {payload[1]} time{'s' if payload[1] != 1 else ''} in your timelines. "
                    "Remove them from the project and the timelines? (The files stay on disk.)\n\n" + shown
                    if kind == "remove_used" else
                    f"Remove {len(names)} unused clip{'s' if len(names) != 1 else ''} from the media pool? "
                    "(The files stay on disk.)\n\n" + shown)
            box = QMessageBox(QMessageBox.Icon.Question, "PR7-VE", text,
                              QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, self)
            return box.exec() == QMessageBox.StandardButton.Yes
        if kind == "proxy_file":
            folder = str(proxies.beside(payload.path)) if proxies.beside(payload.path).is_dir() else \
                str(Path(payload.path).parent)
            return QFileDialog.getOpenFileName(self, f"Link proxy media to {payload.name}", folder, MEDIA_FILTER)[0]
        if kind in ("proxy_replace", "proxy_delete"):
            names = "\n".join(payload[:12]) + ("\n…" if len(payload) > 12 else "")
            text = ("These clips have proxies already. Make them again?\n\n" if kind == "proxy_replace" else
                    "Delete these clips' proxy files? (The camera originals stay.)\n\n") + names
            box = QMessageBox(QMessageBox.Icon.Question, "PR7-VE", text,
                              QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, self)
            return box.exec() == QMessageBox.StandardButton.Yes
        if kind == "proxy_settings":
            from .proxy_ui import ProxySettingsDialog
            d = ProxySettingsDialog(self, payload)
            return d.values() if d.exec() else None
        if kind == "timeline_import":
            return QFileDialog.getOpenFileName(self, "Import timeline", settings.get("timeline_folder", folder),
                                               "Timelines (*.edl *.fcpxml *.xml *.otio *.aaf);;EDL (*.edl);;FCPXML (*.fcpxml);;"
                                               "Final Cut Pro 7 XML (*.xml);;OpenTimelineIO (*.otio);;AAF (*.aaf)")[0]
        if kind == "timeline_export":
            start = str(Path(settings.get("timeline_folder", folder)) / (str(payload) + ".fcpxml"))
            path, chosen = QFileDialog.getSaveFileName(self, "Export timeline", start,
                                                       "FCPXML 1.9 (*.fcpxml);;EDL, CMX 3600 (*.edl);;"
                                                       "Final Cut Pro 7 XML (*.xml);;OpenTimelineIO (*.otio);;AAF (*.aaf)")
            if path and not interchange.kind_of(path):
                c = chosen.lower()
                path += ".edl" if "edl" in c else ".otio" if "otio" in c else ".aaf" if "aaf" in c else \
                    ".xml" if "pro 7" in c else ".fcpxml"
            return path
        if kind == "still_export":
            got = QFileDialog.getSaveFileName(self, "Export Still", os.path.join(settings.get("still_folder", folder),
                                              payload), "JPEG (*.jpg);;PNG (*.png);;TIFF (*.tif);;BMP (*.bmp)")[0]
            if got:
                settings.set("still_folder", os.path.dirname(got))
            return got
        if kind == "still_import":
            got = QFileDialog.getOpenFileNames(self, "Import Stills", settings.get("still_folder", folder),
                                               "PR7-VE grades (*.pr7grade);;Pictures (*.jpg *.jpeg *.png *.tif *.tiff "
                                               "*.bmp)")[0]
            if got:
                settings.set("still_folder", os.path.dirname(got[0]))
            return got
        if kind == "lut_path":
            got = QFileDialog.getSaveFileName(self, "Generate LUT", os.path.join(settings.get("lut_export_folder",
                                              folder), payload), "3D LUT (*.cube)")[0]
            if got:
                settings.set("lut_export_folder", os.path.dirname(got))
            return got
        if kind == "frame_path":
            got = QFileDialog.getSaveFileName(self, "Export Current Frame as Still",
                                              os.path.join(settings.get("frame_folder", folder), payload),
                                              "PNG (*.png);;JPEG (*.jpg *.jpeg);;TIFF (*.tif *.tiff);;BMP (*.bmp)")[0]
            if got:
                settings.set("frame_folder", os.path.dirname(got))
            return got
        if kind == "archive_folder":
            return QFileDialog.getExistingDirectory(self, "Export the project archive into", folder)
        if kind == "archive_open":
            return QFileDialog.getExistingDirectory(self, "Choose a project archive folder", folder)
        if kind == "relink_folder":
            return QFileDialog.getExistingDirectory(self, "Find the offline files in", folder)
        if kind == "replace_clip":
            return QFileDialog.getOpenFileName(self, f"Replace {payload} with", settings.get("media_folder", folder),
                                               MEDIA_FILTER)[0]
        if kind == "reveal":
            if replaceclip.reveal(payload):
                return True
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            return QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(payload)))
        if kind == "sound_folder":
            return QFileDialog.getExistingDirectory(self, "Add a folder of sounds to the Sound Library", folder)
        if kind == "clone":                          # the card, then one destination after another
            source = QFileDialog.getExistingDirectory(self, "Clone this card or folder", folder)
            if not source:
                return None
            dests = []
            while True:
                d = QFileDialog.getExistingDirectory(self, f"Destination {len(dests) + 1}", folder)
                if d:
                    dests.append(d)
                if not dests:
                    return None
                more = QMessageBox.question(self, "Clone Tool", f"{len(dests)} DESTINATION"
                                            f"{'S' if len(dests) != 1 else ''} CHOSEN. ADD ANOTHER?")
                if more != QMessageBox.StandardButton.Yes:
                    return {"source": source, "destinations": dests}
        if kind == "media_management":
            from .media_dialog import MediaDialog
            d = MediaDialog(self, payload, folder)
            return d.values() if d.exec() else None
        if kind == "preferences":
            from .prefs_dialog import PreferencesDialog
            d = PreferencesDialog(self, payload)
            return d.values() if d.exec() else None
        if kind == "project_settings":
            from .settings_dialog import ProjectSettingsDialog
            d = ProjectSettingsDialog(self, payload["project"], payload["rate_locked"], payload["save"])
            return d.values() if d.exec() else None
        if kind == "backup":                         # the project's backups, newest first: the one to open
            from PySide6.QtWidgets import QInputDialog
            labels = [f"{b.label}   ·   {b.size // 1024 + 1} KB" for b in payload]
            text, ok = QInputDialog.getItem(self, "Project Backups", "OPEN THIS BACKUP", labels, 0, False)
            return payload[labels.index(text)] if ok and text in labels else None
        if kind == "marker":
            from .marker_dialog import MarkerDialog
            d = MarkerDialog(self, payload["marker"], payload["where"], payload["rate"])
            if not d.exec():
                return None
            return "delete" if d.deleted else d.values()
        if kind == "marker_menu":
            from PySide6.QtWidgets import QMenu
            from .marker_dialog import swatch
            menu = QMenu(self)
            acts = {menu.addAction("MODIFY MARKER…"): "edit"}
            menu.addSeparator()
            for name, hx in markers.COLORS.items():
                a = menu.addAction(swatch(hx, 12), name.upper())
                a.setCheckable(True)
                a.setChecked(name == payload["marker"]["color"])
                acts[a] = ("color", name)
            menu.addSeparator()
            acts[menu.addAction("DELETE MARKER")] = "delete"
            acts[menu.addAction("DELETE ALL MARKERS")] = "delete_all"
            return acts.get(menu.exec(payload["where"] or self.cursor().pos()))
        if kind == "delete_markers":
            return QMessageBox.question(self, "Delete all markers",
                                        f"Delete all {payload} markers on the timeline?") == \
                QMessageBox.StandardButton.Yes
        if kind == "subtitle_open_path":
            return QFileDialog.getOpenFileName(self, "Import subtitle", folder,
                                               "Subtitles (*.srt *.vtt *.ttml *.dfxp *.xml);;SubRip (*.srt);;"
                                               "WebVTT (*.vtt);;TTML (*.ttml *.dfxp *.xml)")[0]
        if kind == "subtitle_save_path":
            name = self.project.name + (".srt" if payload == "ST1" else f" - {payload}.srt")
            path, kind_chosen = QFileDialog.getSaveFileName(self, "Export subtitle", os.path.join(folder, name),
                                                            "SubRip (*.srt);;WebVTT (*.vtt);;TTML (*.ttml)")
            if path and kind_chosen.startswith("WebVTT") and not path.lower().endswith(".vtt"):
                path = os.path.splitext(path)[0] + ".vtt"
            if path and kind_chosen.startswith("TTML") and not path.lower().endswith(subtitles.TTML_EXTS):
                path = os.path.splitext(path)[0] + ".ttml"
            return path
        if kind == "smart_bin":                      # payload: (the smart bin or None for a new one)
            from .smartbin_dialog import SmartBinDialog
            d = SmartBinDialog(self, self.project, payload)
            return d.value() if d.exec() == d.DialogCode.Accepted else None
        if kind == "power_bin_name":                 # payload: the name to start from
            from PySide6.QtWidgets import QInputDialog
            value, ok = QInputDialog.getText(self, "Power bin", "POWER BIN NAME", text=payload)
            return value if ok else None
        if kind == "power_bin_choice":               # payload: the power bins' names
            from PySide6.QtWidgets import QInputDialog
            value, ok = QInputDialog.getItem(self, "Add to power bin", "POWER BIN", payload, 0, False)
            return value if ok else None
        if kind == "power_bin_delete":
            box = QMessageBox(QMessageBox.Icon.Question, "PR7-VE",
                              f"Delete the power bin {payload}? It goes from every project; the files stay.",
                              QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, self)
            return box.exec() == QMessageBox.StandardButton.Yes
        if kind == "power_bin_menu":
            from PySide6.QtWidgets import QMenu
            menu = QMenu(self)
            acts = {menu.addAction("RENAME POWER BIN…"): "rename", menu.addAction("DELETE POWER BIN"): "delete"}
            return acts.get(menu.exec(payload))
        if kind == "power_item_menu":
            from PySide6.QtWidgets import QMenu
            menu = QMenu(self)
            acts = {menu.addAction("APPEND TO END OF TIMELINE"): "append",
                    menu.addAction("REMOVE FROM POWER BIN"): "remove"}
            return acts.get(menu.exec(payload))
        if kind == "bin_menu":
            from PySide6.QtWidgets import QMenu
            menu = QMenu(self)
            acts = {menu.addAction("NEW BIN…"): "new"}
            for label, key in (("RENAME BIN…", "rename"), ("DELETE BIN", "delete")):
                a = menu.addAction(label)
                a.setEnabled(not payload["master"])
                acts[a] = key
            from .markers import COLORS
            colours = menu.addMenu("BIN COLOR")
            current = payload.get("color", "")
            for name in [""] + list(COLORS):
                a = colours.addAction(name.upper() if name else "NONE")
                a.setCheckable(True)
                a.setChecked(name == current)
                acts[a] = ("color", name or None)
            return acts.get(menu.exec(payload["where"]))
        if kind == "layout_name":
            from PySide6.QtWidgets import QInputDialog
            value, ok = QInputDialog.getText(self, "Save Layout as Preset", "LAYOUT NAME", text=payload)
            return value if ok else None
        if kind == "bin_name":
            from PySide6.QtWidgets import QInputDialog
            value, ok = QInputDialog.getText(self, "Bin", "BIN NAME", text=payload)
            return value if ok else None
        if kind == "smart_bin_menu":
            from PySide6.QtWidgets import QMenu
            menu = QMenu(self)
            acts = {menu.addAction("EDIT SMART BIN…"): "edit", menu.addAction("DELETE SMART BIN"): "delete"}
            return acts.get(menu.exec(payload))
        if kind == "start_timecode":
            from PySide6.QtWidgets import QInputDialog
            value, ok = QInputDialog.getText(self, "Starting Timecode", "TIMELINE STARTS AT", text=payload)
            return value if ok else None
        if kind == "clip_name":
            from PySide6.QtWidgets import QInputDialog
            value, ok = QInputDialog.getText(self, "Rename clip", "CLIP NAME", text=payload)
            return value if ok else None
        if kind == "render_preset_name":
            from PySide6.QtWidgets import QInputDialog
            value, ok = QInputDialog.getText(self, "Render preset", "PRESET NAME", text=payload)
            return value if ok else None
        if kind == "render_preset_menu":            # right-click on one of the user's preset keys
            from PySide6.QtGui import QCursor
            from PySide6.QtWidgets import QMenu
            menu = QMenu(self)
            picks = {menu.addAction("Update with Current Settings"): "update",
                     menu.addAction("Rename…"): "rename", menu.addAction("Delete"): "delete"}
            return picks.get(menu.exec(QCursor.pos()))
        if kind == "version_name":
            from PySide6.QtWidgets import QInputDialog
            value, ok = QInputDialog.getText(self, "Version", "VERSION NAME", text=payload)
            return value if ok else None
        if kind == "version_menu":                   # the COLOR page's VERSION key: Resolve's Local Versions list
            from PySide6.QtGui import QCursor
            from PySide6.QtWidgets import QMenu
            names, shown = payload
            menu = QMenu(self)
            picks = {}
            for i, name in enumerate(names):
                a = menu.addAction(name)
                a.setCheckable(True)
                a.setChecked(i == shown)
                picks[a] = i
            menu.addSeparator()
            picks[menu.addAction("Create New Version")] = "new"
            picks[menu.addAction("Create New Clean Version")] = "clean"
            picks[menu.addAction("Rename…")] = "rename"
            d = menu.addAction("Delete")
            d.setEnabled(len(names) > 1)
            picks[d] = "delete"
            return picks.get(menu.exec(QCursor.pos()))
        if kind == "keyboard":
            from .keyboard_dialog import KeyboardDialog
            KeyboardDialog(self).exec()
            return None
        if kind == "shortcut_taken":
            key, other = payload
            return QMessageBox.question(self, "Keyboard Customization",
                                        f"{key} is used by “{other}”. Use it for this command instead?") \
                == QMessageBox.StandardButton.Yes
        if kind == "oscillator":                    # {kind, freq, level} -> the same, or None
            from PySide6.QtWidgets import QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout
            from . import oscillator
            d = QDialog(self)
            d.setWindowTitle("Oscillator")
            form = QFormLayout(d)
            kinds = QComboBox()
            for k, v in oscillator.KINDS.items():
                kinds.addItem(v.upper(), k)
            freq = QDoubleSpinBox()
            freq.setRange(20, 20000)
            freq.setDecimals(0)
            freq.setSuffix(" HZ")
            freq.setValue(payload["freq"])
            level = QDoubleSpinBox()
            level.setRange(-60, 0)
            level.setDecimals(1)
            level.setSuffix(" DBFS")
            level.setValue(payload["level"])
            form.addRow("SIGNAL", kinds)
            form.addRow("FREQUENCY", freq)
            form.addRow("LEVEL", level)
            keys = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
            keys.accepted.connect(d.accept)
            keys.rejected.connect(d.reject)
            form.addRow(keys)
            if d.exec() != QDialog.DialogCode.Accepted:
                return None
            return {"kind": kinds.currentData(), "freq": freq.value(), "level": level.value()}
        if kind == "clip_attributes":
            from .clipattrs_dialog import ClipAttributesDialog
            from PySide6.QtWidgets import QDialog
            names, shared = payload
            d = ClipAttributesDialog(self, names, shared)
            return d.values() if d.exec() == QDialog.DialogCode.Accepted else None
        if kind == "clip_metadata":
            from PySide6.QtWidgets import QDialog
            from .metadata_dialog import MetadataDialog
            names, shared = payload
            d = MetadataDialog(self, names, shared)
            return d.values() if d.exec() == QDialog.DialogCode.Accepted else None
        if kind == "project_notes":                  # the project's notes, multi-line
            from PySide6.QtWidgets import QInputDialog
            value, ok = QInputDialog.getMultiLineText(self, "Project Notes", "NOTES", payload or "")
            return value if ok else None
        if kind == "timeline_name":
            from PySide6.QtWidgets import QInputDialog
            value, ok = QInputDialog.getText(self, "Timeline", "TIMELINE NAME", text=payload)
            return value if ok else None
        if kind == "intelliscript":                 # the script to build a timeline from
            from PySide6.QtWidgets import QInputDialog
            value, ok = QInputDialog.getMultiLineText(self, "Create Timeline from Script",
                                                      "SCRIPT (ONE LINE OR SENTENCE PER SHOT)", payload or "")
            return value if ok else None
        if kind == "colortrace_from":               # [(id, name)] -> the timeline to trace grades from
            from PySide6.QtWidgets import QInputDialog
            names = [n for _, n in payload]
            value, ok = QInputDialog.getItem(self, "ColorTrace", "COPY GRADES FROM", names, 0, False)
            return payload[names.index(value)][0] if ok and value in names else None
        if kind == "compare_with":                  # [(id, name)] -> the timeline to compare with
            from PySide6.QtWidgets import QInputDialog
            names = [n for _, n in payload]
            value, ok = QInputDialog.getItem(self, "Compare with current timeline", "COMPARE WITH", names, 0, False)
            return payload[names.index(value)][0] if ok and value in names else None
        if kind == "timeline_compare":              # (other name, differences) -> True = add markers
            name, diffs = payload
            box = QMessageBox(self)
            box.setWindowTitle("Compare with current timeline")
            box.setText(f"{timelinecompare.summary(diffs)} against {name}.")
            box.setDetailedText("\n".join(f"{starttc.at(self.project, d['frame'])}  {d['lane']}  {d['kind'].upper()}  {d['name']}"
                                          f"  ({d['detail']})" for d in diffs))
            add = box.addButton("ADD MARKERS", QMessageBox.AcceptRole)
            box.addButton("CLOSE", QMessageBox.RejectRole)
            box.exec()
            return box.clickedButton() is add
        if kind == "audio_assistant":               # a delivery standard's key -> the chosen one, or None
            from PySide6.QtWidgets import QInputDialog
            from . import mixassist
            names = [v[0] for v in mixassist.STANDARDS.values()]
            keys = list(mixassist.STANDARDS)
            at = keys.index(payload) if payload in keys else 0
            value, ok = QInputDialog.getItem(self, "Audio Assistant", "DELIVER FOR", names, at, False)
            return keys[names.index(value)] if ok else None
        if kind == "temporal_nr":                   # {frames, threshold, blend} -> the chosen ones, or None
            from PySide6.QtWidgets import QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QSpinBox
            dlg = QDialog(self)
            dlg.setWindowTitle("Temporal Noise Reduction")
            form = QFormLayout(dlg)
            frames = QSpinBox()
            frames.setRange(1, 3)
            frames.setValue(int(payload["frames"]))
            form.addRow("FRAMES EACH SIDE", frames)
            boxes = {}
            for key, label in (("threshold", "THRESHOLD"), ("blend", "BLEND")):
                b = QDoubleSpinBox()
                b.setRange(0.0, 100.0)
                b.setValue(float(payload[key]))
                form.addRow(label, b)
                boxes[key] = b
            keys_ = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            keys_.accepted.connect(dlg.accept)
            keys_.rejected.connect(dlg.reject)
            form.addRow(keys_)
            if not dlg.exec():
                return None
            return {"frames": frames.value(), **{k: b.value() for k, b in boxes.items()}}
        if kind == "dirt_removal":                  # Strength 0..100 -> the chosen one, or None
            from PySide6.QtWidgets import QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout
            dlg = QDialog(self)
            dlg.setWindowTitle("Automatic Dirt Removal")
            form = QFormLayout(dlg)
            box = QDoubleSpinBox()
            box.setRange(0.0, 100.0)
            box.setValue(payload)
            form.addRow("STRENGTH", box)
            keys_ = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            keys_.accepted.connect(dlg.accept)
            keys_.rejected.connect(dlg.reject)
            form.addRow(keys_)
            return box.value() if dlg.exec() else None
        if kind == "music_length":                  # (seconds now, longest) -> the new length in seconds, or None
            from PySide6.QtWidgets import QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout
            dlg = QDialog(self)
            dlg.setWindowTitle("Fit Music to Length")
            form = QFormLayout(dlg)
            box = QDoubleSpinBox()
            box.setDecimals(2)
            box.setRange(0.5, max(0.5, payload[1]))
            box.setSuffix(" s")
            box.setValue(payload[0])
            form.addRow("NEW LENGTH", box)
            keys_ = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            keys_.accepted.connect(dlg.accept)
            keys_.rejected.connect(dlg.reject)
            form.addRow(keys_)
            return box.value() if dlg.exec() else None
        if kind == "pan_follow":                    # WIDTH % -> the chosen one, or None
            from PySide6.QtWidgets import QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout
            dlg = QDialog(self)
            dlg.setWindowTitle("Pan Sound with Picture")
            form = QFormLayout(dlg)
            box = QDoubleSpinBox()
            box.setRange(0.0, 100.0)
            box.setSuffix(" %")
            box.setValue(payload)
            form.addRow("WIDTH", box)
            keys_ = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            keys_.accepted.connect(dlg.accept)
            keys_.rejected.connect(dlg.reject)
            form.addRow(keys_)
            return box.value() if dlg.exec() else None
        if kind == "dehum":                         # {"base" auto / 50 / 60, "harmonics", "amount" dB} -> same, None
            from PySide6.QtWidgets import QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QSpinBox
            dlg = QDialog(self)
            dlg.setWindowTitle("De-Hummer")
            form = QFormLayout(dlg)
            base = QComboBox()
            for label, value in (("AUTO", "auto"), ("50 HZ", "50"), ("60 HZ", "60")):
                base.addItem(label, value)
            base.setCurrentIndex(max(0, base.findData(str(payload["base"]))))
            form.addRow("FREQUENCY", base)
            harm = QSpinBox()
            harm.setRange(1, 12)
            harm.setValue(payload["harmonics"])
            form.addRow("HARMONICS", harm)
            amount = QDoubleSpinBox()
            amount.setRange(3.0, 60.0)
            amount.setSuffix(" dB")
            amount.setValue(payload["amount"])
            form.addRow("AMOUNT", amount)
            keys_ = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            keys_.accepted.connect(dlg.accept)
            keys_.rejected.connect(dlg.reject)
            form.addRow(keys_)
            if not dlg.exec():
                return None
            return {"base": base.currentData(), "harmonics": harm.value(), "amount": amount.value()}
        if kind == "clean_audio":                   # {"isolate", "reduction", "amount"} -> the same, or None
            from PySide6.QtWidgets import QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout
            dlg = QDialog(self)
            dlg.setWindowTitle("Voice isolation" if payload["isolate"] else "Noise reduction")
            form = QFormLayout(dlg)
            red = QDoubleSpinBox()
            red.setRange(3.0, 40.0)
            red.setSuffix(" dB")
            red.setValue(payload["reduction"])
            form.addRow("REDUCTION", red)
            amt = QDoubleSpinBox()
            amt.setRange(0.0, 100.0)
            amt.setValue(payload["amount"])
            if payload["isolate"]:
                form.addRow("AMOUNT", amt)
            keys = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            keys.accepted.connect(dlg.accept)
            keys.rejected.connect(dlg.reject)
            form.addRow(keys)
            if not dlg.exec():
                return None
            return {**payload, "reduction": red.value(), "amount": amt.value()}
        if kind in ("output_sizing", "input_sizing"):    # the current values -> the new ones (None = cancelled)
            from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout
            dlg = QDialog(self)
            dlg.setWindowTitle("Output sizing" if kind == "output_sizing" else "Input sizing")
            form = QFormLayout(dlg)
            boxes = {}
            for key, label, step, decimals in (("zoom", "ZOOM", 0.05, 2), ("x", "POSITION X", 1, 1),
                                               ("y", "POSITION Y", 1, 1), ("rotation", "ROTATION", 1, 1)):
                b = QDoubleSpinBox()
                b.setRange(*sizing.RANGES[key])
                b.setDecimals(decimals)
                b.setSingleStep(step)
                b.setValue(payload[key])
                form.addRow(label, b)
                boxes[key] = b
            for key, label in (("flip_h", "FLIP HORIZONTAL"), ("flip_v", "FLIP VERTICAL")):
                b = QCheckBox(label)
                b.setChecked(bool(payload[key]))
                form.addRow(b)
                boxes[key] = b
            keys = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            keys.accepted.connect(dlg.accept)
            keys.rejected.connect(dlg.reject)
            form.addRow(keys)
            if not dlg.exec():
                return None
            return {k: (b.isChecked() if isinstance(b, QCheckBox) else b.value()) for k, b in boxes.items()}
        if kind == "timeline_tab":                  # +: the timelines without a tab, as a menu under the key
            from PySide6.QtWidgets import QMenu
            menu = QMenu(self)
            acts = {menu.addAction(name.upper()): mid for mid, name in payload}
            plus = self.tl_tabs.plus
            return acts.get(menu.exec(plus.mapToGlobal(plus.rect().bottomLeft())))
        if kind == "compound_name":
            from PySide6.QtWidgets import QInputDialog
            value, ok = QInputDialog.getText(self, "New compound clip", "COMPOUND CLIP NAME", text=payload)
            return value if ok else None
        if kind == "caption":
            from PySide6.QtWidgets import QInputDialog
            value, ok = QInputDialog.getMultiLineText(self, "Subtitle", f"SUBTITLE AT {payload['where']}",
                                                      payload["text"])
            return value if ok else None
        if kind == "markers_path":
            suffix, kinds = {"youtube": (" - chapters.txt", "Text (*.txt)"), "edl": (" - markers.edl", "EDL (*.edl)")
                             }.get(payload, (" - markers.csv", "CSV (*.csv)"))
            return QFileDialog.getSaveFileName(self, "Export markers", os.path.join(folder, self.project.name + suffix),
                                               kinds)[0]
        if kind == "metadata_csv_save":
            return QFileDialog.getSaveFileName(self, "Export metadata", os.path.join(folder, payload), "CSV (*.csv)")[0]
        if kind == "metadata_csv_open":
            return QFileDialog.getOpenFileName(self, "Import metadata", folder, "CSV (*.csv);;All files (*)")[0]
        if kind == "markers_edl_open":
            return QFileDialog.getOpenFileName(self, "Import markers from EDL", folder, "EDL (*.edl);;All files (*)")[0]
        if kind in ("paste_attributes", "remove_attributes"):
            from .paste_dialog import PasteAttributesDialog
            d = PasteAttributesDialog(self, payload["name"], payload["video"], payload["audio"],
                                      remove=payload.get("remove", False))
            return d.values() if d.exec() else None
        if kind == "track_fx":                      # Fairlight's track FX: an audio track's own effects
            from .fx_panel import TrackFxDialog
            d = TrackFxDialog(self, *payload)
            return d.effects if d.exec() else None
        if kind == "bus_name":
            from PySide6.QtWidgets import QInputDialog
            text, ok = QInputDialog.getText(self, "New Bus", "NAME", text=payload)
            return text.strip() if ok and text.strip() else None
        if kind == "bus_format":
            from .bus_dialog import BusDialog
            d = BusDialog(self, payload)
            return d.rows() if d.exec() else None
        if kind == "aux_format":
            from .bus_dialog import BusDialog
            d = BusDialog(self, payload, aux=True)
            return d.rows() if d.exec() else None
        if kind == "aux_name":
            from PySide6.QtWidgets import QInputDialog
            text, ok = QInputDialog.getText(self, "New Aux", "NAME", text=payload)
            return text.strip() if ok and text.strip() else None
        if kind == "send_level":                     # (track name, aux name, dB | None) -> dB | "remove" | None
            from PySide6.QtWidgets import QInputDialog
            track, aux, now = payload
            value, ok = QInputDialog.getDouble(self, "Send", f"{track.upper()} TO {aux.upper()} (DB; -60 REMOVES IT)",
                                               0.0 if now is None else now, -60.0, 12.0, 1)
            return None if not ok else ("remove" if value <= -60.0 else value)
        if kind == "track_menu":                    # a track head's right-click menu
            from PySide6.QtWidgets import QMenu
            t, at = payload
            menu = QMenu(self)
            word = {"video": "Video", "audio": "Audio", "subtitle": "Subtitle"}[t.kind]
            choices = {menu.addAction(f"Add {word} Track Above"): "add_above",
                       menu.addAction(f"Add {word} Track Below"): "add_below"}
            choices[menu.addAction("Duplicate Track")] = "duplicate"
            choices[menu.addAction("Select All Clips on Track")] = "select_all"
            menu.addSeparator()
            choices[menu.addAction("Move Track Up")] = "up"
            choices[menu.addAction("Move Track Down")] = "down"
            menu.addSeparator()
            choices[menu.addAction("Change Track Name…")] = "rename"
            plural = "Video" if t.kind == "video" else "Audio" if t.kind == "audio" else "Subtitle"
            others = [x for x in self.project.tracks if x.kind == t.kind]
            locks = menu.addMenu(f"All {plural} Tracks")      # Alt+click on a head's lock / eye does the same
            choices[locks.addAction("Lock All")] = "all_lock"
            choices[locks.addAction("Unlock All")] = "all_unlock"
            seen = "Mute" if t.kind == "audio" else "Hide"
            choices[locks.addAction(f"{seen} All")] = "all_hide"
            choices[locks.addAction("Unmute All" if t.kind == "audio" else "Show All")] = "all_show"
            locks.setEnabled(len(others) > 0)
            if t.kind == "subtitle":
                choices[menu.addAction("Caption Style…")] = "caption_style"
                choices[menu.addAction("Language…")] = "language"
            if t.kind == "audio":
                duck = menu.addAction("Ducking…")             # Resolve's Ducker (Fairlight Dynamics)
                duck.setCheckable(True)
                duck.setChecked(bool(t.get("duck_source")))
                choices[duck] = "ducking"
                n = len(t.props.get("fx") or ())
                choices[menu.addAction(f"Track FX ({n})…" if n else "Track FX…")] = "track_fx"
                arm = menu.addAction("Arm for Recording")      # Fairlight's R key on the track
                arm.setCheckable(True)
                arm.setChecked(self.armed == t.id)
                choices[arm] = "arm"
                tt = menu.addMenu("Track Type")              # Fairlight's: Mono / Stereo
                for key, label in (("mono", "Mono"), ("stereo", "Stereo")):
                    a = tt.addAction(label)
                    a.setCheckable(True)
                    a.setChecked((t.get("format") or "stereo") == key)
                    choices[a] = "format_" + key
                inv = menu.addAction("Invert Polarity (Ø)")
                inv.setCheckable(True)
                inv.setChecked(bool(t.get("invert")))
                choices[inv] = "invert"
                safe = menu.addAction("Solo Safe")            # Fairlight's: keeps playing while others are soloed
                safe.setCheckable(True)
                safe.setChecked(bool(t.get("solo_safe")))
                choices[safe] = "solo_safe"
                from . import vca
                vm = menu.addMenu("VCA Master")                # Fairlight's VCA assignment
                for g in ("",) + vca.MASTERS:
                    a = vm.addAction(f"VCA {g}" if g else "None")
                    a.setCheckable(True)
                    a.setChecked(vca.of(t) == g)
                    choices[a] = f"vca_{g or 'none'}"
                from . import automation
                if automation.active(t):
                    choices[menu.addAction("Clear Fader Automation")] = "clear_automation"
                if automation.active(t, "pan"):
                    choices[menu.addAction("Clear Pan Automation")] = "clear_pan_automation"
                from . import busses                  # Resolve's Bus Assign: MAIN or one submix bus
                bm = menu.addMenu("Bus")
                now_bus = busses.of(self.project, t)
                for bid, label in [("main", "MAIN")] + [(b["id"], b["name"]) for b in self.project.busses]:
                    a = bm.addAction(label)
                    a.setCheckable(True)
                    a.setChecked(bid == (now_bus or "main"))
                    choices[a] = "bus_" + bid
                bm.addSeparator()
                choices[bm.addAction("New Bus…")] = "bus_new"
                from . import auxsends                # Fairlight's sends: a copy of the track to an aux bus
                sm = menu.addMenu("Sends")
                now_sends = auxsends.sends_of(t)
                for aux in self.project.auxes:
                    level = now_sends.get(aux["id"])
                    a = sm.addAction(aux["name"] + ("" if level is None else f"  ·  {level:+.1f} dB") + "…")
                    a.setCheckable(True)
                    a.setChecked(level is not None)
                    choices[a] = "send_" + aux["id"]
                sm.addSeparator()
                choices[sm.addAction("New Aux…")] = "send_new"
                from . import gangs                   # Fairlight's fader groups
                gm = menu.addMenu("Fader Group")
                for g in ("",) + gangs.GROUPS:
                    a = gm.addAction("None" if not g else f"Group {g}")
                    a.setCheckable(True)
                    a.setChecked(g == gangs.of(t))
                    choices[a] = "gang_" + g
            colors = menu.addMenu("Change Track Color")
            now = t.get("track_color")
            for name in (None,) + edits.CLIP_COLORS:
                a = colors.addAction("None" if name is None else name.capitalize())
                a.setCheckable(True)
                a.setChecked(name == now)
                choices[a] = "color_" + (name or "none")
            menu.addSeparator()
            gone = menu.addAction(f"Delete Track {t.name}")
            gone.setEnabled(not t.locked)
            choices[gone] = "delete"
            choices[menu.addAction("Delete Empty Tracks")] = "delete_empty"
            return choices.get(menu.exec(at))
        if kind == "caption_style":                 # a subtitle track's caption style (Resolve's Track tab)
            from PySide6.QtWidgets import QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout
            name, s = payload
            d = QDialog(self)
            d.setWindowTitle(f"Caption Style · {name}")
            form = QFormLayout(d)
            spins = {}
            for key, label, scale, suffix in (("size", "SIZE", 1, " pt"), ("position", "POSITION", 100, " %"),
                                              ("bg", "BACKGROUND", 1, " %"), ("line_spacing", "LINE SPACING", 1, "")):
                lo, hi = subtitles.STYLE_RANGES[key]
                sp = QDoubleSpinBox()
                sp.setRange(lo * scale, hi * scale)
                sp.setDecimals(2 if key == "line_spacing" else 0)
                sp.setSingleStep(0.05 if key == "line_spacing" else 1)
                sp.setSuffix(suffix)
                sp.setValue(float(s[key]) * scale)
                spins[key] = (sp, scale)
                form.addRow(label, sp)
            anim = QComboBox()
            for key, label in subtitles.ANIMATIONS.items():
                anim.addItem(label.upper(), key)
            anim.setCurrentIndex(max(0, anim.findData(s.get("animate", ""))))
            form.addRow("ANIMATION", anim)
            picked = {"color": s["color"], "bg_color": s["bg_color"], "word_color": s.get("word_color", "#FF7A1A")}
            for key, label in (("color", "TEXT COLOUR"), ("bg_color", "BACKGROUND COLOUR"),
                               ("word_color", "SPOKEN WORD COLOUR")):
                b = QPushButton(picked[key].upper())

                def pick(_=False, k=key, btn=b):
                    c = QColorDialog.getColor(QColor(picked[k]), d, "Caption colour")
                    if c.isValid():
                        picked[k] = c.name().upper()
                        btn.setText(picked[k])
                b.clicked.connect(pick)
                form.addRow(label, b)
            box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
            box.accepted.connect(d.accept)
            box.rejected.connect(d.reject)
            form.addRow(box)
            if d.exec() != QDialog.DialogCode.Accepted:
                return None
            out = dict(s)
            out.update({k: round(sp.value() / scale, 3) for k, (sp, scale) in spins.items()}, **picked)
            out["animate"] = anim.currentData()
            return out
        if kind == "subtitle_language":             # a subtitle track's language
            from PySide6.QtWidgets import QInputDialog
            name, code = payload
            codes = list(subtitles.LANGUAGES)
            labels = [subtitles.LANGUAGES[c] + (f" ({c})" if c else "") for c in codes]
            text, ok = QInputDialog.getItem(self, f"Language of {name}", "LANGUAGE", labels,
                                            codes.index(code) if code in codes else 0, False)
            return codes[labels.index(text)] if ok else None
        if kind == "track_name":                    # Change Track Name
            from PySide6.QtWidgets import QInputDialog
            text, ok = QInputDialog.getText(self, "Change Track Name", "NAME", text=payload)
            return text if ok else None
        if kind == "ducking":                       # a track's Ducker
            from .ducking_dialog import DuckingDialog
            d = DuckingDialog(self, *payload)
            return d.value() if d.exec() else None
        if kind == "data_burnin":                   # Resolve's Data Burn-In panel
            from .burnin_dialog import BurninDialog
            d = BurninDialog(self, payload)
            return d.value() if d.exec() else None
        if kind == "quick_export":                  # Resolve's Quick Export box
            from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout
            d = QDialog(self)
            d.setWindowTitle("Quick Export")
            form = QFormLayout(d)
            row, group = QHBoxLayout(), QButtonGroup(d)
            for name in payload["presets"]:
                k = QPushButton(name)
                k.setObjectName("preset")             # DELIVER's preset keys: the chosen one in the gradient
                k.setCheckable(True)
                k.setChecked(name == payload["preset"])
                group.addButton(k)
                row.addWidget(k)
            group.setExclusive(True)
            form.addRow("PRESET", row)
            where_row = QHBoxLayout()
            where = QLineEdit(payload["path"])
            pick = QPushButton("BROWSE")
            pick.clicked.connect(lambda: where.setText(
                QFileDialog.getSaveFileName(d, "Quick Export to", where.text())[0] or where.text()))
            where_row.addWidget(where, 1)
            where_row.addWidget(pick)
            form.addRow("FILE", where_row)
            note = QLabel("IN TO OUT" if self.marks[0] is not None and self.marks[1] is not None
                          else "THE WHOLE TIMELINE")
            form.addRow("RENDERS", note)
            keys = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
            keys.button(QDialogButtonBox.StandardButton.Ok).setText("EXPORT")
            keys.button(QDialogButtonBox.StandardButton.Cancel).setText("CANCEL")
            keys.accepted.connect(d.accept)
            keys.rejected.connect(d.reject)
            form.addRow(keys)
            d.resize(560, d.sizeHint().height())
            if not d.exec() or not where.text().strip():
                return None
            return {"preset": group.checkedButton().text(), "path": where.text().strip()}
        if kind == "bounce":                        # Resolve's Bounce Mix to Track box
            from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QFormLayout
            d = QDialog(self)
            d.setWindowTitle("Bounce Mix to Track")
            form = QFormLayout(d)
            boxes = []
            for tid, name, on in payload["tracks"]:
                b = QCheckBox(name)
                b.setChecked(on)
                boxes.append((tid, b))
                form.addRow("TRACK" if len(boxes) == 1 else "", b)
            mute = QCheckBox("Mute the bounced tracks")
            mute.setChecked(payload["mute"])
            form.addRow("", mute)
            row = QHBoxLayout()
            where = QLineEdit(payload["folder"])
            pick = QPushButton("BROWSE")
            pick.clicked.connect(lambda: where.setText(
                QFileDialog.getExistingDirectory(d, "Bounce to", where.text()) or where.text()))
            row.addWidget(where, 1)
            row.addWidget(pick)
            form.addRow("BOUNCE TO", row)
            keys = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
            keys.button(QDialogButtonBox.StandardButton.Ok).setText("BOUNCE")
            keys.accepted.connect(d.accept)
            keys.rejected.connect(d.reject)
            form.addRow(keys)
            if not d.exec():
                return None
            if where.text() != payload["folder"]:
                settings.set("bounce_folder", where.text())
            return {"tracks": [tid for tid, b in boxes if b.isChecked()], "mute": mute.isChecked(),
                    "folder": where.text()}
        if kind == "render_in_place":               # Resolve's Render in Place box
            from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout
            d = QDialog(self)
            d.setWindowTitle("Render in Place")
            form = QFormLayout(d)
            fmt = QComboBox()
            for k, (name, ext, _p) in render_place.FORMATS.items():
                fmt.addItem(f"{name} ({ext})", k)
            fmt.setCurrentIndex(max(0, fmt.findData(payload["format"])))
            form.addRow("FORMAT", fmt)
            row = QHBoxLayout()
            where = QLineEdit(payload["folder"])
            pick = QPushButton("BROWSE")
            pick.clicked.connect(lambda: where.setText(
                QFileDialog.getExistingDirectory(d, "Render in Place to", where.text()) or where.text()))
            row.addWidget(where, 1)
            row.addWidget(pick)
            form.addRow("RENDER TO", row)
            keys = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
            keys.button(QDialogButtonBox.StandardButton.Ok).setText("RENDER")
            keys.accepted.connect(d.accept)
            keys.rejected.connect(d.reject)
            form.addRow(keys)
            if not d.exec():
                return None
            if where.text() != payload["folder"]:
                settings.set("render_place_folder", where.text())
            return {"format": fmt.currentData(), "folder": where.text()}
        if kind == "clip_duration":                 # Resolve's Change Clip Duration box
            from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QFormLayout
            from .speed_dialog import parse_timecode
            d = QDialog(self)
            d.setWindowTitle("Change Clip Duration")
            form = QFormLayout(d)
            box = QLineEdit(timecode(payload["frames"], payload["fps"]))
            box.setToolTip("HH:MM:SS:FF, or fewer fields from the right (2:00 = two seconds)")
            form.addRow("DURATION", box)
            ripple = QCheckBox("RIPPLE SEQUENCE")
            ripple.setChecked(payload["ripple"])
            form.addRow(ripple)
            keys = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
            keys.accepted.connect(d.accept)
            keys.rejected.connect(d.reject)
            form.addRow(keys)
            box.selectAll()
            while d.exec():
                n = parse_timecode(box.text(), payload["fps"])
                if n and n > 0:
                    return {"frames": n, "ripple": ripple.isChecked()}
                self._say("warning", "Type the duration as HH:MM:SS:FF, for example 00:00:05:00.")
            return None
        if kind == "remove_silence":                # Remove Silence's three settings
            from PySide6.QtWidgets import QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout
            d = QDialog(self)
            d.setWindowTitle("Remove Silence")
            form = QFormLayout(d)
            boxes = {}
            for key, label, lo, hi, step, suffix, tip in (
                    ("threshold", "THRESHOLD", -80.0, -10.0, 1.0, " dB", "Quieter than this counts as silence"),
                    ("min", "SHORTEST PAUSE", 0.1, 10.0, 0.1, " s", "Pauses shorter than this stay"),
                    ("pad", "KEEP EACH SIDE", 0.0, 2.0, 0.05, " s", "Silence left before and after each cut")):
                b = QDoubleSpinBox()
                b.setRange(lo, hi)
                b.setSingleStep(step)
                b.setDecimals(2)
                b.setSuffix(suffix)
                b.setValue(float(payload[key]))
                b.setToolTip(tip)
                boxes[key] = b
                form.addRow(label, b)
            keys = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
            keys.accepted.connect(d.accept)
            keys.rejected.connect(d.reject)
            form.addRow(keys)
            if not d.exec():
                return None
            return {k: b.value() for k, b in boxes.items()}
        if kind == "boring":                        # Resolve's Boring Detector box
            from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout
            d = QDialog(self)
            d.setWindowTitle("Boring Detector")
            form = QFormLayout(d)
            on = QCheckBox("Show boring clips and jump cuts")
            on.setChecked(bool(payload["on"]))
            form.addRow(on)
            boxes = {}
            for key, label in (("long", "BORING: LONGER THAN (S)"), ("short", "JUMP CUT: SHORTER THAN (S)")):
                b = QDoubleSpinBox()
                b.setRange(*boring.LIMITS)
                b.setDecimals(1)
                b.setValue(float(payload[key]))
                form.addRow(label, b)
                boxes[key] = b
            keys = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
            keys.accepted.connect(d.accept)
            keys.rejected.connect(d.reject)
            form.addRow(keys)
            if not d.exec():
                return None
            return {"on": on.isChecked(), "long": boxes["long"].value(), "short": boxes["short"].value()}
        if kind == "gap_duration":                  # Resolve's Insert Gap box
            from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout
            from .speed_dialog import parse_timecode
            d = QDialog(self)
            d.setWindowTitle("Insert Gap")
            form = QFormLayout(d)
            box = QLineEdit(timecode(payload["frames"], payload["fps"]))
            box.setToolTip("HH:MM:SS:FF, or fewer fields from the right (2:00 = two seconds)")
            form.addRow("DURATION", box)
            keys = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
            keys.accepted.connect(d.accept)
            keys.rejected.connect(d.reject)
            form.addRow(keys)
            box.selectAll()
            while d.exec():
                n = parse_timecode(box.text(), payload["fps"])
                if n and n > 0:
                    return n
                self._say("warning", "Type the duration as HH:MM:SS:FF, for example 00:00:01:00.")
            return None
        if kind == "transcribe":                    # Resolve's Audio Transcription: language and model
            from .transcribe_dialog import SubtitlesDialog
            d = SubtitlesDialog(self, payload, subtitles=False)
            if not d.exec():
                return None
            v = d.values()
            return {"language": v["language"], "model": v["model"]}
        if kind == "create_subtitles":              # Resolve's Create Subtitles from Audio box
            from .transcribe_dialog import SubtitlesDialog
            d = SubtitlesDialog(self, payload)
            return d.values() if d.exec() else None
        if kind == "normalize_audio":               # Resolve's Normalize Audio Levels box
            from PySide6.QtWidgets import QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout
            d = QDialog(self)
            d.setWindowTitle("Normalize Audio Levels")
            form = QFormLayout(d)
            standard = QComboBox()
            for key, (name, _t, _u) in audio.NORMALIZE_STANDARDS.items():
                standard.addItem(name, key)
            standard.setCurrentIndex(max(0, standard.findData(settings.get("normalize_standard", "peak"))))
            form.addRow("NORMALIZATION MODE", standard)
            target = QDoubleSpinBox()
            target.setRange(-60.0, 0.0)
            target.setDecimals(1)
            targets = {"peak": float(settings.get("normalize_target", audio.NORMALIZE_TARGET))}

            def chosen(_i=0):
                key = standard.currentData()
                _n, start, unit = audio.NORMALIZE_STANDARDS[key]
                target.setSuffix(f" {unit}")
                target.setValue(targets.get(key, start))
            standard.currentIndexChanged.connect(chosen)
            chosen()
            form.addRow("TARGET LEVEL", target)
            mode = QComboBox()
            for key, name in audio.NORMALIZE_MODES.items():
                mode.addItem(name, key)
            mode.setCurrentIndex(max(0, mode.findData(settings.get("normalize_mode", "independent"))))
            form.addRow("SET LEVEL", mode)
            keys = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
            keys.button(QDialogButtonBox.StandardButton.Ok).setText("NORMALIZE")
            keys.accepted.connect(d.accept)
            keys.rejected.connect(d.reject)
            form.addRow(keys)
            if not d.exec():
                return None
            settings.set("normalize_standard", standard.currentData())
            if standard.currentData() == "peak":
                settings.set("normalize_target", target.value())
            settings.set("normalize_mode", mode.currentData())
            return {"target": target.value(), "mode": mode.currentData(), "standard": standard.currentData()}
        if kind == "transition_duration":
            from PySide6.QtWidgets import QInputDialog
            value, ok = QInputDialog.getInt(self, "Change duration", "FRAMES", int(payload), 2, 100000)
            return value if ok else None
        if kind == "speed_value":
            from PySide6.QtWidgets import QInputDialog
            value, ok = QInputDialog.getDouble(self, "Change speed", "SPEED %", float(payload), speed.MIN,
                                               speed.MAX, 1)
            return value if ok else None
        if kind == "change_speed":
            from .speed_dialog import SpeedDialog
            d = SpeedDialog(self, payload["name"], payload["pct"], payload["source_frames"], payload["rate"],
                            payload["reverse"], payload["ripple"], payload["pitch"], payload["segments"])
            return d.values() if d.exec() else None
        if kind == "colour":
            c = QColorDialog.getColor(QColor(payload or "#FFFFFF"), self, "Title colour")
            return c.name() if c.isValid() else None
        if kind == "lut_file":
            return QFileDialog.getOpenFileName(self, "Choose a LUT", settings.get("lut_folder", folder),
                                               "LUTs and DCTLs (*.cube *.dctl);;All files (*)")[0]
        if kind == "render_folder":
            return folder_dialog(self, payload)
        if kind == "group_name":                     # Color > Groups: a name (payload = the suggestion)
            from PySide6.QtWidgets import QInputDialog
            text, ok = QInputDialog.getText(self, "Colour group", "GROUP NAME", text=payload or "")
            return text.strip() if ok else None
        if kind == "group_choice":                   # Add into a Group…: [(id, name)] -> id
            from PySide6.QtWidgets import QInputDialog
            names = [n for _g, n in payload]
            name, ok = QInputDialog.getItem(self, "Colour group", "ADD TO GROUP", names, 0, False)
            return dict((n, g) for g, n in payload).get(name) if ok else None
        if kind == "render_timelines":               # DELIVER's ADD TIMELINES…: [(id, name, frames, open)] -> ids
            from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox
            dlg = QDialog(self)
            dlg.setWindowTitle("Add Timelines")
            v = QVBoxLayout(dlg)
            v.setContentsMargins(20, 16, 20, 16)
            head = QLabel("ADD TIMELINES TO THE RENDER QUEUE")
            head.setProperty("role", "heading")
            v.addWidget(head)
            note = QLabel("Each one renders whole with the current settings, named after it.")
            note.setProperty("role", "dim")
            v.addWidget(note)
            boxes = []
            for mid, name, frames, is_open in payload:
                b = QCheckBox(f"{name}  ·  {timecode(frames, self.project.rate)}" + ("  ·  OPEN" if is_open else ""))
                b.setChecked(frames > 0)
                b.setEnabled(frames > 0)
                boxes.append((mid, b))
                v.addWidget(b)
            keys = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
            keys.button(QDialogButtonBox.StandardButton.Ok).setText("ADD")
            keys.button(QDialogButtonBox.StandardButton.Cancel).setText("CANCEL")
            keys.accepted.connect(dlg.accept)
            keys.rejected.connect(dlg.reject)
            v.addWidget(keys)
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return []
            return [mid for mid, b in boxes if b.isChecked()]
        if kind == "replace_render":
            box = QMessageBox(QMessageBox.Icon.Question, "PR7-VE", f"{payload} exists. Replace it with this render?",
                              parent=self)
            rep = box.addButton("REPLACE", QMessageBox.ButtonRole.DestructiveRole)
            box.addButton("CANCEL", QMessageBox.ButtonRole.RejectRole)
            box.exec()
            return "replace" if box.clickedButton() is rep else "cancel"
        if kind == "rendering":
            box = QMessageBox(QMessageBox.Icon.Question, "PR7-VE",
                              "A render is running. Stop it and close PR7-VE?", parent=self)
            stop = box.addButton("STOP AND CLOSE", QMessageBox.ButtonRole.DestructiveRole)
            box.addButton("KEEP RENDERING", QMessageBox.ButtonRole.RejectRole)
            box.exec()
            return "stop" if box.clickedButton() is stop else "cancel"
        if kind == "unsaved":
            box = QMessageBox(QMessageBox.Icon.Question, "PR7-VE", "Save the changes to this project?", parent=self)
            save = box.addButton("SAVE", QMessageBox.ButtonRole.AcceptRole)
            discard = box.addButton("DON'T SAVE", QMessageBox.ButtonRole.DestructiveRole)
            box.addButton("CANCEL", QMessageBox.ButtonRole.RejectRole)
            box.exec()
            return {save: "save", discard: "discard"}.get(box.clickedButton(), "cancel")
        return None

    def _say(self, kind: str, text: str):
        self.said.append((kind, text))
        if "say" in self.answers:
            self.answers["say"](kind, text)
            return
        icon = QMessageBox.Icon.Warning if kind in ("error", "warning") else QMessageBox.Icon.Information
        QMessageBox(icon, "PR7-VE", text, parent=self).exec()

    def check_updates(self):
        from . import update_ui
        update_ui.check(self, manual=True)

    def about(self):
        self._say("info", f"Paragon PR7-VE {__version__}\nA video editor that works the way DaVinci Resolve works.\n"
                          "Its engine is MLT with FFmpeg (unmodified), as in Shotcut and Kdenlive.")

    def closeEvent(self, e):
        if self.deliver.queue.running and self._ask("rendering") != "stop":
            e.ignore()
            return
        if not self._may_leave():
            e.ignore()
            return
        if self.cinema is not None:
            self.cinema.close()
        if self.clean_feed is not None:
            self.clean_feed.close()
        self.deliver.queue.stop()
        self.proxy.queue.stop()                       # a half-made proxy's part file goes
        self.player.stop()
        super().closeEvent(e)
