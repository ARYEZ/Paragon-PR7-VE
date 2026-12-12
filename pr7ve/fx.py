"""Video effects (Resolve's ResolveFX on the EDIT page), each one an FFmpeg filter run by MLT's avfilter module: no
picture code of our own. A clip's effects are `props["fx"]` = [{"kind": ..., "on": True, <param>: value, ...}, ...],
applied in that order to the clip's own picture, before its transform (so a blur or a mosaic moves with it).

`EFFECTS` names each kind's parameters as (label, low, high, default, step); sizes in pixels are given at the
project's size and `filters` scales them to the engine's, so a render at another size looks the same.
No Qt, no MLT here: `filters` returns (service, {property: value}) pairs that build.py makes into MLT filters."""
from __future__ import annotations

import math

from .project import EditError

# kind: (name, {param: (label, low, high, default, step)}, the Effects library's hint)
EFFECTS: dict[str, tuple[str, dict, str]] = {
    "blur": ("Gaussian Blur", {"strength": ("Strength", 0.0, 100.0, 10.0, 1.0)}, "Softens the picture"),
    "sharpen": ("Sharpen", {"amount": ("Amount", 0.0, 3.0, 1.0, 0.1), "radius": ("Radius", 1.0, 11.0, 5.0, 2.0)},
                "Crisper edges"),
    "mosaic": ("Mosaic", {"size": ("Block size", 2.0, 200.0, 24.0, 1.0)}, "Square blocks, e.g. to hide a face"),
    "vignette": ("Vignette", {"amount": ("Amount", 0.0, 100.0, 50.0, 1.0)}, "Darker corners"),
    "grain": ("Film Grain", {"amount": ("Amount", 0.0, 100.0, 20.0, 1.0)}, "Moving grain"),
    "denoise": ("Noise Reduction", {"spatial": ("Spatial", 0.0, 20.0, 4.0, 0.5),
                                    "temporal": ("Temporal", 0.0, 20.0, 6.0, 0.5)},
                "Smooths sensor noise within a frame and across frames"),
    "lens": ("Lens Distortion", {"amount": ("Amount", -100.0, 100.0, -20.0, 1.0)},
             "Bends straight lines: minus straightens a wide lens' barrel, plus adds it"),
    "deband": ("Deband", {"strength": ("Strength", 0.0, 100.0, 30.0, 1.0)}, "Smooths steps in skies and gradients"),
    "mirror": ("Mirror", {"axis": ("Axis", 0.0, 1.0, 0.0, 1.0)}, "Flip left-right (axis 0) or upside down (1)"),
    "invert": ("Invert", {}, "A negative"),
    "stabilize": ("Stabilizer", {"range": ("Search range", 4.0, 64.0, 16.0, 1.0)}, "Steadies shaky footage"),
    "chroma_key": ("Chroma Key", {"color": ("Key colour", 0, 0, "#00FF00", 0),
                                  "similarity": ("Similarity", 1.0, 100.0, 20.0, 1.0),
                                  "blend": ("Blend", 0.0, 100.0, 5.0, 1.0)},
                   "Makes a green / blue screen see-through"),
}
ORDER = list(EFFECTS)


def name(kind: str) -> str:
    return EFFECTS[kind][0]


def params(kind: str) -> dict:
    return EFFECTS[kind][1]


def new(kind: str) -> dict:
    if kind not in EFFECTS:
        raise EditError(f"There's no effect called {kind}.")
    return {"kind": kind, "on": True, **{k: p[3] for k, p in params(kind).items()}}


def of(clip) -> list[dict]:
    """The clip's effects, each with every parameter (defaults filled in for older ones)."""
    out = []
    for e in clip.props.get("fx") or ():
        if e.get("kind") in EFFECTS:
            out.append({**new(e["kind"]), **e})
    return out


# ------------------------------------------------------------------ edits (through the window's `edit`)
def _video_clip(p, clip_id):
    t, c = p.find(clip_id)
    if t.kind != "video":
        raise EditError("Effects go on video clips (the picture), not on sound or captions.")
    p._writable(t)
    return c


def add(p, clip_id: str, kind: str) -> int:
    """Put an effect on the clip, after the ones it has. Returns its place."""
    c = _video_clip(p, clip_id)
    fx = list(c.props.get("fx") or ())
    fx.append(new(kind))
    c.props["fx"] = fx
    return len(fx) - 1


def change(p, clip_id: str, index: int, **values) -> None:
    c = _video_clip(p, clip_id)
    fx = [dict(e) for e in c.props.get("fx") or ()]
    if not 0 <= index < len(fx):
        raise EditError("That effect isn't on the clip any more.")
    kind = fx[index]["kind"]
    for k, v in values.items():
        if k == "on":
            fx[index]["on"] = bool(v)
            continue
        if k not in params(kind):
            raise EditError(f"{name(kind)} has no setting called {k}.")
        label, lo, hi, _d, _s = params(kind)[k]
        if isinstance(lo, (int, float)) and lo != hi:
            v = max(lo, min(hi, float(v)))
        fx[index][k] = v
    c.props["fx"] = fx


