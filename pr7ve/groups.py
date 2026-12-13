"""Resolve's colour groups (COLOR page, no Qt, no MLT): clips that share a Pre-Clip grade (before each clip's own) and
a Post-Clip grade (after it), so a scene can be balanced once and given one look while each shot keeps its own fix.

`project.groups` = {id: {"name", "pre": props, "post": props}} (props shaped like a clip's grade: GRADE keys, window,
nodes ...; edited through `Project.group_clip`'s stand-in like the timeline grade); a clip's `props["group"]` = its
group's id. Only video clips join; a group with no clips left is kept (Resolve keeps empty groups) until deleted."""
from __future__ import annotations

from .project import EditError, Project


def _video_clips(p: Project, ids):
    out = []
    for cid in ids:
        try:
            t, c = p.find(cid)
        except KeyError:
            continue
        if t.kind == "video" and not p.is_adjustment(c) and t in p.tracks:
            out.append((t, c))
    if not out:
        raise EditError("Choose video clips for the group.")
    return out


def _check_name(p: Project, name: str, but: str | None = None) -> str:
    name = (name or "").strip()
    if not name:
        raise EditError("Give the group a name.")
    if any(g["name"].casefold() == name.casefold() for gid, g in p.groups.items() if gid != but):
        raise EditError(f"There's a group called {name} already.")
    return name


def new_id(p: Project) -> str:
    n = 1
    while f"g{n}" in p.groups:
        n += 1
    return f"g{n}"


def suggest(p: Project) -> str:
    n = 1
    while any(g["name"] == f"Group {n}" for g in p.groups.values()):
        n += 1
    return f"Group {n}"


def create(p: Project, name: str, clip_ids) -> str:
    """A new group holding the clips (taken out of any group they were in); returns its id."""
    name = _check_name(p, name)
    found = _video_clips(p, clip_ids)
    for t, _c in found:
        p._writable(t)
    gid = new_id(p)
    p.groups[gid] = {"name": name, "pre": {}, "post": {}}
    for _t, c in found:
        c.props["group"] = gid
    return gid


def assign(p: Project, group_id: str, clip_ids) -> int:
    """Add Into Current Group: the clips join `group_id`; returns how many joined."""
    if group_id not in p.groups:
        raise EditError("That group is gone.")
    found = _video_clips(p, clip_ids)
    for t, _c in found:
        p._writable(t)
    for _t, c in found:
        c.props["group"] = group_id
    return len(found)


def remove(p: Project, clip_ids) -> int:
    """Remove From Group: the clips leave their groups (the groups stay)."""
    done = 0
    for cid in clip_ids:
        try:
            t, c = p.find(cid)
        except KeyError:
            continue
        if c.props.get("group"):
            p._writable(t)
            c.props.pop("group")
            done += 1
    if not done:
        raise EditError("None of those clips is in a group.")
    return done


def rename(p: Project, group_id: str, name: str) -> None:
    if group_id not in p.groups:
        raise EditError("That group is gone.")
    p.groups[group_id]["name"] = _check_name(p, name, group_id)


def members(p: Project, group_id: str) -> list:
    """The clips in the group, wherever they are (open timeline, other timelines and compound insides are dicts)."""
    return [c for t in p.tracks for c in t.clips if c.props.get("group") == group_id]


def delete(p: Project, group_id: str) -> None:
    """The group and its two grades go; its clips keep their own grades (every timeline, compound clip and the stack
    alike, so no clip is left pointing at nothing)."""
    if p.groups.pop(group_id, None) is None:
        raise EditError("That group is gone.")
    for t in p.tracks:
        for c in t.clips:
            if c.props.get("group") == group_id:
                c.props.pop("group")
    stored = [d for d in p.compounds.values()] + list(p.stack)
    for d in stored:
        for t in d.get("tracks", []):
            for c in t.get("clips", []):
                if (c.get("props") or {}).get("group") == group_id:
                    c["props"].pop("group")


def of(p: Project, clip) -> str | None:
    gid = clip.props.get("group") if clip is not None else None
    return gid if gid in p.groups else None
