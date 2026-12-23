"""Playback: frames pulled from the timeline on a thread, shown in the viewer, their sound sent to the default output.

MLT is used from one thread at a time: while playing, only the player's thread touches the timeline; `stop()` waits
for it before the window rebuilds the timeline or fetches a still frame. The thread keeps to the clock (frames are
skipped, never slowed, when decoding falls behind, as Resolve's viewer drops frames) and hands each frame and its
sound to the GUI thread through a queued signal; the GUI writes the sound to a QAudioSink.

While playing at 1x, each frame also brings its meters: the peaks MLT's `audiolevel` filters measured (per track and
MAIN) and whatever `probe` reads in the player's thread (the window: the loudness meter). `call` runs a function on
the timeline from the right thread (now when stopped, else between two frames).

J / K / L (Resolve's): L plays forward, again for 2x / 4x / 8x; J the same backwards; K stops. Faster than 1x and
backwards play no sound, as in Resolve.
"""
from __future__ import annotations

import threading
import time

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPolygonF
from PySide6.QtMultimedia import QAudioFormat, QAudioSink, QMediaDevices
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from . import phase, spectrum, theme

RATE, CHANNELS = 48000, 2
SPEEDS = [1, 2, 4, 8]


def to_image(pic) -> QImage:
    return QImage(pic.rgba, pic.width, pic.height, pic.width * 4, QImage.Format.Format_RGBA8888).copy()


DIM_DB = -20.0                        # Control Room DIM (Fairlight's default dim is a fixed cut like this)
DIM_LOWEST = -60.0

DROP_MIME = "application/x-pr7ve-media"         # timeline_view.MEDIA_MIME (not imported: timeline_view is heavier)
DROP_SOURCE_MIME = "application/x-pr7ve-source"  # timeline_view.SOURCE_MIME
DROP_ZONES = ((("insert", "INSERT"), ("overwrite", "OVERWRITE"), ("replace", "REPLACE"), ("fit", "FIT TO FILL")),
              (("top", "PLACE ON TOP"), ("append", "APPEND AT END"), ("ripple", "RIPPLE OVERWRITE")))

