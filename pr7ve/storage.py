"""Resolve's Media Storage (the MEDIA page's file browser), no Qt, no MLT: the places on the left, a folder's sub
folders and media files (natural order, hidden ones left out), and the ids files get while they're only previewed
(the source viewer shows them without importing; an edit or ADD TO MEDIA POOL imports them)."""
from __future__ import annotations

import hashlib
import os
import re
import string
import sys
from dataclasses import dataclass
from pathlib import Path

from .project import Media

PREFIX = "storage:"
VIDEO = {".mp4", ".mov", ".mkv", ".avi", ".mts", ".m2ts", ".mxf", ".webm", ".wmv", ".mpg", ".mpeg", ".m4v", ".3gp",
         ".flv"}
AUDIO = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wma", ".aif", ".aiff"}
STILL = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}
MEDIA = VIDEO | AUDIO | STILL


@dataclass
class Entry:
    path: str
    name: str
    folder: bool
    size: int = 0
    kind: str = ""              # "video" / "audio" / "still" for files


def item_id(path: str) -> str:
    """The same file has the same id every time (the source viewer and thumbnails key on it)."""
    return PREFIX + hashlib.sha1(os.path.normcase(os.path.abspath(str(path))).encode("utf-8")).hexdigest()[:16]


def is_storage(media_id: str) -> bool:
    return media_id.startswith(PREFIX)


def kind_of(path: str) -> str:
    ext = Path(path).suffix.lower()
    return "video" if ext in VIDEO else "audio" if ext in AUDIO else "still" if ext in STILL else ""


def is_media(path: str) -> bool:
    return kind_of(path) != ""


def natural(name: str):
    """"Clip 2" before "Clip 10", without case."""
    return [int(t) if t.isdigit() else t.casefold() for t in re.split(r"(\d+)", name)]


def _hidden(entry: os.DirEntry) -> bool:
    if entry.name.startswith("."):
        return True
    if sys.platform == "win32":
        try:
            return bool(entry.stat(follow_symlinks=False).st_file_attributes & 0x6)    # HIDDEN | SYSTEM
        except (OSError, AttributeError):
            return False
    return False


def listing(folder: str, all_files: bool = False) -> list[Entry]:
    """A folder's sub folders (first) and media files (or every file), natural order, hidden ones left out.
    OSError when the folder can't be read."""
    folders, files = [], []
    with os.scandir(folder) as it:
        for e in it:
            try:
                if _hidden(e):
                    continue
                if e.is_dir():
                    folders.append(Entry(e.path, e.name, True))
                elif e.is_file() and (all_files or is_media(e.name)):
                    files.append(Entry(e.path, e.name, False, e.stat().st_size, kind_of(e.name)))
            except OSError:
                continue
    folders.sort(key=lambda x: natural(x.name))
    files.sort(key=lambda x: natural(x.name))
    return folders + files


def media_in(folder: str) -> list[str]:
    """The media files directly in a folder (Resolve's Add Folder into Media Pool without sub folders)."""
    return [e.path for e in listing(folder) if not e.folder]


def parent(folder: str) -> str | None:
    p = Path(folder).resolve().parent
    return None if str(p) == str(Path(folder).resolve()) else str(p)


def places(home: str | None = None) -> list[tuple[str, str]]:
    """(label, folder) for the places list: the user's own folders that exist, then the drives (Windows) or the
    file system root."""
    home = home or str(Path.home())
    out = [("HOME", home)]
    for label, name in (("VIDEOS", "Videos"), ("MUSIC", "Music"), ("PICTURES", "Pictures"), ("DESKTOP", "Desktop"),
                        ("DOWNLOADS", "Downloads")):
        p = os.path.join(home, name)
        if os.path.isdir(p):
            out.append((label, p))
    if sys.platform == "win32":
        for d in string.ascii_uppercase:
            root = f"{d}:\\"
            if os.path.exists(root):
                out.append((f"{d}:", root))
    else:
        out.append(("/", "/"))
    return out


def media_for(path: str, info: dict, rate: float) -> Media:
    """A previewed file as media (what build.probe read), under its storage id; not in the project."""
    frames = int(info.get("frames", 0)) or 1
    if not info.get("still") and info.get("rate"):
        frames = max(1, round(frames * rate / float(info["rate"])))
    return Media(item_id(path), str(path), Path(path).name, frames, int(info.get("width", 0)),
                 int(info.get("height", 0)), bool(info.get("video", True)), bool(info.get("audio", False)),
                 bool(info.get("still", False)), "MASTER")
