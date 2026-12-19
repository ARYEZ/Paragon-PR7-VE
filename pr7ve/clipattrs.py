"""Resolve's Clip Attributes (the media pool's right-click), no Qt, no MLT: per media file, how its picture is read.

- Data Levels: Auto (what the file says), Video (16-235) or Full (0-255). A file that is full range but doesn't say so
  looks washed out (grey blacks); one marked full that isn't looks crushed. MLT's avformat producer `force_full_range`
  overrides the detection (0 = limited, 1 = full).
- Image Orientation: turned 90 / 180 / 270 degrees (a phone clip recorded without its rotation flag). MLT's `rotate`
  override turns it; the frame then fits it as any other picture (a portrait one letterboxed).
- Enable Deinterlacing: the file holds two fields woven together (every other line from a moment later) but doesn't
  say so, so moving things show combs. On, MLT's avformat `force_progressive` 0 marks it interlaced; every frame is
  asked for progressive (`mlt.Producer._frame`), so MLT's deinterlacer puts the fields together.

`Media.attrs` holds only what differs from Auto / 0. A subclip reads its file, so its attributes are its parent's:
changing either changes the file's and every subclip of it."""
from .project import EditError

LEVELS = {"auto": "Auto", "video": "Video", "full": "Full"}
ROTATIONS = (0, 90, 180, 270)
DEFAULT = {"levels": "auto", "rotate": 0, "deinterlace": False}
KINDS = ("file", "subclip")


def of(m) -> dict:
    """The media's attributes, defaults filled in, odd values made safe."""
    a = dict(DEFAULT)
    a.update({k: v for k, v in (getattr(m, "attrs", None) or {}).items() if k in DEFAULT})
    if a["levels"] not in LEVELS:
        a["levels"] = "auto"
    try:
        a["rotate"] = int(a["rotate"]) % 360
    except (TypeError, ValueError):
        a["rotate"] = 0
    if a["rotate"] not in ROTATIONS:
        a["rotate"] = 0
    a["deinterlace"] = a["deinterlace"] is True
    return a


def producer_props(m) -> dict:
    """What the file's MLT producer is told (nothing for the defaults)."""
    a = of(m)
    out = {}
    if a["levels"] != "auto":
        out["force_full_range"] = 1 if a["levels"] == "full" else 0
    if a["rotate"]:
        out["rotate"] = a["rotate"]
    if a["deinterlace"]:
        out["force_progressive"] = 0
    return out


def key(m) -> tuple:
    """Part of a producer's cache key: a change of attributes needs a producer of its own."""
    return tuple(sorted(producer_props(m).items()))


def oriented(m) -> tuple[int, int]:
    """The picture's size as shown: width and height swap when it's turned a quarter."""
    return (m.height, m.width) if of(m)["rotate"] in (90, 270) else (m.width, m.height)


def common(ms) -> dict:
    """The attributes the media share (None where they differ), for the dialog."""
    out = {}
    for k in DEFAULT:
        values = {of(m)[k] for m in ms}
        out[k] = values.pop() if len(values) == 1 else None
    return out


def _family(p, m) -> list:
    """A file and its subclips (they read the same file)."""
    root = p.media.get(m.parent) if m.kind == "subclip" and m.parent in p.media else m
    return [root] + [x for x in p.media.values() if x.kind == "subclip" and x.parent == root.id]


def set_attrs(p, ids, levels: str | None = None, rotate: int | None = None, deinterlace: bool | None = None) -> int:
    """Change the chosen media's attributes (None = leave alone); returns how many media changed."""
    if levels is not None and levels not in LEVELS:
        raise EditError(f"Unknown data levels: {levels}")
    if rotate is not None and int(rotate) % 360 not in ROTATIONS:
        raise EditError("Image orientation turns by quarters: 0, 90, 180 or 270 degrees.")
    if deinterlace is not None and not isinstance(deinterlace, bool):
        raise EditError("Enable Deinterlacing is on or off.")
    targets = {}
    for i in ids:
        m = p.media.get(i)
        if m is None or m.kind not in KINDS:
            continue
        if not m.video or m.still:
            continue
        for x in _family(p, m):
            targets[x.id] = x
    if not targets:
        raise EditError("Clip attributes apply to video files in the media pool.")
    changed = 0
    for m in targets.values():
        a = of(m)
        if levels is not None:
            a["levels"] = levels
        if rotate is not None:
            a["rotate"] = int(rotate) % 360
        if deinterlace is not None:
            a["deinterlace"] = deinterlace
        new = {k: v for k, v in a.items() if v != DEFAULT[k]}
        if new != (m.attrs or {}):
            m.attrs = new
            changed += 1
    return changed
