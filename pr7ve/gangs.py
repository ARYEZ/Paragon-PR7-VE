"""Fairlight's fader groups, no Qt, no MLT: audio tracks in the same group move together.

A track's `props["gang"]` names its group ("" = none; GROUPS are "1" .. "4"). Moving one member's fader moves every
other member by the same number of dB (each kept on the fader's scale, so a mix's balance is kept until a fader hits
an end); muting or soloing one does the same to the rest. A member whose fader is automated follows its keys instead,
so it's left alone."""
from . import automation
from .project import EditError

GROUPS = ("1", "2", "3", "4")
LOW, HIGH = -60.0, 10.0            # the AUDIO page's fader scale (audio_page.LO / HI)


def of(t) -> str:
    g = str(t.get("gang") or "")
    return g if g in GROUPS else ""


def members(p, track_id: str) -> list[str]:
    """The other audio tracks of the open timeline in this track's group ([] when it has none)."""
    t = p.track(track_id)
    g = of(t)
    if not g:
        return []
    return [x.id for x in p.audio_tracks() if x.id != track_id and of(x) == g]


def set_group(p, track_id: str, group: str):
    """Put an audio track in a group ("" = none)."""
    t = p.track(track_id)
    if t.kind != "audio":
        raise EditError("Only audio tracks have faders to group")
    if group and group not in GROUPS:
        raise EditError(f"Fader groups are {', '.join(GROUPS)}")
    p.set_track_props(track_id, gang=group)


def follow_fader(p, track_id: str, old: float, new: float) -> list[str]:
    """The fader of `track_id` went from `old` to `new` dB: every other member moves as far (kept within LOW..HIGH;
    automated members left alone). Returns the tracks moved."""
    moved = []
    for i in members(p, track_id):
        t = p.track(i)
        if automation.active(t):
            continue
        v = max(LOW, min(HIGH, float(t.get("fader")) + new - old))
        p.set_track_props(i, fader=round(v, 2))
        moved.append(i)
    return moved


def follow_switch(p, track_id: str, what: str) -> list[str]:
    """Mute ("mute") or solo ("solo") on `track_id` changed: the other members take the same state."""
    t = p.track(track_id)
    out = members(p, track_id)
    for i in out:
        if what == "mute":
            p.track(i).hidden = t.hidden
        else:
            p.set_track_props(i, solo=bool(t.get("solo")))
    return out
