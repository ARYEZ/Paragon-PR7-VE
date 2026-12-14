"""The media pool's Replace Selected Clip and Reveal in File Explorer (Resolve's), no Qt, no MLT. Replacing points a
file media at another file and keeps every edit made with it (the clips, their grades, effects and marks): only what
the new file can't play is refused (too short for the frames used, no picture or no sound where they're used)."""
from __future__ import annotations

import ntpath
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

from . import speed
from .project import EditError, Project


def _clip_dicts(p: Project):
    """Every clip anywhere (the open timeline, stored timelines and compound insides, the stack) with its track kind."""
    d = p.to_dict()
    tracks = list(d["tracks"])
    for c in list(d.get("compounds", {}).values()) + list(d.get("stack", [])):
        tracks += c.get("tracks", [])
    for t in tracks:
        for c in t["clips"]:
            yield t["kind"], c


def last_frame(c: dict) -> int:
    """The last source frame a clip shows (a retimed one by its speed map)."""
    if not (c.get("props") or {}).get("retime"):
        return int(c["src_out"])
    clip = SimpleNamespace(props=c["props"])
    lo = min(speed.source_at(clip, w) for w in (c["src_in"], c["src_out"]))
    hi = max(speed.source_at(clip, w) for w in range(int(c["src_in"]), int(c["src_out"]) + 1))
    return int(max(lo, hi))


def needs(p: Project, media_id: str) -> dict:
    """What the timelines ask of a file: {frames (the longest used), video, audio}. Its subclips count."""
    subs = {m.id: m for m in p.media.values() if m.kind == "subclip" and m.parent == media_id}
    frames, video, audio = 0, False, False
    for kind, c in _clip_dicts(p):
        if c["media"] == media_id:
            frames = max(frames, last_frame(c) + 1)
        elif c["media"] in subs:
            frames = max(frames, subs[c["media"]].sub_in + last_frame(c) + 1)
        else:
            continue
        video |= kind == "video"
        audio |= kind == "audio"
    for s in subs.values():
        frames = max(frames, s.sub_in + s.frames)
    return {"frames": frames, "video": video, "audio": audio}


def replace(p: Project, media_id: str, path: str, info: dict) -> str:
    """Point a file media at `path` (`info` = build.probe's); returns the clip's name. EditError when the new file
    can't stand in for the old one."""
    m = p.media.get(media_id)
    if m is None or m.kind != "file":
        raise EditError("Only a media file can be replaced (not a compound clip, timeline, subclip or title).")
    if os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(m.path)):
        raise EditError(f"{m.name} already uses that file.")
    want = needs(p, media_id)
    new_name = Path(path).name
    still = bool(info.get("still", False))
    if want["video"] and not info.get("video", True):
        raise EditError(f"{new_name} has no picture, and {m.name} is used on a video track.")
    if want["audio"] and not info.get("audio", False):
        raise EditError(f"{new_name} has no sound, and {m.name} is used on an audio track.")
    frames = int(info["frames"])
    if not still and frames < want["frames"]:
        raise EditError(f"{new_name} is {frames} frames long, and the timelines use {want['frames']} frames of "
                        f"{m.name}.")
    if m.name == ntpath.basename(m.path) or m.name == Path(m.path).name:     # still the file's name: follow it
        m.name = new_name
    m.path = str(path)
    m.frames = frames
    m.width, m.height = int(info.get("width", 0)), int(info.get("height", 0))
    m.video, m.audio, m.still = bool(info.get("video", True)), bool(info.get("audio", False)), still
    m.proxy = ""                      # the old file's proxy doesn't show the new one
    m.poster = -1
    for s in p.media.values():
        if s.kind == "subclip" and s.parent == media_id:
            s.path = m.path
    return m.name


def reveal_command(path: str, platform: str | None = None) -> list[str] | None:
    """What shows a file in the system's file manager, chosen: Explorer's /select on Windows, else None (the window
    opens the folder through Qt instead)."""
    if (platform or sys.platform) == "win32":
        return ["explorer.exe", f"/select,{os.path.normpath(path)}"]
    return None


def reveal(path: str) -> bool:
    cmd = reveal_command(path)
    if cmd is None:
        return False
    subprocess.Popen(cmd)              # Explorer's own exit code is 1 even when it worked: nothing to wait for
    return True
