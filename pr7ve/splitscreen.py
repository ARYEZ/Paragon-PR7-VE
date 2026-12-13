"""Split Screen (Resolve's COLOR page View > Split Screen), no Qt, no MLT: the viewer tiled with several graded
pictures to compare them. Modes: "clips" (the chosen clips, else the current clip and the ones after it on its track)
and "versions" (the current clip's local grade versions at the playhead's frame). This module is the arithmetic; the
COLOR page paints the tiles."""
from __future__ import annotations

MODES = ("clips", "versions")
MODE_NAMES = {"clips": "Selected Clips", "versions": "Versions"}
MAX_TILES = 16
FOLLOWING = 4                 # with fewer than two clips chosen: the current one and the next three


def grid(n: int) -> tuple[int, int]:
    """(columns, rows) for n tiles: 1, 2 side by side, then 2 x 2, 3 x 2, 3 x 3, 4 x 3, 4 x 4."""
    n = max(1, min(MAX_TILES, n))
    for cols, rows in ((1, 1), (2, 1), (2, 2), (3, 2), (3, 3), (4, 3), (4, 4)):
        if cols * rows >= n:
            return cols, rows
    return 4, 4


def cells(n: int, width: int, height: int, gap: int = 4) -> list[tuple[int, int, int, int]]:
    """Each tile's rect (x, y, w, h) in a frame of width x height: the grid's cells, each picture keeping the frame's
    shape and centred in its cell."""
    cols, rows = grid(n)
    cw = (width - gap * (cols + 1)) / cols
    ch = (height - gap * (rows + 1)) / rows
    aspect = width / height
    tw, th = (cw, cw / aspect) if cw / aspect <= ch else (ch * aspect, ch)
    out = []
    for i in range(min(n, MAX_TILES)):
        c, r = i % cols, i // cols
        x = gap + c * (cw + gap) + (cw - tw) / 2
        y = gap + r * (ch + gap) + (ch - th) / 2
        out.append((round(x), round(y), max(1, round(tw)), max(1, round(th))))
    return out


def clip_ids(p, chosen: list[str], current: str | None) -> list[str]:
    """The clips to show: the chosen video clips (two or more), else the current clip and the ones after it on its
    track; at most MAX_TILES, in timeline order."""
    def video(cid):
        hit = p.find(cid)
        return hit is not None and hit[0].kind == "video" and not p.is_title(hit[1])
    ids = [c for c in chosen if video(c)]
    if len(ids) >= 2:
        return sorted(ids, key=lambda c: (p.find(c)[1].start, c))[:MAX_TILES]
    if current is None or not video(current):
        return []
    t, c = p.find(current)
    after = [x for x in sorted(t.clips, key=lambda x: x.start) if x.start >= c.start and not p.is_title(x)]
    return [x.id for x in after][:FOLLOWING]


def frame_for(clip, playhead: int) -> int:
    """The frame each tile shows: the playhead when it's over the clip, else the clip's middle."""
    if clip.start <= playhead <= clip.end - 1:
        return playhead
    return clip.start + clip.frames // 2
