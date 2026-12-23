"""Fairlight's ADR (no Qt, no MLT): automated dialogue replacement. A cue list of lines to re-record (timeline In /
Out, character, the line), takes recorded against each cue, star ratings, and which take plays.

`project.adr` = [{"id", "timeline", "start", "end", "character", "line", "takes": [{"media", "stars"}], "chosen"}];
start / end are timeline frames (end = the first frame after the line), `timeline` the timeline the cue belongs to
(each timeline shows its own cues). Recording a take is the window's: In / Out set to the cue (punch-in), then
`add_take` with the take's media. `use_take` puts a take on a track in the cue's place (an overwrite edit, one Undo
step), as choosing a take in Fairlight's take list does. CSV in and out with Fairlight's columns: Cue In, Cue Out,
Character, Dialogue (timecodes shown with the timeline's starting timecode)."""
from __future__ import annotations

import csv
import io

from . import starttc, timelines
from .project import EditError, Project

STARS = 5
HEADER = ["Cue In", "Cue Out", "Character", "Dialogue"]


def _tl(p: Project) -> str:
    return timelines.current(p).id


def cues(p: Project) -> list[dict]:
    """The open timeline's cues, in timeline order."""
    return sorted((c for c in p.adr if c.get("timeline") == _tl(p)), key=lambda c: (c["start"], c["end"]))


def find(p: Project, cue_id: str) -> dict:
    for c in p.adr:
        if c["id"] == cue_id:
            return c
    raise EditError("That cue isn't in the cue list any more.")


def _check(start: int, end: int) -> tuple[int, int]:
    start, end = int(start), int(end)
    if start < 0 or end <= start:
        raise EditError("A cue's Out must come after its In.")
    return start, end


def add_cue(p: Project, start: int, end: int, character: str = "", line: str = "") -> str:
    start, end = _check(start, end)
    cid = p.new_id("adr")
    p.adr.append({"id": cid, "timeline": _tl(p), "start": start, "end": end, "character": str(character).strip(),
                  "line": str(line).strip(), "takes": [], "chosen": -1})
    return cid


def edit_cue(p: Project, cue_id: str, start: int | None = None, end: int | None = None,
             character: str | None = None, line: str | None = None) -> None:
    c = find(p, cue_id)
    s, e = _check(c["start"] if start is None else start, c["end"] if end is None else end)
    c["start"], c["end"] = s, e
    if character is not None:
        c["character"] = str(character).strip()
    if line is not None:
        c["line"] = str(line).strip()


def delete_cue(p: Project, cue_id: str) -> None:
    """The cue goes; its takes stay in the media pool (and on the timeline where they were used)."""
    c = find(p, cue_id)
    p.adr.remove(c)


def add_take(p: Project, cue_id: str, media_id: str) -> int:
    c = find(p, cue_id)
    if media_id not in p.media:
        raise EditError("That take isn't in the media pool.")
    c["takes"].append({"media": media_id, "stars": 0})
    c["chosen"] = len(c["takes"]) - 1
    return c["chosen"]


def rate(p: Project, cue_id: str, index: int, stars: int) -> None:
    c = find(p, cue_id)
    if not 0 <= index < len(c["takes"]):
        raise EditError("That take isn't in the cue's list.")
    c["takes"][index]["stars"] = max(0, min(STARS, int(stars)))


def best(c: dict) -> int:
    """The highest-rated take (the latest among equals), -1 with none."""
    if not c["takes"]:
        return -1
    return max(range(len(c["takes"])), key=lambda i: (c["takes"][i]["stars"], i))


def use_take(p: Project, cue_id: str, index: int, track_id: str):
    """The take on `track_id` from the cue's In, no longer than the cue (an overwrite edit)."""
    c = find(p, cue_id)
    if not 0 <= index < len(c["takes"]):
        raise EditError("That take isn't in the cue's list.")
    mid = c["takes"][index]["media"]
    m = p.media.get(mid)
    if m is None:
        raise EditError("That take's file isn't in the media pool any more.")
    try:
        t = p.track(track_id)
    except KeyError:
        t = None
    if t is None or t.kind != "audio":
        raise EditError("Choose an audio track for the take.")
    if t.locked:
        raise EditError(f"{t.name} is locked.")
    last = min(m.frames, c["end"] - c["start"]) - 1
    if last < 0:
        raise EditError("That take is empty.")
    c["chosen"] = index
    return p.place(mid, None, track_id, c["start"], 0, last)


def parse_csv(p: Project, text: str) -> list[tuple[int, int, str, str]]:
    """Cue In, Cue Out, Character, Dialogue rows (a header row is skipped; In / Out as shown timecodes)."""
    rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))
    out = []
    for i, row in enumerate(rows):
        if not row or not any(x.strip() for x in row):
            continue
        if i == 0 and row[0].strip().lower() in ("cue in", "in", "start", "timecode in"):
            continue
        if len(row) < 2:
            raise EditError(f"Line {i + 1} of the cue list has no Cue Out.")
        try:
            start = starttc.frames_of(row[0], p.rate) - p.start_tc
            end = starttc.frames_of(row[1], p.rate) - p.start_tc
        except EditError as e:
            raise EditError(f"Line {i + 1} of the cue list: {e}") from None
        _check(start, end)
        out.append((start, end, row[2] if len(row) > 2 else "", row[3] if len(row) > 3 else ""))
    if not out:
        raise EditError("There are no cues in that file.")
    return out


def import_csv(p: Project, text: str) -> int:
    rows = parse_csv(p, text)
    for start, end, who, line in rows:
        add_cue(p, start, end, who, line)
    return len(rows)


def export_csv(p: Project) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(HEADER)
    for c in cues(p):
        w.writerow([starttc.at(p, c["start"]), starttc.at(p, c["end"]), c["character"], c["line"]])
    return buf.getvalue()
