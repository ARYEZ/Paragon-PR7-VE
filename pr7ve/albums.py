"""Resolve's gallery albums (COLOR page): the project's stills sorted into named albums ("Stills 1", "Stills 2" ...).

`project.albums` = [{"id", "name"}] (empty = the one implied album FIRST "Stills 1"); a still's "album" key names its
album (missing or unknown = the first). No Qt, no MLT.
"""

from __future__ import annotations

from . import gallery
from .project import EditError

FIRST = "a1"


def listing(p) -> list[dict]:
    """The albums in order, never empty."""
    got = [dict(a) for a in getattr(p, "albums", []) or []]
    return got or [{"id": FIRST, "name": "Stills 1"}]


def _ensure(p) -> list[dict]:
    if not getattr(p, "albums", None):
        p.albums = listing(p)
    return p.albums


def exists(p, aid: str) -> bool:
    return any(a["id"] == aid for a in listing(p))


def of(p, still: dict) -> str:
    """The album a still is in (the first when its own is gone)."""
    aid = still.get("album") or FIRST
    return aid if exists(p, aid) else listing(p)[0]["id"]


def name_of(p, aid: str) -> str:
    for a in listing(p):
        if a["id"] == aid:
            return a["name"]
    raise EditError("That album isn't in the gallery any more.")


def stills_in(p, aid: str) -> list[dict]:
    return [s for s in gallery.stills(p) if of(p, s) == aid]


def _clean(name) -> str:
    return " ".join(str(name or "").split())


def next_name(p) -> str:
    used = {a["name"] for a in listing(p)}
    n = len(used) + 1
    while f"Stills {n}" in used:
        n += 1
    return f"Stills {n}"


def add(p, name: str | None = None) -> str:
    """A new album at the end; returns its id."""
    albums = _ensure(p)
    name = _clean(name) or next_name(p)
    if any(a["name"] == name for a in albums):
        raise EditError(f"There's already an album called {name}.")
    ids = {a["id"] for a in albums}
    n = len(albums) + 1
    while f"a{n}" in ids:
        n += 1
    albums.append({"id": f"a{n}", "name": name})
    return f"a{n}"


def rename(p, aid: str, name: str) -> None:
    name = _clean(name)
    if not name:
        raise EditError("An album needs a name.")
    albums = _ensure(p)
    if any(a["name"] == name and a["id"] != aid for a in albums):
        raise EditError(f"There's already an album called {name}.")
    for a in albums:
        if a["id"] == aid:
            a["name"] = name
            return
    raise EditError("That album isn't in the gallery any more.")


def delete(p, aid: str) -> int:
    """Removes the album and the stills in it (as Resolve); the last album stays. Returns how many stills went."""
    albums = _ensure(p)
    if len(albums) < 2:
        raise EditError("The gallery keeps at least one album.")
    if not any(a["id"] == aid for a in albums):
        raise EditError("That album isn't in the gallery any more.")
    going = {s["id"] for s in stills_in(p, aid)}
    p.albums = [a for a in albums if a["id"] != aid]
    gallery.delete(p, going)
    return len(going)


def put(p, still_ids, aid: str) -> int:
    """Moves stills into an album; returns how many moved."""
    if not exists(p, aid):
        raise EditError("That album isn't in the gallery any more.")
    _ensure(p)
    moved = 0
    for sid in still_ids:
        s = gallery.find(p, sid)
        if of(p, s) != aid:
            moved += 1
        s["album"] = aid
    return moved


def keep(p, still: dict, aid: str) -> dict:
    """A still just made (grabbed or imported) into the album on show."""
    if exists(p, aid):
        _ensure(p)
        still["album"] = aid
    return still
