"""Subtitles (Resolve's subtitle tracks), no Qt, no MLT.

A subtitle track is a `Track(kind="subtitle")` ("ST1" ...): the video and audio code asks for `video_tracks()` /
`audio_tracks()` and never sees it. A caption is a clip on it using the built-in media `SUBTITLE_MEDIA` (no file, any
length, like titles), its words in `props["text"]`. So every edit (move, trim, blade, ripple, Trim Edit mode, Undo)
works on captions unchanged. Each track keeps its caption style in `track.props` (`STYLE`'s keys; unset = default).

- SubRip: `parse_srt` (any line ending, a BOM, comma or dot before the milliseconds, numbers optional, `<i>`-style tags
  dropped) and `to_srt`; `read_srt` tries UTF-8 then cp1252 (PR7-M's rule). `import_srt` puts the cues on a track (a new
  one unless told) at the frames nearest their times; `export_srt` writes one track's captions inside a render's range,
  timed from the range's start (DELIVER's "Export as a separate file").
- Burn-in: `burn_tracks` turns each visible subtitle track into a video track of title clips (titles.py draws them),
  which build.py lays over every video track: what the viewer shows and DELIVER's "Burn into video" renders.
- `problems`: what makes captions hard to read (lines over CHARS_PER_LINE, more than MAX_LINES lines, shorter than
  MIN_SECONDS), said when importing or exporting, never refused.
"""
from __future__ import annotations

import re

from .project import Clip, EditError, Media, Track

SUBTITLE_MEDIA = "subtitle"
# a caption track's look, the family's: Inter, white words on an onyx box near the bottom (`position` = the bottom of
# the text above the frame's foot, as a fraction of its height; size at 1080 lines)
STYLE = {"font": "Inter", "style": "Medium", "size": 46.0, "color": "#FFFFFF", "bg": 62.0, "bg_color": "#0C0A0C",
         "position": 0.08, "line_spacing": 1.15, "animate": "", "word_color": "#FF7A1A"}
ANIMATIONS = {"": "None", "highlight": "Highlight each word"}     # Resolve 19's animated subtitles
CHARS_PER_LINE = 42                  # the usual broadcast / streaming limit
MAX_LINES = 2
MIN_SECONDS = 0.8
DEFAULT_SECONDS = 3                  # a new caption's length

_TIME = re.compile(r"(\d+):(\d{1,2}):(\d{1,2})[,.](\d{1,3})")
_ARROW = re.compile(_TIME.pattern + r"\s*-->\s*" + _TIME.pattern)
_TAG = re.compile(r"</?[a-zA-Z][^>]*>|\{\\[^}]*\}")


# ---------------------------------------------------------------------- SubRip
def _seconds(h, m, s, ms) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000


def parse_srt(text: str) -> list[tuple[float, float, str]]:
    """(start seconds, end seconds, text) per cue, in the file's order."""
    text = text.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")
    cues = []
    for block in re.split(r"\n\s*\n", text):
        lines = [ln for ln in block.split("\n")]
        for i, ln in enumerate(lines):
            m = _ARROW.search(ln)
            if m:
                g = m.groups()
                words = "\n".join(_TAG.sub("", x).strip() for x in lines[i + 1:]).strip()
                if words:
                    cues.append((_seconds(*g[:4]), _seconds(*g[4:]), words))
                break
    return cues


