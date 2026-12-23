"""Timeline interchange, as Resolve's File > Export > Timeline / Import > Timeline: CMX 3600 EDL and FCPXML (no Qt, no
MLT).

Both formats go through one plain list of `Item`s (a cut of a file on a video or audio lane): `items_of` reads the open
timeline into it for export, `parse_edl` / `parse_fcpxml` read a file into it, and `build` turns items into a new timeline
in the project. What a format can't carry (titles, captions, compound clips and nested timelines, switched-off clips,
speed changes in an EDL) is left out and listed, never written wrong.

EDL (`export_edl`): one video track per file (Resolve's own EDL export), record times from 01:00:00:00 (a timeline's
start timecode in Resolve), source times counted from the file's first frame, reel "AX" with `* FROM CLIP NAME` and
`* SOURCE FILE` notes so an import finds the file again. Channel "B" = picture and sound (its linked sound on an audio
track), "V" picture only. A transition is CMX's dissolve pair: the clip going out ends where the dissolve starts, the one
coming in starts there with `D nnn` frames.

FCPXML 1.9 (`export_fcpxml`): resources (one format, one asset per file with its `media-rep`), the lowest video track as
the spine (clips and gaps), every other track as connected clips by lane (video 1, 2 ... above, audio -1, -2 ... below),
picture and sound kept apart with `srcEnable` so nothing plays twice; transitions on the spine. Import reads Final Cut
Pro's and Resolve's (asset `src` or `media-rep`, `asset-clip`, `clip` with `video` / `audio`, gaps, connected clips and
storylines, transitions).

OpenTimelineIO (`export_otio` / `parse_otio`, Resolve 18.5's .otio): JSON, a Stack of Video then Audio tracks, each a run
of Gap / Clip.2 (an ExternalReference by file URL) / Transition (in_offset before the cut, out_offset after); the
timeline starts at 01:00:00:00. Import also reads Clip.1, other rates (RationalTime rescaled) and media that starts at a
timecode (available_range); nested stacks are listed as left out. OTIO has no clip links: `_pair` re-links them.

Files nobody can find come in as offline media (MEDIA OFFLINE: File > Relink Media finds them), as in Resolve."""
from __future__ import annotations

import ntpath
import os
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

from .project import EditError, Media, Project, SUFFIX  # noqa: F401  (SUFFIX: the caller's file checks)

START_HOURS = 1                   # Resolve's timelines start at 01:00:00:00
FILE_KINDS = ("file",)
FORMATS = {".edl": "edl", ".fcpxml": "fcpxml", ".xml": "fcp7", ".otio": "otio", ".aaf": "aaf"}   # .xml: either XML


@dataclass
class Item:
    kind: str                     # "video" | "audio"
    lane: int                     # 1 = V1 / A1 ...
    start: int                    # timeline frame
    src_in: int
    frames: int
    name: str
    path: str = ""
    dissolve: int = 0             # frames of transition into it (centred on its start)
    group: str | None = None      # items sharing one are linked (picture + its sound)

    @property
    def src_out(self) -> int:
        return self.src_in + self.frames - 1


@dataclass
class Parsed:
    name: str
    items: list[Item] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)      # what the file holds that PR7-VE can't bring in


def kind_of(path) -> str | None:
    return FORMATS.get(Path(path).suffix.lower())


# ================================================================ the open timeline -> items
def items_of(p: Project) -> tuple[list[Item], list[str]]:
    """The open timeline's file clips, lane by lane, plus what can't go out (one line per clip)."""
    items, left = [], []
    for kind in ("video", "audio"):
        tracks = p.video_tracks() if kind == "video" else p.audio_tracks()
        for n, t in enumerate(tracks, 1):
            for c in sorted(t.clips, key=lambda c: c.start):
                m = p.media[c.media]
                if m.kind not in FILE_KINDS:
                    if m.kind not in ("title", "subtitle") or kind == "video":
                        left.append(f"{t.name} {c.start}: {m.name} ({_what(m)})")
                    continue
                if c.props.get("disabled"):
                    left.append(f"{t.name} {c.start}: {m.name} (switched off)")
                    continue
                if c.props.get("retime"):
                    left.append(f"{t.name} {c.start}: {m.name} (speed change: written at 100%)")
                before, after = p.transition_span(t, c)
                items.append(Item(kind, n, c.start, c.src_in, c.frames, m.name, m.path,
                                  dissolve=before + after, group=c.link))
    return items, left


def _what(m: Media) -> str:
    return {"title": "a title", "subtitle": "a caption", "compound": "a compound clip", "multicam": "a multicam clip",
            "timeline": "a nested timeline"}.get(m.kind, m.kind)


# ================================================================ timecode
def nominal(fps: float) -> int:
    return max(1, round(fps))


def tc(frame: int, fps: float) -> str:
    from . import dropframe
    if dropframe.active(fps):                     # the project's drop-frame timecode (FCM: DROP FRAME)
        return dropframe.text(frame, fps)
    n = nominal(fps)
    frame = max(0, int(frame))
    f, s = frame % n, frame // n
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}:{f:02d}"


