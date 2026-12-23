"""Resolve 20's IntelliScript (Timeline > Create Timeline from Script), no Qt, no MLT: a script's lines matched
against the transcribed clips (transcripts.py), and a timeline built from them in the script's order.

Each line (a sentence or a line of the script) is looked for in every transcript: the run of words that best
matches it (difflib's ratio on normalised words, over windows round the line's own length). The best take goes on
V1 / A1 end to end; the other takes that also match (up to ALTERNATES, over MIN_SCORE) go on the tracks above, at
the same place, switched off, as Resolve stacks alternate takes. Lines no clip says are listed."""
from __future__ import annotations

import difflib
import re

from . import timelines, transcripts
from .project import EditError, Project

MIN_SCORE = 0.6              # a match must share this much of the line (difflib ratio on words)
ALTERNATES = 2               # takes kept above the chosen one
PAD = 0.15                   # seconds of room either side of the words (a word's timing is approximate)


def lines(script: str) -> list[str]:
    """The script as lines to find: its own lines, each split at sentence ends; blank / punctuation-only ones out."""
    out = []
    for raw in script.splitlines():
        for part in re.split(r"(?<=[.!?…])\s+", raw.strip()):
            if _words(part):
                out.append(part.strip())
    return out


def _words(text: str) -> list[str]:
    return [w for w in (transcripts._norm(x) for x in text.split()) if w]


def find(p: Project, line: str) -> list[tuple[float, str, int, int]]:
    """Every transcript's best run for `line`: [(score, media id, first word, last word)], best first, at or over
    MIN_SCORE."""
    want = _words(line)
    if not want:
        return []
    n = len(want)
    found = []
    for mid in p.transcripts:
        if mid not in p.media:
            continue
        ws = transcripts.words(p, mid)
        norm = [transcripts._norm(w[2]) for w in ws]
        best = None
        for size in range(max(1, n - 2), n + 3):
            for i in range(0, max(0, len(ws) - size) + 1):
                window = norm[i:i + size]
                if not window or window[0] == "" or window[-1] == "":
                    continue
                score = difflib.SequenceMatcher(None, want, window, autojunk=False).ratio()
                if best is None or score > best[0] + 1e-9:
                    best = (score, mid, i, i + size - 1)
        if best is not None and best[0] >= MIN_SCORE:
            found.append(best)
    found.sort(key=lambda f: (-f[0], f[1]))
    return found


def _range(p: Project, mid: str, first: int, last: int) -> tuple[int, int]:
    ws = transcripts.words(p, mid)
    m = p.media[mid]
    padded = [list(w) for w in ws]
    padded[first][0] = max(0.0, padded[first][0] - PAD)
    padded[last][1] = padded[last][1] + PAD
    a, b = transcripts.frames(padded, first, last, p.rate, m.frames)
    if m.kind == "subclip":
        a, b = max(a - m.sub_in, 0), min(b - m.sub_in, m.frames - 1)
    return a, b


def plan(p: Project, script: str) -> tuple[list, list[str]]:
    """([(line, [(media id, (In, Out)), ...] chosen first)], lines nobody says). EditError: no transcripts / no line."""
    if not p.transcripts:
        raise EditError("Transcribe the clips first (media pool > Audio Transcription): IntelliScript matches the "
                        "script against what they say.")
    todo = lines(script)
    if not todo:
        raise EditError("The script is empty.")
    rows, missing = [], []
    for line in todo:
        hits = find(p, line)
        if not hits:
            missing.append(line)
            continue
        rows.append((line, [(mid, _range(p, mid, a, b)) for _s, mid, a, b in hits[:1 + ALTERNATES]]))
    if not rows:
        raise EditError("No transcribed clip says any line of the script.")
    return rows, missing


def build(p: Project, script: str, name: str | None = None, at: int = 0) -> tuple[str, list[str]]:
    """A new timeline (opened): each line's best take end to end on V1 / A1, alternates above it switched off.
    Returns (timeline id, lines not found)."""
    rows, missing = plan(p, script)
    tid = timelines.from_clips(p, [takes[0] for _line, takes in rows], name, at)
    extra = max(len(t) for _l, t in rows) - 1
    if extra:
        video = [t.id for t in p.video_tracks()]
        audio = [t.id for t in p.audio_tracks()]
        while len(video) < 1 + extra:
            video.append(p.add_track("video").id)
        while len(audio) < 1 + extra:
            audio.append(p.add_track("audio").id)
        starts = []
        end = 0
        for (_line, takes) in rows:                       # where each line's chosen take sits
            mid, (a, b) = takes[0]
            starts.append(end)
            end += b - a + 1
        for (_line, takes), start in zip(rows, starts):
            for k, (mid, (a, b)) in enumerate(takes[1:], start=1):
                m = p.media[mid]
                made = p.place(mid, video[k] if m.video else None, audio[k] if m.audio else None, start, a, b)
                for c in made:
                    c.props["disabled"] = True
    return tid, missing
