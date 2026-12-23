"""Data Burn-In (Resolve's Workspace > Data Burn-In), no Qt, no MLT: timecodes, frame numbers and names written over
the picture, in the viewer and in renders (DELIVER's "Data burn-in": same as project / none).

Drawn by FFmpeg's drawtext through MLT (the Windows engine has no Qt module, and MLT's own text filters need one).
drawtext's frame counter `n` counts the frames that went through the filter, so it is wrong after a seek; its `t`
(the frame's time) is the timeline position, so every number here is worked out from `t` with drawtext's `eif`
expressions. A clip's fields are one filter per clip on the tractor, limited to the clip's frames by in / out.

`project.burnin` = {"on", "items": {item: position}, "custom", "size", "opacity"}; an item absent from "items" is off.
"""
from __future__ import annotations

from pathlib import Path

from . import speed

ITEMS = ("record_tc", "record_frame", "source_tc", "source_frame", "clip_name", "timeline_name", "project_name",
         "custom")
NAMES = {"record_tc": "Record Timecode", "record_frame": "Record Frame Number", "source_tc": "Source Timecode",
         "source_frame": "Source Frame Number", "clip_name": "Source Clip Name", "timeline_name": "Timeline Name",
         "project_name": "Project Name", "custom": "Custom Text"}
CLIP_ITEMS = ("source_tc", "source_frame", "clip_name")   # one filter per clip
POSITIONS = ("top_left", "top", "top_right", "bottom_left", "bottom", "bottom_right")
POSITION_NAMES = {"top_left": "Top Left", "top": "Top", "top_right": "Top Right", "bottom_left": "Bottom Left",
                  "bottom": "Bottom", "bottom_right": "Bottom Right"}
DEFAULTS = {"record_tc": "bottom", "record_frame": "bottom_right", "source_tc": "bottom_left",
            "source_frame": "bottom_left", "clip_name": "top_left", "timeline_name": "top", "project_name": "top",
            "custom": "top_right"}
SIZE = (2.0, 10.0)            # text height, % of the frame's height
OPACITY = (0.0, 1.0)          # the box behind the text
TEXT = "#F7F3EF"              # the family's pearl
FONT = Path(__file__).parent / "fonts" / "Inter-SemiBold.ttf"
MARGIN = 0.03                 # of the frame's height


def default() -> dict:
    return {"on": False, "items": {"record_tc": DEFAULTS["record_tc"]}, "custom": "", "size": 4.5, "opacity": 0.5}


def normal(d) -> dict:
    """A burn-in setting from a file: unknown items / positions dropped, numbers clamped."""
    out = default()
    if not isinstance(d, dict):
        return out
    out["on"] = bool(d.get("on", False))
    items = d.get("items", out["items"])
    if isinstance(items, dict):
        out["items"] = {k: v for k, v in items.items() if k in ITEMS and v in POSITIONS}
    out["custom"] = str(d.get("custom", ""))
    try:
        out["size"] = min(SIZE[1], max(SIZE[0], float(d.get("size", out["size"]))))
        out["opacity"] = min(OPACITY[1], max(OPACITY[0], float(d.get("opacity", out["opacity"]))))
    except (TypeError, ValueError):
        pass
    return out


def active(b: dict) -> bool:
    return bool(b.get("on")) and bool(b.get("items"))


def escape(text: str) -> str:
    """Literal text for drawtext: its expansion reads backslashes and %{...}."""
    return text.replace("\\", "\\\\").replace("%", "\\%")


def frame_expr(fps: float, offset: int = 0) -> str:
    """The frame number at drawtext's `t`, plus `offset`."""
    e = f"trunc(t*{fps:.6f}+0.5)"
    return f"({e}+{offset})" if offset else e


def tc_text(fps: float, offset: int = 0) -> str:
    """HH:MM:SS:FF of the frame at `t` (+ offset), counted at the rounded rate as the viewer's timecode is."""
    from . import dropframe
    r = max(1, round(fps))
    f = frame_expr(fps, offset)
    sep = ":"
    if dropframe.active(fps):                     # drop-frame labels (dropframe.text) worked out by drawtext
        d = 2 * round(fps / 30)
        p10, pm = r * 600 - d * 9, r * 60 - d
        f = (f"({f}+{d * 9}*trunc({f}/{p10})+if(lt(mod({f},{p10}),{d}),0,{d}*trunc((mod({f},{p10})-{d})/{pm})))")
        sep = ";"
    return (f"%{{eif:trunc({f}/{r * 3600}):d:2}}:%{{eif:mod(trunc({f}/{r * 60}),60):d:2}}:"
            f"%{{eif:mod(trunc({f}/{r}),60):d:2}}{sep}%{{eif:mod({f},{r}):d:2}}")