def frames_of(text: str, fps: float, drop: bool = False) -> int:
    """HH:MM:SS:FF -> frames; `drop` reads drop-frame labels (an EDL's FCM: DROP FRAME, at 29.97 / 59.94)."""
    from . import dropframe
    parts = re.split(r"[:;.]", text.strip())
    if len(parts) != 4 or not all(x.isdigit() for x in parts):
        raise EditError(f"{text} isn't a timecode")
    h, m, s, f = (int(x) for x in parts)
    if drop and dropframe.applies(fps):
        try:
            return dropframe.frames_of(h, m, s, f, fps)
        except ValueError as e:
            raise EditError(str(e)) from None
    return ((h * 60 + m) * 60 + s) * nominal(fps) + f


# ================================================================ EDL
def export_edl(p: Project, name: str, lane: int = 1) -> tuple[str, list[str]]:
    """CMX 3600 text for video track `lane` (and the sound linked to it), plus what was left out."""
    items, left = items_of(p)
    fps = p.rate
    start = START_HOURS * 3600 * nominal(fps)
    video = [i for i in items if i.kind == "video" and i.lane == lane]
    sound = {i.group for i in items if i.kind == "audio" and i.group}
    from . import dropframe
    lines = [f"TITLE: {name}", "FCM: DROP FRAME" if dropframe.active(fps) else "FCM: NON-DROP FRAME", ""]
    num = 0
    prev = None                   # (the item before,)
    for it in video:
        chan = "B" if it.group in sound else "V"
        if it.dissolve and prev is not None and prev[0].start + prev[0].frames == it.start:
            before = it.dissolve // 2
            num += 1
            a = prev[0]
            out_src = a.src_in + (it.start - before - a.start)
            rec = start + it.start - before
            lines.append(f"{num:03d}  AX       {chan:<5} C        {tc(out_src, fps)} {tc(out_src, fps)} "
                         f"{tc(rec, fps)} {tc(rec, fps)}")
            s_in = it.src_in - before
            lines.append(f"{num:03d}  AX       {chan:<5} D    {it.dissolve:03d} {tc(s_in, fps)} "
                         f"{tc(it.src_in + it.frames, fps)} {tc(rec, fps)} {tc(start + it.start + it.frames, fps)}")
            lines.append(f"* FROM CLIP NAME: {a.name}")
            lines.append(f"* TO CLIP NAME: {it.name}")
        else:
            num += 1
            lines.append(f"{num:03d}  AX       {chan:<5} C        {tc(it.src_in, fps)} "
                         f"{tc(it.src_in + it.frames, fps)} {tc(start + it.start, fps)} "
                         f"{tc(start + it.start + it.frames, fps)}")
            lines.append(f"* FROM CLIP NAME: {it.name}")
        if it.path:
            lines.append(f"* SOURCE FILE: {it.path}")
        lines.append("")
        prev = (it,)
    # the clip going out of a dissolve ends where the dissolve starts: rewrite its record / source out
    out = _cut_back(lines, fps)
    if any(i.kind == "audio" and i.group not in {v.group for v in video} for i in items):
        left.append("sound that isn't linked to a clip on this track (an EDL holds one track)")
    if any(i.kind == "video" and i.lane != lane for i in items):
        left.append("the other video tracks (an EDL holds one track: export each on its own)")
    return out, left


_EVENT = re.compile(r"^(\d+)\s+(\S+)\s+(\S+)\s+(C|D|W\d+|K\s*B?)\s*(\d*)\s+"
                    r"(\d\d[:;.]\d\d[:;.]\d\d[:;.]\d\d)\s+(\d\d[:;.]\d\d[:;.]\d\d[:;.]\d\d)\s+"
                    r"(\d\d[:;.]\d\d[:;.]\d\d[:;.]\d\d)\s+(\d\d[:;.]\d\d[:;.]\d\d[:;.]\d\d)\s*$")


def _cut_back(lines: list[str], fps: float) -> str:
    """Before a dissolve pair, the event going out must end where the dissolve starts (CMX's rule)."""
    for i, line in enumerate(lines):
        m = _EVENT.match(line)
        if not m or not m.group(4).startswith("D"):
            continue
        cut_rec = m.group(8)
        for j in range(i - 2, -1, -1):          # the event before the pair's first line
            e = _EVENT.match(lines[j])
            if e and e.group(1) != m.group(1):
                rec_out = frames_of(e.group(9), fps)
                new_out = frames_of(cut_rec, fps)
                src_out = frames_of(e.group(7), fps) - (rec_out - new_out)
                lines[j] = (f"{e.group(1)}  {e.group(2):<8} {e.group(3):<5} C        {e.group(6)} {tc(src_out, fps)} "
                            f"{e.group(8)} {tc(new_out, fps)}")
                break
    return "\r\n".join(lines).rstrip() + "\r\n"


