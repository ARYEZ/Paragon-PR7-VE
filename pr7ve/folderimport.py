"""Resolve's Import Folders and Subfolders into Bins (no Qt, no MLT): a folder's media, each folder's files in a
bin of its own named after it ("Shoot", "Shoot / Day 1", "Shoot / Day 1 / Cam A": PR7-VE's bins are flat, so the
path is the name), folders in natural order, hidden ones and folders with no media left out."""
from __future__ import annotations

import os
from pathlib import Path

from . import bins, storage
from .project import EditError, Project

SEP = " / "


def plan(folder: str) -> list[tuple[str, list[str]]]:
    """(the folder's path below and including `folder`, joined by SEP; its media files) for every folder that holds
    media, the top one first, then depth first in natural order. EditError when the folder can't be read or holds
    no media at all."""
    root = Path(folder)
    if not root.is_dir():
        raise EditError(f"{folder} is not a folder")
    out: list[tuple[str, list[str]]] = []

    def walk(path: Path, name: str):
        try:
            entries = storage.listing(str(path))
        except OSError:
            if path == root:
                raise EditError(f"PR7-VE can't read {folder}")
            return
        files = [e.path for e in entries if not e.folder]
        if files:
            out.append((name, files))
        for e in entries:
            if e.folder:
                walk(Path(e.path), name + SEP + e.name)

    walk(root, root.name or str(root))
    if not out:
        raise EditError(f"there is no media in {root.name or folder} or its folders")
    return out


def bin_name(p: Project, wanted: str, taken: set[str]) -> str:
    """A bin name the project can take for `wanted`: within bins.LONGEST (the end kept: the deepest folder's name
    is the useful part), not MASTER, and free (" (2)" and on added when it's taken)."""
    def fit(s: str) -> str:
        return s if len(s) <= bins.LONGEST else "…" + s[-(bins.LONGEST - 1):]

    base = fit(wanted.strip()) or "Bin"
    if base.casefold() == bins.MASTER.casefold():
        base = "Master folder"
    used = taken | {b.casefold() for b in p.bins} | {s["name"].casefold() for s in p.smart_bins}
    name, n = base, 2
    while name.casefold() in used:
        tail = f" ({n})"
        name = fit(base[:bins.LONGEST - len(tail)] + tail) if len(base) + len(tail) > bins.LONGEST else base + tail
        n += 1
    return name


def add(p: Project, groups: list[tuple[str, list[str]]], info: dict) -> list:
    """Each group's probed files (`info`: path -> probe info; files missing from it are left out) into a new bin
    of its own. Returns the new Media, in order. A group whose files all failed makes no bin."""
    added, taken = [], set()
    for wanted, paths in groups:
        ok = [x for x in paths if x in info]
        if not ok:
            continue
        name = bin_name(p, wanted, taken)
        taken.add(name.casefold())
        for x in ok:
            added.append(p.add_media(x, info[x], bin=name))
    return added


def count(groups) -> int:
    return sum(len(files) for _, files in groups)
