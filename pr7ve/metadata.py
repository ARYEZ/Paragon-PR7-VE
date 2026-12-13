"""Clip metadata (Resolve's Metadata panel, "Shot & Scene"), no Qt, no MLT.

`Media.meta` = {field: value} for the FIELDS below; an empty field isn't stored, so old projects need nothing.
Keywords are kept as one "a, b, c" string (trimmed, each once whatever its case), Good Take as True. Metadata lives on
the media (as in Resolve), so every clip of it on any timeline shares it; titles and captions have none.
"""
from __future__ import annotations

from .project import EditError, Media, Project

TEXT = ("description", "scene", "shot", "take", "angle", "camera", "keywords", "comments")
FIELDS = {"description": "Description", "scene": "Scene", "shot": "Shot", "take": "Take", "angle": "Angle",
          "camera": "Camera", "keywords": "Keywords", "comments": "Comments", "good_take": "Good Take"}
NO_META = ("title", "subtitle")


def keywords(text: str) -> list[str]:
    """'Beach, sunset ,beach' -> ['Beach', 'sunset']: split on commas, trimmed, the first spelling of each kept."""
    out, seen = [], set()
    for k in str(text).split(","):
        k = k.strip()
        if k and k.casefold() not in seen:
            seen.add(k.casefold())
            out.append(k)
    return out


def get(m: Media, key: str):
    if key == "good_take":
        return bool(m.meta.get("good_take"))
    return m.meta.get(key, "")


def common(ms: list[Media]) -> dict:
    """What several media share, for the editor: a field differing between them is None (shown as 'mixed')."""
    out = {}
    for key in FIELDS:
        vals = {get(m, key) for m in ms}
        out[key] = vals.pop() if len(vals) == 1 else None
    return out


def set_values(p: Project, ids, values: dict) -> int:
    """Write `values` ({field: value}; None = leave each media's own) onto the media `ids`; returns how many changed."""
    unknown = [k for k in values if k not in FIELDS]
    if unknown:
        raise EditError(f"no metadata field called {unknown[0]}")
    ms = [p.media[i] for i in ids if i in p.media]
    if not ms:
        raise EditError("Choose clips in the media pool first.")
    if any(m.kind in NO_META for m in ms):
        raise EditError("Titles and captions have no clip metadata.")
    changed = 0
    for m in ms:
        meta = dict(m.meta)
        for key, value in values.items():
            if value is None:
                continue
            if key == "good_take":
                value = bool(value)
            elif key == "keywords":
                value = ", ".join(keywords(value))
            else:
                value = str(value).strip()
            if value:
                meta[key] = value
            else:
                meta.pop(key, None)
        if meta != m.meta:
            m.meta = meta
            changed += 1
    return changed


def describe(m: Media) -> str:
    """One line per filled field, for the pool's tooltip."""
    return "\n".join(f"{FIELDS[k]}: {'yes' if k == 'good_take' else m.meta[k]}" for k in FIELDS if m.meta.get(k))