def parse_edl(text: str, fps: float) -> Parsed:
    """CMX 3600 events -> items (V picture, A / A2 / AA sound, B / A/V / AA/V both, linked). Record times start where the
    first event's hour starts (01:00:00:00 in Resolve), so a timeline starting at 00:00:00:00 works too."""
    events, title, drop = [], "Imported EDL", False
    for raw in text.splitlines():
        line = raw.rstrip()
        if line.upper().startswith("TITLE:"):
            title = line.split(":", 1)[1].strip() or title
            continue
        if line.upper().startswith("FCM:"):
            drop = "NON" not in line.upper() and "DROP" in line.upper()
            continue
        m = _EVENT.match(line)
        if m:
            kind = m.group(4).replace(" ", "")
            events.append({"num": m.group(1), "reel": m.group(2), "chan": m.group(3).upper(), "kind": kind,
                           "dur": int(m.group(5) or 0), "s_in": frames_of(m.group(6), fps, drop),
                           "s_out": frames_of(m.group(7), fps, drop), "r_in": frames_of(m.group(8), fps, drop),
                           "r_out": frames_of(m.group(9), fps, drop), "name": "", "path": "", "to": ""})
            continue
        if not events:
            continue
        note = line.lstrip("* ").strip()
        up = note.upper()
        if up.startswith("FROM CLIP NAME:"):
            events[-1]["name"] = note.split(":", 1)[1].strip()
        elif up.startswith("TO CLIP NAME:"):
            events[-1]["to"] = note.split(":", 1)[1].strip()
        elif up.startswith("SOURCE FILE:"):
            events[-1]["path"] = note.split(":", 1)[1].strip()
    out = Parsed(title)
    if not events:
        raise EditError("There are no edit events in that EDL.")
    hour = 3600 * nominal(fps)
    base = min(e["r_in"] for e in events) // hour * hour
    # a dissolve pair: the zero-length first line names the clip going out; the D line is the one coming in
    real = []
    for e in events:
        if e["kind"] == "C" and e["r_out"] == e["r_in"]:
            continue
        if e["kind"] == "D" and e["to"]:
            e["name"] = e["to"]
        if not e["kind"].startswith(("C", "D")):
            out.skipped.append(f"event {e['num']}: a wipe or key (brought in as a cut)")
        if e["reel"].upper() in ("BL", "BLK", "BLACK"):
            out.skipped.append(f"event {e['num']}: black")
            continue
        real.append(e)
    for n, e in enumerate(real):
        frames = e["r_out"] - e["r_in"]
        if frames <= 0:
            continue
        start, s_in, dissolve = e["r_in"] - base, e["s_in"], 0
        if e["kind"] == "D" and e["dur"] and n:
            # CMX: the dissolve starts at r_in; PR7-VE's centred transition sits on a cut half way through it
            half = e["dur"] // 2
            prev = real[n - 1]
            for it in out.items:
                if it.group == f"e{n - 1}":
                    it.frames += half
            start, s_in, frames, dissolve = start + half, s_in + half, frames - half, e["dur"]
            if prev["r_out"] != e["r_in"]:
                dissolve = 0
        chan = e["chan"]
        group = f"e{n}"
        name = e["name"] or e["reel"]
        if chan in ("V", "B") or "V" in chan:
            out.items.append(Item("video", 1, start, s_in, frames, name, e["path"], dissolve, group))
        if chan == "B" or chan.startswith("A"):
            lanes = [2] if chan in ("A2",) else [1]
            for lane in lanes:
                out.items.append(Item("audio", lane, start, s_in, frames, name, e["path"], 0, group))
    return out


# ================================================================ FCPXML
def _t(frames: int, fps_frac: Fraction) -> str:
    sec = Fraction(frames) / fps_frac
    return f"{sec.numerator}s" if sec.denominator == 1 else f"{sec.numerator}/{sec.denominator}s"


def _sec(text: str | None) -> Fraction:
    if not text:
        return Fraction(0)
    text = text.strip().rstrip("s")
    if "/" in text:
        a, b = text.split("/", 1)
        return Fraction(int(a), int(b))
    return Fraction(text)


def file_url(path: str) -> str:
    windows = re.compile(r"^[A-Za-z]:[\\/]|^\\\\")
    if not windows.match(path) and not path.startswith("/"):
        path = os.path.abspath(path)     # on Windows a drive path (D:\\...), so it takes the branch below
    if windows.match(path):
        return "file:///" + quote(path.replace("\\", "/"), safe="/:")
    return "file://" + quote(path, safe="/")


def url_path(url: str) -> str:
    if not url:
        return ""
    if not url.startswith("file:"):
        return url
    u = urlparse(url)
    path = unquote(u.path)
    if u.netloc and u.netloc not in ("", "localhost"):
        return "\\\\" + u.netloc + path.replace("/", "\\")
    if re.match(r"^/[A-Za-z]:/", path):
        return ntpath.normpath(path[1:])
    return path


