"""Resolve's Project Backups and Live Save, for .pr7ve files.

**Backups** are whole copies of the project written every few minutes while it has changes, into
<data>/Backups/<project key>/<date>_<time>.pr7ve (<data> = PR7VE_DATA in tests, else %APPDATA%\\Paragon\\PR7-VE), so a
crash, a bad save or an edit regretted after Undo was emptied never loses more than those minutes. The newest `keep` are
kept (Resolve keeps a set per hour and per day; one count is simpler and keeps the recent ones, which are the ones you
want). A project with no file yet gets a key for this session ("Untitled-<token>"), so its backups still exist.

A backup is written like a save: to a `.part` file first, then os.replace, so a backup is never half written.

**Live Save** is the window's: with it on, a project that has a file is saved a moment after each change.
No Qt, no MLT."""
from __future__ import annotations

import hashlib
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path

from .powerbins import data_dir

STAMP = "%Y-%m-%d_%H-%M-%S"
NAME = re.compile(r"^(\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2})(?:-(\d+))?\.pr7ve$")
DEFAULT_MINUTES = 10                 # Resolve's "Save backups every 10 minutes"
DEFAULT_KEEP = 20


def root() -> Path:
    return data_dir() / "Backups"


def key_for(path, untitled_token: str) -> str:
    """The folder a project's backups go in: its file name plus a hash of its full path (two projects called the same
    in different folders keep their own backups), or this session's untitled token."""
    if not path:
        return f"Untitled-{untitled_token}"
    p = str(Path(path).resolve())
    stem = re.sub(r"[^\w\- ]+", "_", Path(path).stem)[:60] or "Project"
    return f"{stem}-{hashlib.sha1(os.path.normcase(p).encode('utf-8')).hexdigest()[:8]}"


@dataclass
class Backup:
    path: Path
    when: float                       # seconds since the epoch (from the name: file times change when copied)
    size: int

    @property
    def label(self) -> str:
        return time.strftime("%Y-%m-%d  %H:%M:%S", time.localtime(self.when))


def listing(key: str) -> list[Backup]:
    """The project's backups, newest first."""
    folder = root() / key
    out = []
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    for n in names:
        m = NAME.match(n)
        if not m:
            continue
        try:
            when = time.mktime(time.strptime(m.group(1), STAMP)) + int(m.group(2) or 0) * 1e-3
            size = (folder / n).stat().st_size
        except (OSError, ValueError, OverflowError):
            continue
        out.append(Backup(folder / n, when, size))
    out.sort(key=lambda b: b.when, reverse=True)
    return out


def write(project, key: str, now: float | None = None, keep: int = DEFAULT_KEEP) -> Path:
    """A backup of the project now; older ones past `keep` are deleted. Returns the new file."""
    now = time.time() if now is None else now
    folder = root() / key
    folder.mkdir(parents=True, exist_ok=True)
    base = time.strftime(STAMP, time.localtime(now))
    target = folder / f"{base}.pr7ve"
    n = 1
    while target.exists():                       # two in one second (tests, or a manual one): a counter after it
        target = folder / f"{base}-{n}.pr7ve"
        n += 1
    project.save(target)                         # Project.save writes a .part file, then os.replace
    prune(key, keep)
    return target


def prune(key: str, keep: int) -> list[Path]:
    """Delete all but the newest `keep` backups; returns what went."""
    gone = []
    for b in listing(key)[max(1, int(keep)):]:
        try:
            b.path.unlink()
            gone.append(b.path)
        except OSError:
            pass
    return gone


def due(last: float | None, now: float, minutes: float) -> bool:
    """Whether a backup is due: none yet this session, or `minutes` since the last one."""
    return last is None or now - last >= max(1.0, float(minutes)) * 60
