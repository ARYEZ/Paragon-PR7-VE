"""Resolve's Generate LUT (COLOR page, right-click a clip > Generate LUT > 17 / 33 / 65 Point Cube), no Qt, no MLT.

A clip's grade, every switched-on node in order, sampled on a size^3 grid and written as an Adobe / Resolve .cube that
other programs (and PR7-VE's own LUT list) can load. Only colour can live in a LUT: power windows, qualifiers and the
blur palette act on parts of the picture or on neighbouring pixels, so a node with one is baked without it and the
caller is told (Resolve leaves them out the same way)."""
from __future__ import annotations

import os

import numpy as np

from . import grade, nodes
from .project import EditError

SIZES = (17, 33, 65)


def left_out(clip) -> list[str]:
    """What a LUT can't hold, in words ("Node 02: window")."""
    out = []
    for n, node in enumerate(nodes.chain(clip), 1):
        if not node["on"] or grade.neutral(node["grade"]):
            continue
        parts = [w for w, there in (("window", node["window"] is not None), ("qualifier", node["qualifier"] is not None),
                                    ("blur", grade.spatial(node["grade"]) != grade.spatial(grade.normal({}))),
                                    ("midtone detail", grade.midtone_detail(node["grade"]) != 0))
                 if there]
        if parts:
            out.append(f"Node {n:02d}: " + " and ".join(parts))
    return out


def table(clip, size: int = 33) -> np.ndarray:
    """[b, g, r, 3]: the grid through each active node's colour, one after another (clamped between nodes, as the
    lut3d filters that play them clamp)."""
    if size not in SIZES:
        raise EditError(f"A LUT is {', '.join(map(str, SIZES))} points.")
    axis = np.linspace(0.0, 1.0, size, dtype=np.float32)
    b, gg, r = np.meshgrid(axis, axis, axis, indexing="ij")
    rgb = np.stack([r, gg, b], axis=-1)
    for node in nodes.stages(clip):
        if node.get("mix"):                           # parallel nodes: each change on the same input, added up
            rgb = np.clip(rgb + sum(np.clip(grade.run(grade.colour_only(g), rgb), 0.0, 1.0) - rgb
                                    for g in node["mix"]), 0.0, 1.0)
            continue
        rgb = np.clip(grade.run(grade.colour_only(node["grade"]), rgb), 0.0, 1.0)
    return rgb


def text(clip, size: int = 33, title: str = "PR7-VE grade") -> str:
    rows = table(clip, size).reshape(-1, 3)
    body = "\n".join(f"{r:.6f} {g:.6f} {b:.6f}" for r, g, b in rows.tolist())
    title = title.replace('"', "'")
    return f"TITLE \"{title}\"\nLUT_3D_SIZE {size}\nDOMAIN_MIN 0 0 0\nDOMAIN_MAX 1 1 1\n{body}\n"


def write(clip, path, size: int = 33, title: str = "PR7-VE grade") -> list[str]:
    """Writes the .cube (through a .part file, so a half-written LUT never sits under the name); returns what was left
    out. EditError when the clip has no grade to bake."""
    if nodes.neutral(clip):
        raise EditError("This clip has no grade to make a LUT from.")
    data = text(clip, size, title)
    part = f"{path}.part"
    with open(part, "w", encoding="ascii", newline="\n") as fh:
        fh.write(data)
    os.replace(part, path)
    return left_out(clip)
