"""Proxy media (Resolve's Generate Proxy Media), no Qt.

A proxy is a smaller, easy-to-decode copy of a camera file that the viewer plays instead of the original, so 4K and
long-GOP footage edits smoothly. Renders always use the originals (DELIVER can use proxies when asked).

- **Where**: as Resolve 18 does, in a `Proxy` folder beside the original (`<folder>/Proxy/<name>.mov`): a project
  moved with its media finds its proxies again, and so does another project using the same file. When that folder
  can't be written (a read-only card, a protected folder) the proxy goes to `fallback_dir()` (or a folder the user
  chose: the `proxy_folder` setting), named with a hash of the original's path so two `C0001.MP4`s don't collide.
- **What**: `FORMATS` (DNxHR LB, ProRes 422 Proxy, H.264 with a keyframe every frame: all decode one frame without
  the frames before it, which is what makes scrubbing fast) at `SIZES` (Resolve's resolution choices), at the
  project's frame rate, so proxy frame n is original frame n. Sound is copied too (PCM): with the original offline
  the proxy still plays its sound.
- **Linked**: `Media.proxy` holds the proxy's path. `find` looks for one in the usual places (on import and on
  opening a project: Resolve links proxies it finds there by itself); `fits` checks a file matches the original
  (same length in frames, has pictures) before it's linked.
- **Used**: `chosen(project, mode)` says which media play from their proxy for the Playback menu's Proxy Handling:
  "prefer" (proxies when linked), "originals" (proxies only for originals that are offline), "off".
- **Made**: `make` encodes one with its own Engine (MLT is one thread per Engine); `Queue` runs them one at a time on
  a thread, writing `<name>.part.<ext>` and swapping it in, so a stopped or failed proxy never leaves half a file.
"""
from __future__ import annotations

import hashlib
import os
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path

from . import mlt

FORMATS = {   # key: (name, extension, FFmpeg settings for MLT's avformat consumer)
    "dnxhr": ("DNxHR LB", ".mov", {"f": "mov", "vcodec": "dnxhd", "vprofile": "dnxhr_lb", "pix_fmt": "yuv422p"}),
    "prores": ("ProRes 422 Proxy", ".mov", {"f": "mov", "vcodec": "prores_ks", "profile": 0, "vendor": "apl0",
                                            "pix_fmt": "yuv422p10le"}),
    "h264": ("H.264", ".mp4", {"f": "mp4", "vcodec": "libx264", "preset": "veryfast", "crf": 23, "g": 1,
                               "pix_fmt": "yuv420p", "movflags": "+faststart"}),
}
DEFAULT_FORMAT = "dnxhr"
# the smallest frame each encoder takes. Asked for less, FFmpeg can't open the encoder and MLT's avformat consumer
# crashes the process (a segfault: nothing Python can catch), so `make` never asks for less
MINIMUM = {"dnxhr": (256, 120)}
SIZES = {"auto": "Choose automatically", "original": "Original", "half": "Half", "quarter": "Quarter",
         "eighth": "One-Eighth", "sixteenth": "One-Sixteenth"}
DIVISORS = {"original": 1, "half": 2, "quarter": 4, "eighth": 8, "sixteenth": 16}
AUTO_HEIGHT = 540              # "Choose automatically": halved until no taller than this (1080p -> 540, UHD -> 540)
MODES = {"prefer": "Prefer Proxies", "originals": "Prefer Camera Originals", "off": "Disable All Proxies"}
DEFAULT_MODE = "prefer"
FOLDER = "Proxy"
EXTENSIONS = (".mov", ".mp4", ".mxf", ".mkv")
TOLERANCE = 1                  # frames a proxy may differ from the original by (rounding at the end of a file)


def size_for(width: int, height: int, choice: str = "auto") -> tuple[int, int]:
    """The proxy's frame size for an original of width x height: even numbers (4:2:0 / 4:2:2 need them)."""
    if choice == "auto":
        d = 2
        while height / d > AUTO_HEIGHT:
            d *= 2
    else:
        d = DIVISORS.get(choice, 2)
    w, h = max(2, round(width / d)), max(2, round(height / d))
    return w + w % 2, h + h % 2


