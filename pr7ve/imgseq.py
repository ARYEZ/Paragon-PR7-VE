"""Image sequences (Resolve's media pool shows numbered pictures as one clip): `plate.1001.png` ... `plate.1240.png`
are one video clip of 240 frames, a picture per project frame. No Qt.

A sequence media keeps its first file as `Media.path` (so offline checks, relinking and copying see a real file) and
`Media.seq` = {"pattern": "plate.%04d.png", "start": 1001, "count": 240}; build.py opens it with FFmpeg's image2
reader through `resource` (start number and frame rate in MLT's escaped query string)."""
from __future__ import annotations

import os
import re
from fractions import Fraction
from pathlib import Path

PICTURES = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".tga", ".exr", ".dpx"}
NUMBERED = re.compile(r"^(.*?)(\d+)(\.[^.]+)$")


def split(name: str):
    """(prefix, digits, suffix) for a numbered picture's file name, else None."""
    m = NUMBERED.match(name)
    if not m or m.group(3).lower() not in PICTURES:
        return None
    return m.group(1), m.group(2), m.group(3)


def find(path) -> dict | None:
    """The sequence `path` belongs to: the unbroken run of numbers (same prefix, suffix and padding) through its
    number, from the run's first file. None for a lone picture (FFmpeg's image2 stops at a gap, so does Resolve)."""
    path = Path(path)
    parts = split(path.name)
    if parts is None:
        return None
    prefix, digits, suffix = parts
    try:
        names = os.listdir(path.parent)
    except OSError:
        return None
    numbers = set()
    for n in names:
        p = split(n)
        if p and p[0] == prefix and p[2] == suffix and len(p[1]) == len(digits):
            numbers.add(int(p[1]))
    here = int(digits)
    first = here
    while first - 1 in numbers:
        first -= 1
    last = here
    while last + 1 in numbers:
        last += 1
    if last == first:
        return None
    return {"pattern": f"{prefix.replace('%', '%%')}%0{len(digits)}d{suffix}", "start": first,
            "count": last - first + 1, "digits": len(digits)}


def first_file(folder, seq: dict) -> str:
    return str(Path(folder) / (seq["pattern"].replace("%%", "\0") % seq["start"]).replace("\0", "%"))


def name(seq: dict) -> str:
    """Resolve's pool name: plate.[1001-1240].png"""
    pattern = seq["pattern"]
    i = pattern.index(f"%0{seq['digits']}d") if "digits" in seq else pattern.rindex("%0")
    end = pattern.index("d", i) + 1
    width = int(pattern[i + 2:end - 1])
    last = seq["start"] + seq["count"] - 1
    return (pattern[:i].replace("%%", "%") + f"[{seq['start']:0{width}d}-{last:0{width}d}]"
            + pattern[end:].replace("%%", "%"))


def group(paths) -> list[tuple[str, dict | None]]:
    """The paths to import: each sequence once (as its first file and the sequence), other files as they are."""
    out, seen = [], set()
    for path in paths:
        seq = find(path)
        if seq is None:
            out.append((str(path), None))
            continue
        key = (str(Path(path).parent), seq["pattern"], seq["start"])
        if key not in seen:
            seen.add(key)
            out.append((first_file(Path(path).parent, seq), seq))
    return out


def rate_text(fps: float) -> str:
    f = Fraction(fps).limit_denominator(1001)
    return f"{f.numerator}/{f.denominator}"


def resource(path, seq: dict, fps: float) -> str:
    """The producer resource for a sequence whose first file is `path`: FFmpeg's image2 at the project's frame rate
    (one picture per frame), from its own first number."""
    folder = str(Path(path).parent)
    return f"avformat:{os.path.join(folder, seq['pattern'])}\\?start_number={seq['start']}&framerate={rate_text(fps)}"


def open_path(media, fps: float) -> str:
    """What an engine opens for this media: the sequence's resource, else its file."""
    seq = getattr(media, "seq", None)
    return resource(media.path, seq, fps) if seq else media.path


def probe(engine, path, seq: dict) -> dict:
    """`build.probe`'s info for a sequence: its length is its picture count."""
    p = engine.media(resource(path, seq, engine.fps))
    try:
        return {"frames": int(seq["count"]), "width": int(p["width"] or p["meta.media.width"] or 0),
                "height": int(p["height"] or p["meta.media.height"] or 0), "video": True, "audio": False,
                "still": False, "tc": -1, "seq": dict(seq), "name": name(seq)}
    finally:
        p.close()
