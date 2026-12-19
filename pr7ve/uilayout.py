"""The EDIT page's panel sizes (Resolve lets you drag the borders between the media pool, viewer, inspector and
timeline; Workspace > Reset UI Layout puts them back). No Qt: what's saved in the `edit_layout` setting."""
from __future__ import annotations

import json

POOL_W, INSPECTOR_W = 318, 330          # the default widths (the panels' old fixed widths)
POOL_MIN, INSPECTOR_MIN = 240, 260      # narrower than this and their controls overlap
VIEWER_MIN = 320
TOP_SHARE = 11 / 20                     # the top row's share of the page's height (the old 11 : 9 stretch)


def normal(text: str | None) -> dict | None:
    """The saved layout {"top": [pool, viewer, inspector], "main": [top row, timeline]} (whole px, each > 0), or None
    when nothing usable is saved."""
    try:
        d = json.loads(text or "")
    except (TypeError, ValueError):
        return None
    if not isinstance(d, dict):
        return None
    out = {}
    for key, n in (("top", 3), ("main", 2)):
        v = d.get(key)
        if not (isinstance(v, list) and len(v) == n and all(isinstance(x, (int, float)) and x > 0 for x in v)):
            return None
        out[key] = [int(x) for x in v]
    return out


def dump(top: list, main: list) -> str:
    return json.dumps({"top": [int(x) for x in top], "main": [int(x) for x in main]})


def default_top(total: int) -> list[int]:
    """Pool, viewer, inspector widths for a row `total` px wide: the panels at their default widths, the viewer the
    rest (never under VIEWER_MIN: the panels give way)."""
    viewer = max(VIEWER_MIN, total - POOL_W - INSPECTOR_W)
    left = max(0, total - viewer)
    pool = round(left * POOL_W / (POOL_W + INSPECTOR_W))
    return [pool, viewer, left - pool]


def default_main(total: int) -> list[int]:
    top = round(total * TOP_SHARE)
    return [top, total - top]
