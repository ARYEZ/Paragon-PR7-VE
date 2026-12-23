"""Smart bins (Resolve's), no Qt, no MLT.

A smart bin holds no media of its own: it shows the media pool's items that match its rules, at the moment you look.
`project.smart_bins` = [{"name", "match": "all" | "any", "rules": [{"field", "op", "value"}, ...]}], saved with the
project and part of Undo. A media item can be in a bin and any number of smart bins.

Fields (`FIELDS`): name and extension (text: contains, does not contain, is, starts with, ends with; any case), type
(video, audio, still, compound clip, timeline), usage (used / unused: in any timeline or compound clip, nested ones
too), duration (seconds: greater / less than), bin (is / is not), proxy (linked / none); the clip metadata's keywords
(has / lacks a keyword), scene, shot, take, comments, description (text) and good take (yes / no).
"""
from __future__ import annotations

from pathlib import Path

from . import metadata
from .project import EditError, Media, Project

TEXT_OPS = {"contains": "contains", "not_contains": "does not contain", "is": "is", "starts": "starts with",
            "ends": "ends with"}
IS_OPS = {"is": "is", "is_not": "is not"}
TYPES = {"video": "video", "audio": "audio", "still": "still", "compound": "compound clip", "timeline": "timeline",
         "multicam": "multicam clip", "subclip": "subclip"}
# field -> (label, ops {key: label}, choices {key: label} or None for typed values, kind of typed value)
FIELDS = {
    "name": ("Name", TEXT_OPS, None, "text"),
    "extension": ("Extension", TEXT_OPS, None, "text"),
    "type": ("Type", IS_OPS, TYPES, None),
    "usage": ("Usage", {"is": "is"}, {"used": "used in a timeline", "unused": "not used"}, None),
    "duration": ("Duration", {"greater": "longer than", "less": "shorter than"}, None, "seconds"),
    "bin": ("Bin", IS_OPS, None, "text"),
    "proxy": ("Proxy", {"is": "is"}, {"linked": "linked", "none": "none"}, None),
    # clip metadata (metadata.py)
    "keywords": ("Keywords", {"has": "has keyword", "lacks": "lacks keyword"}, None, "text"),
    "scene": ("Scene", TEXT_OPS, None, "text"),
    "shot": ("Shot", TEXT_OPS, None, "text"),
    "take": ("Take", TEXT_OPS, None, "text"),
    "comments": ("Comments", TEXT_OPS, None, "text"),
    "description": ("Description", TEXT_OPS, None, "text"),
    "good_take": ("Good Take", {"is": "is"}, {"yes": "yes", "no": "no"}, None),
    "audio_class": ("Audio Type", IS_OPS, {"dialogue": "dialogue", "music": "music", "effects": "effects",
                                           "none": "not classified"}, None),
    "color": ("Clip Color", IS_OPS, {**{c: c for c in ("pink", "rose", "red", "orange", "amber", "peach", "pearl",
                                                       "onyx")}, "none": "none"}, None),
}


def kind_of(m: Media) -> str:
    if m.kind in ("compound", "timeline", "multicam", "subclip"):
        return m.kind
    if m.still:
        return "still"
    return "video" if m.video else "audio"


def used(p: Project) -> set[str]:
    """Media used anywhere: the open timeline, the ones waiting (other timelines, compound insides, the stack)."""
    out = {c.media for t in p.tracks for c in t.clips}
    for d in list(p.compounds.values()) + p.stack:
        for t in d["tracks"]:
            out.update(c["media"] for c in t["clips"])
    return out


def _text(value: str, have: str, op: str) -> bool:
    a, b = have.casefold(), str(value).casefold()
    return {"contains": b in a, "not_contains": b not in a, "is": a == b, "starts": a.startswith(b),
            "ends": a.endswith(b)}[op]


