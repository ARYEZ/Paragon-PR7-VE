"""Fairlight's Elastic Wave (no Qt, no MLT): slide a moment of an audio clip to another time without moving the clip's
ends; the sound before it stretches and the sound after it squeezes (or the other way round), pitch kept.

The clip keeps a list of anchors, props["elastic"] = [[source sample, clip sample], ...] counted from the clip's first
sample (its ends are implied anchors that never move). Each warp adds one: the moment heard at the In now lands at the
playhead. The stretched sound is written as a WAV (Noise Reduction's way: denoise.read / write_wav / swap) from the
clip's ORIGINAL sound with every anchor, so warps never pile up processing; Reset plays the original again.

The stretch is our own WSOLA (waveform-similarity overlap-add): grains of the source are laid at the output rate, each
one taken from where it continues the previous one best, so the pitch stays and nothing comes late. MLT's pitch-kept
timewarp (Rubber Band) was tried first: it delays the sound by 0.08-0.14 s, too much for lining up dialogue."""
from __future__ import annotations

import numpy as np

from .project import EditError, Project

RATE = 48000
GRAIN = 1024                      # samples per grain (21 ms)
HOP = GRAIN // 2                  # output step between grains (Hann windows at half overlap sum to one)
SEEK = 384                        # how far a grain may move to match the last one's continuation
SHORTEST = 0.05                   # a part may not shrink below 5 % of its length (or grow past 20 times)


def _hann() -> np.ndarray:
    n = np.arange(GRAIN)
    return 0.5 - 0.5 * np.cos(2 * np.pi * n / GRAIN)


def stretch(x: np.ndarray, length: int) -> np.ndarray:
    """(samples, channels) -> exactly `length` samples, the same pitch (WSOLA)."""
    x = np.asarray(x, np.float32)
    if x.ndim == 1:
        x = x[:, None]
    n, ch = x.shape
    if length <= 0:
        return np.zeros((0, ch), np.float32)
    if n == 0:
        return np.zeros((length, ch), np.float32)
    if n == length:
        return x.copy()
    if n < GRAIN * 2 or length < GRAIN * 2:          # too short to stretch by grains: plain resampling
        pos = np.linspace(0, n - 1, length)
        return np.stack([np.interp(pos, np.arange(n), x[:, k]) for k in range(ch)], 1).astype(np.float32)
    ratio = (n - GRAIN) / max(1, length - GRAIN)      # source samples per output sample
    win = _hann()[:, None]
    pad = np.concatenate([x, np.zeros((GRAIN + SEEK, ch), np.float32)])
    mono = pad.mean(axis=1)
    out = np.zeros((length + GRAIN, ch), np.float32)
    norm = np.zeros(length + GRAIN, np.float32)
    prev = 0                                          # where the last grain was taken from
    for o in range(0, length, HOP):
        target = int(round(o * ratio))
        if o == 0:
            at = 0
        else:
            want = mono[prev + HOP:prev + HOP + GRAIN]       # what naturally follows the last grain
            lo, hi = max(0, target - SEEK), min(n - 1, target + SEEK)
            region = mono[lo:hi + GRAIN]
            if len(region) < GRAIN or len(want) < GRAIN:
                at = min(target, n - 1)
            else:
                score = np.correlate(region, want, "valid")
                at = lo + int(np.argmax(score))
        prev = at
        out[o:o + GRAIN] += pad[at:at + GRAIN] * win
        norm[o:o + GRAIN] += win[:, 0]
    norm[norm < 1e-3] = 1.0
    return (out[:length] / norm[:length, None]).astype(np.float32)


def anchors(c) -> list[tuple[int, int]]:
    return [(int(a), int(b)) for a, b in c.props.get("elastic") or []]


def render(x: np.ndarray, marks: list[tuple[int, int]]) -> np.ndarray:
    """The clip's original sound with the anchors applied (same length as x)."""
    n = len(x)
    pts = [(0, 0)] + sorted(marks, key=lambda m: m[1]) + [(n, n)]
    parts = [stretch(x[a0:a1], b1 - b0) for (a0, b0), (a1, b1) in zip(pts, pts[1:])]
    return np.concatenate(parts) if parts else x[:0]


