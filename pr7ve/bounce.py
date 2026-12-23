"""Bounce Mix to Track (Resolve's Fairlight > Bounce Mix to Track): the chosen audio tracks' mix rendered to a WAV and
laid on a new audio track at the same place, so a finished mix is one clip; no Qt.

The mix is rendered the way DELIVER's stems are (deliver.stem_jobs): a copy of the project with only the chosen tracks
soloed, so their clip gain, EQ, dynamics, Track FX, faders and pans apply and MAIN's level and limiter too. The
bounced tracks are muted afterwards when asked (their sound is now on the new track: playing both would double it).
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from . import deliver
from .project import EditError, Project


def candidates(p: Project) -> list[tuple[str, str]]:
    """(track id, name) of the audio tracks with clips that play (not switched off)."""
    return [(t.id, t.name) for t in p.audio_tracks()
            if any(not c.props.get("disabled") for c in t.clips)]


def check(p: Project, track_ids) -> list[str]:
    ids = [t for t in track_ids if any(t == x for x, _n in candidates(p))]
    if not ids:
        raise EditError("Choose audio tracks with clips to bounce.")
    return ids


def _timeline_name(p: Project) -> str:
    m = p.media.get(getattr(p, "timeline", "") or "")
    return (m.name if m is not None else "") or "Timeline"


def name_for(p: Project, folder: Path) -> str:
    """"<timeline> Bounce <n>", the first n not taken in the folder."""
    base = "".join("_" if ch in '<>:"/\\|?*' else ch for ch in _timeline_name(p))
    n = 1
    while (Path(folder) / f"{base} Bounce {n}.wav").exists():
        n += 1
    return f"{base} Bounce {n}"


def job(p: Project, track_ids, folder, marks=(None, None)) -> deliver.Job:
    """The render: a 24-bit WAV of the chosen tracks' mix over In..Out when both are set, else the whole timeline."""
    if p.stack:
        raise EditError("Close the compound clip first: a bounce lays its new track on the timeline itself.")
    ids = check(p, track_ids)
    q = Project.from_dict(p.to_dict())
    for t in q.audio_tracks():
        t.props.pop("solo", None)
        t.props.pop("solo_safe", None)               # a bounce holds the chosen tracks only
        if t.id in ids:
            t.props["solo"] = True
            t.hidden = False
    s = replace(deliver.Settings(), name=name_for(p, Path(folder)), folder=str(folder), format="wav", video=None,
                audio="pcm", range="inout" if None not in marks else "all", individual=False, chapters=False,
                subtitles="off", loudness="", stems=False, open_after=False)
    first, last = deliver.frame_range(s, q, marks)
    return deliver.Job(s, q.to_dict(), first, last, s.path.name, deliver.describe(s, q))


def place(p: Project, path: str, info: dict, start: int, track_ids, mute: bool) -> str:
    """The bounced file as a new audio track's clip at `start` (where the render began); the bounced tracks muted
    when `mute`. Returns the new track's id."""
    m = p.add_media(str(path), info)
    t = p.add_track("audio")
    t.name = Path(path).stem if len(Path(path).stem) <= 24 else "Bounce"
    p.place(m.id, None, t.id, start)
    if mute:
        for tid in track_ids:
            p.track(tid).hidden = True
    return t.id
