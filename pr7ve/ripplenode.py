"""Resolve's Ripple Node Changes to Selected Clips (COLOR page), no Qt, no MLT.

The current clip's current node is copied onto the same node of every other chosen clip: its grade, and its
window and qualifier (an outside node's key comes from the node before it, so only its grade travels). A clip
with fewer nodes is skipped and counted, never given new nodes."""
from __future__ import annotations

import copy

from .project import EditError


def _node_values(clip, index: int) -> tuple[dict, object, object, bool]:
    from . import nodes
    links = nodes.chain(clip)
    if not 0 <= index < len(links):
        raise EditError("The current clip has no such node.")
    n = links[index]
    outside = bool(n.get("outside"))
    raw = clip.props if index == 0 else (clip.get("nodes") or ())[index - 1]
    return dict(n["grade"]), copy.deepcopy(raw.get("window")), copy.deepcopy(raw.get("qualifier")), outside


def ripple(p, source_id: str, index: int, ids) -> tuple[int, int]:
    """Copy node `index` of `source_id` onto the same node of each clip in `ids`.
    Returns (clips changed, clips skipped for having no such node)."""
    from . import nodes
    _t, src = p.find(source_id)
    g, window, qualifier, outside = _node_values(src, index)
    targets = [i for i in dict.fromkeys(ids) if i != source_id]
    if not targets:
        raise EditError("Choose the other clips to ripple the node change to.")
    changed = skipped = 0
    for cid in targets:
        t, c = p.find(cid)
        if t.kind != "video":
            continue
        if index >= len(nodes.chain(c)):
            skipped += 1
            continue
        if index == 0:
            props = dict(g)
            if not outside:
                props.update(window=window, qualifier=qualifier)
        else:
            extra = [copy.deepcopy(dict(n)) for n in c.get("nodes")]
            extra[index - 1]["grade"] = dict(g)
            if not outside and not extra[index - 1].get("outside"):
                extra[index - 1]["window"] = copy.deepcopy(window)
                extra[index - 1]["qualifier"] = copy.deepcopy(qualifier)
            props = {"nodes": extra}
        p.set_props([cid], **props)
        changed += 1
    if not changed:
        raise EditError("None of the chosen clips has that node: they have fewer nodes than this one.")
    return changed, skipped
