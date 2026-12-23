"""Resolve 20's Audio Assistant (Fairlight > Audio Assistant), no Qt, no MLT: a first mix of the open timeline in
one step.

Every audio clip of a sound file (or subclip) gets its file's class (audioclass.py: dialogue, music, effects; classified
first where missing) and its measured loudness (LUFS of the part it plays). Its volume is then set so it sits at its
class's level for the chosen delivery standard: dialogue at the standard's target, effects EFFECTS_BELOW under it,
music MUSIC_BELOW under it. A track that holds mostly music ducks (ducking.py) under the track holding most dialogue.
Clips it can't measure (silent, too short) are left as they were; the main bus isn't touched."""
from __future__ import annotations

import math

from . import audio, audioclass, ducking
from .project import EditError, Project

STANDARDS = {"youtube": ("YouTube / streaming (-14 LUFS)", -14.0),
             "podcast": ("Podcast (-16 LUFS)", -16.0),
             "ebu": ("Broadcast EBU R128 (-23 LUFS)", -23.0),
             "atsc": ("Broadcast ATSC A/85 (-24 LUFS)", -24.0)}
EFFECTS_BELOW = 6.0
MUSIC_BELOW = 10.0
DUCK = {"duck_threshold": -35.0, "duck_depth": 8.0, "duck_attack": 80.0, "duck_hold": 300.0, "duck_release": 700.0}


def target(standard: str, cls: str) -> float:
    base = STANDARDS[standard][1]
    return base - {"dialogue": 0.0, "effects": EFFECTS_BELOW, "music": MUSIC_BELOW}[cls]


def clips(p: Project) -> list:
    """[(track, clip, media)] the assistant works on: audio clips of sound files / subclips on unlocked tracks."""
    out = []
    for t in p.audio_tracks():
        if t.locked:
            continue
        for c in t.clips:
            m = p.media.get(c.media)
            if m is not None and m.kind in ("file", "subclip") and m.audio and not c.props.get("disabled"):
                out.append((t, c, m))
    if not out:
        raise EditError("The Audio Assistant needs sound clips on unlocked audio tracks.")
    return out


def unclassified(p: Project) -> list:
    """Media ids among the timeline's sound clips with no class yet."""
    seen = []
    for _t, _c, m in clips(p):
        if not m.meta.get(audioclass.KEY) and m.id not in seen:
            seen.append(m.id)
    return seen


def plan(p: Project, loudness: dict, standard: str) -> dict:
    """{clip id: volume dB} from {clip id: (LUFS, frame)}: each to its class's level (classless clips are left out)."""
    if standard not in STANDARDS:
        raise EditError(f"No delivery standard called {standard}.")
    out = {}
    for _t, c, m in clips(p):
        cls = m.meta.get(audioclass.KEY)
        got = loudness.get(c.id)
        if cls not in audioclass.CLASSES or got is None or got[0] is None or got[0] == -math.inf:
            continue
        gain = target(standard, cls) - got[0]
        out[c.id] = round(max(audio.CLIP_DB[0], min(audio.CLIP_DB[1], gain)), 2)
    return out


def tracks_by_class(p: Project) -> dict:
    """{track id: the class holding most of its frames} for unlocked audio tracks."""
    out = {}
    for t in p.audio_tracks():
        if t.locked:
            continue
        frames = {}
        for c in t.clips:
            m = p.media.get(c.media)
            cls = m.meta.get(audioclass.KEY) if m is not None else None
            if cls:
                frames[cls] = frames.get(cls, 0) + c.frames
        if frames:
            out[t.id] = max(frames, key=frames.get)
    return out


def ducking_plan(p: Project) -> dict:
    """{music track id: ducking props} listening to the track with the most dialogue (none when there isn't one)."""
    kinds = tracks_by_class(p)
    talk = [t for t in p.audio_tracks() if kinds.get(t.id) == "dialogue"]
    if not talk:
        return {}
    key = max(talk, key=lambda t: sum(c.frames for c in t.clips))
    return {tid: ducking.check(p, tid, {"duck_source": key.id, **DUCK})
            for tid, cls in kinds.items() if cls == "music" and tid != key.id}


def apply(p: Project, loudness: dict, standard: str) -> tuple[int, int]:
    """Set the clip volumes and the music tracks' ducking; returns (clips levelled, tracks ducked)."""
    gains = plan(p, loudness, standard)
    for i, g in gains.items():
        p.set_props([i], **audio.normalized(p.find(i)[1], g, loudness[i][1]))
    ducks = ducking_plan(p)
    for tid, values in ducks.items():
        p.track(tid).props.update(values)
    return len(gains), len(ducks)