def srt_time(seconds: float) -> str:
    ms = int(round(max(0.0, seconds) * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def to_srt(cues: list[tuple[float, float, str]]) -> str:
    return "".join(f"{n}\n{srt_time(a)} --> {srt_time(b)}\n{t}\n\n" for n, (a, b, t) in enumerate(cues, 1))


# ---------------------------------------------------------------------- WebVTT (Resolve imports and exports it too)
_VTT_SHORT = re.compile(r"(?<![\d:])(\d{1,2}:\d{2}\.\d{1,3})")    # mm:ss.ttt (VTT may leave the hours out)


def is_vtt(text: str, path=None) -> bool:
    return (path is not None and str(path).lower().endswith(".vtt")) or text.lstrip("\ufeff").startswith("WEBVTT")


def parse_vtt(text: str) -> list[tuple[float, float, str]]:
    """(start, end, text) per cue: the WEBVTT header, NOTE / STYLE / REGION blocks, cue ids and cue settings
    ("align:start" after the times) are skipped, short times get their hours, voice / class tags are dropped."""
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    blocks = [b for b in re.split(r"\n\s*\n", text)
              if b.strip() and not re.match(r"(WEBVTT|NOTE|STYLE|REGION)\b", b.strip())]
    return parse_srt("\n\n".join(_VTT_SHORT.sub(r"00:\1", b) for b in blocks))


def vtt_time(seconds: float) -> str:
    return srt_time(seconds).replace(",", ".")


def to_vtt(cues: list[tuple[float, float, str]]) -> str:
    return "WEBVTT\n\n" + "".join(f"{vtt_time(a)} --> {vtt_time(b)}\n{t}\n\n" for a, b, t in cues)


# ---------------------------------------------------------------------- TTML (W3C Timed Text; DFXP is its old name)
TTML_NS = "http://www.w3.org/ns/ttml"
TTML_EXTS = (".ttml", ".dfxp", ".xml")


def is_ttml(text: str, path=None) -> bool:
    if path is not None and str(path).lower().endswith((".ttml", ".dfxp")):
        return True
    head = text.lstrip("\ufeff").lstrip()[:400]
    return head.startswith("<") and "<tt" in head


def ttml_time(seconds: float) -> str:
    return vtt_time(seconds)                         # clock time HH:MM:SS.mmm


def _ttml_seconds(value: str, fps: float, tick_rate: float) -> float:
    """A TTML time expression: clock time (HH:MM:SS(.fraction) or HH:MM:SS:FF) or an offset (12.5s, 400ms, 3m, 1h,
    250f, 10000t)."""
    v = (value or "").strip()
    m = re.fullmatch(r"(\d+):(\d\d):(\d\d)(?:(\.\d+)|:(\d+)(?:\.\d+)?)?", v)
    if m:
        h, mi, s, frac, frames = m.groups()
        out = int(h) * 3600 + int(mi) * 60 + int(s)
        if frac:
            out += float(frac)
        elif frames:
            out += int(frames) / fps
        return out
    m = re.fullmatch(r"([\d.]+)(h|ms|m|s|f|t)", v)
    if not m:
        raise ValueError(f"a time PR7-VE can't read: {v!r}")
    n, unit = float(m.group(1)), m.group(2)
    return {"h": n * 3600, "m": n * 60, "s": n, "ms": n / 1000, "f": n / fps, "t": n / tick_rate}[unit]


def _ttml_text(el) -> str:
    """A <p>'s words: spans flattened, <br/> as a new line, runs of white space as one space (TTML's default)."""
    return "\n".join(" ".join(line.split()) for line in _ttml_runs(el).split(BREAK)).strip()


BREAK = "\x00"                                       # a <br/> while the text is gathered (white space is collapsed)


def _ttml_runs(el) -> str:
    parts = [el.text or ""]
    for child in el:
        parts.append(BREAK if child.tag.rsplit("}", 1)[-1] == "br" else _ttml_runs(child))
        parts.append(child.tail or "")
    return "".join(parts)


def parse_ttml(text: str) -> list[tuple[float, float, str]]:
    """(start, end, text) per <p>, in time order: begin / end (or dur) on the <p> or inherited from its <div> /
    <body> (offsets added, as TTML's timing says); frame and tick times use the file's ttp:frameRate / tickRate."""
    import xml.etree.ElementTree as ET
    try:
        root = ET.fromstring(text.lstrip("\ufeff").encode("utf-8"))
    except ET.ParseError as e:
        raise EditError(f"that isn't a TTML file PR7-VE can read ({e})") from None
    params = "{http://www.w3.org/ns/ttml#parameter}"
    fps = float(root.get(params + "frameRate") or 30)
    mult = (root.get(params + "frameRateMultiplier") or "").split()
    if len(mult) == 2 and float(mult[1]):
        fps = fps * float(mult[0]) / float(mult[1])
    tick_rate = float(root.get(params + "tickRate") or 1)
    out = []

    def walk(el, base):
        tag = el.tag.rsplit("}", 1)[-1]
        begin = base + (_ttml_seconds(el.get("begin"), fps, tick_rate) if el.get("begin") else 0.0)
        if tag == "p":
            if el.get("end"):
                end = base + _ttml_seconds(el.get("end"), fps, tick_rate)
            elif el.get("dur"):
                end = begin + _ttml_seconds(el.get("dur"), fps, tick_rate)
            else:
                return
            words = _ttml_text(el)
            if words and end > begin:
                out.append((begin, end, words))
            return
        for child in el:
            walk(child, begin)
    walk(root, 0.0)
    return sorted(out, key=lambda c: c[0])


def to_ttml(cues: list[tuple[float, float, str]], lang: str = "") -> str:
    """TTML 1 (the common ground of IMSC, Netflix and YouTube's readers): one <p> per caption, lines split by <br/>."""
    from xml.sax.saxutils import escape
    lang = lang or "en"
    rows = []
    for a, b, words in cues:
        body = "<br/>".join(escape(line) for line in words.split("\n"))
        rows.append(f'      <p begin="{ttml_time(a)}" end="{ttml_time(b)}">{body}</p>')
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<tt xmlns="{TTML_NS}" xml:lang="{escape(lang)}">\n  <body>\n    <div>\n'
            + "".join(r + "\n" for r in rows) + "    </div>\n  </body>\n</tt>\n")


def read_srt(path) -> str:
    data = open(path, "rb").read()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


# ---------------------------------------------------------------------- the project's subtitle tracks
def media(p) -> Media:
    """The built-in media every caption uses (made on first use)."""
    if SUBTITLE_MEDIA not in p.media:
        p.media[SUBTITLE_MEDIA] = Media(SUBTITLE_MEDIA, "", "Subtitle", 25 * 60 * 60, p.width, p.height, False, False,
                                        still=True, kind="subtitle")
    return p.media[SUBTITLE_MEDIA]


def tracks(p) -> list[Track]:
    return [t for t in p.tracks if t.kind == "subtitle"]


def add_track(p) -> Track:
    return p.add_track("subtitle")


def is_subtitle(p, c: Clip) -> bool:
    m = p.media.get(c.media)
    return m is not None and m.kind == "subtitle"


# Resolve's subtitle track language (the track's menu): ISO 639-1 codes, written into file names and embedded streams
LANGUAGES = {"": "None", "en": "English", "es": "Spanish", "fr": "French", "de": "German", "it": "Italian",
             "pt": "Portuguese", "nl": "Dutch", "sv": "Swedish", "da": "Danish", "no": "Norwegian", "fi": "Finnish",
             "pl": "Polish", "cs": "Czech", "hu": "Hungarian", "el": "Greek", "tr": "Turkish", "ru": "Russian",
             "uk": "Ukrainian", "he": "Hebrew", "ar": "Arabic", "hi": "Hindi", "ja": "Japanese", "ko": "Korean",
             "zh": "Chinese", "th": "Thai", "vi": "Vietnamese", "id": "Indonesian"}
# ISO 639-2 (what MP4 / MKV stream tags take)
LANGUAGE_3 = {"en": "eng", "es": "spa", "fr": "fre", "de": "ger", "it": "ita", "pt": "por", "nl": "dut", "sv": "swe",
              "da": "dan", "no": "nor", "fi": "fin", "pl": "pol", "cs": "cze", "hu": "hun", "el": "gre", "tr": "tur",
              "ru": "rus", "uk": "ukr", "he": "heb", "ar": "ara", "hi": "hin", "ja": "jpn", "ko": "kor", "zh": "chi",
              "th": "tha", "vi": "vie", "id": "ind"}


def language(t: Track) -> str:
    code = str(t.props.get("language") or "")
    return code if code in LANGUAGES else ""


def set_language(p, track_id: str, code: str) -> None:
    t = p.track(track_id)
    if t.kind != "subtitle":
        raise EditError("Languages belong to subtitle tracks.")
    if code not in LANGUAGES:
        raise EditError(f"PR7-VE doesn't know the language {code!r}.")
    if code:
        t.props["language"] = code
    else:
        t.props.pop("language", None)


def style(t: Track) -> dict:
    return {k: t.props.get(k, v) for k, v in STYLE.items()}


STYLE_RANGES = {"size": (12.0, 160.0), "bg": (0.0, 100.0), "position": (0.0, 0.45), "line_spacing": (0.8, 2.5)}
_HEX = re.compile(r"#[0-9A-Fa-f]{6}")


def set_style(p, track_id: str, **values) -> None:
    """Resolve's subtitle track style (the inspector's Track tab): size (points at 1080 lines), colour, background
    opacity (%) and colour, position (the bottom line's height above the foot, a fraction of the frame) and line
    spacing; numbers are clamped, a value equal to the default is dropped (the track follows STYLE)."""
    t = p.track(track_id)
    if t.kind != "subtitle":
        raise EditError("Caption styles belong to subtitle tracks.")
    p._writable(t)
    for k, v in values.items():
        if k not in STYLE:
            raise EditError(f"There's no caption style called {k}.")
        if k in STYLE_RANGES:
            lo, hi = STYLE_RANGES[k]
            v = round(max(lo, min(hi, float(v))), 3)
        elif k == "animate":
            if v not in ANIMATIONS:
                raise EditError(f"There's no caption animation called {v}.")
        elif k in ("color", "bg_color", "word_color"):
            if not _HEX.fullmatch(str(v)):
                raise EditError(f"{v} isn't a colour.")
            v = str(v).upper()
        if v == STYLE[k]:
            t.props.pop(k, None)
        else:
            t.props[k] = v


def add(p, track_id: str, start: int, frames: int | None = None, text: str = "Subtitle") -> Clip:
    """A caption on a subtitle track (an overwrite edit, as titles), DEFAULT_SECONDS unless told."""
    t = p.track(track_id)
    if t.kind != "subtitle":
        raise EditError("captions go on subtitle tracks")
    p._writable(t)
    n = int(round(DEFAULT_SECONDS * p.rate)) if frames is None else max(1, int(frames))
    c = Clip(p.new_id("c"), media(p).id, max(0, start), 0, n - 1, props={"text": text})
    p.clear(t, c.start, c.end)
    t.clips.append(c)
    t.sort()
    return c


def set_text(p, clip_id: str, text: str) -> None:
    t, c = p.find(clip_id)
    if not is_subtitle(p, c):
        raise EditError("that isn't a caption")
    p._writable(t)
    c.props["text"] = text


def text(c: Clip) -> str:
    return str(c.props.get("text", ""))


def at(p, frame: int) -> list[str]:
    """The captions showing at `frame` (visible tracks, ST1 first)."""
    out = []
    for t in tracks(p):
        if not t.hidden:
            c = t.at(frame)
            if c is not None:
                out.append(text(c))
    return out


def import_srt(p, srt_text: str, track_id: str | None = None, offset: int = 0,
               word_starts: list | None = None) -> tuple[Track, int]:
    """The file's cues as captions (on a new track unless told), `offset` frames later. Returns (track, cues).
    `word_starts` (one list of seconds per cue, from transcribe.timed_captions) keeps when each word is spoken, as the
    caption's `word_at` (frames into the caption's own source, so trims keep them in place)."""
    cues = parse_srt(srt_text)
    if not cues:
        raise EditError("there are no subtitles in that file")
    t = p.track(track_id) if track_id else add_track(p)
    for i, (a, b, words) in enumerate(cues):
        start = offset + int(round(a * p.rate))
        end = offset + int(round(b * p.rate))
        c = add(p, t.id, start, max(1, end - start), words)
        if word_starts and i < len(word_starts) and len(word_starts[i]) == len(words.split()):
            c.props["word_at"] = [max(0, offset + int(round(s * p.rate)) - start) for s in word_starts[i]]
    return t, len(cues)


def cues(p, track_id: str, first: int = 0, end: int | None = None) -> list[tuple[float, float, str]]:
    """One track's captions inside [first, end) (clipped to it), in seconds from `first`."""
    end = p.length if end is None else end
    out = []
    for c in p.track(track_id).clips:
        a, b = max(c.start, first), min(c.end, end)
        if b > a and text(c).strip():
            out.append(((a - first) / p.rate, (b - first) / p.rate, text(c)))
    return out


def export_srt(p, track_id: str, first: int = 0, end: int | None = None) -> str:
    return to_srt(cues(p, track_id, first, end))


def export_vtt(p, track_id: str, first: int = 0, end: int | None = None) -> str:
    return to_vtt(cues(p, track_id, first, end))


def export_ttml(p, track_id: str, first: int = 0, end: int | None = None) -> str:
    return to_ttml(cues(p, track_id, first, end), language(p.track(track_id)))


def write_file(p, track_id: str, path, first: int = 0, end: int | None = None) -> None:
    """One track's captions to `path`: WebVTT for .vtt (LF, as the format's own examples), TTML for .ttml / .dfxp /
    .xml, else SubRip (CRLF)."""
    from pathlib import Path
    path = Path(path)
    if path.suffix.lower() in TTML_EXTS:
        path.write_text(export_ttml(p, track_id, first, end), encoding="utf-8", newline="\n")
    elif path.suffix.lower() == ".vtt":
        path.write_text(export_vtt(p, track_id, first, end), encoding="utf-8", newline="\n")
    else:
        path.write_text(export_srt(p, track_id, first, end), encoding="utf-8", newline="\r\n")


def problems(p, track_id: str) -> list[str]:
    out = []
    for c in p.track(track_id).clips:
        lines = text(c).split("\n")
        where = f"the caption at {_clock(c.start / p.rate)}"
        if len(lines) > MAX_LINES:
            out.append(f"{where} has {len(lines)} lines (two read best)")
        elif max(len(x) for x in lines) > CHARS_PER_LINE:
            out.append(f"{where} has a line over {CHARS_PER_LINE} characters")
        elif c.frames / p.rate < MIN_SECONDS:
            out.append(f"{where} is on screen for less than {MIN_SECONDS:g} s")
    return out


def _clock(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 60}:{s % 60:02d}"


# ---------------------------------------------------------------------- burn-in
def title_values(p, t: Track, c: Clip) -> dict:
    """The title (titles.py) a caption is drawn as: centred, its track's style, its bottom line `position` above the
    frame's foot (the block grows upwards with more lines)."""
    s = style(t)
    size = float(s["size"]) * p.height / 1080
    n = max(1, len(text(c).split("\n")))
    block = size * float(s["line_spacing"]) * n
    bottom = p.height * (0.5 - float(s["position"]))          # from the centre, downwards
    return {"kind": "text", "text": text(c), "font": s["font"], "style": s["style"], "color": s["color"],
            "size": round(size, 1), "line_spacing": float(s["line_spacing"]), "align": "center", "tx": 0.0,
            "ty": round(-(bottom - block / 2), 1), "bg": float(s["bg"]), "bg_color": s["bg_color"], "corner": 6.0,
            "shadow": 0.0 if float(s["bg"]) > 0 else 3.0, "animate": s["animate"], "word_color": s["word_color"],
            "word_at": list(c.props.get("word_at") or ())}


def burn_tracks(p) -> list[Track]:
    """Each visible subtitle track as a video track of title clips (ST1 lowest), for build.py to lay over the picture."""
    out = []
    for t in tracks(p):
        if t.hidden or not t.clips:
            continue
        clips = [Clip(c.id, c.media, c.start, c.src_in, c.src_out, props=title_values(p, t, c)) for c in t.clips
                 if text(c).strip()]
        out.append(Track(t.id, "video", t.name, clips))
    return out
