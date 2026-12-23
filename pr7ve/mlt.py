"""The MLT engine (Shotcut's and Kdenlive's) through ctypes, no Qt.

PR7-Z's rule: no media code of our own. MLT decodes (FFmpeg), plays the timeline, mixes, renders. Its C API is plain C,
so ctypes reaches it from any CPython: no SWIG bindings to build, and the same code runs on Windows (MSYS2's MLT DLLs)
and Linux (Debian's libmlt-7). Every object here owns one MLT handle and closes it once.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path

IMAGE_RGBA = 2          # mlt_image_format.mlt_image_rgba
AUDIO_S16 = 1           # mlt_audio_format.mlt_audio_s16

_P = ctypes.c_void_p
_lib = None


class EngineMissing(RuntimeError):
    pass


def engine_dir() -> Path | None:
    """Where a bundled MLT is: PR7VE_MLT, else <app>/engine (the Windows build ships it there), else None (system)."""
    env = os.environ.get("PR7VE_MLT")
    if env:
        return Path(env)
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    d = base / "engine"
    return d if (d / "bin").is_dir() else None


def _library_path(root: Path | None) -> str:
    if root is not None:
        names = ["libmlt-7.dll", "libmlt-7.so.7", "libmlt-7.so"]
        for folder in (root / "bin", root / "lib", root):
            for n in names:
                if (folder / n).exists():
                    return str(folder / n)
        raise EngineMissing(f"no libmlt-7 in {root}")
    found = ctypes.util.find_library("mlt-7")
    if not found:
        raise EngineMissing("MLT 7 isn't installed (Debian: libmlt7, or the bundled engine folder)")
    return found


def _sig(name, res, *args):
    f = getattr(_lib, name)
    f.restype, f.argtypes = res, list(args)


def _load():
    global _lib
    if _lib is not None:
        return _lib
    root = engine_dir()
    modules = data = None
    if root is not None:
        # MLT finds its modules and data (profiles, presets, luma wipes) through these.
        modules = next((d for d in (root / "lib" / "mlt-7", root / "lib" / "mlt") if d.is_dir()), root / "lib" / "mlt")
        data = next((d for d in (root / "share" / "mlt-7", root / "share" / "mlt") if d.is_dir()), root / "share" / "mlt")
        os.environ.setdefault("MLT_REPOSITORY", str(modules))
        os.environ.setdefault("MLT_DATA", str(data))
        os.environ.setdefault("MLT_PROFILES_PATH", str(data / "profiles"))
        frei0r = root / "lib" / "frei0r-1"            # composite modes: frei0r's cairoblend (stage_engine.sh)
        if frei0r.is_dir():
            os.environ["FREI0R_PATH"] = str(frei0r)
        if os.name == "nt":
            os.add_dll_directory(str(root / "bin"))
            os.environ["PATH"] = str(root / "bin") + os.pathsep + os.environ.get("PATH", "")
    _lib = ctypes.CDLL(_library_path(root))
    I, D, S = ctypes.c_int, ctypes.c_double, ctypes.c_char_p
    _sig("mlt_factory_init", _P, S)
    _sig("mlt_version_get_int", I)
    _sig("mlt_environment_set", I, S, S)
    _sig("mlt_profile_load_string", _P, S)
    _sig("mlt_profile_close", None, _P)
    _sig("mlt_profile_fps", D, _P)
    _sig("mlt_factory_producer", _P, _P, S, S)
    _sig("mlt_factory_transition", _P, _P, S, S)
    _sig("mlt_factory_filter", _P, _P, S, S)
    _sig("mlt_factory_consumer", _P, _P, S, S)
    _sig("mlt_producer_properties", _P, _P)
    _sig("mlt_producer_service", _P, _P)
    _sig("mlt_producer_get_length", I, _P)
    _sig("mlt_producer_get_playtime", I, _P)
    _sig("mlt_producer_seek", I, _P, I)
    _sig("mlt_producer_position", I, _P)
    _sig("mlt_producer_set_in_and_out", I, _P, I, I)
    _sig("mlt_producer_attach", I, _P, _P)
    _sig("mlt_producer_close", None, _P)
    _sig("mlt_playlist_new", _P, _P)
    _sig("mlt_playlist_producer", _P, _P)
    _sig("mlt_playlist_append_io", I, _P, _P, I, I)
    _sig("mlt_playlist_blank", I, _P, I)
    _sig("mlt_playlist_mix", I, _P, I, I, _P)
    _sig("mlt_playlist_count", I, _P)
    _sig("mlt_playlist_repeat_clip", I, _P, I, I)
    _sig("mlt_playlist_close", None, _P)
    _sig("mlt_tractor_new", _P)
    _sig("mlt_tractor_producer", _P, _P)
    _sig("mlt_tractor_set_track", I, _P, _P, I)
    _sig("mlt_tractor_field", _P, _P)
    _sig("mlt_field_plant_transition", I, _P, _P, I, I)
    _sig("mlt_field_plant_filter", I, _P, _P, I)
    _sig("mlt_tractor_close", None, _P)
    _sig("mlt_transition_properties", _P, _P)
    _sig("mlt_transition_close", None, _P)
    _sig("mlt_filter_properties", _P, _P)
    _sig("mlt_filter_close", None, _P)
    _sig("mlt_properties_set", I, _P, S, S)
    _sig("mlt_properties_get", S, _P, S)
    _sig("mlt_properties_set_int", I, _P, S, I)
    _sig("mlt_properties_count", I, _P)
    _sig("mlt_properties_get_name", S, _P, I)
    _sig("mlt_properties_get_data", _P, _P, S, _P)
    _sig("mlt_frame_properties", _P, _P)
    _sig("mlt_service_get_frame", I, _P, ctypes.POINTER(_P), I)
    _sig("mlt_frame_get_image", I, _P, ctypes.POINTER(_P), ctypes.POINTER(I), ctypes.POINTER(I),
         ctypes.POINTER(I), I)
    _sig("mlt_frame_get_audio", I, _P, ctypes.POINTER(_P), ctypes.POINTER(I), ctypes.POINTER(I),
         ctypes.POINTER(I), ctypes.POINTER(I))
    _sig("mlt_frame_close", None, _P)
    _sig("mlt_audio_calculate_frame_samples", I, ctypes.c_float, I, ctypes.c_int64)
    _sig("mlt_consumer_connect", I, _P, _P)
    _sig("mlt_consumer_properties", _P, _P)
    _sig("mlt_consumer_start", I, _P)
    _sig("mlt_consumer_stop", I, _P)
    _sig("mlt_consumer_is_stopped", I, _P)
    _sig("mlt_consumer_close", None, _P)
    # Windows' MLT works its folders out from the running program (python.exe here) and skips MLT_REPOSITORY:
    # the modules folder goes in as the argument, the data folder through MLT's own environment afterwards.
    if not _lib.mlt_factory_init(_b(modules) if modules else None):
        raise EngineMissing("MLT found no modules")
    if data:
        _lib.mlt_environment_set(b"MLT_DATA", _b(data))
    if os.name == "nt" and root is not None and modules is not None:
        _frei0r_windows(root, modules)
    return _lib


def _frei0r_windows(root: Path, modules: Path) -> None:
    """Windows' MLT ignores FREI0R_PATH: its frei0r module only looks in MLT_APPDIR\\lib\\frei0r-1, and MLT_APPDIR is
    worked out from the running program (python.exe / PR7-VE.exe) inside mlt_factory_init, which also registers the
    modules. So point MLT_APPDIR at the engine (whose lib\\frei0r-1 holds cairoblend) and register the frei0r module
    again; it stays set because the module looks the plugin up there again each time it makes a blend."""
    module = modules / "libmltfrei0r.dll"
    if not (root / "lib" / "frei0r-1").is_dir() or not module.is_file():
        return
    _lib.mlt_environment_set(b"MLT_APPDIR", _b(root))
    try:
        frei0r = ctypes.CDLL(str(module))         # MLT has it loaded already: the same module comes back
        frei0r.mlt_register.argtypes = [_P]
        frei0r.mlt_register.restype = None
        _lib.mlt_factory_repository.restype = _P
        frei0r.mlt_register(_lib.mlt_factory_repository())
    except (OSError, AttributeError):
        pass                                      # no frei0r: composite modes play as Normal (a Timeline problem)


def _b(s) -> bytes | None:
    return None if s is None else str(s).encode("utf-8")


@dataclass
class Picture:
    width: int
    height: int
    rgba: bytes

    def pixel(self, x: int, y: int) -> tuple[int, int, int, int]:
        i = (y * self.width + x) * 4
        return tuple(self.rgba[i:i + 4])


@dataclass
class Sound:
    frequency: int
    channels: int
    samples: int
    s16: bytes        # interleaved signed 16-bit


class Engine:
    """One project's frame size and rate (an MLT profile) and the things made with it."""

    rescale = None      # the scaler's filter (resize.py: MLT's swscale names; None = MLT's own default)
    hwaccel = None      # hardware decoding for build.py's video producers (hwdecode.py: "cuda" | "d3d11va" | None)

    def __init__(self, width=1920, height=1080, fps=(25, 1), aspect=(16, 9)):
        lib = _load()
        # a description is required: MLT copies the profile (the loader, blanks) with strdup(description)
        text = (f"description=PR7-VE {width}x{height}\nwidth={width}\nheight={height}\nprogressive=1\nsample_aspect_num=1\nsample_aspect_den=1\n"
                f"display_aspect_num={aspect[0]}\ndisplay_aspect_den={aspect[1]}\n"
                f"frame_rate_num={fps[0]}\nframe_rate_den={fps[1]}\ncolorspace=709\n")
        self.profile = lib.mlt_profile_load_string(text.encode())
        if not self.profile:
            raise EngineMissing("MLT refused the profile")
        self.width, self.height = width, height
        self.fps = lib.mlt_profile_fps(self.profile)

    # producers
    def media(self, path) -> "Producer":
        p = _lib.mlt_factory_producer(self.profile, None, _b(path))     # the loader picks avformat / qimage ...
        if not p:
            raise OSError(f"MLT can't read {path}")
        return Producer(self, p)

    def colour(self, colour: str, length: int) -> "Producer":
        # through the loader ("service:resource"), which adds MLT's normalisers: they convert pictures to the
        # format asked for (a dissolve works in YUV and would otherwise hand back YUV for an RGBA request)
        p = Producer(self, _lib.mlt_factory_producer(self.profile, None, _b(f"color:{colour}")))
        p["length"] = length
        p["out"] = length - 1
        return p

    def tone(self, frequency: int, length: int) -> "Producer":
        p = Producer(self, _lib.mlt_factory_producer(self.profile, None, b"tone:"))
        p["frequency"] = frequency
        p["length"] = length
        p["out"] = length - 1
        return p

    def transition(self, service: str, resource=None, **props) -> "Service":
        t = _lib.mlt_factory_transition(self.profile, _b(service), _b(resource))
        if not t:
            raise EngineMissing(f"no MLT transition {service}")
        s = Service(_lib.mlt_transition_properties(t), t, _lib.mlt_transition_close)
        for k, v in props.items():
            s[k] = v
        return s

    def filter(self, service: str, resource=None, **props) -> "Service":
        f = _lib.mlt_factory_filter(self.profile, _b(service), _b(resource))
        if not f:
            raise EngineMissing(f"no MLT filter {service}")
        s = Service(_lib.mlt_filter_properties(f), f, _lib.mlt_filter_close)
        for k, v in props.items():
            s[k] = v
        return s

    def playlist(self) -> "Playlist":
        return Playlist(self)

    def tractor(self, tracks: list["Producer"]) -> "Producer":
        """Tracks stacked: index 0 at the bottom. Compositing / audio mixing is planted with `plant`."""
        t = _lib.mlt_tractor_new()
        for i, track in enumerate(tracks):
            _lib.mlt_tractor_set_track(t, track.producer_handle, i)
        p = Producer(self, _lib.mlt_tractor_producer(t), owner=t, close=_lib.mlt_tractor_close)
        p.keep = list(tracks)
        p.tractor_handle = t
        return p

    def close(self):
        if self.profile:
            _lib.mlt_profile_close(self.profile)
            self.profile = None


