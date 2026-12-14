"""Fader automation (Resolve's Fairlight automation), no Qt, no MLT.

An audio track's `props["auto_fader"]` = [[timeline frame, dB], ...] sorted. With keys the track's fader follows them
(straight lines between keys, the first / last value held before / after), and its static fader is not used. The
AUDIO page writes keys in TOUCH mode: what a fader drag gave while playing replaces the keys it passed over, and the
old level comes back right after it (`record`'s guard keys), as Resolve's Touch does.
"""
from __future__ import annotations

KEY = "auto_fader"
MODES = ("read", "touch")          # the AUDIO page's AUTOMATION key: READ plays the keys, TOUCH writes them
THIN_DB = 0.1                      # a written key is dropped when the line through its neighbours is this close
LOW, HIGH = -60.0, 12.0            # the fader's range


def keys(track) -> list[tuple[int, float]]:
    """The track's keys, sorted, as (frame, dB)."""
    raw = track.props.get(KEY) or ()
    out = {}
    for f, v in raw:
        out[int(f)] = max(LOW, min(HIGH, float(v)))
    return sorted(out.items())


def active(track) -> bool:
    return bool(keys(track))


def _at(ks: list[tuple[int, float]], frame: int, base: float) -> float:
    if not ks:
        return base
    if frame <= ks[0][0]:
        return ks[0][1]
    if frame >= ks[-1][0]:
        return ks[-1][1]
    for (f0, v0), (f1, v1) in zip(ks, ks[1:]):
        if f0 <= frame <= f1:
            return v0 + (v1 - v0) * (frame - f0) / (f1 - f0)
    return ks[-1][1]


def value_at(track, frame: int) -> float:
    """The fader's level at a timeline frame (the static fader when there are no keys)."""
    return _at(keys(track), frame, float(track.get("fader")))


def thin(points: list[tuple[int, float]], tolerance: float = THIN_DB) -> list[tuple[int, float]]:
    """Keys where the level bends: a point the line through its kept neighbour and the next one passes within
    `tolerance` dB of is left out (the first and last always stay)."""
    if len(points) <= 2:
        return list(points)
    out = [points[0]]
    for i in range(1, len(points) - 1):
        (f0, v0), (f1, v1), (f2, v2) = out[-1], points[i], points[i + 1]
        line = v0 + (v2 - v0) * (f1 - f0) / (f2 - f0)
        if abs(line - v1) > tolerance:
            out.append(points[i])
    out.append(points[-1])
    return out


def record(old: list[tuple[int, float]], base: float, take: list[tuple[int, float]], guard: bool = True) -> list[list]:
    """The keys after a touch. `old` = the keys before it (`keys(track)`), `base` = the static fader, `take` = (timeline
    frame, dB) as the fader moved (later values win on a frame). Keys between the take's first and last frame are
    replaced by the take (thinned); with `guard`, the old level is kept one frame either side (the rest of the track
    sounds as before, Resolve's Touch)."""
    pts = {}
    for f, v in take:
        if int(f) >= 0:
            pts[int(f)] = round(max(LOW, min(HIGH, float(v))), 2)
    if not pts:
        return [list(k) for k in old]
    first, last = min(pts), max(pts)
    out = {f: v for f, v in old if f < first or f > last}
    if guard:
        if first - 1 >= 0 and first - 1 not in out:
            out[first - 1] = round(_at(old, first - 1, base), 2)
        if last + 1 not in out:
            out[last + 1] = round(_at(old, last + 1, base), 2)
    for f, v in thin(sorted(pts.items())):
        out[f] = v
    return [[f, v] for f, v in sorted(out.items())]


def level(track) -> str | None:
    """MLT `volume` level keyframes (dB, linear between keys; None without keys)."""
    ks = keys(track)
    if not ks:
        return None
    if ks[0][0] > 0:
        ks = [(0, ks[0][1])] + ks
    return ";".join(f"{f}={v:.3f}" for f, v in ks)
