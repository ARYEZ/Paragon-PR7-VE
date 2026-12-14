"""Remove Silence (Resolve 20's silence detection, on the timeline), no Qt, no MLT.

The chosen clips' sound is read as one peak per frame (the pool's waveform peaks, or `build.envelope`). A stretch is
silent where every chosen sound clip under it stays below the threshold; stretches at least `min_frames` long, less
`pad` frames kept at each side (so words aren't clipped), are cut out of every rippling track and the gaps closed, so
picture and sound stay in step. Retimed clips are refused: their frames don't follow the file's."""
from __future__ import annotations

import math

from .project import EditError, Project

THRESHOLD_DB = -40.0       # what counts as silence (dBFS, the file's peak per frame)
MIN_SECONDS = 0.5          # the shortest pause removed
PAD_SECONDS = 0.1          # silence kept either side of what's removed
FLOOR_DB = -120.0


def db(peak: float) -> float:
    return 20 * math.log10(peak) if peak > 0 else FLOOR_DB


def sound_clips(p: Project, ids) -> list:
    """The chosen clips' sound: each chosen audio clip, and the audio clips linked to a chosen video clip (once)."""
    out, seen = [], set()
    for i in ids:
        t, c = p.find(i)
        group = [c] if t.kind == "audio" else \
            [x for tr in p.audio_tracks() for x in tr.clips if c.link and x.link == c.link]
        for x in group:
            if x.id not in seen:
                seen.add(x.id)
                out.append(x)
    return out


def check(p: Project, ids) -> list:
    clips = sound_clips(p, ids)
    if not clips:
        raise EditError("Choose clips with sound first: Remove Silence listens to them.")
    for c in clips:
        m = p.media.get(c.media)
        if m is None or m.kind not in ("file", "subclip") or not m.audio:
            raise EditError("Remove Silence works on clips of sound files.")
        if c.props.get("retime"):
            raise EditError("Remove Silence can't work on a clip with a speed change.")
    return clips


def spans(p: Project, ids, envelopes: dict, threshold_db: float = THRESHOLD_DB, min_frames: int = 12,
          pad: int = 2) -> list[tuple[int, int]]:
    """Timeline stretches [a, b) to remove, earliest first. `envelopes` = {media id: peak per file frame} (a subclip's
    are its parent file's)."""
    clips = check(p, ids)
    loud: dict[int, bool] = {}                         # timeline frame -> any chosen sound loud there
    for c in clips:
        m = p.media[c.media]
        env = envelopes.get(m.parent if m.kind == "subclip" else m.id) or []
        base = m.sub_in if m.kind == "subclip" else 0
        for k in range(c.end - c.start):
            src = base + c.src_in + k
            peak = env[src] if 0 <= src < len(env) else 0.0
            f = c.start + k
            loud[f] = loud.get(f, False) or db(peak) >= threshold_db
    out, run = [], None
    for f in sorted(loud) + [None]:
        quiet = f is not None and not loud[f]
        if quiet and run is not None and f == run[1]:
            run[1] = f + 1
            continue
        if run is not None:
            a, b = run[0] + pad, run[1] - pad
            if run[1] - run[0] >= min_frames and b > a:
                out.append((a, b))
            run = None
        if quiet:
            run = [f, f + 1]
    return out


def remove(p: Project, ids, cut: list[tuple[int, int]]) -> int:
    """Cut the stretches out of every rippling track (plus the chosen clips' own), the latest first so earlier
    positions stay right. Returns the frames removed."""
    tracks = {p.find(i)[0].id for i in ids}
    tracks |= {p.find(c.id)[0].id for c in sound_clips(p, ids)}
    rip = p.ripple_ids(*tracks)
    for a, b in sorted(cut, reverse=True):
        p.delete_range(a, b, rip)
    return sum(b - a for a, b in cut)
