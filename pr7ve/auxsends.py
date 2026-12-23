"""Aux sends (Resolve's Fairlight Aux busses and track Sends), no Qt, no MLT.

`project.auxes` = [{"id": "aux1", "name": "Aux 1", "level": dB, "mute": bool, "fx": [audio effects as fx.py's]}] and
an audio track's `props["sends"]` = {aux id: send level dB} (post-fader, as Fairlight's default). A send is a copy
of the track's sound after its own strip (EQ, dynamics, fader, pan), scaled by the send level, run through the aux's
effects (a reverb, say) and its level, then mixed into MAIN beside the track itself: the track's dry sound stays
where it was and the aux adds the wet one. build.py builds each send as an extra audio track (the outermost timeline
only: a compound clip's insides mix straight down).
"""
from __future__ import annotations

from . import fx
from .project import EditError, Project

KEY = "sends"
LEVEL_MIN, LEVEL_MAX = -60.0, 12.0


def find(p: Project, aux_id: str) -> dict | None:
    return next((a for a in p.auxes if a.get("id") == aux_id), None)


def add(p: Project, name: str | None = None) -> dict:
    """A new aux at 0 dB with no effects; "Aux n" unless named."""
    n = 1
    while find(p, f"aux{n}"):
        n += 1
    name = (name or "").strip() or f"Aux {n}"
    if any(a["name"].casefold() == name.casefold() for a in p.auxes):
        raise EditError(f"There's already an aux called {name}.")
    aux = {"id": f"aux{n}", "name": name, "level": 0.0, "mute": False, "fx": []}
    p.auxes.append(aux)
    return aux


def _need(p: Project, aux_id: str) -> dict:
    aux = find(p, aux_id)
    if aux is None:
        raise EditError("That aux is gone.")
    return aux


def change(p: Project, aux_id: str, **values) -> dict:
    """Rename / level (dB, clamped) / mute an aux."""
    aux = _need(p, aux_id)
    if "name" in values:
        name = str(values["name"]).strip()
        if not name:
            raise EditError("An aux needs a name.")
        if any(a is not aux and a["name"].casefold() == name.casefold() for a in p.auxes):
            raise EditError(f"There's already an aux called {name}.")
        aux["name"] = name
    if "level" in values:
        aux["level"] = max(LEVEL_MIN, min(LEVEL_MAX, float(values["level"])))
    if "mute" in values:
        aux["mute"] = bool(values["mute"])
    return aux


def _all_tracks(p: Project):
    from . import busses
    yield from busses._all_tracks(p)


def remove(p: Project, aux_id: str) -> None:
    """The aux goes, and every send to it (open timeline, compound clips, other timelines)."""
    aux = _need(p, aux_id)
    p.auxes.remove(aux)
    for props in _all_tracks(p):
        sends = props.get(KEY)
        if isinstance(sends, dict) and aux_id in sends:
            sends = {k: v for k, v in sends.items() if k != aux_id}
            if sends:
                props[KEY] = sends
            else:
                props.pop(KEY, None)


def sends_of(track) -> dict[str, float]:
    props = track.props if hasattr(track, "props") else track
    got = props.get(KEY) or {}
    return {str(k): float(v) for k, v in got.items()} if isinstance(got, dict) else {}


def set_send(p: Project, track_id: str, aux_id: str, level: float | None) -> None:
    """The track's send to the aux at `level` dB (clamped), or None to remove it."""
    _need(p, aux_id)
    t = next((t for t in p.tracks if t.id == track_id), None)
    if t is None or t.kind != "audio":
        raise EditError("Sends are on audio tracks.")
    sends = sends_of(t)
    if level is None:
        sends.pop(aux_id, None)
    else:
        sends[aux_id] = max(LEVEL_MIN, min(LEVEL_MAX, float(level)))
    if sends:
        t.props[KEY] = sends
    else:
        t.props.pop(KEY, None)


class _Holder:
    """The aux's effects, shaped like a clip for fx.audio_filters."""
    def __init__(self, aux):
        self.props = {"fx": aux.get("fx") or []}


def effect_filters(aux) -> list:
    """(MLT service, resource, props) of the aux's effects that are on (fx.audio_filters' form; the leveler, which
    reads a clip's file, never applies here)."""
    return [x for x in fx.audio_filters(_Holder(aux)) if x[0] != fx.LEVELER]


def add_effect(p: Project, aux_id: str, kind: str) -> dict:
    if not fx.is_audio(kind):
        raise EditError("An aux takes audio effects.")
    e = fx.new(kind)
    _need(p, aux_id).setdefault("fx", []).append(e)
    return e


def change_effect(p: Project, aux_id: str, index: int, **values) -> None:
    effects = _need(p, aux_id).setdefault("fx", [])
    if not 0 <= index < len(effects):
        raise EditError("That effect is gone.")
    effects[index].update(values)


def remove_effect(p: Project, aux_id: str, index: int) -> None:
    effects = _need(p, aux_id).setdefault("fx", [])
    if not 0 <= index < len(effects):
        raise EditError("That effect is gone.")
    del effects[index]


AUX_EFFECTS = ("reverb", "echo", "chorus", "flanger", "phaser", "tremolo", "pitch")   # the Aux Format's EFFECT list


def effect_kind(aux) -> str:
    """The aux's first effect's kind, "" when it has none (what the Aux Format's EFFECT column shows)."""
    effects = aux.get("fx") or []
    return effects[0]["kind"] if effects else ""


def replace(p: Project, rows: list[dict]) -> None:
    """The Aux Format dialog's answer: rows {id (None = new), name, level, mute, effect kind | ""} in order; auxes
    missing from it are removed with their sends. An aux keeps its effects' settings unless its EFFECT changed."""
    keep = {r.get("id") for r in rows if r.get("id")}
    for a in list(p.auxes):
        if a["id"] not in keep:
            remove(p, a["id"])
    names = [str(r.get("name", "")).strip().casefold() for r in rows]
    if any(not n for n in names):
        raise EditError("Every aux needs a name.")
    if len(set(names)) != len(names):
        raise EditError("Two auxes have the same name.")
    for a in p.auxes:                        # free every name first, so a swap of two names works
        a["name"] = "\0" + a["id"]
    order = []
    for r in rows:
        aux = find(p, r["id"]) if r.get("id") else add(p, "\0new" + str(len(order)))
        change(p, aux["id"], name=r["name"], level=r.get("level", 0.0), mute=r.get("mute", False))
        kind = r.get("effect", effect_kind(aux)) or ""
        if kind != effect_kind(aux):
            if kind and not fx.is_audio(kind):
                raise EditError("An aux takes audio effects.")
            aux["fx"] = [fx.new(kind)] if kind else []
        order.append(aux)
    p.auxes = order


def active(p: Project) -> list[tuple[dict, list]]:
    """[(aux, [(track, send dB)])] for unmuted auxes fed by audible tracks of the open timeline."""
    out = []
    for aux in p.auxes:
        if aux.get("mute"):
            continue
        members = [(t, sends_of(t)[aux["id"]]) for t in p.audio_tracks()
                   if aux["id"] in sends_of(t) and p.audible(t)]
        if members:
            out.append((aux, members))
    return out