def export_fcpxml(p: Project, name: str) -> tuple[str, list[str]]:
    items, left = items_of(p)
    fps = Fraction(*p.fps)
    root = ET.Element("fcpxml", version="1.9")
    res = ET.SubElement(root, "resources")
    ET.SubElement(res, "format", id="r0", name=f"FFVideoFormat{p.height}p{nominal(p.rate)}",
                  frameDuration=_t(1, fps), width=str(p.width), height=str(p.height))
    assets: dict[str, str] = {}
    for it in items:
        if it.path in assets:
            continue
        m = next(m for m in p.media.values() if m.path == it.path and m.kind == "file")
        rid = f"r{len(assets) + 1}"
        assets[it.path] = rid
        a = ET.SubElement(res, "asset", id=rid, name=m.name, start="0s", duration=_t(max(1, m.frames), fps),
                          hasVideo="1" if m.video else "0", hasAudio="1" if m.audio else "0", format="r0")
        ET.SubElement(a, "media-rep", kind="original-media", src=file_url(m.path))
    lib = ET.SubElement(root, "library")
    ev = ET.SubElement(lib, "event", name="PR7-VE")
    proj = ET.SubElement(ev, "project", name=name)
    length = max([p.length] + [i.start + i.frames for i in items] + [1])
    seq = ET.SubElement(proj, "sequence", format="r0", duration=_t(length, fps), tcStart="0s", tcFormat="NDF")
    spine = ET.SubElement(seq, "spine")
    main = [i for i in items if i.kind == "video" and i.lane == 1]
    hosts = []                         # (start, frames, element, local start)
    at = 0
    for it in main:
        if it.start > at:
            g = ET.SubElement(spine, "gap", name="Gap", offset=_t(at, fps), start="0s", duration=_t(it.start - at, fps))
            hosts.append((at, it.start - at, g, 0))
        if it.dissolve:
            before = it.dissolve // 2
            ET.SubElement(spine, "transition", name="Cross Dissolve", offset=_t(it.start - before, fps),
                          duration=_t(it.dissolve, fps))
        e = ET.SubElement(spine, "asset-clip", ref=assets[it.path], name=it.name, offset=_t(it.start, fps),
                          start=_t(it.src_in, fps), duration=_t(it.frames, fps), srcEnable="video")
        hosts.append((it.start, it.frames, e, it.src_in))
        at = it.start + it.frames
    if at < length:
        g = ET.SubElement(spine, "gap", name="Gap", offset=_t(at, fps), start="0s", duration=_t(length - at, fps))
        hosts.append((at, length - at, g, 0))
    for it in items:
        if it.kind == "video" and it.lane == 1:
            continue
        lane = it.lane - 1 if it.kind == "video" else -it.lane
        host = next(h for h in hosts if h[0] <= it.start < h[0] + h[1])
        local = host[3] + (it.start - host[0])
        ET.SubElement(host[2], "asset-clip", ref=assets[it.path], name=it.name, lane=str(lane),
                      offset=_t(local, fps), start=_t(it.src_in, fps), duration=_t(it.frames, fps),
                      srcEnable="audio" if it.kind == "audio" else "video")
    ET.indent(root)
    text = '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n\n' + ET.tostring(root, encoding="unicode") + "\n"
    return text, left


def parse_fcpxml(text: str, fps: float) -> Parsed:
    try:
        root = ET.fromstring(text.encode("utf-8") if isinstance(text, str) else text)
    except ET.ParseError as e:
        raise EditError(f"That FCPXML can't be read ({e}).") from None
    if root.tag != "fcpxml":
        raise EditError("That isn't an FCPXML file.")
    assets = {}
    for a in root.iter("asset"):
        rep = a.find("media-rep")
        src = a.get("src") or (rep.get("src") if rep is not None else "")
        assets[a.get("id")] = {"name": a.get("name") or Path(url_path(src)).name, "path": url_path(src or ""),
                               "start": _sec(a.get("start")), "video": a.get("hasVideo", "0") == "1",
                               "audio": a.get("hasAudio", "0") == "1"}
    proj = root.find(".//project")
    seq = root.find(".//sequence")
    if seq is None or seq.find("spine") is None:
        raise EditError("That FCPXML has no timeline in it.")
    out = Parsed((proj.get("name") if proj is not None else None) or "Imported FCPXML")
    rate = Fraction(fps).limit_denominator(1001)

    def frames(sec: Fraction) -> int:
        return round(sec * rate)

    count = [0]

    def clip(e, abs_start: Fraction, lane: int):
        ref = e.get("ref")
        enable = e.get("srcEnable", "all")
        tag = e.tag
        if tag == "clip":                   # FCP's clip: its picture / sound are video / audio children
            inner = e.find("video") if e.find("video") is not None else e.find("asset-clip")
            if inner is None and e.find("audio") is not None:
                inner, enable = e.find("audio"), "audio"
            if inner is None:
                out.skipped.append(f"{e.get('name', 'a clip')}: nothing it plays could be read")
                return
            ref = inner.get("ref")
            if tag == "clip" and inner.tag == "video" and e.find("audio") is None:
                enable = "video"
        if tag in ("video", "audio"):
            enable = tag
        a = assets.get(ref)
        if a is None:
            out.skipped.append(f"{e.get('name', 'a clip')}: not a media file (a title or generator)")
            return
        src = _sec(e.get("start")) - a["start"]
        dur = frames(_sec(e.get("duration")))
        if dur <= 0:
            return
        count[0] += 1
        group = f"x{count[0]}"
        start = frames(abs_start)
        video = a["video"] and enable in ("all", "video") and lane >= 0
        audio = a["audio"] and (enable in ("all", "audio") or tag == "audio")
        if video:
            out.items.append(Item("video", lane + 1, start, frames(src), dur, a["name"], a["path"], 0, group))
        if audio:
            out.items.append(Item("audio", max(1, -lane) if lane < 0 else lane + 1, start, frames(src), dur,
                                  a["name"], a["path"], 0, group))

    def walk(container, base: Fraction, local0: Fraction, lane: int):
        """`base` = where the container's own time `local0` sits on the timeline."""
        pending = 0
        for e in container:
            off = _sec(e.get("offset"))
            here = base + (off - local0)
            tag = e.tag
            if tag == "transition":
                pending = frames(_sec(e.get("duration")))
                continue
            if tag in ("asset-clip", "clip", "video", "audio"):
                n = len(out.items)
                clip(e, here, int(e.get("lane", lane)) if container.tag != "spine" or lane else lane)
                if pending and len(out.items) > n and out.items[n].kind == "video":
                    out.items[n].dissolve = pending
                pending = 0
            elif tag == "gap":
                pending = 0
            elif tag in ("title", "ref-clip", "mc-clip", "sync-clip", "audition"):
                out.skipped.append(f"{e.get('name', tag)}: a {tag} (left out)")
            elif tag == "spine":                 # a connected storyline
                walk(e, here, _sec(e.get("offset")), int(e.get("lane", 1)))
                continue
            else:
                continue
            # connected clips hang off this one, timed in its own source time
            children = [c for c in e if c.get("lane") is not None or c.tag == "spine"]
            if children:
                own = _sec(e.get("start"))
                for c in children:
                    if c.tag == "spine":
                        walk(c, here + (_sec(c.get("offset")) - own), _sec(c.get("offset")), int(c.get("lane", 1)))
                    else:
                        clip(c, here + (_sec(c.get("offset")) - own), int(c.get("lane")))

    walk(seq.find("spine"), Fraction(0), Fraction(0), 0)
    if not out.items:
        raise EditError("There are no media clips in that FCPXML.")
    return out


