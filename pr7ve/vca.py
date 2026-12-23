"""Fairlight's VCA groups (no Qt, no MLT): a VCA master is one fader that turns a set of audio tracks up or down
together, on top of their own faders (and their automation), without moving them. Unlike a fader group (gangs.py),
the members' faders stay where they are, so the mix inside the group keeps its balance whatever the master does.

A track's `props["vca"]` names its master ("" = none; MASTERS are "1" .. "4"); `project.vcas` = {master: dB} holds each
master's level (missing = 0 dB). The build adds the master's level after the track's fader (build.py)."""
from __future__ import annotations

from .project import EditError

MASTERS = ("1", "2", "3", "4")
LOW, HIGH = -60.0, 10.0            # the same scale as a track fader


def of(t) -> str:
    v = t.props.get("vca", "")
    return v if v in MASTERS else ""


def level(p, master: str) -> float:
    return float(p.vcas.get(master, 0.0)) if master in MASTERS else 0.0


def gain_db(p, t) -> float:
    """What a track's VCA master adds (0 when it has none)."""
    return level(p, of(t))


def members(p, master: str) -> list[str]:
    return [t.id for t in p.audio_tracks() if of(t) == master]


def assign(p, track_id: str, master: str) -> None:
    t = p.track(track_id)
    if t.kind != "audio":
        raise EditError("VCA masters control audio tracks.")
    if master not in ("",) + MASTERS:
        raise EditError(f"There's no VCA master {master}.")
    if master:
        t.props["vca"] = master
    else:
        t.props.pop("vca", None)


def set_level(p, master: str, db: float) -> None:
    if master not in MASTERS:
        raise EditError(f"There's no VCA master {master}.")
    db = max(LOW, min(HIGH, round(float(db), 1)))
    if db == 0.0:
        p.vcas.pop(master, None)
    else:
        p.vcas[master] = db
