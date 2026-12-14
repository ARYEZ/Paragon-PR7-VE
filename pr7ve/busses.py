"""Submix busses (Resolve's Fairlight Bus Format / Bus Assign), no Qt, no MLT.

`project.busses` = [{"id": "bus1", "name": "Bus 1", "level": dB, "mute": bool}] and an audio track's
`props["bus"]` = the bus it feeds ("" or missing = MAIN). A bus sums its tracks (each after its own strip: EQ,
dynamics, fader, pan), then its own level and mute, and feeds MAIN: one fader for all the dialogue, say. build.py
plays a bus as an extra silent track that the member tracks are mixed into, with the bus's filters planted on it,
then mixed into MAIN (outermost timeline only: a compound clip's tracks mix straight into its picture's sound).
"""
from __future__ import annotations

from .project import EditError, Project

KEY = "bus"
LEVEL_MIN, LEVEL_MAX = -60.0, 12.0


def find(p: Project, bus_id: str) -> dict | None:
    return next((b for b in p.busses if b.get("id") == bus_id), None)


def _new_id(p: Project) -> str:
    n = 1
    while find(p, f"bus{n}"):
        n += 1
    return f"bus{n}"


def add(p: Project, name: str | None = None) -> dict:
    """A new bus at 0 dB; its name "Bus n" unless given."""
    bid = _new_id(p)
    name = (name or "").strip() or f"Bus {bid[3:]}"
    if any(b["name"].casefold() == name.casefold() for b in p.busses):
        raise EditError(f"There's already a bus called {name}.")
    bus = {"id": bid, "name": name, "level": 0.0, "mute": False}
    p.busses.append(bus)
    return bus


def _all_tracks(p: Project):
    """Every audio track dict / Track there is: the open timeline's, compound clips' and timelines' insides, the stack."""
    for t in p.tracks:
        yield t.props
    for inside in list(p.compounds.values()) + list(p.stack):
        for t in inside.get("tracks", []) if isinstance(inside, dict) else []:
            if isinstance(t, dict):
                yield t.setdefault("props", {})


def change(p: Project, bus_id: str, **values) -> dict:
    """Rename / level (dB, clamped) / mute a bus."""
    bus = find(p, bus_id)
    if bus is None:
        raise EditError("That bus is gone.")
    if "name" in values:
        name = str(values["name"]).strip()
        if not name:
            raise EditError("A bus needs a name.")
        if any(b is not bus and b["name"].casefold() == name.casefold() for b in p.busses):
            raise EditError(f"There's already a bus called {name}.")
        bus["name"] = name
    if "level" in values:
        bus["level"] = max(LEVEL_MIN, min(LEVEL_MAX, float(values["level"])))
    if "mute" in values:
        bus["mute"] = bool(values["mute"])
    return bus


def remove(p: Project, bus_id: str) -> None:
    """Delete a bus; the tracks that fed it go back to MAIN (inside compound clips and other timelines too)."""
    if find(p, bus_id) is None:
        raise EditError("That bus is gone.")
    p.busses = [b for b in p.busses if b["id"] != bus_id]
    for props in _all_tracks(p):
        if props.get(KEY) == bus_id:
            props.pop(KEY, None)


def route(p: Project, track_id: str, bus_id: str | None) -> None:
    """Send an audio track to a bus (None / "" = MAIN)."""
    t = p.track(track_id)
    if t.kind != "audio":
        raise EditError("Only audio tracks go to a bus.")
    if bus_id and find(p, bus_id) is None:
        raise EditError("That bus is gone.")
    if bus_id:
        t.props[KEY] = bus_id
    else:
        t.props.pop(KEY, None)


def of(p: Project, track) -> str:
    """The bus a track feeds ("" = MAIN; a bus that's gone counts as MAIN)."""
    b = track.props.get(KEY) or ""
    return b if b and find(p, b) else ""


def members(p: Project) -> dict[str, list]:
    """{bus id: [its audio tracks in the open timeline]}, busses with no tracks left out, in p.busses order."""
    out = {}
    for b in p.busses:
        ts = [t for t in p.audio_tracks() if of(p, t) == b["id"]]
        if ts:
            out[b["id"]] = ts
    return out


def replace(p: Project, rows: list[dict]) -> None:
    """The Bus Format dialog's answer: rows {id (None = new), name, level, mute} in order; busses missing from it are
    removed (their tracks back to MAIN)."""
    keep = {r.get("id") for r in rows if r.get("id")}
    for b in list(p.busses):
        if b["id"] not in keep:
            remove(p, b["id"])
    names = [str(r.get("name", "")).strip().casefold() for r in rows]
    if any(not n for n in names):
        raise EditError("Every bus needs a name.")
    if len(set(names)) != len(names):
        raise EditError("Two busses have the same name.")
    for b in p.busses:                       # free every name first, so a swap of two names works
        b["name"] = "\0" + b["id"]
    order = []
    for r in rows:
        bus = find(p, r["id"]) if r.get("id") else add(p, "\0new" + str(len(order)))
        change(p, bus["id"], name=r["name"], level=r.get("level", 0.0), mute=r.get("mute", False))
        order.append(bus)
    p.busses = order