def add_anchor(c, frame_rate: float, at: int, to: int) -> list[list[int]]:
    """The anchors with one more: the sound heard at clip frame `at` lands at clip frame `to`. Checks the parts stay
    in order and within the stretch limits; returns the new list (the caller re-renders)."""
    n = round((c.src_out - c.src_in + 1) * RATE / frame_rate)
    spf = RATE / frame_rate
    marks = anchors(c)
    pts = [(0, 0)] + sorted(marks, key=lambda m: m[1]) + [(n, n)]
    dst = int(round(to * spf))
    heard = int(round(at * spf))
    for (a0, b0), (a1, b1) in zip(pts, pts[1:]):      # the source sample heard at `at` now
        if b0 <= heard <= b1:
            src = a0 + (heard - b0) * (a1 - a0) // max(1, b1 - b0)
            break
    else:
        raise EditError("Both moments must lie inside the clip, away from its ends.")
    if not 0 < dst < n or not 0 < src < n:
        raise EditError("Both moments must lie inside the clip, away from its ends.")
    near = spf / 2                                    # a point already at the In is moved, not doubled
    new = [m for m in marks if m[1] != dst and abs(m[1] - heard) > near] + [(src, dst)]
    pts = [(0, 0)] + sorted(new, key=lambda m: m[1]) + [(n, n)]
    for (a0, b0), (a1, b1) in zip(pts, pts[1:]):
        if a1 <= a0:
            raise EditError("That would play the sound backwards past another Elastic Wave point.")
        r = (b1 - b0) / (a1 - a0)
        if not SHORTEST <= r <= 1 / SHORTEST:
            raise EditError("That stretch is too far for Elastic Wave (5 % to 20 times a part's length).")
    return [list(m) for m in sorted(new, key=lambda m: m[1])]


def audio_clip(p: Project, clip_id: str):
    t, c = p.find(clip_id)
    if t.kind != "audio":
        raise EditError("Elastic Wave works on audio clips.")
    if t.locked:
        raise EditError(f"{t.name} is locked.")
    m = p.media[c.media]
    if m.still or m.kind in ("compound", "timeline", "multicam"):
        raise EditError("Elastic Wave needs a sound file's clip, not a compound clip.")
    if c.get("retime"):
        raise EditError("Elastic Wave can't work on a clip with a speed change: set it back to 100 % first.")
    return t, c, m


def clip_at(p: Project, frame: int, chosen=()) -> str:
    """The audio clip Elastic Wave works on: a chosen audio clip holding `frame`, else the topmost one there."""
    for cid in chosen:
        try:
            t, c = p.find(cid)
        except KeyError:
            continue
        if t.kind == "audio" and c.start < frame < c.end:
            return c.id
    for t in p.audio_tracks():
        if t.locked:
            continue
        for c in t.clips:
            if c.start < frame < c.end:
                return c.id
    raise EditError("There's no audio clip at the In to stretch.")


def original(p: Project, c) -> tuple[str, int, int]:
    """(media id, first frame, last frame) of what the clip played before any Elastic Wave."""
    was = c.props.get("cleaned_from") if c.props.get("elastic") else None
    if was:
        return was["media"], c.src_in + was["src_in"], c.src_out + was["src_in"]
    return c.media, c.src_in, c.src_out


def apply(p: Project, clip_id: str, media_id: str, frames: int, marks) -> None:
    """Point the clip at its freshly rendered sound (`media_id`, written for the clip's original range) and keep the
    anchors. An earlier Elastic Wave's file is replaced, so Reset still goes back to the recording."""
    from . import denoise
    _t, c = p.find(clip_id)
    if c.props.get("elastic") and c.props.get("cleaned_from"):
        denoise.restore(p, clip_id)
    denoise.swap(p, clip_id, media_id, frames)
    p.find(clip_id)[1].props["elastic"] = [list(m) for m in marks]


def reset(p: Project, clip_id: str) -> bool:
    """Every warp undone: the clip plays its original sound again. False when it had none."""
    from . import denoise
    _t, c = p.find(clip_id)
    if not c.props.get("elastic"):
        return False
    denoise.restore(p, clip_id)
    c = p.find(clip_id)[1]
    c.props = {k: v for k, v in c.props.items() if k != "elastic"}
    return True