# ================================================================ OpenTimelineIO
def _rt(frames, fps: float) -> dict:
    return {"OTIO_SCHEMA": "RationalTime.1", "rate": float(fps), "value": float(frames)}


def _range(start, frames, fps: float) -> dict:
    return {"OTIO_SCHEMA": "TimeRange.1", "start_time": _rt(start, fps), "duration": _rt(frames, fps)}


def _base(schema: str, name: str = "") -> dict:
    return {"OTIO_SCHEMA": schema, "metadata": {}, "name": name}


def export_otio(p: Project, name: str) -> tuple[str, list[str]]:
    """OpenTimelineIO JSON (Resolve 18.5's .otio): a Stack of Video then Audio tracks, each a run of Gap / Clip /
    Transition, clips pointing at their files by URL; the timeline starts at 01:00:00:00. A dissolve is centred on its
    cut (in_offset before it, out_offset after), as the EDL writes it."""
    import json
    items, left = items_of(p)
    fps = p.rate
    tracks = []
    for kind, label in (("video", "Video"), ("audio", "Audio")):
        n = len(p.video_tracks() if kind == "video" else p.audio_tracks())
        for lane in range(1, n + 1):
            kids, at = [], 0
            for it in sorted((i for i in items if i.kind == kind and i.lane == lane), key=lambda i: i.start):
                if it.start > at:
                    kids.append({**_base("Gap.1"), "source_range": _range(0, it.start - at, fps), "effects": [],
                                 "markers": [], "enabled": True})
                if it.dissolve and kids and kids[-1]["OTIO_SCHEMA"].startswith("Clip.") and it.start == at:
                    before = it.dissolve // 2
                    kids.append({**_base("Transition.1", "Cross Dissolve"), "transition_type": "SMPTE_Dissolve",
                                 "in_offset": _rt(before, fps), "out_offset": _rt(it.dissolve - before, fps)})
                ref = {**_base("ExternalReference.1"), "target_url": file_url(it.path), "available_range": None}
                kids.append({**_base("Clip.2", it.name), "source_range": _range(it.src_in, it.frames, fps),
                             "media_references": {"DEFAULT_MEDIA": ref}, "active_media_reference_key": "DEFAULT_MEDIA",
                             "effects": [], "markers": [], "enabled": True})
                at = it.start + it.frames
            tracks.append({**_base("Track.1", f"{label[0]}{lane}"), "kind": label, "children": kids,
                           "source_range": None, "effects": [], "markers": [], "enabled": True})
    doc = {**_base("Timeline.1", name), "global_start_time": _rt(START_HOURS * 3600 * nominal(fps), fps),
           "tracks": {**_base("Stack.1", "tracks"), "children": tracks, "source_range": None, "effects": [],
                      "markers": [], "enabled": True}}
    return json.dumps(doc, indent=4) + "\n", left


def _frames(rt, fps: float) -> int:
    """A RationalTime in this project's frames."""
    if not isinstance(rt, dict):
        return 0
    rate = float(rt.get("rate") or fps)
    return round(float(rt.get("value", 0)) * fps / rate)


