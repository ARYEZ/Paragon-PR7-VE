"""The DELIVER page (the approved mock-up's): render settings with Resolve's presets on the left, the timeline viewer
in the middle (the window moves its one viewer here), the render queue on the right.

ADD TO RENDER QUEUE checks the settings (`deliver.problem`), asks before replacing a file that exists, and queues a
copy of the project as it is; RENDER ALL renders the waiting jobs one after another on a thread (deliver.Queue).
The rows are redrawn from a timer while rendering; the thread's news (a job finished) reaches the GUI through a
queued signal. The settings are remembered (the `deliver` setting, JSON).
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QObject, QRectF, QStandardPaths, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QMenu, QPushButton, QRadioButton, QScrollArea, QSpinBox, QVBoxLayout,
                               QWidget)

from . import deliver, family, settings, theme, widgets
from .deliver import AUDIO, FORMATS, PRESETS, SIZES, VIDEO, Settings
from .inspector import Knob
from .timeline_view import ORANGE, font

FAILED = "#FF3B5C"                 # the family red, lifted to read on the dark rows
STATE_TEXT = {"waiting": "WAITING", "rendering": "", "done": "DONE · OPEN", "failed": "FAILED", "stopped": "STOPPED"}


def clock(seconds: float) -> str:
    s = int(round(seconds))
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60:02d}:{s % 60:02d}"


class _Bridge(QObject):
    news = Signal(object)          # (job or None, its state then) from the render thread


class JobRow(QWidget):
    """One queued job, painted: the file name, its state on the right, what it is, the progress bar."""

    def __init__(self, page, job):
        super().__init__()
        self.page, self.job = page, job
        self.setFixedHeight(76)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)

    def state_text(self) -> str:
        j = self.job
        if j.state == "rendering":
            left = j.left
            return f"{j.fraction * 100:.0f} %" + (f" · {clock(left)} LEFT" if left is not None else "")
        return STATE_TEXT[j.state]

    def detail(self) -> str:
        j = self.job
        if j.state == "done":
            return f"{j.detail} · done in {clock(j.took)}"
        if j.note and j.state in ("failed", "rendering"):
            return j.note
        return j.detail

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0, 0, 0, -6)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.WIDGET))
        p.drawRoundedRect(r, 6, 6)
        p.setFont(font(11.5, True))
        p.setPen(QColor(theme.TEXT))
        state = self.state_text()
        p.setFont(font(10.5, True))
        sw = p.fontMetrics().horizontalAdvance(state) + 4
        p.setPen(QColor(FAILED if self.job.state == "failed" else ORANGE))
        p.drawText(QRectF(r.right() - 12 - sw, r.top() + 8, sw, 18), Qt.AlignmentFlag.AlignRight, state)
        p.setFont(font(11.5, True))
        p.setPen(QColor(theme.TEXT))
        title = p.fontMetrics().elidedText(self.job.title, Qt.TextElideMode.ElideMiddle, int(r.width() - 36 - sw))
        p.drawText(QRectF(r.left() + 12, r.top() + 8, r.width() - 24, 18), Qt.AlignmentFlag.AlignLeft, title)
        p.setFont(font(11))
        p.setPen(QColor(theme.TEXT_DIM))
        detail = p.fontMetrics().elidedText(self.detail(), Qt.TextElideMode.ElideRight, int(r.width() - 24))
        p.drawText(QRectF(r.left() + 12, r.top() + 30, r.width() - 24, 18), Qt.AlignmentFlag.AlignLeft, detail)
        if self.job.state in ("rendering", "done"):
            bar = QRectF(r.left() + 12, r.bottom() - 14, r.width() - 24, 5)
            p.setBrush(QColor(theme.BUTTON))
            p.drawRoundedRect(bar, 2.5, 2.5)
            done = QRectF(bar.left(), bar.top(), bar.width() * self.job.fraction, bar.height())
            if done.width() > 1:
                p.setBrush(theme.family_gradient(done.left(), 0, done.right(), 0))
                p.drawRoundedRect(done, 2.5, 2.5)

    def mouseDoubleClickEvent(self, _):
        if self.job.state == "done":
            self.page.open_file(self.job.settings.path)

    def mousePressEvent(self, e):
        # "DONE · OPEN" is a link on the row's right
        if self.job.state == "done" and e.button() == Qt.MouseButton.LeftButton and e.position().x() > self.width() - 110 \
                and e.position().y() < 30:
            self.page.open_file(self.job.settings.path)

    def _menu(self, pos):
        m = QMenu(self)
        j = self.job
        if j.state == "done":
            m.addAction("Open", lambda: self.page.open_file(j.settings.path))
            m.addAction("Show in Folder", lambda: self.page.show_folder(j.settings.path))
        if j is not self.page.queue.current:
            m.addAction("Remove", lambda: self.page.remove(j))
        m.addAction("Clear Finished Jobs", self.page.clear_finished)
        m.exec(self.mapToGlobal(pos))


class DeliverPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.queue = deliver.Queue()
        self.bridge = _Bridge()
        self.bridge.news.connect(self._news, Qt.ConnectionType.QueuedConnection)
        # the state travels with the job: the job object itself may have moved on by the time the GUI reads it
        self.queue.changed = lambda job: self.bridge.news.emit((job, job and job.state)) \
            if job is None or job.state != "rendering" else None
        self.settings = self._load_settings()
        self._filling = False
        self._run_started = 0.0
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        lay.addWidget(self._settings_panel())
        self.viewer_slot = QVBoxLayout()
        lay.addLayout(self.viewer_slot, 1)
        lay.addWidget(self._queue_panel())
        self._timer = QTimer(self, interval=150)
        self._timer.timeout.connect(self._tick)
        self.fill()

    # ------------------------------------------------------------------ settings
    def _load_settings(self) -> Settings:
        try:
            s = Settings.from_dict(json.loads(settings.get("deliver", "{}") or "{}"))
        except (ValueError, TypeError):
            s = Settings()
        if not s.folder or not Path(s.folder).is_dir():
            videos = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.MoviesLocation)
            s.folder = videos if videos and Path(videos).is_dir() else str(Path.home())
        s.range = "all"
        return s

    def _save_settings(self):
        d = self.settings.to_dict()
        d.pop("name", None)                          # the name follows the project
        settings.set("deliver", json.dumps(d))

    def _settings_panel(self):
        f = QFrame()
        f.setObjectName("settings")
        f.setFixedWidth(430)
        v = QVBoxLayout(f)
        v.setContentsMargins(16, 12, 16, 12)
        v.setSpacing(10)
        v.addWidget(_heading("Render settings"))
        grid = QGridLayout()
        grid.setSpacing(6)
        self.preset_grid = grid
        self.preset_keys = {}
        self._fill_presets()
        v.addLayout(grid)
        pr = QHBoxLayout()
        pr.addStretch(1)
        self.save_preset_key = QPushButton("SAVE AS NEW PRESET…")     # Resolve's render settings menu
        self.save_preset_key.setObjectName("bin")
        self.save_preset_key.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_preset_key.setToolTip("Keep these render settings as a preset of your own (right-click one to "
                                        "update, rename or delete it)")
        self.save_preset_key.clicked.connect(self.save_preset)
        pr.addWidget(self.save_preset_key)
        v.addLayout(pr)
        g = QGridLayout()
        g.setHorizontalSpacing(12)
        g.setVerticalSpacing(8)
        self.name_edit = QLineEdit()
        self.name_edit.setToolTip("The file's name. Variables are filled in when the job is added: "
                                  + ", ".join(f"%{{{t}}}" for t in deliver.NAME_TOKENS))
        self.name_edit.textEdited.connect(lambda t: self._set(name=t))
        folder_row = QHBoxLayout()
        folder_row.setSpacing(4)
        self.folder_edit = QLineEdit()
        self.folder_edit.editingFinished.connect(lambda: self._set(folder=self.folder_edit.text().strip()))
        folder_row.addWidget(self.folder_edit, 1)
        browse = widgets.SmallKey("open", "Choose the folder")
        browse.clicked.connect(self.choose_folder)
        folder_row.addWidget(browse)
        self.combos = {}

        def combo(key, items):
            c = QComboBox()
            for text, data in items:
                c.addItem(text, data)
            c.currentIndexChanged.connect(lambda _i, k=key, c=c: self._set(**{k: c.currentData()}))
            self.combos[key] = c
            return c

        rows = [("File name", self.name_edit), ("Location", folder_row),
                ("Format", combo("format", [(v[0], k) for k, v in FORMATS.items()])),
                ("Video codec", combo("video", [(v[0], k) for k, v in VIDEO.items()] + [("None (audio only)", "")])),
                ("Resolution", combo("size", [("Timeline (" + "{w} × {h})", "0x0")] +
                                     [(deliver.size_text(w, h), f"{w}x{h}") for w, h in SIZES if w])),
                ("Frame rate", combo("rate", [("", "timeline")])),
                ("Encoder", combo("hardware", [("Hardware (NVENC) when there", "hw"), ("Software", "sw")])),
                ("Audio", combo("audio", [(text, k) for k, text in AUDIO.items()])),
                ("Sample rate", combo("sample_rate", [(f"{r / 1000:g} kHz", r) for r in deliver.SAMPLE_RATES])),
                ("Bit depth", combo("bit_depth", [(f"{b}-bit", b) for b in deliver.BIT_DEPTHS])),
                ("Data rate", combo("audio_kbps", [("Automatic" if k == 0 else f"{k} kb/s", k)
                                                   for k in deliver.AUDIO_KBPS])),
                ("Channels", combo("audio_channels", [(t, n) for n, t in deliver.AUDIO_CHANNELS.items()])),
                ("Data levels", combo("levels", [(t, k) for k, t in deliver.LEVELS.items()])),
                ("Gamma tag", combo("gamma_tag", [(t, k) for k, t in deliver.GAMMA_TAGS.items()])),
                ("HDR", combo("hdr", [(t, k) for k, t in __import__("pr7ve.hdr", fromlist=["MODES"]).MODES.items()])),
                ("Profile", combo("profile", [(t, k) for k, t in deliver.PROFILES.items()])),
                ("Normalize", combo("loudness", [("Off", "")] + [(f"{n} · {t:g} LUFS · {c:g} dBTP", k)
                                                                for k, (n, t, c) in deliver.LOUDNESS.items()])),
                ("Subtitles", combo("subtitles", [(text, k) for k, text in deliver.SUBTITLE_MODES.items()]))]
        for i, (label, w) in enumerate(rows):
            g.addWidget(_field(label), i, 0)
            if isinstance(w, QHBoxLayout):
                g.addLayout(w, i, 1)
            else:
                g.addWidget(w, i, 1)
        v.addLayout(g)
        self.quality = Knob("Quality", 0, 51, 33, lambda val: f"CRF {51 - round(val)}")
        self.quality.change.connect(lambda val: self._set(quality=51 - round(val)))
        v.addWidget(self.quality)
        br = QHBoxLayout()                            # Resolve's Quality: Automatic or Restrict to X Kb/s
        self.restrict = QCheckBox("Restrict to")
        self.restrict.setToolTip("Resolve's Restrict to: hold the video to an average bit rate instead of a quality "
                                 "(for upload limits and file sizes you can work out)")
        self.bitrate = QSpinBox()
        self.bitrate.setRange(100, deliver.BITRATE_MAX)
        self.bitrate.setSingleStep(1000)
        self.bitrate.setValue(10000)
        self.bitrate.setSuffix(" Kb/s")
        self.restrict.toggled.connect(lambda on: self._set(bitrate=self.bitrate.value() if on else 0))
        self.bitrate.valueChanged.connect(lambda n: self.restrict.isChecked() and self._set(bitrate=n))
        br.addWidget(self.restrict)
        br.addWidget(self.bitrate)
        self.two_pass = QCheckBox("Two passes")
        self.two_pass.setToolTip("Resolve's Multi-pass encode (H.264 with Restrict to): the first pass measures the "
                                 "picture, the second spends the bits where they're needed. Takes about twice as long.")
        self.two_pass.toggled.connect(lambda on: self._set(two_pass=on))
        br.addWidget(self.two_pass)
        br.addStretch(1)
        v.addLayout(br)
        kr = QHBoxLayout()                            # Resolve's Key Frames (Automatic / Every N) and Frame reordering
        self.key_every = QCheckBox("Key frames every")
        self.key_every.setToolTip("Resolve's Key Frames: a key frame every N frames (some players and upload sites "
                                  "ask for it), else the encoder's own choice")
        self.keyframes = QSpinBox()
        self.keyframes.setRange(1, deliver.KEYFRAMES_MAX)
        self.keyframes.setValue(25)
        self.keyframes.setSuffix(" frames")
        self.key_every.toggled.connect(lambda on: self._set(keyframes=self.keyframes.value() if on else 0))
        self.keyframes.valueChanged.connect(lambda n: self.key_every.isChecked() and self._set(keyframes=n))
        self.reorder = QCheckBox("Frame reordering")
        self.reorder.setToolTip("Resolve's Frame reordering: B-frames (smaller files); off, each frame only refers back")
        self.reorder.toggled.connect(lambda on: self._set(reorder=on))
        kr.addWidget(self.key_every)
        kr.addWidget(self.keyframes)
        kr.addWidget(self.reorder)
        self.network = QCheckBox("Network optimization")
        self.network.setToolTip("Resolve's Network Optimization (MP4 / MOV): the file's index goes first, so a web "
                                "player can start before the whole file has arrived")
        self.network.toggled.connect(lambda on: self._set(network=on))
        kr.addWidget(self.network)
        self.alpha = QCheckBox("Export alpha")
        self.alpha.setToolTip("Resolve's Export Alpha: what no clip covers stays see-through (ProRes 4444, PNG and "
                              "TIFF only)")
        self.alpha.toggled.connect(lambda on: self._set(alpha=on))
        kr.addWidget(self.alpha)
        self.ten_bit = QCheckBox("10-bit")
        self.ten_bit.setToolTip("Resolve's Main10 / 10-bit encoding (H.265, AV1, VP9): smoother gradients, and what "
                                "HDR deliveries ask for; H.264 and the intermediate codecs keep their own depth")
        self.ten_bit.toggled.connect(lambda on: self._set(ten_bit=on))
        kr.addWidget(self.ten_bit)
        self.flat_pass = QCheckBox("Flat pass")
        self.flat_pass.setToolTip("Resolve's Enable Flat Pass: render without any colour grade (clips, groups and the "
                                  "timeline grade), as the footage looks before grading")
        self.flat_pass.toggled.connect(lambda on: self._set(flat_pass=on))
        kr.addWidget(self.flat_pass)
        self.no_sizing = QCheckBox("No sizing / blanking")
        self.no_sizing.setToolTip("Resolve's Disable sizing and blanking output: render without the timeline's Output "
                                  "Sizing and Output Blanking")
        self.no_sizing.toggled.connect(lambda on: self._set(no_sizing=on))
        kr.addWidget(self.no_sizing)
        kr.addStretch(1)
        v.addLayout(kr)
        rr = QHBoxLayout()
        rr.addWidget(_field("Range"))
        self.range_all = QRadioButton("Entire timeline")
        self.range_inout = QRadioButton("In / out range")
        rg = QButtonGroup(self)                       # siblings need a group of their own (PR7-HB's lesson)
        for b in (self.range_all, self.range_inout):
            rg.addButton(b)
            rr.addWidget(b)
        self.range_all.toggled.connect(lambda on: self._set(range="all" if on else "inout"))
        rr.addStretch(1)
        v.addLayout(rr)
        ir = QHBoxLayout()
        ir.addWidget(_field("Render"))
        self.single = QRadioButton("Single clip")
        self.individual = QRadioButton("Individual clips")       # Resolve's: a file per timeline clip
        ig = QButtonGroup(self)
        for b in (self.single, self.individual):
            ig.addButton(b)
            ir.addWidget(b)
        self.individual.toggled.connect(lambda on: self._set(individual=on))
        ir.addStretch(1)
        v.addLayout(ir)
        hr = QHBoxLayout()
        hr.addWidget(_field("Handles"))
        self.handles = QSpinBox()
        self.handles.setRange(0, 999)
        self.handles.setSuffix(" frames")
        self.handles.setToolTip("Extra source frames before and after each clip (Individual clips)")
        self.handles.valueChanged.connect(lambda n: self._set(handles=n))
        hr.addWidget(self.handles)
        hr.addSpacing(12)
        hr.addWidget(_field("Filename"))
        self.clip_naming = QComboBox()
        for key, text in deliver.CLIP_NAMING.items():
            self.clip_naming.addItem(text, key)
        self.clip_naming.setToolTip("How each file is named (Individual clips)")
        self.clip_naming.currentIndexChanged.connect(
            lambda _i: self._set(clip_naming=self.clip_naming.currentData()))
        hr.addWidget(self.clip_naming)
        hr.addSpacing(12)
        self.source_size = QCheckBox("Render at source resolution")
        self.source_size.setToolTip("Each clip at its own file's frame size (Individual clips)")
        self.source_size.toggled.connect(lambda on: self._set(source_size=on))
        hr.addWidget(self.source_size)
        hr.addStretch(1)
        v.addLayout(hr)
        self.open_after = QCheckBox("Open in PR7-M when done")
        self.open_after.toggled.connect(lambda on: self._set(open_after=on))
        v.addWidget(self.open_after)
        self.use_proxies = QCheckBox("Use proxy media")       # Resolve's: off renders the camera originals
        self.use_proxies.toggled.connect(lambda on: self._set(use_proxies=on))
        v.addWidget(self.use_proxies)
        self.burnin = QCheckBox("Data burn-in (same as project)")   # Resolve's Data burn-in: Same as project / None
        self.burnin.toggled.connect(lambda on: self._set(burnin=on))
        v.addWidget(self.burnin)
        self.stems = QCheckBox("Export each audio track (stems)")   # Resolve's audio "Export each track"
        self.stems.setToolTip("A WAV per audio track as well, over the same range, named <name>_<track>")
        self.stems.toggled.connect(lambda on: self._set(stems=on))
        v.addWidget(self.stems)
        self.chapters = QCheckBox("YouTube chapters from markers")   # Resolve's "Chapters from markers"
        self.chapters.toggled.connect(lambda on: self._set(chapters=on))
        v.addWidget(self.chapters)
        v.addStretch(1)
        self.add_key = QPushButton("ADD TO RENDER QUEUE")
        self.add_key.setObjectName("primary")
        self.add_key.setFixedHeight(40)
        self.add_key.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_key.clicked.connect(self.add_job)
        v.addWidget(self.add_key)
        self.timelines_key = QPushButton("ADD TIMELINES…")        # Resolve: several timelines into the queue at once
        self.timelines_key.setToolTip("One render per chosen timeline, each whole, named after it")
        self.timelines_key.clicked.connect(self.add_timelines)
        v.addWidget(self.timelines_key)
        # in a scroll area: the column grew past a laptop screen's height and set the whole window's minimum
        # (every page shares it); now it scrolls instead
        scroll = QScrollArea()
        scroll.setObjectName("settings_scroll")
        scroll.setWidget(f)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFixedWidth(f.width() + scroll.verticalScrollBar().sizeHint().width() + 2)
        scroll.setStyleSheet("QScrollArea#settings_scroll { background: transparent; }")
        scroll.viewport().setAutoFillBackground(False)
        return scroll

    def _queue_panel(self):
        f = QFrame()
        f.setObjectName("queue")
        f.setFixedWidth(380)
        v = QVBoxLayout(f)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(8)
        h = QHBoxLayout()
        h.addWidget(_heading("Render queue"))
        h.addStretch(1)
        self.count = _dim()
        h.addWidget(self.count)
        v.addLayout(h)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setObjectName("jobs")
        holder = QWidget()
        holder.setObjectName("rows")
        self.rows_lay = QVBoxLayout(holder)
        self.rows_lay.setContentsMargins(0, 0, 0, 0)
        self.rows_lay.setSpacing(2)
        self.rows_lay.addStretch(1)
        scroll.setWidget(holder)
        v.addWidget(scroll, 1)
        self.empty = _dim("Add a render: choose the settings, then ADD TO RENDER QUEUE.")
        self.empty.setWordWrap(True)
        v.addWidget(self.empty)
        self.render_key = QPushButton("RENDER ALL")
        self.render_key.setObjectName("primary")
        self.render_key.setFixedHeight(40)
        self.render_key.setCursor(Qt.CursorShape.PointingHandCursor)
        self.render_key.clicked.connect(self.render_or_stop)
        v.addWidget(self.render_key)
        self.rows: list[JobRow] = []
        return f

    def fill(self):
        """Show self.settings in the controls (after a preset, a project change, start-up)."""
        self._filling = True
        s, p = self.settings, self.win.project
        if not self.name_edit.hasFocus():
            self.name_edit.setText(s.name)
        self.folder_edit.setText(s.folder)
        c = self.combos
        c["format"].setCurrentIndex(c["format"].findData(s.format))
        c["video"].setCurrentIndex(c["video"].findData(s.video or ""))
        c["size"].setItemText(0, f"Timeline ({p.width} × {p.height})")
        c["size"].setCurrentIndex(max(0, c["size"].findData(f"{s.width}x{s.height}")))
        c["rate"].setItemText(0, f"{p.rate:g} (timeline)")
        c["hardware"].setCurrentIndex(0 if s.hardware else 1)
        c["audio"].setCurrentIndex(c["audio"].findData(s.audio))
        c["subtitles"].setCurrentIndex(max(0, c["subtitles"].findData(s.subtitles)))
        sound = s.audio != "none" and not s.sequence              # Resolve's audio rows, greyed where they mean nothing
        c["sample_rate"].setCurrentIndex(max(0, c["sample_rate"].findData(deliver.audio_rate(s))))
        c["sample_rate"].setEnabled(sound and s.audio != "opus")
        c["sample_rate"].setToolTip("Opus is always 48 kHz" if s.audio == "opus" else "")
        c["bit_depth"].setCurrentIndex(max(0, c["bit_depth"].findData(s.bit_depth)))
        c["bit_depth"].setEnabled(sound and s.audio in ("pcm", "flac"))
        c["audio_kbps"].setCurrentIndex(max(0, c["audio_kbps"].findData(s.audio_kbps)))
        c["audio_kbps"].setEnabled(sound and s.audio in deliver.DEFAULT_KBPS)
        c["audio_channels"].setCurrentIndex(max(0, c["audio_channels"].findData(s.audio_channels)))
        c["audio_channels"].setEnabled(sound)
        c["levels"].setCurrentIndex(max(0, c["levels"].findData(s.levels or "auto")))
        c["levels"].setEnabled(s.video is not None and not s.sequence)
        c["gamma_tag"].setCurrentIndex(max(0, c["gamma_tag"].findData(s.gamma_tag or "")))
        c["gamma_tag"].setEnabled(s.video is not None and not s.sequence)
        c["gamma_tag"].setToolTip("Resolve's Gamma Tag: only the file's label changes, not the picture. Gamma 2.2 or "
                                  "sRGB stops some players (QuickTime) showing Rec.709 washed out")
        c["hdr"].setCurrentIndex(max(0, c["hdr"].findData(s.hdr or "")))
        c["hdr"].setEnabled(deliver.can_ten_bit(s) and s.ten_bit)
        c["hdr"].setToolTip("Resolve's Rec.2020 HDR delivery: the Rec.709 picture mapped to HDR10 (PQ) or HLG with SDR "
                            "white at 203 nits, and tagged so players read it as HDR. Needs 10-bit H.265, AV1 or VP9")
        c["levels"].setToolTip("Resolve's Data Levels: Auto and Video keep video's 16-235, Full stores 0-255 (and says "
                               "so in the file)")
        c["loudness"].setCurrentIndex(max(0, c["loudness"].findData(s.loudness or "")))
        c["loudness"].setEnabled(s.audio != "none" and not s.sequence)
        c["loudness"].setToolTip("Resolve's Normalize Audio: the render's range is measured first and the MAIN fader "
                                 "moved to the standard's loudness (the true peak kept under its ceiling)")
        audio_only = s.video is None
        for key in ("size", "rate", "hardware"):
            c[key].setEnabled(not audio_only)
        self.quality.setEnabled(not audio_only and s.video not in deliver.INTERMEDIATE and not s.sequence)
        for key in ("video", "audio", "subtitles"):               # an image sequence is pictures only
            c[key].setEnabled(not s.sequence)
        c["hardware"].setEnabled(not audio_only and not s.sequence)
        self.quality.set_value(51 - s.quality)
        rate_ok = not audio_only and s.video not in deliver.INTERMEDIATE and not s.sequence
        self.restrict.setChecked(bool(s.bitrate))
        if s.bitrate:
            self.bitrate.setValue(s.bitrate)
        self.restrict.setEnabled(rate_ok)
        self.bitrate.setEnabled(rate_ok and bool(s.bitrate))
        self.quality.setEnabled(rate_ok and not s.bitrate)       # one or the other, as in Resolve
        self.two_pass.blockSignals(True)
        self.two_pass.setChecked(s.two_pass)
        self.two_pass.blockSignals(False)
        self.two_pass.setEnabled(deliver.can_two_pass(s))
        gop_ok = not audio_only and s.video in ("h264", "h265") and not s.sequence
        for w, value in ((self.key_every, bool(s.keyframes)), (self.reorder, s.reorder)):
            w.blockSignals(True)
            w.setChecked(value)
            w.blockSignals(False)
            w.setEnabled(gop_ok)
        if s.keyframes:
            self.keyframes.blockSignals(True)
            self.keyframes.setValue(s.keyframes)
            self.keyframes.blockSignals(False)
        self.keyframes.setEnabled(gop_ok and bool(s.keyframes))
        self.network.blockSignals(True)
        self.network.setChecked(s.network)
        self.network.blockSignals(False)
        self.network.setEnabled(s.format in deliver.NETWORK_FORMATS and not s.sequence)
        self.alpha.blockSignals(True)
        self.alpha.setChecked(s.alpha)
        self.alpha.blockSignals(False)
        self.alpha.setEnabled(deliver.can_alpha(s))
        self.ten_bit.blockSignals(True)
        self.ten_bit.setChecked(s.ten_bit)
        self.ten_bit.blockSignals(False)
        self.ten_bit.setEnabled(deliver.can_ten_bit(s))
        self.flat_pass.blockSignals(True)
        self.flat_pass.setChecked(s.flat_pass)
        self.flat_pass.blockSignals(False)
        self.flat_pass.setEnabled(s.video != "none")
        self.no_sizing.blockSignals(True)
        self.no_sizing.setChecked(s.no_sizing)
        self.no_sizing.blockSignals(False)
        self.no_sizing.setEnabled(s.video != "none")
        c["profile"].setCurrentIndex(max(0, c["profile"].findData(s.profile or "auto")))
        c["profile"].setEnabled(not audio_only and s.video == "h264" and not s.sequence)
        (self.range_inout if s.range == "inout" else self.range_all).setChecked(True)
        (self.individual if s.individual else self.single).setChecked(True)
        self.handles.setValue(s.handles)
        self.handles.setEnabled(s.individual)
        self.clip_naming.setCurrentIndex(max(0, self.clip_naming.findData(s.clip_naming)))
        self.clip_naming.setEnabled(s.individual)
        self.source_size.blockSignals(True)
        self.source_size.setChecked(s.source_size)
        self.source_size.blockSignals(False)
        self.source_size.setEnabled(s.individual and s.video is not None)
        self.chapters.setEnabled(not s.individual and not s.sequence)
        self.open_after.setChecked(s.open_after)
        self.use_proxies.setChecked(s.use_proxies)
        self.burnin.setChecked(s.burnin)
        self.chapters.setChecked(s.chapters)
        self.stems.setChecked(s.stems)
        self.stems.setEnabled(not s.individual and not s.sequence and s.audio != "none")
        name = deliver.preset_of(s, self.user_presets())
        for n, k in self.preset_keys.items():
            k.setChecked(n == name)
        self._filling = False

    def _set(self, **changes):
        if self._filling:
            return
        if "size" in changes:
            w, h = (int(x) for x in changes.pop("size").split("x"))
            changes.update(width=w, height=h)
        if "video" in changes:
            changes["video"] = changes["video"] or None
            if changes["video"] is None:
                if self.settings.format not in deliver.AUDIO_FORMATS:
                    changes.update(format="wav", audio="pcm")
            elif self.settings.format in deliver.AUDIO_FORMATS:
                if changes.get("format") in (None, *deliver.AUDIO_FORMATS):
                    changes["format"] = "mp4"
                if "audio" not in changes and self.settings.audio in deliver.AUDIO_FORMATS.values():
                    changes["audio"] = "aac"
        if changes.get("format") in deliver.AUDIO_FORMATS:
            changes.update(video=None, audio=deliver.AUDIO_FORMATS[changes["format"]])
        elif "format" in changes and self.settings.video is None and not changes.get("video"):
            changes["video"] = "h264"
        if "hardware" in changes:
            changes["hardware"] = changes["hardware"] == "hw"
        changes.pop("rate", None)
        for k, v in changes.items():
            setattr(self.settings, k, v)
        self._save_settings()
        self.fill()

    # ------------------------------------------------------------------ presets (PR7-VE's and the user's own)
    def user_presets(self) -> dict:
        return deliver.user_presets(settings.get("render_presets", "{}"))

    def _store_presets(self, user: dict):
        settings.set("render_presets", json.dumps(user))
        self._fill_presets()
        self.fill()

    def _fill_presets(self):
        """The preset keys: PR7-VE's, the user's (dashed edge), CUSTOM; rebuilt when the user's change."""
        for k in self.preset_keys.values():
            k.hide()                                  # deleteLater waits for the event loop: hidden at once
            k.setParent(None)
            k.deleteLater()
        self.preset_keys = {}
        group = QButtonGroup(self)
        user = list(self.user_presets())
        for i, name in enumerate(list(PRESETS) + user + ["CUSTOM"]):
            k = QPushButton(name.upper())
            k.setObjectName("userpreset" if name in user else "preset")
            k.setCheckable(True)
            k.setFixedHeight(34)
            k.setCursor(Qt.CursorShape.PointingHandCursor)
            k.clicked.connect(lambda _=False, n=name: self.use_preset(n))
            if name in user:
                k.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                k.customContextMenuRequested.connect(lambda _pos, n=name: self.preset_menu(n))
            group.addButton(k)
            self.preset_grid.addWidget(k, i // 3, i % 3)
            self.preset_keys[name] = k
        self._preset_group = group

    def use_preset(self, name: str):
        if name != "CUSTOM":
            self.settings = deliver.apply_preset(self.settings, name, self.user_presets())
            self._save_settings()
        self.fill()

    def save_preset(self):
        user = self.user_presets()
        name = self.win._ask("render_preset_name", "")
        if not name:
            return
        why = deliver.preset_name_problem(name, user)
        if why:
            self.win._say("warning", why)
            return
        user[name.strip()] = deliver.preset_values(self.settings)
        self._store_presets(user)

    def preset_menu(self, name: str):
        user = self.user_presets()
        what = self.win._ask("render_preset_menu", name)
        if name not in user or not what:
            return
        if what == "update":                          # the preset takes the settings shown now
            user[name] = deliver.preset_values(self.settings)
        elif what == "rename":
            new = self.win._ask("render_preset_name", name)
            if not new or new.strip() == name:
                return
            why = deliver.preset_name_problem(new, user, replacing=name)
            if why:
                self.win._say("warning", why)
                return
            user = {(new.strip() if n == name else n): v for n, v in user.items()}
        elif what == "delete":
            del user[name]
        self._store_presets(user)

    def choose_folder(self):
        d = self.win._ask("render_folder", self.settings.folder)
        if d:
            self._set(folder=d)

    def project_changed(self):
        """A new / opened project: the file name follows it."""
        self.settings.name = self.win.project.name
        self.fill()

    # ------------------------------------------------------------------ the queue
    def add_job(self) -> bool:
        s, p = self.settings, self.win.project
        why = deliver.problem(s, p, tuple(self.win.marks))
        if why:
            self.win._say("warning", why)
            return False
        s = deliver.named(s, p)                 # %{Timeline Name} ... filled in (Resolve's render name variables)
        if any(j.settings.path == s.path and j.state in ("waiting", "rendering") for j in self.queue.jobs):
            self.win._say("warning", f"{s.path.name} is already in the queue.")
            return False
        if s.individual:
            jobs = deliver.clip_jobs(p, s, tuple(self.win.marks))
            if not jobs:
                self.win._say("warning", "There are no clips to render in that range.")
                return False
            for j in jobs:
                self.queue.add(j)
            self.refresh()
            return True
        if s.path.exists() and self.win._ask("replace_render", str(s.path)) != "replace":
            return False
        self.queue.add(deliver.make_job(p, s, tuple(self.win.marks)))
        if s.stems and s.audio != "none" and not s.sequence:
            for j in deliver.stem_jobs(p, s, tuple(self.win.marks)):
                self.queue.add(j)
        self.refresh()
        return True

    def add_timelines(self) -> int:
        """ADD TIMELINES…: the project's timelines to choose from (all ticked); a job per chosen one, each whole
        and named "<name>_<timeline>" with these settings. Returns how many were queued."""
        from . import timelines
        p, s = self.win.project, self.settings
        why = deliver.problem(replace(s, range="all"), p)
        if why and why != "The timeline is empty.":
            self.win._say("warning", why)
            return 0
        open_id = timelines.current(p).id
        listing = []
        for m in timelines.all_of(p):
            frames = max(0, p.length) if m.id == open_id else m.frames
            listing.append((m.id, m.name, frames, m.id == open_id))
        chosen = self.win._ask("render_timelines", listing)
        if not chosen:
            return 0
        jobs, empty = deliver.timeline_jobs(p, s, chosen)     # each on its own copy: compound clips open here close there
        for j in jobs:
            self.queue.add(j)
        if empty:
            self.win._say("warning", f"Left out (nothing on {'it' if len(empty) == 1 else 'them'}): "
                                     + ", ".join(empty))
        self.refresh()
        return len(jobs)

    def render_or_stop(self):
        if self.queue.running:
            self.queue.stop()
        elif self.queue.waiting() or any(j.state in ("failed", "stopped") for j in self.queue.jobs):
            self.win.player.stop()
            self._run_started = time.monotonic()
            self.queue.start()
            self._timer.start()
        self.refresh()

    def render_now(self, job):
        """Queue a job and render what's waiting (Quick Export), stopped / failed jobs left as they are."""
        self.queue.add(job)
        if not self.queue.running:
            self.win.player.stop()
            self._run_started = time.monotonic()
            self.queue.start(retry=False)
            self._timer.start()
        self.refresh()

    def remove(self, job):
        self.queue.remove(job)
        self.refresh()

    def clear_finished(self):
        self.queue.clear_done()
        self.refresh()

    def _news(self, news):
        job, state = news
        if state == "done" and job.settings.open_after:
            self.open_file(job.settings.path, player=True)
        if state == "failed":
            self.win._say("error", f"{job.title} wasn't rendered: {job.note}")
        if state == "done" and job.quick:
            self.win._say("info", f"Quick Export finished: {job.settings.path}")
        if not self.queue.running:
            self._timer.stop()
        self.refresh()

    def _tick(self):
        for r in self.rows:
            r.update()
        self.win._sync()
        if not self.queue.running:
            self._timer.stop()
            self.refresh()

    def refresh(self):
        jobs = self.queue.jobs
        if [r.job for r in self.rows] != jobs:
            for r in self.rows:
                r.setParent(None)
                r.deleteLater()
            self.rows = []
            for j in jobs:
                row = JobRow(self, j)
                self.rows_lay.insertWidget(self.rows_lay.count() - 1, row)
                self.rows.append(row)
        for r in self.rows:
            r.update()
        self.count.setText(f"{len(jobs)} JOB{'S' if len(jobs) != 1 else ''}")
        self.empty.setVisible(not jobs)
        self.render_key.setText("STOP" if self.queue.running else "RENDER ALL")
        self.win._sync()

    def status(self) -> str | None:
        """The foot's left text while rendering: "RENDERING 1 OF 2 · 92 FPS"."""
        j = self.queue.current
        if j is None or not self.queue.running:
            return None
        todo = [x for x in self.queue.jobs if x.state in ("waiting", "rendering")]
        done = [x for x in self.queue.jobs if x.state == "done" and x.started >= self._run_started]
        return f"RENDERING {len(done) + 1} OF {len(todo) + len(done)} · {j.fps:.0f} FPS"

    # ------------------------------------------------------------------ opening results
    def open_file(self, path, player: bool = False):
        """Open a render: in PR7-M when asked and installed (Resolve's "open when done"), else the default app."""
        path = str(path)
        if player and os.path.isdir(path):           # an image sequence: its folder, not a player
            player = False
        if player:
            if "launch" in self.win.answers:
                self.win.answers["launch"](("PR7-M", path))
                return
            if family.find("PR7-M") and family.launch("PR7-M", [path]):
                return
        if "open_url" in self.win.answers:
            self.win.answers["open_url"](path)
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def show_folder(self, path):
        folder = os.path.dirname(str(path))
        if "open_url" in self.win.answers:
            self.win.answers["open_url"](folder)
            return
        if family.find("PR7-E"):
            family.launch("PR7-E", [folder])
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))


def _heading(text):
    lab = QLabel(text.upper())
    lab.setProperty("role", "heading")
    return lab


def _field(text):
    lab = QLabel(text.upper())
    lab.setProperty("role", "field")
    lab.setMinimumWidth(96)
    return lab


def _dim(text=""):
    lab = QLabel(text)
    lab.setProperty("role", "dim")
    return lab


def folder_dialog(parent, start):
    return QFileDialog.getExistingDirectory(parent, "Render to", start)