def at_least(fmt: str, width: int, height: int) -> tuple[int, int]:
    """width x height, grown (keeping its shape) to what `fmt`'s encoder accepts."""
    mw, mh = MINIMUM.get(fmt, (2, 2))
    k = max(1.0, mw / max(1, width), mh / max(1, height))
    w, h = round(width * k), round(height * k)
    return w + w % 2, h + h % 2


def fallback_dir() -> Path:
    """Where proxies go when the original's folder can't take them: PR7VE_PROXIES (tests), else the user's local
    data folder (not roaming: proxies are big and can be made again)."""
    env = os.environ.get("PR7VE_PROXIES")
    if env:
        return Path(env)
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return base / "Paragon" / "PR7-VE" / FOLDER
    base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "paragon" / "pr7ve" / FOLDER


def _hashed(original: str) -> str:
    stem = Path(original).stem
    return f"{stem}-{hashlib.sha1(str(Path(original)).encode('utf-8', 'surrogatepass')).hexdigest()[:8]}"


def beside(original: str) -> Path:
    return Path(original).parent / FOLDER


def target(original: str, fmt: str = DEFAULT_FORMAT, folder: str | None = None) -> Path:
    """Where a new proxy of `original` goes: the chosen folder, else the Proxy folder beside it when that can be
    written, else the fallback folder."""
    ext = FORMATS[fmt][1]
    if folder:
        return Path(folder) / (_hashed(original) + ext)
    here = beside(original)
    if writable(here):
        return here / (Path(original).stem + ext)
    return fallback_dir() / (_hashed(original) + ext)


def writable(folder: Path) -> bool:
    """Can a file be made in `folder` (made if missing)? Tried for real: Windows' permissions and read-only media
    don't show in os.access."""
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / f".pr7ve-{os.getpid()}-{threading.get_ident()}.tmp"
        probe.write_bytes(b"")
        probe.unlink()
        return True
    except OSError:
        return False


def candidates(original: str, folder: str | None = None) -> list[Path]:
    """The files that could be `original`'s proxy, best first: beside it, then the chosen and fallback folders."""
    stem, hashed = Path(original).stem, _hashed(original)
    out = [beside(original) / (stem + ext) for ext in EXTENSIONS]
    for d in ([Path(folder)] if folder else []) + [fallback_dir()]:
        out += [d / (hashed + ext) for ext in EXTENSIONS]
    return [p for p in out if p.is_file()]


def fits(engine: mlt.Engine, path, frames: int) -> bool:
    """Does the file at `path` hold pictures `frames` long (give or take TOLERANCE), at this engine's frame rate?"""
    from .build import probe
    try:
        info = probe(engine, str(path))
    except OSError:
        return False
    return info["video"] and not info["still"] and abs(info["frames"] - frames) <= TOLERANCE


def find(engine: mlt.Engine, media, folder: str | None = None) -> str:
    """A proxy for `media` that's already there ("" when there's none)."""
    if media.kind != "file" or media.still or not media.video:
        return ""
    for p in candidates(media.path, folder):
        if fits(engine, p, media.frames):
            return str(p)
    return ""


def link_found(engine: mlt.Engine, project, folder: str | None = None) -> list[str]:
    """Link every proxy `find` finds for media that has none linked (or whose linked proxy is gone); the ids done."""
    done = []
    for m in project.files():
        if m.proxy and Path(m.proxy).is_file():
            continue
        p = find(engine, m, folder)
        if p != m.proxy:
            m.proxy = p
            done.append(m.id)
    return done


def usable(media) -> bool:
    """Can `media` have a proxy at all (a moving picture from a file)?"""
    return media.kind == "file" and media.video and not media.still


def chosen(project, mode: str = DEFAULT_MODE) -> dict[str, str]:
    """media id -> the proxy it plays from, by Proxy Handling `mode`."""
    out = {}
    if mode == "off":
        return out
    for m in project.files():
        if not m.proxy or not Path(m.proxy).is_file():
            continue
        if mode == "prefer" or not Path(m.path).exists():
            out[m.id] = m.proxy
    return out


def state(media, jobs: "Queue | None" = None) -> str:
    """What the media pool says: "linked", "offline" (linked but the file's gone), "making" / "waiting" (in the
    queue), "" (none)."""
    if jobs is not None:
        j = jobs.job_for(media.id)
        if j is not None and j.state in ("making", "waiting"):
            return j.state
    if media.proxy:
        return "linked" if Path(media.proxy).is_file() else "offline"
    return ""