def parse_otio(text: str, fps: float, name: str = "Timeline") -> Parsed:
    import json
    try:
        doc = json.loads(text)
    except ValueError:
        raise EditError("That isn't an OpenTimelineIO file.")
    if not isinstance(doc, dict) or not str(doc.get("OTIO_SCHEMA", "")).startswith("Timeline."):
        raise EditError("That OpenTimelineIO file holds no timeline.")
    out = Parsed(doc.get("name") or name)
    lanes = {"video": 0, "audio": 0}
    for track in (doc.get("tracks") or {}).get("children", []):
        if not str(track.get("OTIO_SCHEMA", "")).startswith("Track."):
            out.skipped.append(f"{track.get('name') or 'a stack'} (nested tracks)")
            continue
        kind = "audio" if str(track.get("kind", "")).lower() == "audio" else "video"
        lanes[kind] += 1
        at, dissolve = 0, 0
        for child in track.get("children", []):
            schema = str(child.get("OTIO_SCHEMA", ""))
            if schema.startswith("Transition."):
                dissolve = _frames(child.get("in_offset"), fps) + _frames(child.get("out_offset"), fps)
                continue
            rng = child.get("source_range") or {}
            frames = _frames(rng.get("duration"), fps)
            if schema.startswith("Clip.") and child.get("enabled", True):
                refs = child.get("media_references") or {}
                ref = refs.get(child.get("active_media_reference_key") or "DEFAULT_MEDIA") or \
                    child.get("media_reference") or {}
                path = url_path(ref.get("target_url", "")) if "ExternalReference" in str(ref.get("OTIO_SCHEMA")) else ""
                first = _frames((ref.get("available_range") or {}).get("start_time"), fps)
                nm = child.get("name") or (Path(path).name if path else "Clip")
                if frames > 0:
                    out.items.append(Item(kind, lanes[kind], at, _frames(rng.get("start_time"), fps) - first, frames,
                                          nm, path, dissolve=dissolve))
            elif schema.startswith("Clip."):
                out.skipped.append(f"{child.get('name') or 'a clip'} (switched off)")
            elif not schema.startswith("Gap."):
                out.skipped.append(f"{child.get('name') or schema} ({schema.split('.')[0]})")
            at += frames
            dissolve = 0
    return out