def rule_matches(p: Project, m: Media, rule: dict, in_use: set) -> bool:
    field, op, value = rule["field"], rule["op"], rule["value"]
    if field == "name":
        return _text(value, m.name, op)
    if field == "extension":
        return _text(str(value).lstrip("."), Path(m.path).suffix.lstrip(".") if m.path else "", op)
    if field == "type":
        return (kind_of(m) == value) == (op == "is")
    if field == "usage":
        return (m.id in in_use) == (value == "used")
    if field == "duration":
        if m.still:
            return False                                       # a picture has no length of its own
        seconds = m.frames / p.rate
        return seconds > float(value) if op == "greater" else seconds < float(value)
    if field == "bin":
        return (m.bin.casefold() == str(value).casefold()) == (op == "is")
    if field == "proxy":
        return bool(m.proxy) == (value == "linked")
    if field == "keywords":
        have = {k.casefold() for k in metadata.keywords(m.meta.get("keywords", ""))}
        return (str(value).casefold() in have) == (op == "has")
    if field == "good_take":
        return bool(m.meta.get("good_take")) == (value == "yes")
    if field == "color":
        return ((m.color or "none") == value) == (op == "is")
    if field == "audio_class":
        return ((m.meta.get("audio_class") or "none") == value) == (op == "is")
    if field in metadata.TEXT:
        return _text(value, m.meta.get(field, ""), op)
    return False


def find(p: Project, name: str) -> dict | None:
    return next((s for s in p.smart_bins if s["name"] == name), None)


def items(p: Project, sb: dict) -> list[Media]:
    """The pool's items the smart bin shows, in the pool's order."""
    in_use = used(p) if any(r["field"] == "usage" for r in sb["rules"]) else set()
    test = all if sb.get("match", "all") == "all" else any
    return [m for m in p.pool_items() if test(rule_matches(p, m, r, in_use) for r in sb["rules"])]


def check(p: Project, sb: dict, old: str | None = None) -> dict:
    """A smart bin as kept (name trimmed, values as their kind wants), or EditError saying what's wrong."""
    name = str(sb.get("name", "")).strip()
    if not name:
        raise EditError("a smart bin needs a name")
    taken = {b.casefold() for b in p.bins} | {s["name"].casefold() for s in p.smart_bins if s["name"] != old}
    if name.casefold() in taken:
        raise EditError(f"there is a bin called {name} already")
    match = sb.get("match", "all")
    if match not in ("all", "any"):
        raise EditError("a smart bin matches all or any of its rules")
    rules = []
    for r in sb.get("rules", []):
        field, op, value = r.get("field"), r.get("op"), r.get("value")
        if field not in FIELDS:
            raise EditError(f"no rule field called {field}")
        label, ops, choices, kind = FIELDS[field]
        if op not in ops:
            raise EditError(f"{label} can't be '{op}'")
        if choices is not None:
            if value not in choices:
                raise EditError(f"{label} can't be '{value}'")
        elif kind == "seconds":
            try:
                value = float(str(value).replace(",", "."))
            except ValueError:
                raise EditError(f"{label}: '{value}' isn't a number of seconds") from None
            if value < 0:
                raise EditError(f"{label} can't be less than nothing")
        else:
            value = str(value).strip()
            if not value:
                raise EditError(f"{label}: type what to look for")
        rules.append({"field": field, "op": op, "value": value})
    if not rules:
        raise EditError("a smart bin needs one rule at least")
    return {"name": name, "match": match, "rules": rules}


def add(p: Project, sb: dict) -> dict:
    sb = check(p, sb)
    p.smart_bins.append(sb)
    return sb


def change(p: Project, old: str, sb: dict) -> dict:
    i = next((n for n, s in enumerate(p.smart_bins) if s["name"] == old), None)
    if i is None:
        raise EditError(f"no smart bin called {old}")
    sb = check(p, sb, old)
    p.smart_bins[i] = sb
    return sb


def remove(p: Project, name: str) -> None:
    if find(p, name) is None:
        raise EditError(f"no smart bin called {name}")
    p.smart_bins = [s for s in p.smart_bins if s["name"] != name]


def describe(sb: dict) -> str:
    """One line for a tooltip: "Type is video and Usage is not used"."""
    parts = []
    for r in sb["rules"]:
        label, ops, choices, kind = FIELDS[r["field"]]
        value = choices[r["value"]] if choices else (f"{r['value']:g} s" if kind == "seconds" else f"'{r['value']}'")
        parts.append(f"{label} {ops[r['op']]} {value}")
    return f" {'and' if sb.get('match', 'all') == 'all' else 'or'} ".join(parts)