STACKED_MASK_FORMAT = "yuv422"   # mask_apply's format from the second pair on a producer (MLT before 7.42)
STACKED_MASK_FORMAT_742 = "rgb"  # the same from MLT 7.42 on (Windows' engine): yuv422 / rgba lose the first pair there


def version() -> int:
    """MLT's version as major << 16 | minor << 8 | revision (7.42.0 = 0x072A00)."""
    return _load().mlt_version_get_int()


def stacked_mask_format() -> str:
    return STACKED_MASK_FORMAT_742 if version() >= 0x072A00 else STACKED_MASK_FORMAT


class Service:
    def __init__(self, props, handle, close):
        self.props, self.handle, self._close = props, handle, close

    def __setitem__(self, key, value):
        _lib.mlt_properties_set(self.props, _b(key), _b(value))

    def __getitem__(self, key):
        v = _lib.mlt_properties_get(self.props, _b(key))
        return None if v is None else v.decode("utf-8", "replace")

    def close(self):
        if self.handle:
            self._close(self.handle)
            self.handle = None


class Producer(Service):
    def __init__(self, engine: Engine, handle, owner=None, close=None):
        if not handle:
            raise OSError("MLT made no producer")
        self.engine = engine
        self.producer_handle = handle
        super().__init__(_lib.mlt_producer_properties(handle), owner or handle, close or _lib.mlt_producer_close)
        self.keep = []
        self.levels: dict = {}
        self.masks = 0                      # mask_apply filters attached so far (see attach)

    @property
    def length(self) -> int:
        return _lib.mlt_producer_get_playtime(self.producer_handle)

    def attach(self, f: Service):
        if f["mlt_service"] == "mask_apply":
            # MLT's mask_apply hands its picture back without the frame's format, so a second pair on one producer
            # read the first pair's result in the wrong format: a Screen blend (Glow, Halation ...) after another
            # mask pair laid the plain picture over itself. A YUV format from the second pair on fixes it and leaves
            # a single pair exactly as before (mask_apply's own default is "rgba", which is what goes wrong).
            # Which format works depends on MLT's version: yuv422 on 7.22 (rgb gave white), rgb on 7.42.
            if self.masks:
                f["mlt_image_format"] = stacked_mask_format()
            self.masks += 1
        _lib.mlt_producer_attach(self.producer_handle, f.handle)
        self.keep.append(f)

    def plant(self, transition: Service, a_track: int, b_track: int):
        """A transition between two of a tractor's tracks (composite, mix) for its whole length."""
        transition["a_track"] = a_track
        transition["b_track"] = b_track
        _lib.mlt_field_plant_transition(_lib.mlt_tractor_field(self.tractor_handle), transition.handle,
                                        a_track, b_track)
        self.keep.append(transition)

    def plant_filter(self, f: Service, track: int = 0):
        """A filter on what the tractor has made of its tracks so far (planted after the composites below it: it sees
        their result, and the tracks planted later go over it). `in` / `out` on `f` limit it to those frames."""
        f["track"] = track
        _lib.mlt_field_plant_filter(_lib.mlt_tractor_field(self.tractor_handle), f.handle, track)
        self.keep.append(f)

    def _frame(self, position: int):
        _lib.mlt_producer_seek(self.producer_handle, position)
        frame = _P()
        _lib.mlt_service_get_frame(_lib.mlt_producer_service(self.producer_handle), ctypes.byref(frame), 0)
        if not frame:
            raise OSError(f"no frame at {position}")
        # asked for progressive, as a render's consumer asks: a file marked interlaced (Clip Attributes' Enable
        # Deinterlacing) is then deinterlaced by MLT in the viewer and stills too; progressive files are untouched
        _lib.mlt_properties_set(_lib.mlt_frame_properties(frame), b"consumer.progressive", b"1")
        if self.engine.rescale:            # Image Scaling's resize filter, as a render's consumer asks
            _lib.mlt_properties_set(_lib.mlt_frame_properties(frame), b"consumer.rescale", _b(self.engine.rescale))
        return frame

    def picture(self, position: int, width=None, height=None) -> Picture:
        return self.frame(position, width, height, sound=False)[0]

    def sound(self, position: int, frequency=48000, channels=2) -> Sound:
        return self.frame(position, picture=False, frequency=frequency, channels=channels)[1]

    def frame(self, position: int, width=None, height=None, picture=True, sound=True, frequency=48000,
              channels=2, levels=False) -> tuple[Picture | None, Sound | None]:
        """One frame's picture (RGBA, scaled by MLT to width x height) and its sound (S16), decoded once:
        playback asks for both. `levels`: also read the peaks `audiolevel` filters wrote while the sound was made
        into `self.levels` ({"main": (l, r), track index: (l, r)} in dBFS; see `frame_levels`)."""
        frame = self._frame(position)
        pic = snd = None
        try:
            if picture:
                buf, fmt = _P(), ctypes.c_int(IMAGE_RGBA)
                w, h = ctypes.c_int(width or self.engine.width), ctypes.c_int(height or self.engine.height)
                if _lib.mlt_frame_get_image(frame, ctypes.byref(buf), ctypes.byref(fmt), ctypes.byref(w),
                                            ctypes.byref(h), 0) or not buf or fmt.value != IMAGE_RGBA:
                    raise OSError(f"no picture at {position}")
                pic = Picture(w.value, h.value, ctypes.string_at(buf, w.value * h.value * 4))
            if sound:
                n = _lib.mlt_audio_calculate_frame_samples(ctypes.c_float(self.engine.fps), frequency, position)
                buf, fmt = _P(), ctypes.c_int(AUDIO_S16)
                fr, ch, sa = ctypes.c_int(frequency), ctypes.c_int(channels), ctypes.c_int(n)
                if _lib.mlt_frame_get_audio(frame, ctypes.byref(buf), ctypes.byref(fmt), ctypes.byref(fr),
                                            ctypes.byref(ch), ctypes.byref(sa)) or not buf:
                    raise OSError(f"no sound at {position}")
                snd = Sound(fr.value, ch.value, sa.value, ctypes.string_at(buf, sa.value * ch.value * 2))
                if levels:
                    self.levels = frame_levels(frame)
            return pic, snd
        finally:
            _lib.mlt_frame_close(frame)

    def set_range(self, first: int, last: int):
        """Play / render only frames first..last (MLT's in and out points)."""
        _lib.mlt_producer_set_in_and_out(self.producer_handle, int(first), int(last))

    @property
    def playtime(self) -> int:
        """Frames between the in and out points."""
        return _lib.mlt_producer_get_playtime(self.producer_handle)

    STALL_S = 120          # a render whose position hasn't moved for this long has hung: an error, never a wait

    def render(self, path, progress=None, stop=None, **props) -> bool:
        """Encode the producer (its in..out frames) to `path` with FFmpeg (MLT's avformat consumer); blocks until
        done. `progress(done, total)` is called as it goes; `stop` (a threading.Event) ends it early: False then."""
        c = _lib.mlt_factory_consumer(self.engine.profile, b"avformat", _b(path))
        if not c:
            raise EngineMissing("no avformat consumer")
        cp = _lib.mlt_consumer_properties(c)
        settings = {"real_time": -1, "terminate_on_pause": 1, "vcodec": "libx264", "acodec": "aac",
                    "preset": "veryfast", "crf": 20, "frequency": 48000, "channels": 2,
                    "rescale": self.engine.rescale}
        settings.update(props)
        for k, v in settings.items():
            if v is not None:                      # None: leave that setting out
                _lib.mlt_properties_set(cp, _b(k), _b(v))
        _lib.mlt_producer_seek(self.producer_handle, 0)
        self["speed"] = 1      # a paused producer (after picture / sound) would end the render at once
        _lib.mlt_consumer_connect(c, _lib.mlt_producer_service(self.producer_handle))
        total = self.playtime
        try:
            if _lib.mlt_consumer_start(c):
                raise OSError(f"can't start writing {path}")
            last, moved = None, time.monotonic()
            while not _lib.mlt_consumer_is_stopped(c):
                if stop is not None and stop.is_set():
                    return False
                # the position as a number: reading the "_position" property as text raced with the render
                # thread, which frees that text whenever it moves on (garbage now and then, a crash at worst)
                at = _lib.mlt_producer_position(self.producer_handle)
                if at != last:
                    last, moved = at, time.monotonic()
                elif time.monotonic() - moved > self.STALL_S:
                    raise OSError(f"the render stopped moving at frame {at}")
                if progress:
                    progress(max(0, min(total, at)), total)
                time.sleep(0.05)
            return True
        finally:
            _lib.mlt_consumer_stop(c)
            _lib.mlt_consumer_close(c)
            self["speed"] = 0


