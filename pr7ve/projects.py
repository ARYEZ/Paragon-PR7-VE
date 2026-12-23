"""Resolve's Project Manager (no Qt): the projects in one folder (and the recent ones kept elsewhere) as a list, and
what can be done to them: new, rename, duplicate, delete.

A PR7-VE project is one .pr7ve file, so the Project Manager's folder plays Resolve's project library. Each entry is
read for its details (timelines, clips, length, last changed) without building anything. Delete hands the file to a
`trash` function (the window's: the Recycle Bin, or PR7VE_TRASH in tests); nothing here deletes a file itself."""
from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from .project import SUFFIX, EditError, Project

BAD = '<>:"/\\|?*'
RESERVED = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | {f"LPT{i}" for i in range(1, 10)}


@dataclass
class Entry:
    path: str
    name: str
    modified: float
    timelines: int = 0
    clips: int = 0
    frames: int = 0
    rate: float = 25.0
    elsewhere: bool = False         # a recent project outside the folder
    broken: str = ""                # why it can't be read, else ""
    notes: str = ""                 # the project's notes (File > Project Notes)

    @property
    def length(self) -> str:
        secs = int(self.frames / self.rate) if self.rate else 0
        return f"{secs // 3600:02d}:{secs // 60 % 60:02d}:{secs % 60:02d}"


def _details(e: Entry) -> Entry:
    try:
        d = json.loads(Path(e.path).read_text(encoding="utf-8"))
        p = Project.from_dict(d)
        from . import timelines
        e.timelines = len(timelines.all_of(p))
        e.clips = len([m for m in p.media.values() if m.kind not in ("title", "subtitle", "timeline")])
        e.frames = p.length
        e.rate = p.rate
        e.notes = p.notes
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as x:
        e.broken = str(x) or type(x).__name__
    return e


def listing(folder, recent=()) -> list[Entry]:
    """The folder's projects, newest first, then the recent ones that live elsewhere (still there)."""
    out, seen = [], set()
    folder = Path(folder)
    if folder.is_dir():
        for f in folder.iterdir():
            if f.suffix.lower() == SUFFIX and f.is_file():
                out.append(_details(Entry(str(f), f.stem, f.stat().st_mtime)))
                seen.add(os.path.normcase(str(f.resolve())))
    out.sort(key=lambda e: -e.modified)
    for r in recent:
        f = Path(r)
        if f.is_file() and os.path.normcase(str(f.resolve())) not in seen:
            seen.add(os.path.normcase(str(f.resolve())))
            out.append(_details(Entry(str(f), f.stem, f.stat().st_mtime, elsewhere=True)))
    return out


def name_problem(name: str) -> str:
    """Why `name` can't be a project's file name on Windows, else ""."""
    n = name.strip()
    if not n:
        return "Type a name for the project."
    if any(c in n for c in BAD):
        return f"A project's name can't contain any of {' '.join(BAD)}"
    if n.endswith("."):
        return "A project's name can't end with a full stop."
    if n.split(".")[0].upper() in RESERVED:
        return f"Windows keeps the name {n} for itself."
    return ""


def free_name(folder, base: str = "Untitled Project") -> str:
    folder = Path(folder)
    if not (folder / (base + SUFFIX)).exists():
        return base
    n = 2
    while (folder / f"{base} {n}{SUFFIX}").exists():
        n += 1
    return f"{base} {n}"


def create(folder, name: str, template: Project | None = None) -> Path:
    """A new, empty project file (the project settings of `template` when given) in `folder`."""
    problem = name_problem(name)
    if problem:
        raise EditError(problem)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (name.strip() + SUFFIX)
    if path.exists():
        raise EditError(f"There's already a project called {name.strip()}.")
    p = Project(template.width, template.height, template.fps) if template is not None else Project(1920, 1080, (25, 1))
    p.save(path)
    return path


def rename(path, name: str) -> Path:
    problem = name_problem(name)
    if problem:
        raise EditError(problem)
    path = Path(path)
    new = path.with_name(name.strip() + SUFFIX)
    if new == path:
        return path
    if new.exists() and os.path.normcase(str(new)) != os.path.normcase(str(path)):
        raise EditError(f"There's already a project called {name.strip()}.")
    os.replace(path, new)
    return new


def duplicate(path) -> Path:
    """"<name> Copy" (then "<name> Copy 2" ...) beside it."""
    path = Path(path)
    name = free_name(path.parent, f"{path.stem} Copy")
    new = path.with_name(name + SUFFIX)
    shutil.copy2(path, new)
    return new


def delete(path, trash) -> None:
    """The project file goes to the trash (`trash(path)` returns whether it went)."""
    path = Path(path)
    if not path.is_file():
        raise EditError(f"{path.name} isn't there any more.")
    if not trash(str(path)):
        raise EditError(f"{path.stem} couldn't be moved to the Recycle Bin.")


def send_to_trash(path: str) -> bool:
    """The Recycle Bin (Qt's moveToTrash); PR7VE_TRASH points it at a folder (tests)."""
    folder = os.environ.get("PR7VE_TRASH")
    if folder:
        Path(folder).mkdir(parents=True, exist_ok=True)
        target = Path(folder) / Path(path).name
        n = 1
        while target.exists():
            n += 1
            target = Path(folder) / f"{Path(path).stem} ({n}){Path(path).suffix}"
        os.replace(path, target)
        return True
    from PySide6.QtCore import QFile
    return bool(QFile.moveToTrash(path))