def remove(p, clip_id: str, index: int) -> None:
    c = _video_clip(p, clip_id)
    fx = list(c.props.get("fx") or ())
    if not 0 <= index < len(fx):
        raise EditError("That effect isn't on the clip any more.")
    del fx[index]
    if fx:
        c.props["fx"] = fx
    else:
        c.props.pop("fx", None)


def move(p, clip_id: str, index: int, to: int) -> None:
    """Change an effect's place in the order (they run top to bottom)."""
    c = _video_clip(p, clip_id)
    fx = list(c.props.get("fx") or ())
    if not 0 <= index < len(fx):
        raise EditError("That effect isn't on the clip any more.")
    e = fx.pop(index)
    fx.insert(max(0, min(len(fx), to)), e)
    c.props["fx"] = fx


# ------------------------------------------------------------------ what build.py runs
def _rgb(color: str) -> str:
    return "0x" + color.lstrip("#")[:6].upper()


def filters(clip, scale: float = 1.0) -> list[tuple[str, dict]]:
    """(MLT service, properties) per effect that's on; `scale` = engine width / project width."""
    out = []
    for e in of(clip):
        if not e["on"]:
            continue
        k = e["kind"]
        if k == "blur":
            sigma = e["strength"] / 100 * 30 * scale
            if sigma > 0:
                out.append(("avfilter.gblur", {"av.sigma": f"{sigma:g}", "av.steps": 2}))
        elif k == "sharpen":
            size = int(e["radius"]) | 1                       # the matrix is odd-sized, 3..23
            size = max(3, min(23, size))
            out.append(("avfilter.unsharp", {"av.luma_msize_x": size, "av.luma_msize_y": size,
                                              "av.luma_amount": f"{e['amount']:g}"}))
        elif k == "mosaic":
            n = max(1, round(e["size"] * scale))
            out.append(("avfilter.pixelize", {"av.width": n, "av.height": n}))
        elif k == "vignette":
            if e["amount"] > 0:
                out.append(("avfilter.vignette", {"av.angle": f"{e['amount'] / 100 * math.pi / 2:.4f}"}))
        elif k == "grain":
            if e["amount"] > 0:
                out.append(("avfilter.noise", {"av.alls": round(e["amount"]), "av.allf": "t+u"}))
        elif k == "denoise":
            # Spatial: FFmpeg's bilateral (smooths flat areas, keeps edges; hqdn3d's own spatial part hardly
            # touches one frame). Temporal: hqdn3d with its spatial part off (averages along time where still).
            if e["spatial"] > 0:
                s = e["spatial"] / 20
                out.append(("avfilter.bilateral", {"av.sigmaS": f"{max(0.1, (0.5 + 3.5 * s) * scale):.3f}",
                                                    "av.sigmaR": f"{0.02 + 0.13 * s:.3f}", "av.planes": 7}))
            if e["temporal"] > 0:
                t = e["temporal"]
                out.append(("avfilter.hqdn3d", {"av.luma_spatial": "0", "av.chroma_spatial": "0",
                                                 "av.luma_tmp": f"{t:g}", "av.chroma_tmp": f"{t * 0.75:g}"}))
        elif k == "lens":
            if e["amount"]:
                k1 = e["amount"] / 100 * 0.3
                out.append(("avfilter.lenscorrection", {"av.k1": f"{k1:.4f}", "av.k2": "0",
                                                         "av.i": "bilinear"}))
        elif k == "deband":
            if e["strength"] > 0:
                th = 0.005 + e["strength"] / 100 * 0.045
                out.append(("avfilter.deband", {"av.1thr": f"{th:.4f}", "av.2thr": f"{th:.4f}",
                                                 "av.3thr": f"{th:.4f}", "av.range": max(4, round(16 * scale))}))
        elif k == "mirror":
            out.append(("avfilter.vflip" if e["axis"] >= 0.5 else "avfilter.hflip", {}))
        elif k == "invert":
            out.append(("avfilter.negate", {}))
        elif k == "stabilize":
            r = max(4, min(64, round(e["range"] * scale)))
            out.append(("avfilter.deshake", {"av.rx": r - r % 4 or 4, "av.ry": r - r % 4 or 4, "av.edge": "mirror"}))
        elif k == "chroma_key":
            out.append(("avfilter.chromakey", {"av.color": _rgb(str(e["color"])),
                                               "av.similarity": f"{e['similarity'] / 100:.3f}",
                                               "av.blend": f"{e['blend'] / 100:.3f}"}))
    return out


def describe(e: dict) -> str:
    """One line for the inspector's list."""
    bits = []
    for k, (label, lo, hi, _d, _s) in params(e["kind"]).items():
        v = e.get(k)
        bits.append(f"{label} {v}" if isinstance(v, str) else f"{label} {v:g}")
    return name(e["kind"]) + (" · " + ", ".join(bits) if bits else "")
