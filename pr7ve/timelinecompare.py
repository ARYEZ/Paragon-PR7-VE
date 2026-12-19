"""Resolve's Compare with Current Timeline (no Qt, no MLT).

Two timelines of the project are compared lane by lane (V1 with V1, A2 with A2, ST1 with ST1: the n-th track of each
kind). A clip on the same lane at the same place showing the same media and the same frames is the same clip; when
its settings (grade, effects, transform ...) differ it is "changed". A clip of the current timeline with no such twin
is "changed" when the other timeline has the same media overlapping it on that lane (trimmed, slipped or moved a
little), else "added"; what is left on the other timeline is "removed". `differences` lists them in time order and
`mark` puts one timeline marker on each (Resolve shows the differences as markers on the current timeline).
"""
from __future__ import annotations

import json

from . import markers
from .project import EditError, Project
from . import timelines

KINDS = ("added", "removed", "changed")
COLORS = {"added": "orange", "removed": "red", "changed": "pink"}     # markers.COLORS names
LETTER = {"video": "V", "audio": "A", "subtitle": "ST"}
LEFT_OUT = ("id", "link", "start")                                     # not settings: where a clip is, not what


def tracks_of(p: Project, mid: str) -> list[dict]:
    """A timeline's tracks as stored: the open one from the editor (inside compound clips: its outer tracks)."""
    timelines._check(p, mid)
    if mid == p.timeline:
        return timelines._outer(p)[0]
    return p.compounds[mid]["tracks"]


def lanes(tracks: list[dict]) -> dict[str, list[dict]]:
    """{"V1": clips, "A1": clips, "ST1": clips ...} by each kind's order of tracks."""
    out, count = {}, {}
    for t in tracks:
        count[t["kind"]] = count.get(t["kind"], 0) + 1
        out[f"{LETTER.get(t['kind'], '?')}{count[t['kind']]}"] = sorted(t["clips"], key=lambda c: c["start"])
    return out


def _settings(c: dict) -> str:
    return json.dumps({k: v for k, v in c.items() if k not in LEFT_OUT}, sort_keys=True, default=str)


def _place(c: dict) -> tuple:
    return c["start"], c["media"], c["src_in"], c["src_out"]


def _end(c: dict) -> int:
    return c["start"] + c["src_out"] - c["src_in"] + 1


def _name(p: Project, c: dict) -> str:
    text = (c.get("props") or {}).get("text")
    if isinstance(text, str) and text.strip():
        return text.strip().splitlines()[0][:40]
    m = p.media.get(c["media"])
    return m.name if m else c["media"]


def differences(p: Project, other: str, current: str | None = None) -> list[dict]:
    """[{frame, lane, kind (KINDS), name, detail}] in time order (then lane): how `current` (the open timeline when
    None) differs from `other`. Frames are the current timeline's; a removed clip is shown where it was."""
    current = current or p.timeline
    if other == current:
        raise EditError("choose another timeline to compare with")
    mine, theirs = lanes(tracks_of(p, current)), lanes(tracks_of(p, other))
    out = []
    for lane in list(mine) + [k for k in theirs if k not in mine]:
        a, b = list(mine.get(lane, [])), list(theirs.get(lane, []))
        for c in list(a):                                  # the same clip in the same place
            twin = next((d for d in b if _place(d) == _place(c)), None)
            if twin is None:
                continue
            a.remove(c)
            b.remove(twin)
            if _settings(c) != _settings(twin):
                out.append({"frame": c["start"], "lane": lane, "kind": "changed", "name": _name(p, c),
                            "detail": "settings changed"})
        for c in a:                                        # moved / trimmed: the same media overlapping
            twin = next((d for d in b if d["media"] == c["media"] and d["start"] < _end(c) and c["start"] < _end(d)),
                        None)
            if twin is None:
                out.append({"frame": c["start"], "lane": lane, "kind": "added", "name": _name(p, c),
                            "detail": f"{c['src_out'] - c['src_in'] + 1} frames"})
                continue
            b.remove(twin)
            what = []
            if c["start"] != twin["start"]:
                what.append(f"moved {c['start'] - twin['start']:+d}")
            if c["src_in"] != twin["src_in"] and c["src_out"] - c["src_in"] == twin["src_out"] - twin["src_in"]:
                what.append("slipped")
            if c["src_out"] - c["src_in"] != twin["src_out"] - twin["src_in"]:
                what.append(f"length {twin['src_out'] - twin['src_in'] + 1} -> {c['src_out'] - c['src_in'] + 1}")
            out.append({"frame": c["start"], "lane": lane, "kind": "changed", "name": _name(p, c),
                        "detail": ", ".join(what) or "trimmed"})
        for d in b:
            out.append({"frame": d["start"], "lane": lane, "kind": "removed", "name": _name(p, d),
                        "detail": f"{d['src_out'] - d['src_in'] + 1} frames"})
    order = {k: i for i, k in enumerate(list(mine) + list(theirs))}
    return sorted(out, key=lambda x: (x["frame"], order.get(x["lane"], 0), KINDS.index(x["kind"])))


def summary(diffs: list[dict]) -> str:
    if not diffs:
        return "The timelines match"
    n = {k: sum(1 for d in diffs if d["kind"] == k) for k in KINDS}
    return ", ".join(f"{n[k]} {k}" for k in KINDS if n[k])


def mark(p: Project, diffs: list[dict], other_name: str) -> int:
    """One marker per frame with differences on the open timeline (`p.markers`), coloured by the first kind there
    (removed red, added orange, changed pink), named after it and noting every difference at that frame; frames
    that already hold a marker are left alone. Returns how many markers were added."""
    by_frame: dict[int, list[dict]] = {}
    for d in diffs:
        by_frame.setdefault(d["frame"], []).append(d)
    added = 0
    for frame, ds in sorted(by_frame.items()):
        if frame in p.markers:
            continue
        first = sorted(ds, key=lambda d: ("removed", "added", "changed").index(d["kind"]))[0]
        note = "\n".join(f"{d['lane']} {d['kind'].upper()}: {d['name']} ({d['detail']})" for d in ds)
        markers.add(p, frame, name=f"{first['kind'].upper()} vs {other_name}", note=note,
                    color=COLORS[first["kind"]])
        added += 1
    return added
