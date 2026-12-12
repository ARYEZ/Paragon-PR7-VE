"""Multicam clips (Resolve's), no Qt, no MLT.

A multicam clip is media of kind "multicam" kept like a compound clip (`project.compounds[media_id]`), whose inside
holds one **angle** per camera: angle n is the inside's n-th video track and n-th audio track (its sound; empty when
the camera had none), lined up by `sync`. The entry also keeps `"angles"`: their names.

On the timeline a multicam clip plays **one angle**: `props["angle"]` (0 = the first), each clip on its own, so the
picture can show one camera while the sound comes from another. build.py plays the chosen angle's tracks only
(`angle_project`).

- `make` (Create New Multicam Clip Using Selected Clips): the chosen files, synced by their first frame ("in") or by
  their sound ("sound": `offsets_by_sound` lines their loudness up frame by frame, as a clap on set does).
- `switch` (clicking an angle in the multicam viewer, or Ctrl+1..9 while playing): the clip under the playhead is cut
  there and the part from the playhead on takes the new angle; picture and sound, or only one of them.
- `flatten` (Flatten Multicam Clip): each multicam clip becomes the clips of the angle it shows.
Since "multicam" is in compound.NESTED, it opens in the timeline, can't hold itself, and gets shorter like a compound
clip.
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np

from .project import Clip, EditError, Media, Project, Track, track_dict

KIND = "multicam"
SYNCS = {"in": "In point", "sound": "Sound"}
MAX_ANGLES = 16                          # Resolve's viewer grid goes to 4 x 4


def is_multicam(p: Project, media_id: str) -> bool:
    m = p.media.get(media_id)
    return m is not None and m.kind == KIND


def angles(p: Project, media_id: str) -> list[str]:
    """The angles' names (Angle 1 ... when it has none)."""
    entry = p.compounds.get(media_id, {})
    n = sum(1 for t in entry.get("tracks", ()) if t["kind"] == "video")
    names = list(entry.get("angles", ()))
    return [names[i] if i < len(names) else f"Angle {i + 1}" for i in range(n)]


def angle_of(clip: Clip) -> int:
    return int(clip.props.get("angle", 0) or 0)


def angle_project(p: Project, media_id: str, angle: int) -> Project:
    """What the multicam clip plays when it shows `angle`: a project with that angle's video and audio tracks only."""
    from . import compound
    q = compound.inside(p, media_id)
    videos, audios = q.video_tracks(), q.audio_tracks()
    if not videos:
        q.tracks = []
        return q
    angle = max(0, min(angle, len(videos) - 1))
    keep = [videos[angle]] + ([audios[angle]] if angle < len(audios) else [])
    q.tracks = [t for t in q.tracks if t in keep]
    return q


# ---------------------------------------------------------------------- sync
def offsets_by_sound(envelopes: list, most: int | None = None) -> list[int]:
    """Where each angle starts, in frames after the first one, so their sounds line up: the lag with the highest
    correlation of the loudness (one value a frame), within `most` frames either way. The first angle is 0; others may
    be negative (they started earlier)."""
    if not envelopes or any(len(e) == 0 for e in envelopes):
        raise EditError("syncing by sound needs every clip to have sound")
    ref = _shape(envelopes[0])
    out = [0]
    for env in envelopes[1:]:
        e = _shape(env)
        corr = np.correlate(ref, e, mode="full")      # index k: e shifted by k - (len(e) - 1) frames
        lags = np.arange(-(len(e) - 1), len(ref))
        if most is not None:
            keep = np.abs(lags) <= most
            corr, lags = corr[keep], lags[keep]
        if not len(corr) or float(np.max(corr)) <= 0:
            raise EditError("those clips' sounds have nothing in common to sync by")
        out.append(int(lags[int(np.argmax(corr))]))
    return out


def _shape(env) -> np.ndarray:
    """Loudness as how much it rises each frame (an onset: claps line up, steady sound counts for little)."""
    a = np.asarray(env, dtype=float)
    rise = np.maximum(np.diff(a, prepend=a[:1]), 0.0)
    if rise.max() <= 0:
        return a - a.mean()
    return rise - rise.mean()


# ---------------------------------------------------------------------- Create New Multicam Clip
def _new_name(p: Project) -> str:
    names = {m.name for m in p.media.values()}
    n = 1
    while f"Multicam Clip {n}" in names:
        n += 1
    return f"Multicam Clip {n}"


