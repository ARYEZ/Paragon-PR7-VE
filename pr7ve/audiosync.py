"""Auto Sync Audio (Resolve's media pool: Auto Sync Audio > Based on Waveform), no Qt, no MLT.

A camera file and a separate sound recording of the same take (a recorder on set) are lined up by their sound and
joined into one synced clip in the media pool: a compound clip ("compound" kind, so it plays, opens, decomposes and
renders like any other) holding the camera's picture on V1 and the recorder's sound on A1, linked, for exactly the
camera clip's length (Based on Timecode: the two files' own start timecodes, a recorder's BWF WAV and the camera's,
decide instead; the camera then needs no sound of its own). With `keep_camera` the camera's own sound stays on A2 with its track hidden (Resolve's "Append
Tracks": there if wanted, silent until shown); otherwise the recorder replaces it. The offset comes from
`multicam.offsets_by_sound` (each file's loudness per frame, the same reading a clap gives)."""
from __future__ import annotations

from . import compound, multicam
from .project import Clip, EditError, Media, Project, Track, track_dict


def pair(p: Project, ids, timecode: bool = False) -> tuple[Media, Media]:
    """The camera file (video, with sound unless synced by timecode) and the recording (sound only) among the two
    chosen items; by timecode both must carry one."""
    ms = [p.media[i] for i in ids if i in p.media]
    if len(ms) != 2 or any(m.kind != "file" for m in ms):
        raise EditError("choose one camera clip and one sound recording to sync")
    cams = [m for m in ms if m.video]
    recs = [m for m in ms if not m.video and m.audio]
    if len(cams) != 1 or len(recs) != 1:
        raise EditError("choose one camera clip (picture) and one sound recording (sound only)")
    if timecode:
        for m in (cams[0], recs[0]):
            if getattr(m, "tc", -1) < 0:
                raise EditError(f"{m.name} has no timecode to sync by")
    elif not cams[0].audio:
        raise EditError(f"{cams[0].name} has no sound to sync by")
    return cams[0], recs[0]


def by_timecode(cam: Media, rec: Media) -> int:
    """Where the recording's first frame lands on the camera clip, from their start timecodes (project frames)."""
    return rec.tc - cam.tc


def offset(cam_env, rec_env) -> int:
    """Where the recording's first frame lands on the camera clip (negative: the recording started earlier)."""
    starts = multicam.offsets_by_sound([cam_env, rec_env])
    return starts[1] - starts[0]


def make(p: Project, ids, envelopes=None, keep_camera: bool = False, name: str | None = None,
         timecode: bool = False) -> Media:
    """A synced clip in the media pool; `envelopes` = {media id: loudness per frame} for both files (by sound), or
    `timecode` to line them up by their start timecodes."""
    cam, rec = pair(p, ids, timecode)
    if timecode:
        at = by_timecode(cam, rec)
    else:
        if not envelopes or cam.id not in envelopes or rec.id not in envelopes:
            raise EditError("syncing needs both clips' sound read first")
        at = offset(envelopes[cam.id], envelopes[rec.id])
    first = max(0, at)                               # the stretch of the camera clip the recording covers
    last = min(cam.frames, at + rec.frames) - 1
    if last < first:
        raise EditError(f"{rec.name} doesn't overlap {cam.name}: " + (
            "their timecodes don't meet" if timecode else "their sound doesn't match"))
    tracks = [Track("v1", "video", "V1", [Clip("s1v", cam.id, 0, 0, cam.frames - 1, "l1")]),
              Track("a1", "audio", "A1", [Clip("s1a", rec.id, first, first - at, last - at, "l1")])]
    if keep_camera and cam.audio:
        t = Track("a2", "audio", "A2", [Clip("s2a", cam.id, 0, 0, cam.frames - 1, "l1")])
        t.hidden = True
        tracks.append(t)
    mid = p.new_id("m")
    p.compounds[mid] = {"tracks": [track_dict(t) for t in tracks], "markers": {}, "synced": [cam.id, rec.id, at]}
    p.media[mid] = Media(mid, "", name or f"{cam.name} (Synced)", cam.frames, cam.width, cam.height,
                         video=True, audio=True, kind=compound.KIND)
    return p.media[mid]
