"""Resolve's Gallery (COLOR page): stills, each a frame and the whole grade it was graded with.

A still is a dict in `project.stills`: {"id", "label", "grade" (nodes.grade_props: every node, window and qualifier),
"image" (the graded frame as base64 JPEG, so the .pr7ve file carries it, as Resolve's project gallery does), "clip"
(the clip's name), "frame" (timeline frame), "timeline" (its name)}. Labels follow Resolve's "<timeline>.<still>.1"
numbering ("1.3.1": the third still of the first timeline), renameable. No Qt and no MLT here: the window encodes and
decodes the picture.

Applying a still's grade is Copy / Paste Grade from the gallery: the clip gets every node, window and qualifier.
"""

from __future__ import annotations

import base64
import copy

from . import nodes
from .project import EditError

KEEP_WIDTH = 960            # the stored picture's width at most (the wipe shows it at the viewer's size)


def stills(p) -> list[dict]:
    return getattr(p, "stills", [])


def find(p, still_id: str) -> dict:
    for s in stills(p):
        if s["id"] == still_id:
            return s
    raise EditError("That still isn't in the gallery any more.")


def _timeline_number(p) -> int:
    """The open timeline's place among the project's timelines (1-based), for Resolve's still labels."""
    order = [m.id for m in p.media.values() if m.kind == "timeline"]
    tid = getattr(p, "timeline", None)
    return order.index(tid) + 1 if tid in order else 1


def next_label(p) -> str:
    n = _timeline_number(p)
    used = {s["label"] for s in stills(p)}
    i = 1 + sum(1 for s in stills(p) if s["label"].startswith(f"{n}."))
    while f"{n}.{i}.1" in used:
        i += 1
    return f"{n}.{i}.1"


def grab(p, clip, frame: int, jpeg: bytes, timeline_name: str = "") -> dict:
    """Keeps a still of `clip` (its grade now) with the picture `jpeg`; returns it."""
    if clip is None:
        raise EditError("There's no clip under the playhead to grab a still from.")
    if not jpeg:
        raise EditError("There's no picture to grab.")
    if not hasattr(p, "stills"):
        p.stills = []
    sid = p.new_id("g")
    name = p.media[clip.media].name if clip.media in p.media else ""
    still = {"id": sid, "label": next_label(p), "grade": copy.deepcopy(nodes.grade_props(clip)),
             "image": base64.b64encode(jpeg).decode("ascii"), "clip": name, "frame": int(frame),
             "timeline": timeline_name}
    p.stills.append(still)
    return still


def grab_frame(clip, where: str) -> int:
    """Grab All Stills' frame of a clip (timeline frames): its first, or its middle ("middle")."""
    return clip.start + ((clip.end - clip.start) // 2 if where == "middle" else 0)


def picture(still: dict) -> bytes:
    try:
        return base64.b64decode(still.get("image") or "")
    except (ValueError, TypeError):
        return b""


def rename(p, still_id: str, label: str) -> None:
    label = " ".join(str(label).split())
    if not label:
        raise EditError("A still needs a label.")
    find(p, still_id)["label"] = label


def delete(p, still_ids) -> None:
    ids = set(still_ids)
    if not ids:
        return
    p.stills = [s for s in stills(p) if s["id"] not in ids]


def move(p, still_id: str, to: int) -> None:
    s = find(p, still_id)
    rest = [x for x in stills(p) if x is not s]
    rest.insert(max(0, min(len(rest), to)), s)
    p.stills = rest


def apply(p, still_id: str, clip_ids) -> int:
    """Apply Grade: the still's whole grade on each clip (video clips only); returns how many changed."""
    return apply_grade(p, find(p, still_id)["grade"], clip_ids)


def apply_grade(p, grade: dict, clip_ids) -> int:
    """A still's grade (a project still's or a PowerGrade's) on each video clip; returns how many changed."""
    done = 0
    for cid in clip_ids:
        try:
            track, clip = p.find(cid)
        except KeyError:
            continue
        if track.kind != "video":                      # (the COLOR page grades titles too)
            continue
        clip.props.update(copy.deepcopy(grade))
        done += 1
    if not done:
        raise EditError("Choose a video clip to apply the still's grade to.")
    return done


def append_grade(p, grade: dict, clip_ids) -> int:
    """Append Node Graph: the still's nodes after each video clip's own; returns how many changed."""
    done = 0
    for cid in clip_ids:
        try:
            track, clip = p.find(cid)
        except KeyError:
            continue
        if track.kind != "video":
            continue
        clip.props.update(nodes.append_graph(clip, grade))
        done += 1
    if not done:
        raise EditError("Choose a video clip to append the still's nodes to.")
    return done


# ------------------------------------------------------------------------- export / import (Resolve's .drx beside a still)
GRADE_SUFFIX = ".pr7grade"
GRADE_FORMAT = "pr7ve-grade"
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp")


def grade_path(image_path) -> str:
    """Where a still's grade goes: next to its picture with the same name (Resolve writes name.drx the same way)."""
    import os
    return os.path.splitext(str(image_path))[0] + GRADE_SUFFIX


def write_grade(still: dict, path) -> None:
    import json
    import os
    data = json.dumps({"format": GRADE_FORMAT, "version": 1, "label": still.get("label", ""),
                       "grade": still["grade"]}, indent=1)
    part = f"{path}.part"
    with open(part, "w", encoding="utf-8") as fh:
        fh.write(data)
    os.replace(part, path)


def read_grade(path) -> tuple[str, dict]:
    """(label, grade) from a .pr7grade file; EditError when it isn't one."""
    import json
    import os
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError) as e:
        raise EditError(f"{os.path.basename(str(path))} couldn't be read: {e}") from None
    if not isinstance(d, dict) or d.get("format") != GRADE_FORMAT or not isinstance(d.get("grade"), dict):
        raise EditError(f"{os.path.basename(str(path))} isn't a PR7-VE grade file.")
    label = " ".join(str(d.get("label") or "").split()) or os.path.splitext(os.path.basename(str(path)))[0]
    return label, d["grade"]


def picture_beside(grade_file) -> str | None:
    """The still's picture saved next to its grade file, if there is one."""
    import os
    stem = os.path.splitext(str(grade_file))[0]
    for ext in IMAGE_SUFFIXES:
        for e in (ext, ext.upper()):
            if os.path.isfile(stem + e):
                return stem + e
    return None


def add_imported(p, label: str, grade: dict, jpeg: bytes) -> dict:
    """An imported still into the project's gallery (keeps its label when free, else the next number)."""
    if not hasattr(p, "stills"):
        p.stills = []
    used = {s["label"] for s in stills(p)}
    still = {"id": p.new_id("g"), "label": label if label not in used else next_label(p),
             "grade": copy.deepcopy(grade), "image": base64.b64encode(jpeg).decode("ascii"), "clip": "",
             "frame": 0, "timeline": ""}
    p.stills.append(still)
    return still