def frame_text(fps: float, offset: int = 0) -> str:
    return f"%{{eif:{frame_expr(fps, offset)}:d}}"


def layout(b: dict) -> dict[str, list[str]]:
    """Each position's items, top to bottom (ITEMS order)."""
    out: dict[str, list[str]] = {}
    for item in ITEMS:
        pos = b["items"].get(item)
        if pos is not None and not (item == "custom" and not b.get("custom", "").strip()):
            out.setdefault(pos, []).append(item)
    return out


def place(pos: str, line: int, lines: int, size: float) -> tuple[str, str]:
    """drawtext's x / y for line `line` of `lines` at a position, as expressions of the frame's height `h`: MLT runs
    the filter on frames at the size asked for (the viewer's), so pixel numbers would be the wrong size there."""
    m = f"h*{MARGIN:.4f}"
    lh = size / 100 * 1.5
    x = {"left": m, "right": f"w-text_w-{m}"}.get(pos.split("_")[-1], "(w-text_w)/2")
    if pos.startswith("top"):
        y = f"{m}+h*{line * lh:.4f}"
    else:
        y = f"h-{m}-h*{(lines - line) * lh:.4f}"
    return x, y


def specs(p) -> list[tuple[dict, tuple[int, int] | None]]:
    """(drawtext props, (first, last) timeline frame or None for every frame) for the project's burn-in; [] when it's
    off. Sizes are fractions of the frame's height, so any frame size MLT is asked for gets the same look."""
    b = normal(p.burnin)
    if not active(b):
        return []
    fps = p.rate
    base = {"av.fontfile": str(FONT), "av.fontsize": f"h*{b['size'] / 100:.4f}", "av.fontcolor": TEXT,
            "av.box": "1", "av.boxcolor": f"black@{b['opacity']:.2f}", "av.boxborderw": "3"}
    clips = _clips(p)
    out = []
    for pos, items in layout(b).items():
        for line, item in enumerate(items):
            x, y = place(pos, line, len(items), b["size"])
            props = dict(base, **{"av.x": x, "av.y": y})
            if item in CLIP_ITEMS:
                for c, name, a, z in clips:
                    text = _clip_text(item, c, name, fps)
                    if text is not None:
                        out.append((dict(props, **{"av.text": text}), (a, z)))
                continue
            text = {"record_tc": tc_text(fps, p.start_tc), "record_frame": frame_text(fps),
                    "timeline_name": escape(_timeline_name(p)), "project_name": escape(p.name),
                    "custom": escape(b["custom"])}[item]
            out.append((dict(props, **{"av.text": text}), None))
    return out


def _clip_text(item: str, c, name: str, fps: float) -> str | None:
    if item == "clip_name":
        return escape(name)
    if speed.retimed(c):           # a retimed clip's source frame isn't t + offset: left out
        return None
    offset = c.src_in - c.start
    return tc_text(fps, offset) if item == "source_tc" else frame_text(fps, offset)


def _clips(p) -> list:
    """(clip, name, first, last) per stretch where a clip is the top visible source, as the viewer shows it: the
    topmost unhidden video track's clip wins; titles, adjustment clips and switched-off clips are not sources."""
    found = []
    taken: list[tuple[int, int]] = []
    for t in reversed(p.video_tracks()):
        if t.hidden:
            continue
        for c in sorted(t.clips, key=lambda c: c.start):
            m = p.media.get(c.media)
            if m is None or m.kind in ("title", "subtitle") or c.get("disabled"):
                continue
            for a, z in _uncovered(c.start, c.end - 1, taken):
                found.append((c, m.name, a, z))
        taken += [(c.start, c.end - 1) for c in t.clips
                  if p.media.get(c.media) is not None and p.media[c.media].kind not in ("title", "subtitle")
                  and not c.get("disabled")]
    return sorted(found, key=lambda x: x[2])


def _uncovered(a: int, z: int, taken: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """a..z without the stretches in `taken`."""
    parts = [(a, z)]
    for s, e in taken:
        nxt = []
        for x, y in parts:
            if e < x or s > y:
                nxt.append((x, y))
                continue
            if x < s:
                nxt.append((x, s - 1))
            if y > e:
                nxt.append((e + 1, y))
        parts = nxt
    return parts


def _timeline_name(p) -> str:
    from . import timelines
    try:
        return timelines.current(p).name
    except (KeyError, AttributeError, IndexError):       # a bare project with no timeline media yet
        return p.name