class Player(QObject):
    shown = Signal(QImage, int)          # a frame and its position
    _played = Signal(QImage, int, bytes, object, int)      # frame, position (-1: the end), sound, meters, which play
    metered = Signal(object)             # a played frame's meters (`probe`'s result)
    state = Signal(float)                # the speed: 0 = stopped
    scrubbed = Signal(bytes)             # Audio Scrubbing: the sound of the frame a seek landed on (S16)

    def __init__(self, fps: float, audio: bool = True):
        super().__init__()
        self.fps = fps
        self.producer = None
        self.length = 0
        self.position = 0
        self.speed = 0.0
        self.size = (640, 360)
        self.loop = False
        self.until = None                    # play only to this frame (Play In to Out / Around), else the end
        self.loop_from = 0                   # where a loop starts again (the In while playing In to Out)
        self.back_to = None                  # Play Around: the playhead goes back here when it ends
        self.probe = None                    # probe(producer) -> meters, run in the player's thread
        self.scrub = False                   # Audio Scrubbing (Shift+S): a seek also plays that frame's sound
        self.loop_jog = False                # Resolve's Loop Jog: the scrub plays a short loop round the frame
        self._calls: list = []
        self._calls_lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._halt = threading.Event()
        self._gen = 0
        self._played.connect(self._show_played, Qt.ConnectionType.QueuedConnection)
        self.sink = self.out = None
        self.dim = self.mute = False          # Fairlight's Control Room DIM / MUTE: what you hear only
        self.dim_db = DIM_DB
        if audio and not QMediaDevices.defaultAudioOutput().isNull():
            fmt = QAudioFormat()
            fmt.setSampleRate(RATE)
            fmt.setChannelCount(CHANNELS)
            fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
            self.sink = QAudioSink(QMediaDevices.defaultAudioOutput(), fmt, self)
            self.sink.setBufferSize(RATE * CHANNELS * 2 // 4)        # a quarter second
            self.sink.setVolume(self.monitor_volume())

    def monitor_volume(self) -> float:
        """The monitor's gain as the sink's linear volume: 0 muted, DIM's dB down while dimmed, else 1. Only what is
        heard: meters, renders and bounces never see it."""
        if self.mute:
            return 0.0
        return 10 ** (self.dim_db / 20) if self.dim else 1.0

    def set_monitor(self, dim: bool | None = None, mute: bool | None = None, dim_db: float | None = None):
        if dim is not None:
            self.dim = bool(dim)
        if mute is not None:
            self.mute = bool(mute)
        if dim_db is not None:
            self.dim_db = max(DIM_LOWEST, min(0.0, float(dim_db)))
        if self.sink is not None:
            self.sink.setVolume(self.monitor_volume())

    # ------------------------------------------------------------------ the timeline
    def set_producer(self, producer, length: int):
        self.stop()
        self.producer, self.length = producer, length
        self.position = min(self.position, max(0, length))

    def frame_size(self, width: int, height: int):
        self.size = (max(16, width - width % 2), max(16, height - height % 2))

    # ------------------------------------------------------------------ still frames
    def seek(self, position: int):
        """Show one frame (stops playback first)."""
        self.stop()
        self.position = max(0, min(position, self.length))      # the end: the first frame after the last clip (Resolve's)
        self.show_current(scrub=self.scrub)

    def show_current(self, scrub: bool = False):
        """Show the frame at the playhead; `scrub`: also play its sound (Resolve's Audio Scrubbing: one frame's
        worth, so dragging the playhead or stepping frames sounds as it goes). Redraws after an edit don't scrub."""
        if self.producer is None or self.length <= 0:
            self.shown.emit(QImage(), self.position)
            return
        if not scrub or self.position >= self.length:           # the end has no sound
            pic, _ = self.producer.frame(self.position, *self.size, sound=False)
            self.shown.emit(to_image(pic), self.position)
            return
        try:
            pic, snd = self.producer.frame(self.position, *self.size, frequency=RATE, channels=CHANNELS)
        except OSError:                                          # no sound there: the picture alone
            pic, snd = self.producer.frame(self.position, *self.size, sound=False)
        self.shown.emit(to_image(pic), self.position)
        pcm = snd.s16 if snd else b""
        if pcm and self.loop_jog:
            pcm = self._jog_loop(pcm)
        if pcm:
            if self.sink is not None:
                self.out = self.sink.start()                     # the next seek's stop() cuts it short, as Resolve's
                self.out.write(pcm)
            self.scrubbed.emit(pcm)

    LOOP_FRAMES = 4                          # Loop Jog: this many frames of sound from the playhead ...
    LOOP_REPEATS = 4                         # ... played this many times over
    LOOP_FADE = 64                           # samples faded in and out at each turn, so the loop doesn't click

    def _jog_loop(self, first: bytes) -> bytes:
        """Resolve's Loop Jog: the sound of LOOP_FRAMES frames from the playhead (fewer at the end), each turn faded
        in and out over LOOP_FADE samples, LOOP_REPEATS times."""
        import numpy as np
        parts = [first]
        for f in range(self.position + 1, min(self.length, self.position + self.LOOP_FRAMES)):
            try:
                _pic, snd = self.producer.frame(f, 16, 16, frequency=RATE, channels=CHANNELS)
            except OSError:
                break
            if not snd or not snd.s16:
                break
            parts.append(snd.s16)
        a = np.frombuffer(b"".join(parts), np.int16).reshape(-1, CHANNELS).astype(np.float32)
        n = min(self.LOOP_FADE, len(a) // 2)
        if n:
            ramp = np.linspace(0.0, 1.0, n, dtype=np.float32)[:, None]
            a[:n] *= ramp
            a[-n:] *= ramp[::-1]
        return np.tile(a.astype(np.int16), (self.LOOP_REPEATS, 1)).tobytes()

    def call(self, fn):
        """Run fn() on the timeline from the thread allowed to use it."""
        if self._thread is None:
            fn()
        else:
            with self._calls_lock:
                self._calls.append(fn)

    def _run_calls(self):
        with self._calls_lock:
            calls, self._calls = self._calls, []
        for fn in calls:
            fn()

    # ------------------------------------------------------------------ playing
    @property
    def playing(self) -> bool:
        return self._thread is not None

    def play(self, speed: float = 1.0, until: int | None = None, back_to: int | None = None):
        """Play at `speed`; `until` stops (or loops back to `loop_from`) after that frame; `back_to` puts the playhead
        there when it stops by itself (Resolve's Play Around Current Frame)."""
        if self.producer is None or self.length <= 0:
            return
        self.stop()
        self.until = None if until is None else max(0, min(int(until), self.length - 1))
        self.back_to = back_to
        if self.until is None:
            self.loop_from = 0
        if speed > 0 and self.position >= self.length - 1:
            self.position = 0
        if not getattr(self, "_keep_start", False):
            # Resolve's Play Again starts here again, at this speed, over the same range
            self.started = (self.position, speed, self.until, back_to, self.loop_from)
        elif getattr(self, "started", None):          # faster the same way: the same start, the new speed
            self.started = (self.started[0], speed) + self.started[2:]
        self.speed = speed
        self._halt.clear()
        self._gen += 1
        if self.sink is not None and speed == 1:
            self.out = self.sink.start()
        self._thread = threading.Thread(target=self._run, args=(self._gen,), name="pr7ve-player", daemon=True)
        self._thread.start()
        self.state.emit(speed)

    def stop(self):
        if self._thread is not None:
            self._halt.set()
            self._thread.join()
            self._thread = None
            self._run_calls()
        if self.sink is not None and self.out is not None:
            self.sink.stop()
            self.out = None
        if self.speed:
            self.speed = 0.0
            self.state.emit(0.0)
            self.metered.emit(None)              # meters fall back to silence

    def play_range(self, first: int, last: int, back_to: int | None = None):
        """Play first..last (Resolve's Play In to Out; with Loop on it plays round)."""
        self.stop()
        self.position = max(0, min(int(first), self.length - 1))
        self.loop_from = self.position
        self.play(1.0, last, back_to)

    def toggle(self):
        self.stop() if self.playing else self.play(1.0)

    def play_again(self) -> bool:
        """Resolve's Play Again: back to where the last playback started and play it again the same way (speed,
        range, return point). False when nothing has played yet."""
        last = getattr(self, "started", None)
        if self.producer is None or last is None:
            return False
        position, speed, until, back_to, loop_from = last
        self.stop()
        self.position = max(0, min(position, self.length - 1))
        self.loop_from = loop_from
        self.play(speed, until, back_to)
        self.loop_from = loop_from                       # play() resets it when there's no range
        return True

    def shuttle(self, direction: int):
        """L (1) / J (-1): start that way, or go faster in it."""
        if self.playing and (self.speed > 0) == (direction > 0):
            i = SPEEDS.index(abs(int(self.speed))) if abs(int(self.speed)) in SPEEDS else 0
            self._keep_start = True                       # going faster isn't a new start for Play Again
            try:
                self.play(direction * SPEEDS[min(i + 1, len(SPEEDS) - 1)])
            finally:
                self._keep_start = False
        else:
            self.play(float(direction))

    def _run(self, gen: int):
        start, first = time.monotonic(), self.position
        sound = self.speed == 1
        limit = self.length if self.until is None else self.until + 1
        while not self._halt.is_set():
            due = first + int((time.monotonic() - start) * self.fps * self.speed)
            if self.speed > 0 and due >= limit and self.position != limit - 1:
                # the clock ran past the end between two frames (a slow machine drops frames): the last one is still
                # shown before stopping or looping, so a range always reaches its Out, as in Resolve
                due = limit - 1
            elif self.speed > 0 and due >= limit:
                if not self.loop or self.back_to is not None:
                    break
                start, first, due = time.monotonic(), self.loop_from, self.loop_from
            if self.speed < 0 and due < 0:
                self.position = 0
                break
            if due == self.position and due != first:
                time.sleep(0.002)           # this frame is shown: wait for the next one's time
                continue
            self.position = due
            self._run_calls()
            pic, snd = self.producer.frame(due, *self.size, sound=sound, frequency=RATE, channels=CHANNELS,
                                           levels=sound)
            meters = self.probe(self.producer) if sound and self.probe else None
            if isinstance(meters, dict) and snd:
                meters["phase"] = phase.correlation(snd.s16, CHANNELS)    # the AUDIO page's phase meter
                meters["spectrum"] = spectrum.bands(snd.s16, RATE, CHANNELS)  # and the EQ's analyser
            self._played.emit(to_image(pic), due, snd.s16 if snd else b"", meters, gen)
        if not self._halt.is_set():
            self._played.emit(QImage(), -1, b"", None, gen)      # reached the end by itself

    def _show_played(self, img: QImage, position: int, pcm: bytes, meters, gen: int):
        if gen != self._gen or self._thread is None:
            return                                            # from a play that was stopped since
        if position < 0:
            back, self.back_to = self.back_to, None
            self.stop()
            if back is not None:
                self.position = max(0, min(back, self.length))
            self.show_current()
            return
        if pcm and self.out is not None:
            self.out.write(pcm)
        if meters is not None:
            self.metered.emit(meters)
        self.shown.emit(img, position)


def start_drag(widget, md) -> None:
    """A drag out of the source viewer (its picture or the VIDEO / AUDIO keys) with `md` (nothing when None)."""
    if md is None:
        return
    from PySide6.QtGui import QDrag
    d = QDrag(widget)
    d.setMimeData(md)
    d.exec(Qt.DropAction.CopyAction)


class DragKey(QPushButton):
    """VIDEO / AUDIO above the source viewer (Resolve's drag handles): pressed and moved, it drags only that part of the
    source clip; `data()` gives what the drag carries."""

    def __init__(self, text: str, data):
        super().__init__(text)
        self.setObjectName("dragkey")
        self.data = data
        self._from = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._from = e.position()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._from is not None and (e.position() - self._from).manhattanLength() >= \
                QApplication.startDragDistance():
            self._from = None
            self.setDown(False)
            start_drag(self, self.data())
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._from = None
        super().mouseReleaseEvent(e)


class Viewer(QWidget):
    """The picture letterboxed in black with the safe-area corners (the mock-up's viewer)."""

    resized = Signal(int, int)
    box_begin = Signal()                     # a drag of the title's box starts (one Undo step)
    box_moved = Signal(float, float)         # ... and moves: by so many project pixels (right, down) since the press
    xform_begin = Signal(str, float, float)  # the on-screen Transform: a press on "move" / "corner<n>" at (project px)
    xform_moved = Signal(float, float)       # ... and a drag: by so many project pixels (right, down) since the press
    window_begin = Signal()                  # the COLOR page's power window: a drag starts (one Undo step)
    window_moved = Signal(int, float, float) # ... (-1 = the window, n = polygon point n) by frame fractions since the press
    picked = Signal(float, float)            # the qualifier's picker: a click while `picking`, as frame fractions
    stroke_done = Signal(list)               # Annotations: a line drawn on the picture, [[x, y], ...] frame fractions
    pressed = Signal()                       # any mouse press (the dual viewer makes the clicked side the live one)
    edit_dropped = Signal(str, bool)         # the edit overlay: a clip dropped on zone `how` (True = from the source viewer)
    zoom_changed = Signal(object)            # Resolve's viewer zoom: None = fit, else 1.0 = one project pixel a screen pixel
    ZOOMS = (0.1, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 4.0)

    def __init__(self, aspect: float = 16 / 9):
        super().__init__()
        self.aspect = aspect
        self.image = QImage()
        self.wave = None            # a sound-only source: {peaks, pos, length, marks} drawn instead of a picture
        self.split: float | None = None      # the COLOR page's before / after: where the line is (0..1), None = off
        self.split_label = ""                # the left side's name ("" = BEFORE; the gallery's wipe names its still)
        self.box: QRectF | None = None       # the selected title's box in project pixels (dashed, dragged to move)
        self.xform = None                    # the on-screen control: the clip's four corners in project pixels
        self.xform_kind = "transform"        # "transform" (corner handles) or "crop" (edge handles)
        self._xform_press = None             # the press position while an on-screen Transform drag runs
        self.project_size = (1920, 1080)
        self.path = None                     # the motion path: centre points per frame (project pixels), see set_path
        self.window = None                   # the power window: (points, closed, handles, centre) in frame fractions
        self._window_press = None            # (which, press position) while a window drag runs
        self.picking = False                 # the COLOR page's qualifier picker is on: a click picks a colour
        self.annotating = False              # Resolve's Annotations overlay: a left drag draws on the picture
        self.annotation_color = "#F06292"    # the colour new lines are drawn in
        self.strokes: list[dict] = []        # the marker's annotations shown now (markers.strokes_of, colour names)
        self.drop_zones = None               # Resolve's edit overlay: a callable saying whether a clip dragged here
        self.setAcceptDrops(True)            # shows DROP_ZONES (None = never)
        self._drop_hover = None              # the zone under a drag (None = no drag here)
        self._stroke = None                  # the line being drawn: [[x, y], ...] frame fractions
        self.safe = True                     # the safe-area corners (off in the Cinema Viewer)
        self.guides: set[str] = set()        # View > Safe Area / Grid (guides.KINDS) drawn over the picture
        self._press = None
        self.drag_data = None                # callable(part) -> QMimeData | None: the source viewer's picture drags out
        self._drag_from = None
        self.zoom = None                     # None = fit the panel; else project pixels to screen (device) pixels
        self.pan = QPointF(0, 0)             # the picture's centre off the panel's centre (zoomed), logical pixels
        self._pan_from = None
        self.setMinimumSize(320, 180)

    # ------------------------------------------------------------------ zoom (Resolve's viewer zoom menu, Ctrl+wheel)
    def fit_zoom(self) -> float:
        """The zoom that fitting the panel works out at (for the steps from Fit)."""
        w = min(self.width(), self.height() * self.aspect)
        return w * self.devicePixelRatioF() / max(1, self.project_size[0])

    def set_zoom(self, zoom, about: QPointF | None = None):
        """Zoom to `zoom` (None = fit), keeping the picture point under `about` (a panel position) where it is."""
        if zoom is not None:
            zoom = max(self.ZOOMS[0], min(self.ZOOMS[-1], float(zoom)))
        old = self.picture_rect()
        frac = None
        if about is not None and old.width() > 0:
            frac = ((about.x() - old.left()) / old.width(), (about.y() - old.top()) / old.height())
        self.zoom = zoom
        if zoom is None:
            self.pan = QPointF(0, 0)
        elif frac is not None:
            r = self.picture_rect(pan=QPointF(0, 0))
            self.pan = QPointF(about.x() - (r.left() + frac[0] * r.width()),
                               about.y() - (r.top() + frac[1] * r.height()))
        self._clamp_pan()
        self._emit_size()
        self.update()
        self.zoom_changed.emit(zoom)

    def step_zoom(self, steps: int, about: QPointF | None = None):
        here = self.zoom if self.zoom is not None else self.fit_zoom()
        if steps > 0:
            bigger = [z for z in self.ZOOMS if z > here * 1.001]
            self.set_zoom(bigger[0] if bigger else self.ZOOMS[-1], about)
        elif steps < 0:
            smaller = [z for z in self.ZOOMS if z < here * 0.999]
            self.set_zoom(smaller[-1] if smaller else self.ZOOMS[0], about)

    def _clamp_pan(self):
        """A picture bigger than the panel can't be dragged past its edges; a smaller one stays centred."""
        if self.zoom is None:
            return
        r = self.picture_rect(pan=QPointF(0, 0))
        mx, my = max(0.0, (r.width() - self.width()) / 2), max(0.0, (r.height() - self.height()) / 2)
        self.pan = QPointF(max(-mx, min(mx, self.pan.x())), max(-my, min(my, self.pan.y())))

    def wheelEvent(self, e):
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier and e.angleDelta().y():
            self.step_zoom(1 if e.angleDelta().y() > 0 else -1, e.position())
            e.accept()
            return
        super().wheelEvent(e)

    def set_path(self, points=None, knots=(), current=0, project_size=(1920, 1080), key_index=False, key_count=0):
        """The selected clip's motion path (Resolve's): `points` = its centre on every frame from the first position key
        to the last, `knots` = the keys' indexes in it, `current` = the playhead's; `key_index` = which key the playhead
        is on (False: none), for the "KEY 2 OF 3" tag."""
        self.path = None if not points else (list(points), list(knots), current, key_index, key_count)
        if points:
            self.project_size = project_size
        self.update()

    def path_on_screen(self):
        """The path's points and knots in widget coordinates (None without a path)."""
        if self.path is None:
            return None
        r = self.picture_rect()
        k = r.width() / max(1, self.project_size[0])
        pts = [QPointF(r.left() + x * k, r.top() + y * k) for x, y in self.path[0]]
        return pts, [pts[i] for i in self.path[1]], pts[self.path[2]]

    def set_window(self, points=None, closed=True, handles=(), centre=(0.5, 0.5)):
        """The COLOR page's current node window (Resolve's power window outline): points, polygon handles and the
        centre, all as fractions of the frame; None hides it."""
        self.window = None if not points else (list(points), closed, list(handles), centre)
        self.update()

    def _on_screen(self, pt) -> QPointF:
        r = self.picture_rect()
        return QPointF(r.left() + pt[0] * r.width(), r.top() + pt[1] * r.height())

    def window_hit(self, pos: QPointF):
        """What a press at `pos` grabs: a polygon point's index, -1 = the whole window, None = nothing."""
        if self.window is None:
            return None
        points, closed, handles, centre = self.window
        for i, h in enumerate(handles):
            if (self._on_screen(h) - pos).manhattanLength() <= 10:
                return i
        if (self._on_screen(centre) - pos).manhattanLength() <= 12:
            return -1
        if not closed:                       # a gradient: anywhere on the picture moves its line
            return -1 if self.picture_rect().contains(pos) else None
        poly = QPolygonF([self._on_screen(p) for p in points])
        return -1 if poly.containsPoint(pos, Qt.FillRule.OddEvenFill) else None

    def set_box(self, box: QRectF | None, project_size=(1920, 1080)):
        self.box, self.project_size = box, project_size
        self.update()

    def set_xform(self, corners=None, project_size=(1920, 1080), kind: str = "transform"):
        """Resolve's on-screen Transform / Crop control: the chosen clip's box (corners in project pixels) or None."""
        self.xform, self.project_size = (list(corners) if corners else None), project_size
        self.xform_kind = kind
        self.update()

    def to_project(self, pos: QPointF) -> tuple[float, float]:
        r = self.picture_rect()
        k = self.project_size[0] / max(1.0, r.width())
        return (pos.x() - r.left()) * k, (pos.y() - r.top()) * k

    def from_project(self, x: float, y: float) -> QPointF:
        r = self.picture_rect()
        k = r.width() / max(1, self.project_size[0])
        return QPointF(r.left() + x * k, r.top() + y * k)

    def box_on_screen(self) -> QRectF | None:
        if self.box is None:
            return None
        r = self.picture_rect()
        k = r.width() / max(1, self.project_size[0])
        return QRectF(r.left() + self.box.left() * k, r.top() + self.box.top() * k, self.box.width() * k,
                      self.box.height() * k)

    def mousePressEvent(self, e):
        self.pressed.emit()
        if e.button() == Qt.MouseButton.MiddleButton and self.zoom is not None:   # Resolve: middle drag pans
            self._pan_from = (e.position(), QPointF(self.pan))
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        if self.annotating and e.button() == Qt.MouseButton.LeftButton:
            r = self.picture_rect()
            if r.contains(e.position()):
                self._stroke = [self._fraction(e.position())]
            return
        if self.picking and e.button() == Qt.MouseButton.LeftButton:
            r = self.picture_rect()
            if r.contains(e.position()):
                self.picked.emit((e.position().x() - r.left()) / r.width(), (e.position().y() - r.top()) / r.height())
            return
        hit = self.window_hit(e.position()) if e.button() == Qt.MouseButton.LeftButton else None
        if hit is not None:
            self._window_press = (hit, e.position())
            self.window_begin.emit()
            self.setCursor(Qt.CursorShape.SizeAllCursor)
            return
        if self.xform is not None and e.button() == Qt.MouseButton.LeftButton:
            from . import onscreen
            at = self.to_project(e.position())
            scale = self.project_size[0] / max(1.0, self.picture_rect().width())
            part = (onscreen.crop_hit(self.xform, at, scale) if self.xform_kind == "crop"
                    else onscreen.hit(self.xform, at, scale))
            if part is not None:
                self._xform_press = e.position()
                self.xform_begin.emit(part, *at)
                self.setCursor(Qt.CursorShape.SizeAllCursor if part == "move" else Qt.CursorShape.SizeFDiagCursor
                               if part.startswith("corner") else Qt.CursorShape.SplitHCursor
                               if part in ("left", "right") else Qt.CursorShape.SplitVCursor)
                return
        b = self.box_on_screen()
        if b is not None and e.button() == Qt.MouseButton.LeftButton and b.adjusted(-6, -6, 6, 6).contains(e.position()):
            self._press = e.position()
            self.box_begin.emit()
            self.setCursor(Qt.CursorShape.SizeAllCursor)
        elif e.button() == Qt.MouseButton.LeftButton and self.drag_data is not None:
            self._drag_from = e.position()

    def mouseMoveEvent(self, e):
        if self._pan_from is not None:
            at, pan = self._pan_from
            self.pan = pan + (e.position() - at)
            self._clamp_pan()
            self.update()
            return
        if self._stroke is not None:
            self._stroke.append(self._fraction(e.position()))
            self.update()
            return
        if self._xform_press is not None:
            k = self.project_size[0] / max(1.0, self.picture_rect().width())
            d = e.position() - self._xform_press
            self.xform_moved.emit(d.x() * k, d.y() * k)
            return
        if self._window_press is not None:
            which, at = self._window_press
            r = self.picture_rect()
            d = e.position() - at
            self.window_moved.emit(which, d.x() / max(1.0, r.width()), d.y() / max(1.0, r.height()))
            return
        if self._drag_from is not None and self._press is None:
            if (e.position() - self._drag_from).manhattanLength() >= QApplication.startDragDistance():
                self._drag_from = None
                start_drag(self, self.drag_data("all"))
            return
        if self._press is not None:
            k = self.project_size[0] / max(1.0, self.picture_rect().width())
            d = e.position() - self._press
            self.box_moved.emit(d.x() * k, d.y() * k)

    def mouseReleaseEvent(self, e):
        if self._pan_from is not None:
            self._pan_from = None
            self.unsetCursor()
            return
        if self._stroke is not None:
            end = self._fraction(e.position())
            if end != self._stroke[-1]:
                self._stroke.append(end)
            line, self._stroke = self._stroke, None
            if len(line) >= 2:
                self.stroke_done.emit(line)
            self.update()
            return
        self._drag_from = None
        if self._xform_press is not None:
            self._xform_press = None
            self.unsetCursor()
        if self._window_press is not None:
            self._window_press = None
            self.unsetCursor()
        if self._press is not None:
            self._press = None
            self.unsetCursor()

    def _fraction(self, pos) -> list[float]:
        """A screen position as frame fractions (clamped to the picture)."""
        r = self.picture_rect()
        return [min(1.0, max(0.0, (pos.x() - r.left()) / max(1.0, r.width()))),
                min(1.0, max(0.0, (pos.y() - r.top()) / max(1.0, r.height())))]

    def set_strokes(self, strokes: list[dict]):
        if strokes != self.strokes:
            self.strokes = strokes
            self.update()

    def _draw_strokes(self, p: QPainter, r: QRectF):
        from .markers import COLORS
        lines = [(COLORS.get(s["color"], "#F06292"), s["pts"]) for s in self.strokes]
        if self._stroke is not None:
            lines.append((self.annotation_color, self._stroke))
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for colour, pts in lines:
            pen = QPen(QColor(colour), max(2.0, r.height() / 200))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.drawPolyline(QPolygonF([QPointF(r.left() + x * r.width(), r.top() + y * r.height()) for x, y in pts]))

    def picture_rect(self, pan: QPointF | None = None) -> QRectF:
        if self.zoom is None:
            w = min(self.width(), self.height() * self.aspect)
            return QRectF((self.width() - w) / 2, (self.height() - w / self.aspect) / 2, w, w / self.aspect)
        pan = self.pan if pan is None else pan
        w = self.project_size[0] * self.zoom / self.devicePixelRatioF()
        h = w / self.aspect
        return QRectF((self.width() - w) / 2 + pan.x(), (self.height() - h) / 2 + pan.y(), w, h)

    def set_image(self, img: QImage):
        self.image = img
        self.update()

    def set_wave(self, wave: dict | None):
        """A sound-only source's waveform (Resolve's viewer for an audio clip); None = the picture again."""
        if wave != self.wave:
            self.wave = wave
            self.update()

    def _draw_wave(self, p: QPainter, r: QRectF):
        from . import waveview
        w = self.wave
        p.fillRect(r, QColor(theme.PANEL))
        mid, half = r.center().y(), r.height() * 0.42
        cols = max(1, int(r.width() / 2))
        a, b = w["marks"]
        if a is not None or b is not None:          # In to Out shaded, as the scrubber shows it
            x0 = waveview.x_of(a or 0, w["length"], r.left(), r.width())
            x1 = waveview.x_of((b + 1) if b is not None else w["length"], w["length"], r.left(), r.width())
            p.fillRect(QRectF(x0, r.top(), max(1.0, x1 - x0), r.height()), QColor(255, 255, 255, 22))
        played = waveview.x_of(w["pos"], w["length"], r.left(), r.width())
        p.setPen(Qt.PenStyle.NoPen)
        for i, v in enumerate(waveview.bars(w["peaks"], cols)):
            x = r.left() + i * r.width() / cols
            p.setBrush(QColor("#FF7A1A") if x < played else QColor("#F5A07A"))
            h = max(1.0, v * half)
            p.drawRect(QRectF(x, mid - h, max(1.0, r.width() / cols - 0.6), 2 * h))
        p.setPen(QPen(QColor("#F06292"), 2))         # the playhead
        p.drawLine(QPointF(played, r.top()), QPointF(played, r.bottom()))
        if not w["peaks"]:
            p.setPen(QColor(theme.TEXT_DIM))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, "READING THE SOUND…")

    def set_aspect(self, aspect: float):
        """The project's shape (width / height): the picture's box, and the size frames are asked for, follow it."""
        self.aspect = max(0.05, float(aspect))
        self._emit_size()
        self.update()

    def _emit_size(self):
        r = self.picture_rect()
        dpr = self.devicePixelRatioF()
        w, h = r.width() * dpr, r.height() * dpr
        if self.zoom is not None and w > self.project_size[0]:   # zoomed past 100 %: the project's own pixels, scaled up
            w, h = self.project_size[0], self.project_size[0] / self.aspect
        self.resized.emit(int(w), int(h))

    def resizeEvent(self, e):
        self._clamp_pan()
        self._emit_size()
        super().resizeEvent(e)

    # ------------------------------------------------------------------ the edit overlay (Resolve's)
    def zone_rects(self) -> list:
        """[(how, label, QRectF)] over the picture: two rows, the edits Resolve's overlay offers."""
        r = self.picture_rect()
        out = []
        for row, items in enumerate(DROP_ZONES):
            w = r.width() / len(items)
            h = r.height() / len(DROP_ZONES)
            for i, (how, label) in enumerate(items):
                out.append((how, label, QRectF(r.left() + i * w, r.top() + row * h, w, h).adjusted(4, 4, -4, -4)))
        return out

    def zone_at(self, pos) -> str | None:
        return next((how for how, _l, rect in self.zone_rects() if rect.contains(QPointF(pos))), None)

    def _drop_wanted(self, e) -> bool:
        return self.drop_zones is not None and self.drop_zones() and e.mimeData().hasFormat(DROP_MIME)

    def dragEnterEvent(self, e):
        if self._drop_wanted(e):
            self._drop_hover = self.zone_at(e.position()) or ""
            e.acceptProposedAction()
            self.update()
        else:
            e.ignore()

    def dragMoveEvent(self, e):
        if self._drop_wanted(e):
            self._drop_hover = self.zone_at(e.position()) or ""
            e.acceptProposedAction()
            self.update()
        else:
            e.ignore()

    def dragLeaveEvent(self, _e):
        self._drop_hover = None
        self.update()

    def dropEvent(self, e):
        if not self._drop_wanted(e):
            return e.ignore()
        how = self.zone_at(e.position()) or "overwrite"          # off the zones: Resolve overwrites
        self._drop_hover = None
        self.update()
        e.acceptProposedAction()
        self.edit_dropped.emit(how, e.mimeData().hasFormat(DROP_SOURCE_MIME))

    def _paint_zones(self):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.picture_rect(), QColor(0, 0, 0, 150))
        f = QFont("Inter", 10)
        f.setBold(True)
        p.setFont(f)
        for how, label, rect in self.zone_rects():
            on = how == self._drop_hover
            if on:
                p.setBrush(theme.family_gradient(rect.left(), 0, rect.right(), 0))
            else:
                p.setBrush(QColor(20, 16, 22, 190))
            p.setPen(QPen(QColor(theme.ACCENT if on else theme.TEXT_DIM), 1))
            p.drawRoundedRect(rect, 6, 6)
            p.setPen(QColor("#FFFFFF" if on else theme.ON_DARK))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)
        p.end()

    def paintEvent(self, e):
        self._paint_viewer(e)
        if self._drop_hover is not None:
            self._paint_zones()

    def _paint_viewer(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor("#000000"))
        r = self.picture_rect()
        if self.wave is not None:
            self._draw_wave(p, r)
        elif not self.image.isNull():
            p.drawImage(r, self.image)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.split is not None and not self.image.isNull():
            x = r.left() + r.width() * self.split
            p.setPen(QPen(QColor(255, 255, 255, 230), 2))
            p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
            f = QFont("Inter", 1)
            f.setPixelSize(13)
            f.setWeight(QFont.Weight.DemiBold)
            p.setFont(f)
            p.drawText(QRectF(r.left() + 14, r.top() + 10, r.width() / 2, 20), Qt.AlignmentFlag.AlignLeft,
                       self.split_label or "BEFORE")
            p.drawText(QRectF(r.right() - 14 - r.width() / 2, r.top() + 10, r.width() / 2, 20),
                       Qt.AlignmentFlag.AlignRight, "AFTER")
        b = self.box_on_screen()
        if b is not None:                    # the mock-up's dashed box with orange corner handles
            pen = QPen(QColor("#FF7A1A"), 1.2, Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(b)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#FF7A1A"))
            for c in (b.topLeft(), b.topRight(), b.bottomLeft(), b.bottomRight()):
                p.drawRect(QRectF(c.x() - 3, c.y() - 3, 6, 6))
        if self.xform is not None:           # the on-screen Transform: the clip's box, square corner handles
            pts = [self.from_project(x, y) for x, y in self.xform]
            p.setBrush(Qt.BrushStyle.NoBrush)
            for colour, width in ((QColor(0, 0, 0, 140), 3.0), (QColor("#FFFFFF"), 1.2)):
                p.setPen(QPen(colour, width))
                p.drawPolygon(QPolygonF(pts))
            p.setPen(QPen(QColor(0, 0, 0, 160), 1))
            p.setBrush(QColor("#FF7A1A"))
            handles = pts if self.xform_kind != "crop" else [(a + b) / 2 for a, b in zip(pts, pts[1:] + pts[:1])]
            for c in handles:
                p.drawRect(QRectF(c.x() - 4, c.y() - 4, 8, 8))
            mid = QPointF(sum(c.x() for c in pts) / 4, sum(c.y() for c in pts) / 4)
            p.setPen(QPen(QColor("#FFFFFF"), 1.2))
            p.drawLine(QPointF(mid.x() - 6, mid.y()), QPointF(mid.x() + 6, mid.y()))
            p.drawLine(QPointF(mid.x(), mid.y() - 6), QPointF(mid.x(), mid.y() + 6))
        if self.window is not None:          # the power window: a white outline, orange handles and centre
            points, closed, handles, centre = self.window
            pts = [self._on_screen(q) for q in points]
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.save()
            p.setClipRect(r)
            for colour, width in ((QColor(0, 0, 0, 140), 3.2), (QColor("#FFFFFF"), 1.4)):
                p.setPen(QPen(colour, width))
                (p.drawPolygon if closed else p.drawPolyline)(QPolygonF(pts))
            p.restore()
            p.setPen(QPen(QColor("#1A1214"), 1.2))
            p.setBrush(QColor("#FF7A1A"))
            for h in handles:
                c = self._on_screen(h)
                p.drawRect(QRectF(c.x() - 4, c.y() - 4, 8, 8))
            p.drawEllipse(self._on_screen(centre), 5, 5)
        on = self.path_on_screen()
        if on is not None:                   # the mock-up's dashed orange path, white knots, the playhead's dot
            pts, knots, here = on
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor("#FF7A1A"), 1.6, Qt.PenStyle.DashLine))
            p.drawPolyline(pts)
            p.setPen(QPen(QColor("#1A1214"), 1.2))
            p.setBrush(QColor("#FFFFFF"))
            for k in knots:
                p.drawEllipse(k, 4, 4)
            p.setBrush(QColor("#FF7A1A"))
            p.drawEllipse(here, 7, 7)
            _pts, _knots, _cur, key_index, key_count = self.path
            if key_index is not False:
                f = QFont("Inter", 1)
                f.setPixelSize(12)
                f.setWeight(QFont.Weight.DemiBold)
                p.setFont(f)
                text = f"KEY {key_index + 1} OF {key_count}"
                tag = QRectF(here.x() + 14, here.y() - 30, p.fontMetrics().horizontalAdvance(text) + 16, 20)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(26, 18, 20, 220))
                p.drawRoundedRect(tag, 4, 4)
                p.setPen(QColor("#FFFFFF"))
                p.drawText(tag, Qt.AlignmentFlag.AlignCenter, text)
        if self.strokes or self._stroke is not None:
            self._draw_strokes(p, r)
        if self.guides:
            from . import guides
            pen = QPen(QColor(255, 255, 255, 150), 1)
            pen.setCosmetic(True)
            p.setPen(pen)
            aspect = r.width() / max(r.height(), 1)
            for l, t, rr, b in guides.mattes(self.guides, aspect):
                p.fillRect(QRectF(r.left() + l * r.width(), r.top() + t * r.height(), (rr - l) * r.width(),
                                  (b - t) * r.height()), QColor(0, 0, 0, int(255 * guides.DIM)))
            for x1, y1, x2, y2 in guides.lines(self.guides, aspect):
                p.drawLine(QPointF(r.left() + x1 * r.width(), r.top() + y1 * r.height()),
                           QPointF(r.left() + x2 * r.width(), r.top() + y2 * r.height()))
        p.setPen(QPen(QColor(255, 255, 255, 60), 1))
        safe = r.adjusted(r.width() * .05, r.height() * .05, -r.width() * .05, -r.height() * .05)
        for corner, dx, dy in ((safe.topLeft(), 1, 1), (safe.topRight(), -1, 1), (safe.bottomLeft(), 1, -1),
                               (safe.bottomRight(), -1, -1)) if self.safe and not self.guides else ():
            p.drawLine(corner, corner + QPointF(16 * dx, 0))
            p.drawLine(corner, corner + QPointF(0, 16 * dy))


