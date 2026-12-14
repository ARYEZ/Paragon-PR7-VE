"""Shared nodes (Resolve's COLOR page "Save as Shared Node"), no Qt, no MLT.

A shared node is an extra node (index >= 1) carrying `"shared": sid`. Every clip holding a node with that sid shows
the same correction: when one of them changes (`Project.set_props` with "nodes"), `propagate` copies its grade,
window, qualifier and label to the others, in the open timeline, compound clips' and timelines' insides and the
stack. Each copy keeps its own on / off switch and its place in the clip's graph (parallel or serial), as Resolve's
do. Node 01 can't be shared: it is the clip's own grade props, not a node dict.
"""
from __future__ import annotations

import copy

from .project import EditError

SYNC_KEYS = ("grade", "window", "qualifier", "label")


def _node_lists(p):
    """Every clip's "nodes" list there is (live lists: changing them changes the project)."""
    for t in p.tracks:
        for c in t.clips:
            n = c.props.get("nodes")
            if n:
                yield n
    for inside in list(p.compounds.values()) + list(p.stack):
        if not isinstance(inside, dict):
            continue
        for t in inside.get("tracks", []):
            for c in t.get("clips", []) if isinstance(t, dict) else []:
                n = (c.get("props") or {}).get("nodes")
                if n:
                    yield n


def nodes_with(p, sid: str):
    return [n for lst in _node_lists(p) for n in lst if isinstance(n, dict) and n.get("shared") == sid]


def listing(p) -> dict:
    """{sid: the node as it is now} for every shared node in the project, in the order they're met."""
    out = {}
    for lst in _node_lists(p):
        for n in lst:
            sid = n.get("shared") if isinstance(n, dict) else None
            if sid and sid not in out:
                out[sid] = n
    return out


def users(p, sid: str) -> int:
    return len(nodes_with(p, sid))


def _new_sid(p) -> str:
    have = set(listing(p))
    i = 1
    while f"sn{i}" in have:
        i += 1
    return f"sn{i}"


def make(p, clip, index: int) -> dict:
    """Save as Shared Node: node `index` of `clip` gets a new sid (and a label if it has none). Returns the props."""
    if index == 0:
        raise EditError("Node 01 is the clip's own grade: add a serial node (Alt+S) and share that one.")
    lst = [copy.deepcopy(dict(n)) for n in (clip.get("nodes") or ())]
    if not 0 < index <= len(lst):
        raise EditError("There's no such node.")
    node = lst[index - 1]
    if node.get("shared"):
        raise EditError("That node is shared already.")
    sid = _new_sid(p)
    node["shared"] = sid
    if not str(node.get("label") or "").strip():
        node["label"] = f"Shared Node {sid[2:]}"
    return {"nodes": lst}


def add(p, clip, sid: str, after: int, max_nodes: int) -> tuple[dict, int]:
    """Add Shared Node: a copy of shared node `sid` after node `after`; returns (props, the new node's index)."""
    src = listing(p).get(sid)
    if src is None:
        raise EditError("That shared node is gone.")
    lst = [copy.deepcopy(dict(n)) for n in (clip.get("nodes") or ())]
    if any(n.get("shared") == sid for n in lst):
        raise EditError("This clip has that shared node already.")
    if len(lst) + 1 >= max_nodes:
        raise EditError(f"A clip can have up to {max_nodes} nodes.")
    node = {k: copy.deepcopy(src.get(k)) for k in SYNC_KEYS}
    node.update({"on": True, "shared": sid})
    at = max(0, min(after, len(lst)))
    lst.insert(at, node)
    return {"nodes": lst}, at + 1


def unshare(clip, index: int) -> dict:
    """Unlock Node: this copy keeps its grade but stops following the others."""
    lst = [copy.deepcopy(dict(n)) for n in (clip.get("nodes") or ())]
    if not 0 < index <= len(lst) or not lst[index - 1].get("shared"):
        raise EditError("That node isn't shared.")
    lst[index - 1].pop("shared", None)
    return {"nodes": lst}


def propagate(p, changed) -> int:
    """After a clip's nodes became `changed` (a list of node dicts): its shared nodes' settings go to every other
    node with the same sid. Returns how many other nodes changed."""
    count = 0
    for src in changed or ():
        sid = src.get("shared") if isinstance(src, dict) else None
        if not sid:
            continue
        for n in nodes_with(p, sid):
            if n is src:
                continue
            if any(n.get(k) != src.get(k) for k in SYNC_KEYS):
                for k in SYNC_KEYS:
                    n[k] = copy.deepcopy(src.get(k))
                count += 1
    return count
