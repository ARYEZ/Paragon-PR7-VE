"""Audio Transcription (Resolve 19's text-based editing), no Qt, no MLT.

A file's transcript lives in the project: `project.transcripts` = {media id: {"model", "language", "words":
[[start s, end s, text], ...]}} (times in seconds of the file, so a new frame rate doesn't change it; it is part of
`to_dict`, so the .pr7ve file and Undo carry it). The TRANSCRIPT panel lays the words out as paragraphs (`layout`),
maps a click or a selection back to words (`word_at`, `words_in`) and words to the file's frames (`frames`), which
become the source viewer's In / Out for the edit keys."""
from __future__ import annotations

import re

PARAGRAPH_GAP = 2.0           # seconds of silence that start a new paragraph (as Resolve's transcript breaks)
SENTENCE_ENDS = (".", "?", "!", "…")
PARAGRAPH_WORDS = 80          # a long run with no pause still breaks at the next sentence end after this many words


def can_transcribe(m) -> bool:
    """Files with sound (not stills, titles, compounds or timelines)."""
    return getattr(m, "kind", "") == "file" and bool(getattr(m, "audio", False)) and not getattr(m, "still", False)


def store(p, media_id: str, segments, model: str, language: str):
    """Whisper's segments (transcribe.Segment with words) as the file's transcript; empty words are left out."""
    words = []
    for s in segments:
        for w in (s.words or []):
            text = w.text.strip()
            if text:
                words.append([round(float(w.start), 3), round(float(max(w.end, w.start)), 3), text])
    p.transcripts[media_id] = {"model": model, "language": language, "words": words}


def words(p, media_id: str) -> list:
    t = p.transcripts.get(media_id)
    return [tuple(w) for w in t["words"]] if t else []


def has(p, media_id: str) -> bool:
    return media_id in p.transcripts


def clear(p, media_id: str) -> bool:
    return p.transcripts.pop(media_id, None) is not None


def paragraphs(ws) -> list[list[int]]:
    """Word indexes in paragraphs: a new one after a pause of PARAGRAPH_GAP, or at a sentence end once a paragraph
    has PARAGRAPH_WORDS words."""
    out: list[list[int]] = []
    for i, w in enumerate(ws):
        if not out:
            out.append([i])
            continue
        prev = ws[out[-1][-1]]
        long_one = len(out[-1]) >= PARAGRAPH_WORDS and prev[2].endswith(SENTENCE_ENDS)
        if w[0] - prev[1] >= PARAGRAPH_GAP or long_one:
            out.append([i])
        else:
            out[-1].append(i)
    return out


def layout(ws) -> tuple[str, list[tuple[int, int]], list[int]]:
    """The text the panel shows and, per word, its (first, end) character span; paragraphs are separated by a blank
    line and start with nothing else (the panel shows each paragraph's time beside it from `starts`)."""
    text, spans, starts = [], [None] * len(ws), []
    pos = 0
    for n, para in enumerate(paragraphs(ws)):
        if n:
            text.append("\n\n")
            pos += 2
        starts.append(para[0])
        for k, i in enumerate(para):
            if k:
                text.append(" ")
                pos += 1
            spans[i] = (pos, pos + len(ws[i][2]))
            text.append(ws[i][2])
            pos += len(ws[i][2])
    return "".join(text), spans, starts


def word_at(spans, pos: int) -> int | None:
    """The word at a character position (the one before it when the position is between words)."""
    best = None
    for i, (a, b) in enumerate(spans):
        if a <= pos <= b:
            return i
        if a <= pos:
            best = i
    return best if best is not None else (0 if spans else None)


def words_in(spans, a: int, b: int) -> tuple[int, int] | None:
    """The first and last word touched by the characters a .. b (b exclusive)."""
    a, b = min(a, b), max(a, b)
    hit = [i for i, (s, e) in enumerate(spans) if s < b and e > a]
    return (hit[0], hit[-1]) if hit else None


def frames(ws, first: int, last: int, rate: float, length: int) -> tuple[int, int]:
    """The file's frames from the start of word `first` to the end of word `last` (Out inclusive), within the file."""
    import math
    a = max(0, int(math.floor(ws[first][0] * rate + 1e-6)))
    b = int(math.ceil(ws[last][1] * rate - 1e-6)) - 1
    b = max(a, min(b, length - 1))
    return min(a, length - 1), b


def word_at_frame(ws, frame: int, rate: float) -> int | None:
    """The word being spoken at a frame of the file (the last one started before it), for the panel to follow."""
    t = (frame + 0.5) / rate
    best = None
    for i, w in enumerate(ws):
        if w[0] <= t:
            best = i
        else:
            break
    return best


def _norm(text: str) -> str:
    return re.sub(r"[^\w']+", "", text.casefold())


def search(ws, query: str) -> list[tuple[int, int]]:
    """Every run of words matching the query word by word (case and punctuation ignored; the last query word may be
    the start of a word, so typing finds as it goes)."""
    q = [_norm(x) for x in query.split()]
    q = [x for x in q if x]
    if not q:
        return []
    norm = [_norm(w[2]) for w in ws]
    hits = []
    for i in range(len(ws) - len(q) + 1):
        ok = all(norm[i + k] == q[k] for k in range(len(q) - 1)) and norm[i + len(q) - 1].startswith(q[-1])
        if ok:
            hits.append((i, i + len(q) - 1))
    return hits


def text(ws, first: int = 0, last: int | None = None) -> str:
    last = len(ws) - 1 if last is None else last
    return " ".join(w[2] for w in ws[first:last + 1])
