"""The media pool's bins (Resolve's), no Qt, no MLT.

`project.bins` = the bin names in the bins row (MASTER first, always there) and each pool item's `Media.bin` says
which one holds it; MASTER shows everything (Resolve's Master bin). Smart bins share the names' space (smartbins.py).

- `add` (Resolve's New Bin), `with_clips` (Create Bin With Selected Clips: a new bin and the chosen items moved in),
  `move` (items into a bin), `rename` (items follow, smart-bin rules naming the bin too), `remove` (Delete Bin: its
  items go back to MASTER; Resolve deletes them with the bin, PR7-VE never deletes media this way).
"""
from __future__ import annotations

from .project import EditError, Project

MASTER = "MASTER"
LONGEST = 40


def names(p: Project) -> list[str]:
    return list(p.bins)


def new_name(p: Project, base: str = "Bin") -> str:
    """The next free "Bin n"."""
    taken = {b.casefold() for b in p.bins} | {s["name"].casefold() for s in p.smart_bins}
    n = 1
    while f"{base} {n}".casefold() in taken:
        n += 1
    return f"{base} {n}"


def check_name(p: Project, name, old: str | None = None) -> str:
    """The name as kept (trimmed), or EditError saying what's wrong with it."""
    name = str(name or "").strip()
    if not name:
        raise EditError("a bin needs a name")
    if len(name) > LONGEST:
        raise EditError(f"a bin's name can be {LONGEST} characters at most")
    if name.casefold() == MASTER.casefold() and old != MASTER:
        raise EditError("MASTER is the bin that shows everything: choose another name")
    taken = {b.casefold() for b in p.bins if b != old} | {s["name"].casefold() for s in p.smart_bins}
    if name.casefold() in taken:
        raise EditError(f"there is a bin called {name} already")
    return name


def _real(p: Project, name: str) -> str:
    if name not in p.bins:
        raise EditError(f"no bin called {name}")
    return name


def add(p: Project, name) -> str:
    name = check_name(p, name)
    p.bins.append(name)
    return name


def movable(p: Project, ids) -> list[str]:
    """The pool items among `ids` (the project's own media: power-bin / storage ids aren't)."""
    items = {m.id for m in p.pool_items()}
    return [i for i in ids if i in items]


def move(p: Project, ids, name: str) -> int:
    """Put the items into bin `name`; how many changed bin."""
    _real(p, name)
    ids = movable(p, ids)
    if not ids:
        raise EditError("choose clips in the media pool first")
    n = 0
    for i in ids:
        m = p.media[i]
        if m.bin != name:
            m.bin = name
            n += 1
    return n


def with_clips(p: Project, ids, name) -> str:
    """Resolve's Create Bin With Selected Clips."""
    if not movable(p, ids):
        raise EditError("choose clips in the media pool first")
    name = add(p, name)
    move(p, ids, name)
    return name


def rename(p: Project, old: str, new) -> str:
    _real(p, old)
    if old == MASTER:
        raise EditError("the MASTER bin keeps its name")
    new = check_name(p, new, old)
    p.bins[p.bins.index(old)] = new
    if old in p.bin_colors:
        p.bin_colors[new] = p.bin_colors.pop(old)
    for m in p.media.values():
        if m.bin == old:
            m.bin = new
    for sb in p.smart_bins:                       # a smart bin's "Bin is <old>" rule follows
        for r in sb["rules"]:
            if r["field"] == "bin" and r["value"] == old:
                r["value"] = new
    return new


def remove(p: Project, name: str) -> int:
    """Delete Bin: the bin goes, what it held goes back to MASTER (never deleted); how many items moved."""
    _real(p, name)
    if name == MASTER:
        raise EditError("the MASTER bin can't be deleted")
    p.bins.remove(name)
    p.bin_colors.pop(name, None)
    n = 0
    for m in p.media.values():
        if m.bin == name:
            m.bin = MASTER
            n += 1
    return n


def color_of(p: Project, name: str) -> str:
    """The bin's colour name ('' = none)."""
    return p.bin_colors.get(name, "")


def set_color(p: Project, name: str, color: str | None) -> bool:
    """Resolve's Set Bin Color: a markers.COLORS name, or None / '' for none; True when it changed."""
    from .markers import COLORS
    _real(p, name)
    if color and color not in COLORS:
        raise EditError(f"Unknown colour: {color}")
    if (color or "") == color_of(p, name):
        return False
    if color:
        p.bin_colors[name] = color
    else:
        p.bin_colors.pop(name, None)
    return True
