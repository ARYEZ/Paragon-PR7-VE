"""Resolve 20's multicam Smart Switch (Clip > Smart Switch), no Qt, no MLT: a multicam clip's picture cut to the
angle whose own microphone is loudest, as a podcast or interview edit starts.

Resolve also looks for faces and lips; this reads sound only (every angle needs its own mic, as two-person shoots
have). Per angle: its file's per-frame loudness (build.envelope) laid where the angle sits in the multicam clip,
smoothed over SMOOTH_S. The loudest angle wins a frame; a change needs MARGIN_DB more than the angle shown and must
hold for most of the next MIN_SECONDS (else it's a cough or a laugh), so shots aren't choppy. Only the picture is cut: the sound stays as
it is, as Resolve's does."""
from __future__ import annotations

import numpy as np

from . import multicam
from .project import EditError, Project

SMOOTH_S = 0.4
MARGIN_DB = 3.0
MIN_SECONDS = 1.5
FLOOR_DB = -60.0
MAJORITY = 0.6               # share of the next MIN_SECONDS the new angle must be the loudest


def angle_levels(p: Project, mid: str, envelopes: dict) -> np.ndarray:
    """(angles, frames) dB: each angle's sound (its audio track's clips; `envelopes` = {media id: peaks per frame})
    along the multicam clip's frames; FLOOR_DB where it has none."""
    from . import compound
    if not multicam.is_multicam(p, mid):
        raise EditError("Smart Switch works on a multicam clip.")
    q = compound.inside(p, mid)
    n = len(multicam.angles(p, mid))
    length = p.media[mid].frames
    out = np.full((n, length), FLOOR_DB)
    audios = q.audio_tracks()
    for a in range(n):
        if a >= len(audios):
            continue
        for c in audios[a].clips:
            env = envelopes.get(c.media)
            if env is None:
                continue
            env = np.asarray(env, dtype=float)
            src = np.arange(c.src_in, c.src_out + 1)
            ok = src < len(env)
            frames = np.arange(c.start, c.start + len(src))[ok]
            keep = frames < length
            vals = env[src[ok]][keep]
            out[a, frames[keep]] = 20 * np.log10(np.maximum(vals, 10 ** (FLOOR_DB / 20)))
    return out


def _smooth(levels: np.ndarray, fps: float) -> np.ndarray:
    k = max(1, int(round(SMOOTH_S * fps)))
    if k == 1:
        return levels
    kernel = np.ones(k) / k
    power = 10 ** (levels / 10)
    sm = np.array([np.convolve(row, kernel, mode="same") for row in power])
    return 10 * np.log10(np.maximum(sm, 10 ** (FLOOR_DB / 10)))


def plan(levels: np.ndarray, fps: float, first: int = 0, last: int | None = None) -> list[tuple[int, int]]:
    """[(multicam frame, angle)] from `first`: where the picture changes to the angle that's talking."""
    if levels.size == 0:
        return []
    last = levels.shape[1] - 1 if last is None else min(last, levels.shape[1] - 1)
    sm = _smooth(levels, fps)
    hold = max(1, int(round(MIN_SECONDS * fps)))
    loud = np.argmax(sm, axis=0)
    span = sm[:, first:last + 1]
    if span.size == 0:
        return []
    shown = int(np.argmax(span.mean(axis=1)))       # start on whoever talks most... until the first change
    shown = int(loud[first]) if sm[loud[first], first] > FLOOR_DB + 1 else shown
    cuts = [(first, shown)]
    f = first
    while f <= last:
        best = int(loud[f])
        if best != shown and sm[best, f] - sm[shown, f] >= MARGIN_DB:
            end = min(last, f + hold - 1)
            if np.mean(loud[f:end + 1] == best) >= MAJORITY:   # mostly them for the next while: a real turn
                g = f                                       # the cut goes where their level crossed over
                while g > cuts[-1][0] + 1 and sm[best, g - 1] >= sm[shown, g - 1]:
                    g -= 1
                shown = best
                cuts.append((g, shown))
                f = g + hold                                # held at least MIN_SECONDS
                continue
        f += 1
    out = [cuts[0]]
    for c in cuts[1:]:
        if c[1] != out[-1][1]:
            out.append(c)
    return out


def apply(p: Project, clip_id: str, envelopes: dict) -> int:
    """Cut the multicam clip's picture (timeline clip `clip_id`) by `plan`; returns how many cuts were made."""
    t, c = p.find(clip_id)
    if t.kind != "video" or not multicam.is_multicam(p, c.media):
        raise EditError("Choose a multicam clip on a video track for Smart Switch.")
    levels = angle_levels(p, c.media, envelopes)
    if np.all(levels <= FLOOR_DB + 1):
        raise EditError("Smart Switch listens to each angle's own sound: these angles have none.")
    steps = plan(levels, p.rate, c.src_in, c.src_out)
    start, src_in = c.start, c.src_in
    made = 0
    for frame, angle in steps:
        at = start + (frame - src_in)
        here = p.track(t.id).at(at)
        if here is None or not multicam.is_multicam(p, here.media):
            continue
        if multicam.angle_of(here) == angle and here.start == at:
            continue
        if multicam.angle_of(here) == angle and frame != src_in:
            continue
        multicam.switch(p, here.id, angle, at, "video")
        made += 1
    return made


def files(p: Project, mid: str) -> dict:
    """{media id: path} of the angles' sound files, for the window to read."""
    from . import compound
    q = compound.inside(p, mid)
    return {c.media: p.media[c.media].path for t in q.audio_tracks() for c in t.clips if c.media in p.media}
