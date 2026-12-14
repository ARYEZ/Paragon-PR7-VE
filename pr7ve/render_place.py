"""Resolve's Render in Place and Decompose to Original (no Qt).

Render in Place bakes a video clip with everything done to it (grade and nodes, effects, speed, Dynamic Zoom, the
transform and crop) into a new media file, then swaps the clip on the timeline for that file. Playback no longer has to
work all of it out each frame, which is why Resolve offers it for heavy clips.

- **What's rendered**: `isolated` = a copy of the project holding only that clip, at the timeline frames it covers,
  over black. Opacity and the composite mode are left out of the render and kept on the new clip, so the clip still
  mixes with what's under it as before (the file has no transparency: DNxHR / ProRes / H.264 here carry none).
  Transitions belong to the cuts, not the clip, and stay live. Sound isn't rendered: the linked sound clips stay.
- **Swapped in**: `swap` points the clip at the new media (src 0 .. its frames - 1) with the processing props cleared,
  and keeps what it was in `props["rendered_from"]` (media, src_in, src_out, props), so `decompose` can give the
  original back later, keeping trims made since.
- **Written**: `render` writes `<name>.part.<ext>` with its own Engine at the project's size, then os.replace (a stopped
  or failed render leaves no half file). `out_path` picks a free name in the folder given.
"""
from __future__ import annotations

import copy
import os
from pathlib import Path

from . import build, deliver, mlt
from .project import EditError, Project

FORMATS = {   # key: (name, extension, FFmpeg settings for MLT's avformat consumer)
    "dnxhr": ("DNxHR HQ", ".mov", {"f": "mov", "vcodec": "dnxhd", "vprofile": "dnxhr_hq", "pix_fmt": "yuv422p"}),
    "prores": ("ProRes 422 HQ", ".mov", {"f": "mov", "vcodec": "prores_ks", "profile": 3, "vendor": "apl0",
                                         "pix_fmt": "yuv422p10le"}),
    "h264": ("H.264", ".mp4", {"f": "mp4", "vcodec": "libx264", "preset": "medium", "crf": 16,
                               "pix_fmt": "yuv420p", "movflags": "+faststart"}),
}
DEFAULT_FORMAT = "dnxhr"
# The Render Cache's own format, not offered for Render in Place: lossless RGB (QuickTime Animation) with MLT asked for
# RGB frames, so no YUV matrix or range is involved anywhere (a DNxHR cache read back 43 levels off on Windows' MLT).
CACHE = {"cache": ("QuickTime Animation", ".mov", {"f": "mov", "vcodec": "qtrle", "pix_fmt": "rgb24",
                                                   "mlt_image_format": "rgb", "color_range": "pc"})}
MINIMUM = {"dnxhr": (256, 120)}        # FFmpeg's dnxhd refuses less, and MLT then crashes (proxies.py's lesson)
KEPT = ("clip_color", "composite", "opacity", "disabled")    # props the new clip keeps (not baked into the file)


def check(p: Project, clip_id: str):
    """EditError when the clip can't be rendered in place."""
    t, c = p.find(clip_id)
    if t.kind != "video":
        raise EditError("Render in Place works on video clips.")
    if t.locked:
        raise EditError(f"{t.name} is locked.")
    if p.is_adjustment(c):
        raise EditError("An adjustment clip has no picture of its own to render.")
    if "rendered_from" in c.props:
        raise EditError("That clip is already rendered in place (Decompose to Original gives the original back).")


def isolated(p: Project, clip_id: str) -> Project:
    """A copy of the project with only this clip, its opacity and composite mode left out (kept on the new clip)."""
    q = Project.from_dict(p.to_dict())
    for t in q.tracks:
        t.clips = [c for c in t.clips if c.id == clip_id]
        if t.clips:
            t.hidden = False                       # a hidden track's clip still renders as itself
    _t, c = q.find(clip_id)
    c.dissolve = 0
    c.props.pop("disabled", None)
    c.props["opacity"] = 100.0
    c.props["composite"] = "normal"
    keys = c.props.get("keys")
    if isinstance(keys, dict):
        keys.pop("opacity", None)
    return q


def out_path(folder, name: str, fmt: str = DEFAULT_FORMAT) -> Path:
    """`<name> Render in Place.<ext>` in `folder`, numbered when taken."""
    folder = Path(folder)
    ext = FORMATS[fmt][1]
    stem = f"{Path(name).stem} Render in Place"
    out, n = folder / (stem + ext), 2
    while out.exists():
        out, n = folder / f"{stem} {n}{ext}", n + 1
    return out


def render(p: Project, clip_id: str, out, fmt: str = DEFAULT_FORMAT, progress=None, stop=None) -> bool:
    """Encode the clip as it plays (over black) to `out`; False when stopped."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_name(out.stem + ".part" + out.suffix)
    q = isolated(p, clip_id)
    c = q.find(clip_id)[1]
    formats = {**FORMATS, **CACHE}
    mw, mh = MINIMUM.get(fmt, (2, 2))
    if p.width < mw or p.height < mh:
        raise EditError(f"{formats[fmt][0]} needs a picture of at least {mw} x {mh}: choose another format.")
    eng = mlt.Engine(p.width, p.height, p.fps)
    tl = None
    try:
        tl = build.Timeline(eng, q)
        prod = tl.producer
        prod.set_range(c.start, c.end - 1)
        props = dict(formats[fmt][2])
        props.update(an=1, acodec=None, frequency=None, channels=None, threads=0)
        if fmt not in CACHE:
            props.update(deliver.colour_tags(p.height))   # else Windows reads an SD file back with BT.709's colours
        done = prod.render(str(part), progress, stop, **props)
        if not done:
            part.unlink(missing_ok=True)
            return False
        os.replace(part, out)
        return True
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    finally:
        if tl is not None:
            tl.close()
        eng.close()


def swap(p: Project, clip_id: str, media_id: str):
    """Point the clip at the rendered media; what it was goes in props["rendered_from"]."""
    t, c = p.find(clip_id)
    p._writable(t)
    m = p.media[media_id]
    if m.frames < c.frames:
        raise EditError("The rendered file is shorter than the clip: it wasn't swapped in.")
    before = {"media": c.media, "src_in": c.src_in, "src_out": c.src_out, "props": copy.deepcopy(c.props)}
    props = {k: copy.deepcopy(v) for k, v in c.props.items() if k in KEPT}
    keys = c.props.get("keys")
    if isinstance(keys, dict) and "opacity" in keys:
        props["keys"] = {"opacity": copy.deepcopy(keys["opacity"])}
    props["rendered_from"] = before
    c.media, c.src_in, c.src_out, c.props = media_id, 0, c.frames - 1, props


def decompose(p: Project, clip_id: str):
    """Give a rendered-in-place clip its original back, keeping trims made since (frame for frame)."""
    t, c = p.find(clip_id)
    p._writable(t)
    was = c.props.get("rendered_from")
    if not was:
        raise EditError("That clip wasn't rendered in place.")
    if was["media"] not in p.media:
        raise EditError("The original media isn't in the project any more.")
    shift, frames = c.src_in, c.frames                 # frames trimmed off the head since the render; its length
    props = copy.deepcopy(was["props"])
    for k in KEPT:                                     # what was changed since on the rendered clip wins
        if k in c.props:
            props[k] = copy.deepcopy(c.props[k])
        else:
            props.pop(k, None)
    c.media = was["media"]
    c.src_in = was["src_in"] + shift
    c.src_out = c.src_in + frames - 1
    c.props = props