# ------------------------------------------------------------------------------------------------- making them
def make(original: str, out, width: int, height: int, fps: tuple[int, int], fmt: str = DEFAULT_FORMAT,
         sound: bool = True, progress=None, stop=None) -> bool:
    """Encode `original` to `out` at width x height and the project's rate; False when stopped. Written to a part file
    first and swapped in, so `out` is either whole or not there."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_name(out.stem + ".part" + out.suffix)
    width, height = at_least(fmt, width, height)
    engine = mlt.Engine(width, height, fps, aspect=(width, height))
    p = engine.media(str(original))
    try:
        props = dict(FORMATS[fmt][2])
        if sound:
            props.update(acodec="pcm_s16le", frequency=48000, channels=2)
        else:
            props["an"] = 1
            p["audio_index"] = -1
        ok = p.render(str(part), progress, stop, threads=0, **props)
    except Exception:
        part.unlink(missing_ok=True)
        raise
    finally:
        p.close()
        engine.close()
    if not ok:
        part.unlink(missing_ok=True)
        return False
    os.replace(part, out)
    return True


@dataclass
class Job:
    media_id: str
    name: str
    original: str
    out: str
    width: int
    height: int
    fps: tuple[int, int]
    fmt: str = DEFAULT_FORMAT
    sound: bool = True
    frames: int = 0
    state: str = "waiting"          # waiting, making, done, failed, stopped
    done: int = 0                   # frames made
    note: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def fraction(self) -> float:
        return self.done / self.frames if self.frames else 0.0


class Queue:
    """Proxies made one at a time on a thread. `changed(job)` is called from that thread as they go (the window turns
    it into a queued signal); `sync = True` makes them inline (tests)."""

    def __init__(self):
        self.jobs: list[Job] = []
        self.sync = False
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.current: Job | None = None

    def changed(self, job: Job | None):
        pass

    def job_for(self, media_id: str) -> Job | None:
        for j in reversed(self.jobs):
            if j.media_id == media_id:
                return j
        return None

    def add(self, job: Job) -> bool:
        """Queue `job` unless that media's proxy is already waiting or being made; starts the queue."""
        old = self.job_for(job.media_id)
        if old is not None and old.state in ("waiting", "making"):
            return False
        self.jobs = [j for j in self.jobs if j.media_id != job.media_id]
        self.jobs.append(job)
        self.changed(job)
        self.start()
        return True

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive() or (self.sync and self.current is not None)

    def waiting(self) -> list[Job]:
        return [j for j in self.jobs if j.state == "waiting"]

    def busy(self) -> list[Job]:
        return [j for j in self.jobs if j.state in ("waiting", "making")]

    def start(self):
        if self.running:
            return
        self._stop.clear()
        if self.sync:
            self._run()
        else:
            self._thread = threading.Thread(target=self._run, name="pr7ve-proxies", daemon=True)
            self._thread.start()

    def _run(self):
        while not self._stop.is_set():
            todo = self.waiting()
            if not todo:
                break
            j = self.current = todo[0]
            j.state = "making"
            self.changed(j)

            def progress(done, total, j=j):
                if done != j.done:
                    j.done = done
                    self.changed(j)
            try:
                ok = make(j.original, j.out, j.width, j.height, j.fps, j.fmt, j.sound, progress, self._stop)
                j.state = "done" if ok else "stopped"
                if ok:
                    j.done = j.frames
            except Exception as e:          # an unreadable original, a full disk: that proxy fails, the rest go on
                j.state, j.note = "failed", str(e) or type(e).__name__
            self.current = None
            self.changed(j)
        for j in self.jobs:                 # stopped: the waiting ones don't start by themselves later
            if j.state == "waiting" and self._stop.is_set():
                j.state = "stopped"
        self.current = None
        self.changed(None)

    def cancel(self, media_id: str):
        """Take a waiting proxy out of the queue (one being made is stopped with `stop`)."""
        j = self.job_for(media_id)
        if j is not None and j.state == "waiting":
            j.state = "stopped"
            self.changed(j)

    def stop(self):
        """Stop the proxy being made (its part file goes) and the ones waiting."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
            self._thread = None