def make(p: Project, media_ids, sync: str = "in", name: str | None = None, envelopes=None) -> Media:
    """A new multicam clip in the media pool from the chosen files (one angle each, in order). `envelopes`: each
    file's loudness per frame, for sync "sound"."""
    files = [p.media[i] for i in media_ids if i in p.media]
    if len(files) < 2:
        raise EditError("choose two or more clips (one per camera) to make a multicam clip")
    if len(files) > MAX_ANGLES:
        raise EditError(f"a multicam clip holds up to {MAX_ANGLES} angles")
    for m in files:
        if m.kind != "file" or not m.video:
            raise EditError(f"{m.name} isn't a video file: angles are camera files")
    if sync not in SYNCS:
        raise EditError(f"no sync called {sync}")
    if sync == "sound":
        if envelopes is None or len(envelopes) != len(files):
            raise EditError("syncing by sound needs every clip's sound read first")
        if not all(m.audio for m in files):
            raise EditError("syncing by sound needs every clip to have sound")
        starts = offsets_by_sound(envelopes)
    else:
        starts = [0] * len(files)
    first = min(starts)
    starts = [s - first for s in starts]
    length = max(s + m.frames for s, m in zip(starts, files))
    videos, audios = [], []
    for n, (m, at) in enumerate(zip(files, starts), 1):
        link = f"l{n}" if m.audio else None
        videos.append(Track(f"v{n}", "video", f"V{n}", [Clip(f"c{n}v", m.id, at, 0, m.frames - 1, link)]))
        audios.append(Track(f"a{n}", "audio", f"A{n}",
                            [Clip(f"c{n}a", m.id, at, 0, m.frames - 1, link)] if m.audio else []))
    mid = p.new_id("m")
    p.compounds[mid] = {"tracks": [track_dict(t) for t in videos + audios], "markers": {},
                        "angles": [m.name for m in files]}
    p.media[mid] = Media(mid, "", name or _new_name(p), length, p.width, p.height, video=True,
                         audio=any(m.audio for m in files), kind=KIND)
    return p.media[mid]


# ---------------------------------------------------------------------- switching angles
def switch(p: Project, clip_id: str, angle: int, frame: int, which: str = "both") -> list[str]:
    """Cut the multicam clip (and its linked sound) at `frame`; from there it shows `angle`. `which`: "both",
    "video" (picture only) or "audio" (sound only). Returns the clips that now show the angle."""
    t, c = p.find(clip_id)
    if not is_multicam(p, c.media):
        raise EditError("that isn't a multicam clip")
    n = len(angles(p, c.media))
    if not 0 <= angle < n:
        raise EditError(f"{p.media[c.media].name} has {n} angles")
    group = [p.find(i) for i in p.linked([clip_id])]
    group = [(gt, x) for gt, x in group if x.media == c.media and (which == "both" or gt.kind == which)]
    if not group:
        raise EditError("nothing of that kind to switch: the clip has no " + which)
    changed = []
    for gt, x in group:
        p._writable(gt)
        if not x.start <= frame < x.end:
            continue
        if frame > x.start:
            p.blade(frame, {gt.id})
            x = gt.at(frame)
        x.props["angle"] = angle
        changed.append(x.id)
    if not changed:
        raise EditError("the playhead isn't over that multicam clip")
    return changed


def clip_under(p: Project, frame: int, kind: str = "video") -> Clip | None:
    """The multicam clip under the playhead (the topmost video track first; else on an audio track)."""
    tracks = list(reversed(p.video_tracks())) if kind == "video" else p.audio_tracks()
    for t in tracks:
        c = t.at(frame)
        if c is not None and is_multicam(p, c.media) and not c.props.get("disabled"):
            return c
    return None


# ---------------------------------------------------------------------- Flatten Multicam Clip
def flatten(p: Project, clip_ids) -> list[str]:
    """Each multicam clip (and its linked sound) becomes the clips of the angle it shows, cut to the part shown."""
    out = []
    done = set()
    for cid in p.linked(clip_ids):
        if cid in done:
            continue
        t, c = p.find(cid)
        if not is_multicam(p, c.media):
            continue
        p._writable(t)
        q = angle_project(p, c.media, angle_of(c))
        mine = [x for x in q.tracks if x.kind == t.kind]
        q.blade(c.src_in, {x.id for x in mine})
        q.blade(c.src_out + 1, {x.id for x in mine})
        t.clips.remove(c)
        done.add(cid)
        offset = c.start - c.src_in
        for it in mine:
            for x in it.clips:
                if x.start < c.src_in or x.end > c.src_out + 1:
                    continue
                y = replace(x, id=p.new_id("c"), start=x.start + offset, link=c.link, props=dict(x.props))
                y.dissolve = c.dissolve if x.start == c.src_in else 0
                t.clips.append(y)
                out.append(y.id)
        t.sort()
    if not done:
        raise EditError("choose a multicam clip to flatten")
    return out          # the multicam clip itself stays in the media pool, as in Resolve