class Scrubber(QWidget):
    """The viewer's position bar: the played part in the family gradient, the In-Out range orange."""

    moved = Signal(int)

    def __init__(self):
        super().__init__()
        self.length, self.position, self.marks = 1, 0, (None, None)
        self.setFixedHeight(18)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set(self, position, length, marks=(None, None)):
        self.position, self.length, self.marks = position, max(1, length), marks
        self.update()

    def _track(self) -> QRectF:
        return QRectF(6, 7, self.width() - 12, 4)

    def _at(self, x) -> int:
        r = self._track()
        return int(round(max(0.0, min(1.0, (x - r.left()) / max(1.0, r.width()))) * (self.length - 1)))

    def mousePressEvent(self, e):
        self.moved.emit(self._at(e.position().x()))

    def mouseMoveEvent(self, e):
        if e.buttons():
            self.moved.emit(self._at(e.position().x()))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self._track()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.WIDGET))
        p.drawRoundedRect(r, 2, 2)
        span = max(1, self.length - 1)
        a, b = self.marks
        if a is not None or b is not None:
            a = 0 if a is None else a
            b = self.length - 1 if b is None else b
            p.setBrush(QColor(255, 122, 26, 70))
            p.drawRect(QRectF(r.left() + r.width() * a / span, r.top() - 2, r.width() * (b - a) / span,
                              r.height() + 4))
        done = QRectF(r.left(), r.top(), r.width() * self.position / span, r.height())
        if done.width() > 0:
            p.setBrush(theme.family_gradient(done.left(), 0, max(done.right(), done.left() + 1), 0))
            p.drawRoundedRect(done, 2, 2)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(done.right(), r.center().y()), 5.5, 5.5)
