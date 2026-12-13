"""Local grade versions (Resolve's COLOR page "Local Versions"), no Qt, no MLT.

A clip can keep several grades and show one at a time. `props["versions"]` = [{"name", "grade"}] and
`props["version"]` = the one shown; the shown version's grade is the clip's live grade (its GRADE props, window,
qualifier and nodes), so everything else (build, copy / paste, Undo) works unchanged. The stored "grade" of the shown
version is refreshed whenever the user switches away. No versions stored = one implicit "Version 1".
Every function returns the props to set (`Project.set_props`), so each change is one Undo step.
"""
from __future__ import annotations

import copy

from . import nodes
from .project import EditError


def listing(clip) -> list[dict]:
    """The versions, with the shown one's grade read live from the clip."""
    vs = copy.deepcopy(clip.props.get("versions") or [{"name": "Version 1", "grade": None}])
    vs[current(clip)]["grade"] = nodes.grade_props(clip)
    return vs


def current(clip) -> int:
    n = len(clip.props.get("versions") or [None])
    return max(0, min(int(clip.props.get("version", 0) or 0), n - 1))


def names(clip) -> list[str]:
    return [v["name"] for v in listing(clip)]


def _free(vs, base: str = "Version") -> str:
    taken = {v["name"].casefold() for v in vs}
    n = len(vs) + 1
    while f"{base} {n}".casefold() in taken:
        n += 1
    return f"{base} {n}"


def create(clip, copy_grade: bool = True) -> dict:
    """A new version after the others, shown at once: a copy of the shown grade (or a clean grade)."""
    vs = listing(clip)
    grade = copy.deepcopy(vs[current(clip)]["grade"]) if copy_grade else nodes.reset_props()
    vs.append({"name": _free(vs), "grade": grade})
    return {"versions": vs, "version": len(vs) - 1, **grade}


def switch(clip, index: int) -> dict:
    vs = listing(clip)
    if not 0 <= index < len(vs):
        raise EditError("There's no such version.")
    return {"versions": vs, "version": index, **copy.deepcopy(vs[index]["grade"])}


def step(clip, by: int) -> dict:
    n = len(listing(clip))
    return switch(clip, (current(clip) + by) % n)


def rename(clip, index: int, name: str) -> dict:
    vs = listing(clip)
    name = str(name).strip()
    if not name:
        raise EditError("A version needs a name.")
    if any(v["name"].casefold() == name.casefold() for i, v in enumerate(vs) if i != index):
        raise EditError(f"There's a version called {name} already.")
    vs[index]["name"] = name
    return {"versions": vs, "version": current(clip)}


def delete(clip, index: int) -> dict:
    """Removes a version; the last one stays. Deleting the shown one shows its neighbour."""
    vs = listing(clip)
    if len(vs) <= 1:
        raise EditError("A clip keeps one version at least.")
    if not 0 <= index < len(vs):
        raise EditError("There's no such version.")
    shown = current(clip)
    del vs[index]
    if index == shown:
        shown = min(index, len(vs) - 1)
        return {"versions": vs, "version": shown, **copy.deepcopy(vs[shown]["grade"])}
    return {"versions": vs, "version": shown - (index < shown)}
