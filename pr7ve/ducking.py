"""Ducking (Resolve's Fairlight Dynamics "Ducker"): a track listens to another one (its side chain) and turns itself down
by DEPTH while that one is louder than THRESHOLD; no Qt, no MLT.

Each build works the gain out again from the listened-to track's clips, so it follows every edit: the key signal is
each clip's file peak per frame (the pool analyser's peaks, else `build.envelope`; both one 0..1 peak per media frame)
times the clip's own level, the louder clip where they overlap. The gain moves down over ATTACK, stays down HOLD after
the key drops, and comes back over RELEASE; build.py plays it as the track's keyframed `volume` (dB, straight lines,
so a key is only needed where the slope changes).

Track props (in project.MIX): duck_source ("" = off), duck_threshold dBFS, duck_depth dB, duck_attack / duck_hold /
duck_release in ms.
"""
from __future__ import annotations

import math

from . import audio, speed

DEFAULTS = {"duck_source": "", "duck_threshold": -30.0, "duck_depth": 12.0, "duck_attack": 50.0,
            "duck_hold": 200.0, "duck_release": 500.0}
RANGES = {"duck_threshold": (-60.0, 0.0), "duck_depth": (0.0, 40.0), "duck_attack": (0.0, 2000.0),
          "duck_hold": (0.0, 5000.0), "duck_release": (0.0, 5000.0)}
FLOOR_DB = -96.0


def settings(track) -> dict:
    return {k: track.get(k) for k in DEFAULTS}


def check(p, track_id: str, values: dict) -> dict:
    """The values to store, clamped; ValueError when the source isn't another audio track."""
    out = {}
    src = values.get("duck_source", "") or ""
    if src:
        t = p.track(src) if any(x.id == src for x in p.tracks) else None
        if t is None or t.kind != "audio" or src == track_id:
            raise ValueError("A track can only duck under another audio track.")
    out["duck_source"] = src
    for k, (lo, hi) in RANGES.items():
        out[k] = min(hi, max(lo, float(values.get(k, DEFAULTS[k]))))
    return out


def key_signal(p, source_id: str, envelopes: dict, length: int) -> list[float]:
    """The listened-to track's level per timeline frame (0..1): each clip's file peak at its source frame times the
    clip's level at that frame; the loudest clip wins where clips overlap (a dissolve)."""
    out = [0.0] * length
    t = next((x for x in p.tracks if x.id == source_id), None)
    if t is None or t.hidden:
        return out
    for c in t.clips:
        if c.get("disabled"):
            continue
        env = envelopes.get(c.media)
        if not env:
            continue
        for f in range(max(0, c.start), min(length, c.end)):
            rel = f - c.start
            src = speed.source_at(c, c.src_in + rel) if speed.retimed(c) else c.src_in + rel
            i = int(round(src))
            if not 0 <= i < len(env):
                continue
            gain = 10 ** (audio.level_at(c, rel) / 20)
            out[f] = max(out[f], env[i] * gain)
    return out


def gains(signal: list[float], fps: float, s: dict) -> list[float]:
    """The ducked track's gain per frame in dB (0 or down to -depth)."""
    depth = float(s["duck_depth"])
    if depth <= 0:
        return [0.0] * len(signal)
    threshold = float(s["duck_threshold"])
    hold = int(round(float(s["duck_hold"]) / 1000 * fps))
    down = depth / max(1.0, float(s["duck_attack"]) / 1000 * fps)
    up = depth / max(1.0, float(s["duck_release"]) / 1000 * fps)
    out, g, held = [], 0.0, -1
    for f, v in enumerate(signal):
        db = 20 * math.log10(v) if v > 0 else FLOOR_DB
        if db >= threshold:
            held = f + hold
        target = -depth if f <= held else 0.0
        g = max(target, g - down) if target < g else min(target, g + up)
        out.append(g)
    return out


def level(g: list[float]) -> str | None:
    """MLT volume `level` keyframes for a gain curve (None when it never ducks): a key where the slope changes."""
    if not g or all(abs(x) < 1e-6 for x in g):
        return None
    keys = [0]
    for f in range(1, len(g) - 1):
        if abs((g[f] - g[f - 1]) - (g[f + 1] - g[f])) > 1e-6:
            keys.append(f)
    keys.append(len(g) - 1)
    return ";".join(f"{f}={g[f]:.3f}" for f in sorted(set(keys)))


def curve(p, track, envelopes: dict, length: int) -> str | None:
    """The `level` for `track` (None when it doesn't duck)."""
    src = track.get("duck_source") or ""
    if not src or src == track.id or not any(x.id == src for x in p.tracks):
        return None
    sig = key_signal(p, src, envelopes, length)
    return level(gains(sig, p.rate, settings(track)))