def _peaks(props) -> tuple[float, float] | None:
    vals = []
    for ch in (0, 1):
        v = _lib.mlt_properties_get(props, f"meta.media.audio_level.{ch}".encode())
        if v is None:
            return None
        try:
            vals.append(float(v))
        except ValueError:
            return None
    return vals[0], vals[1]


def frame_levels(frame) -> dict:
    """Peaks (dBFS, left and right) an `audiolevel` filter wrote: "main" from the frame itself (a filter on the
    tractor), and each track's from the track frames a tractor keeps inside its frame as data named
    "mlt_tractor <id>_<track index>" (filters on the track playlists)."""
    props = _lib.mlt_frame_properties(frame)
    out = {}
    main = _peaks(props)
    if main is not None:
        out["main"] = main
    for i in range(_lib.mlt_properties_count(props)):
        name = _lib.mlt_properties_get_name(props, i)
        if not name or not name.startswith(b"mlt_tractor "):
            continue
        sub = _lib.mlt_properties_get_data(props, name, None)
        if not sub:
            continue
        pk = _peaks(_lib.mlt_frame_properties(sub))
        if pk is not None:
            out[int(name.rsplit(b"_", 1)[1])] = pk
    return out


class Playlist(Producer):
    """One track: clips one after another (with gaps and dissolves)."""

    def __init__(self, engine: Engine):
        self._pl = _lib.mlt_playlist_new(engine.profile)
        super().__init__(engine, _lib.mlt_playlist_producer(self._pl), owner=self._pl, close=_lib.mlt_playlist_close)

    def append(self, clip: Producer, start=0, end=None):
        """The clip from frame `start` to `end` (inclusive, MLT's in / out)."""
        _lib.mlt_playlist_append_io(self._pl, clip.producer_handle, start, clip.length - 1 if end is None else end)
        self.keep.append(clip)

    def gap(self, frames: int):
        _lib.mlt_playlist_blank(self._pl, frames - 1)

    def dissolve(self, clip_index: int, frames: int):
        """Cross dissolve from clip `clip_index` into the next one, `frames` long (the two overlap)."""
        self.mix(clip_index, frames, self.engine.transition("luma"))

    def mix(self, clip_index: int, frames: int, transition: Service):
        """Clip `clip_index` into the next one through `transition`, `frames` long: the last `frames` of the first and
        the first `frames` of the second overlap (the playlist gets that much shorter), the transition running from
        the first one's picture / sound (its A) to the second's (B)."""
        _lib.mlt_playlist_mix(self._pl, clip_index, frames, transition.handle)
        self.keep.append(transition)

    def repeat(self, clip_index: int, times: int):
        """Play clip `clip_index` `times` times over (its own frames again each time)."""
        _lib.mlt_playlist_repeat_clip(self._pl, clip_index, times)

    @property
    def count(self) -> int:
        return _lib.mlt_playlist_count(self._pl)