def parse(path, fps: float) -> Parsed:
    kind = kind_of(path)
    if kind is None:
        raise EditError("Import Timeline reads .edl, .fcpxml, .xml, .otio and .aaf files.")
    if kind == "aaf":
        from . import aafio
        return aafio.parse_aaf(path, fps)
    raw = Path(path).read_bytes()
    for enc in ("utf-8-sig", "cp1252"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if kind == "otio":
        return parse_otio(text, fps, Path(path).stem)
    if kind == "fcp7":
        return parse_fcp7(text, fps) if is_fcp7(text) else parse_fcpxml(text, fps)
    return parse_edl(text, fps) if kind == "edl" else parse_fcpxml(text, fps)


def export(p: Project, path, name: str) -> list[str]:
    """Write the open timeline; returns what was left out."""
    kind = kind_of(path)
    if kind is None:
        raise EditError("Export Timeline writes .edl, .fcpxml, .xml, .otio and .aaf files.")
    if kind == "aaf":
        from . import aafio
        return aafio.export_aaf(p, path, name)
    write = {"edl": export_edl, "fcpxml": export_fcpxml, "fcp7": export_fcp7, "otio": export_otio}[kind]
    text, left = write(p, name)
    target = Path(path)
    part = target.with_name(target.name + ".part")
    with open(part, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    os.replace(part, target)
    return left


# ================================================================ Final Cut Pro 7 XML (xmeml)
FCP7_VERSION = "5"


def _rate(parent, fps: float) -> None:
    r = ET.SubElement(parent, "rate")
    ET.SubElement(r, "timebase").text = str(nominal(fps))
    ET.SubElement(r, "ntsc").text = "TRUE" if abs(fps - round(fps)) > 0.001 else "FALSE"


def _sub(parent, tag: str, text) -> ET.Element:
    e = ET.SubElement(parent, tag)
    e.text = str(text)
    return e


def export_fcp7(p: Project, name: str) -> tuple[str, list[str]]:
    """Final Cut Pro 7 XML (xmeml version 5), which Resolve writes as .xml and Premiere Pro reads: a sequence of
    clipitems (start / end on the timeline, in / out in the file, out and end exclusive), each file written in full
    once and referred to by id after that, linked picture and sound joined by <link>, a dissolve as a centred
    Cross Dissolve transitionitem before its clip."""
    items, left = items_of(p)
    fps = p.rate
    length = max([p.length] + [i.start + i.frames for i in items] + [1])
    root = ET.Element("xmeml", version=FCP7_VERSION)
    seq = ET.SubElement(root, "sequence", id="sequence-1")
    _sub(seq, "name", name)
    _sub(seq, "duration", length)
    _rate(seq, fps)
    media = ET.SubElement(seq, "media")
    files: dict[str, str] = {}
    ids = {id(it): f"clipitem-{n}" for n, it in enumerate(items, 1)}
    groups: dict = {}
    for it in items:
        if it.group:
            groups.setdefault(it.group, []).append(it)
    for kind in ("video", "audio"):
        part = ET.SubElement(media, kind)
        if kind == "video":
            fmt = ET.SubElement(ET.SubElement(part, "format"), "samplecharacteristics")
            _rate(fmt, fps)
            _sub(fmt, "width", p.width)
            _sub(fmt, "height", p.height)
        lanes = max([i.lane for i in items if i.kind == kind] + [1])
        for lane in range(1, lanes + 1):
            track = ET.SubElement(part, "track")
            for it in sorted((i for i in items if i.kind == kind and i.lane == lane), key=lambda i: i.start):
                if it.dissolve:
                    before = it.dissolve // 2
                    tr = ET.SubElement(track, "transitionitem")
                    _sub(tr, "start", it.start - before)
                    _sub(tr, "end", it.start - before + it.dissolve)
                    _sub(tr, "alignment", "center")
                    _rate(tr, fps)
                    eff = ET.SubElement(tr, "effect")
                    _sub(eff, "name", "Cross Dissolve")
                    _sub(eff, "effectid", "Cross Dissolve")
                    _sub(eff, "effecttype", "transition")
                    _sub(eff, "mediatype", kind)
                c = ET.SubElement(track, "clipitem", id=ids[id(it)])
                m = next((m for m in p.media.values() if m.path == it.path and m.kind == "file"), None)
                total = max(it.src_in + it.frames, m.frames if m else 0)
                _sub(c, "name", it.name)
                _sub(c, "enabled", "TRUE")
                _sub(c, "duration", total)
                _rate(c, fps)
                _sub(c, "start", it.start)
                _sub(c, "end", it.start + it.frames)
                _sub(c, "in", it.src_in)
                _sub(c, "out", it.src_in + it.frames)
                if it.path in files:
                    ET.SubElement(c, "file", id=files[it.path])
                else:
                    files[it.path] = fid = f"file-{len(files) + 1}"
                    f = ET.SubElement(c, "file", id=fid)
                    _sub(f, "name", m.name if m else it.name)
                    _sub(f, "pathurl", file_url(it.path))
                    _rate(f, fps)
                    _sub(f, "duration", total)
                    fm = ET.SubElement(f, "media")
                    if m is None or m.video:
                        ET.SubElement(fm, "video")
                    if m is None or m.audio:
                        ET.SubElement(fm, "audio")
                for other in groups.get(it.group, []) if it.group else []:
                    if len(groups[it.group]) < 2:
                        break
                    ln = ET.SubElement(c, "link")
                    _sub(ln, "linkclipref", ids[id(other)])
                    _sub(ln, "mediatype", other.kind)
                    _sub(ln, "trackindex", other.lane)
    ET.indent(root)
    text = '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n' + ET.tostring(root, encoding="unicode") + "\n"
    return text, left


def _int(e, tag: str, default: int = -1) -> int:
    x = e.find(tag) if e is not None else None
    try:
        return int(round(float(x.text))) if x is not None and x.text else default
    except ValueError:
        return default


def is_fcp7(text: str) -> bool:
    return "<xmeml" in text[:2000]


def parse_fcp7(text: str, fps: float) -> Parsed:
    """Final Cut Pro 7 XML's first sequence: clipitems on each video / audio track (start / end -1 next to a
    transition take the transition's middle), files by id, <link>s into linked groups, transitions as dissolves.
    Generators, nested sequences and effects are reported as left out."""
    try:
        root = ET.fromstring(text.encode("utf-8") if isinstance(text, str) else text)
    except ET.ParseError as e:
        raise EditError(f"that file isn't readable XML: {e}")
    seq = root.find(".//sequence")
    if root.tag != "xmeml" or seq is None:
        raise EditError("that file has no Final Cut Pro 7 sequence")
    out = Parsed((seq.findtext("name") or "Timeline").strip() or "Timeline")
    files: dict[str, tuple[str, str]] = {}          # file id -> (name, path)
    for f in root.iter("file"):
        if f.get("id") and (f.find("pathurl") is not None or f.find("name") is not None):
            files[f.get("id")] = ((f.findtext("name") or "").strip(), url_path((f.findtext("pathurl") or "").strip()))
    by_id: dict[str, Item] = {}
    links: list[set] = []
    for kind in ("video", "audio"):
        part = seq.find(f"media/{kind}")
        if part is None:
            continue
        for lane, track in enumerate(part.findall("track"), 1):
            kids = list(track)
            for n, e in enumerate(kids):
                if e.tag != "clipitem":
                    continue
                f = e.find("file")
                if f is None or (f.get("id") not in files and f.find("pathurl") is None):
                    out.skipped.append(f"{(e.findtext('name') or 'a clip').strip()} ({kind} {lane}): not a file")
                    continue
                name, path = files.get(f.get("id"), ((e.findtext("name") or "").strip(), ""))
                start, end = _int(e, "start"), _int(e, "end")
                src_in, src_out = _int(e, "in", 0), _int(e, "out", 0)
                before = kids[n - 1] if n and kids[n - 1].tag == "transitionitem" else None
                after = kids[n + 1] if n + 1 < len(kids) and kids[n + 1].tag == "transitionitem" else None
                dissolve = 0
                if before is not None:
                    a, b = _int(before, "start"), _int(before, "end")
                    dissolve = max(0, b - a)
                    if start < 0:
                        start = (a + b) // 2
                if end < 0 and after is not None:
                    end = (_int(after, "start") + _int(after, "end")) // 2
                if end < 0:
                    end = start + (src_out - src_in)
                frames = min(end - start, src_out - src_in) if src_out > src_in else end - start
                if start < 0 or frames < 1:
                    out.skipped.append(f"{name or 'a clip'} ({kind} {lane}): no place on the timeline")
                    continue
                it = Item(kind, lane, start, src_in, frames, name or Path(path).name, path, dissolve=dissolve)
                out.items.append(it)
                if e.get("id"):
                    by_id[e.get("id")] = it
                    refs = {e.get("id")} | {(ln.findtext("linkclipref") or "").strip() for ln in e.findall("link")}
                    refs.discard("")
                    if len(refs) > 1:
                        links.append(refs)
    joined: list[set] = []
    for refs in links:
        hit = [g for g in joined if g & refs]
        for g in hit:
            joined.remove(g)
            refs |= g
        joined.append(refs)
    for n, refs in enumerate(joined):
        for r in refs:
            if r in by_id:
                by_id[r].group = f"x{n}"
    if not out.items:
        raise EditError("that Final Cut Pro 7 sequence has no clips PR7-VE can bring in")
    return out


# ================================================================ items -> a new timeline
def _pair(items: list[Item]) -> None:
    """Picture and sound written as separate clips (FCPXML's srcEnable) of the same cut of the same file are one
    linked clip again."""
    count: dict = {}
    for i in items:
        count[i.group] = count.get(i.group, 0) + 1
    alone = {}
    for i in items:
        if i.group is not None and count[i.group] > 1:
            continue
        key = (i.path, i.name, i.start, i.src_in, i.frames)
        other = alone.get((key, "audio" if i.kind == "video" else "video"))
        if other is not None:
            i.group = other.group = other.group or f"p{id(other)}"
            alone.pop((key, other.kind))
        else:
            alone[(key, i.kind)] = i



def build(p: Project, parsed: Parsed, media_for, at: int = 0) -> tuple[str, list[str]]:
    """A new timeline named after the file holding the items, opened. `media_for(name, path)` gives a media id for a
    file (imported when found) or None: then an offline media stands in (Relink Media finds it later). Returns the
    timeline's id and the names that came in offline."""
    from . import timelines
    names = {m.name for m in p.media.values()}
    name, n = parsed.name, 2
    while name in names:
        name, n = f"{parsed.name} {n}", n + 1
    ids: dict[tuple, str] = {}
    offline: list[str] = []
    need: dict[tuple, Item] = {}
    for it in parsed.items:
        key = (it.path or "", it.name)
        if key not in ids:
            mid = media_for(it.name, it.path)
            if mid is None:
                need[key] = it
                ids[key] = ""
            else:
                ids[key] = mid
    for key, it in need.items():
        uses = [i for i in parsed.items if (i.path or "", i.name) == key]
        mid = p.new_id("m")
        p.media[mid] = Media(mid, it.path or it.name, it.name, max(i.src_out for i in uses) + 1,
                             p.width, p.height, video=any(i.kind == "video" for i in uses),
                             audio=any(i.kind == "audio" for i in uses))
        ids[key] = mid
        offline.append(it.name)
    tid = timelines.new(p, name, at)
    for kind in ("video", "audio"):
        want = max([i.lane for i in parsed.items if i.kind == kind] + [1])
        while len([t for t in p.tracks if t.kind == kind]) < want:
            p.add_track(kind)
    _pair(parsed.items)
    links: dict[str, str] = {}
    placed = []
    for it in sorted(parsed.items, key=lambda i: (i.kind != "video", i.lane, i.start)):
        mid = ids[(it.path or "", it.name)]
        m = p.media[mid]
        if it.src_in < 0 or (not m.still and it.src_out >= m.frames):
            m_frames = m.frames
            if it.src_in < 0 or it.src_in >= m_frames:
                parsed.skipped.append(f"{it.name} at {it.start}: outside the file")
                continue
            it.frames = m_frames - it.src_in
        tracks = p.video_tracks() if it.kind == "video" else p.audio_tracks()
        t = tracks[it.lane - 1]
        made = p.place(mid, t.id if it.kind == "video" else None, t.id if it.kind == "audio" else None,
                       it.start, it.src_in, it.src_out)
        c = made[0]
        if it.group and (m.video and m.audio):
            c.link = links.setdefault(it.group, p.new_id("l"))
        placed.append((c, it))
    for c, it in placed:
        if it.dissolve:
            try:
                p.set_transition(c.id, it.dissolve)
            except EditError:
                pass
    for c in [c for c, _ in placed]:            # a lone half of a pair isn't linked
        if c.link and sum(1 for x, _ in placed if x.link == c.link) < 2:
            c.link = None
    return tid, offline
