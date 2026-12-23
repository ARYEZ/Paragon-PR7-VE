"""Resolve's Clip Attributes (the media pool's right-click), no Qt, no MLT: per media file, how its picture is read.

- Data Levels: Auto (what the file says), Video (16-235) or Full (0-255). A file that is full range but doesn't say so
  looks washed out (grey blacks); one marked full that isn't looks crushed. MLT's avformat producer `force_full_range`
  overrides the detection (0 = limited, 1 = full).
- Image Orientation: turned 90 / 180 / 270 degrees (a phone clip recorded without its rotation flag). MLT's `rotate`
  override turns it; the frame then fits it as any other picture (a portrait one letterboxed).
- Enable Deinterlacing: the file holds two fields woven together (every other line from a moment later) but doesn't
  say so, so moving things show combs. On, MLT's avformat `force_progressive` 0 marks it interlaced; every frame is
  asked for progressive (`mlt.Producer._frame`), so MLT's deinterlacer puts the fields together.

- Pixel Aspect Ratio: how wide each stored pixel is meant to be shown. Anamorphic footage is squeezed sideways (a
  2x Cinemascope lens records a 2.39:1 scene into a 1.2:1 frame); with its ratio set, the picture is widened back.
  MLT's `force_aspect_ratio` on the producer gives the sample aspect, and `oriented` reports the shape as shown, so
  Fit / Fill / Crop / Stretch and the transforms all see the un-squeezed picture.

`Media.attrs` holds only what differs from Auto / 0. A subclip reads its file, so its attributes are its parent's:
changing either changes the file's and every subclip of it."""
from .project import EditError

LEVELS = {"auto": "Auto", "video": "Video", "full": "Full"}
ROTATIONS = (0, 90, 180, 270)
PARS = {"square": ("Square", 1.0), "sd43": ("4:3 Standard Definition", 10 / 11),
        "sd169": ("16:9 Standard Definition", 40 / 33), "ana133": ("Anamorphic 1.33x", 4 / 3),
        "ana15": ("Anamorphic 1.5x", 1.5), "ana18": ("Anamorphic 1.8x", 1.8), "scope": ("Cinemascope 2x", 2.0)}
DEFAULT = {"levels": "auto", "rotate": 0, "deinterlace": False, "par": "square", "superscale": "off",
           "sharpness": "medium", "input_space": "rec709", "channels": "stereo", "stream": 1}
# Clip Attributes > Audio (Resolve's channel mapping): how a file's two channels reach the timeline, as FFmpeg aeval's
# "left|right" expressions; "" = as recorded
CHANNELS = {"stereo": ("Stereo (as recorded)", ""), "left": ("Left on both", "val(0)|val(0)"),
            "right": ("Right on both", "val(1)|val(1)"), "mono": ("Mono (both mixed)", "(val(0)+val(1))/2|(val(0)+val(1))/2"),
            "swap": ("Swap left and right", "val(1)|val(0)")}
# Resolve Color Management's Input Color Space (Clip Attributes): log footage turned into Rec.709 / Gamma 2.4 wherever
# it's used, by the COLOR page's own Color Space Transform (grade.color_space, simple tone mapping)
INPUT_SPACES = {"rec709": "Rec.709 Gamma 2.4", "slog3": "Sony S-Log3 / S-Gamut3.Cine",
                "vlog": "Panasonic V-Log / V-Gamut", "logc3": "ARRI LogC3 / Wide Gamut 3"}
# Resolve's Super Scale (Clip Attributes > Video): a better enlargement for footage smaller than the timeline. PR7-VE has
# no trained model: the enlarged picture is sharpened (FFmpeg's unsharp) with a kernel that grows with the factor
SUPERSCALES = {"off": ("Off", 0), "2x": ("2x", 5), "3x": ("3x", 7), "4x": ("4x", 9)}     # key: (name, kernel size)
SHARPNESS = {"low": ("Low", 0.6), "medium": ("Medium", 1.1), "high": ("High", 1.8)}      # key: (name, amount)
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
    if a["par"] not in PARS:
        a["par"] = "square"
    if a["superscale"] not in SUPERSCALES:
        a["superscale"] = "off"
    if a["sharpness"] not in SHARPNESS:
        a["sharpness"] = "medium"
    if a["input_space"] not in INPUT_SPACES:
        a["input_space"] = "rec709"
    if a["channels"] not in CHANNELS:
        a["channels"] = "stereo"
    return a


def channel_exprs(m) -> str:
    """aeval's exprs for the file's channel mapping ("" = none needed, also for a mono file)."""
    return CHANNELS[of(m)["channels"]][1]


def set_channels(p, ids, mapping: str) -> int:
    """Clip Attributes' audio channel mapping for the chosen files with sound (subclips follow their file)."""
    if mapping not in CHANNELS:
        raise EditError(f"Unknown channel mapping: {mapping}")
    targets = {}
    for i in ids:
        m = p.media.get(i)
        if m is None or m.kind not in KINDS or not m.audio:
            continue
        for x in _family(p, m):
            targets[x.id] = x
    if not targets:
        raise EditError("Channel mapping applies to sound files in the media pool.")
    n = 0
    for m in targets.values():
        a = of(m)
        a["channels"] = mapping
        new = {k: v for k, v in a.items() if v != DEFAULT[k]}
        if new != (m.attrs or {}):
            m.attrs = new
            n += 1
    return n


def stream(m) -> int:
    """Which of the file's sound streams plays (1 = the first, FFmpeg's default)."""
    try:
        return max(1, int(of(m)["stream"]))
    except (TypeError, ValueError):
        return 1


def streams_of(p, m) -> int:
    """How many sound streams the file (a subclip: its file) has."""
    root = p.media.get(m.parent) if m.kind == "subclip" and m.parent in p.media else m
    return max(1, int(getattr(root, "streams", 1) or 1))


def set_stream(p, ids, n: int) -> int:
    """Resolve's Clip Attributes > Audio: which sound stream of a file with several plays (subclips follow their
    file). EditError when a chosen file has no such stream."""
    n = int(n)
    targets = {}
    for i in ids:
        m = p.media.get(i)
        if m is None or m.kind not in KINDS or not m.audio:
            continue
        if not 1 <= n <= streams_of(p, m):
            raise EditError(f"{m.name} has {streams_of(p, m)} sound stream(s), not {n}.")
        for x in _family(p, m):
            targets[x.id] = x
    if not targets:
        raise EditError("Sound streams apply to sound files in the media pool.")
    changed = 0
    for m in targets.values():
        a = of(m)
        a["stream"] = n
        new = {k: v for k, v in a.items() if v != DEFAULT[k]}
        if new != (m.attrs or {}):
            m.attrs = new
            changed += 1
    return changed


def input_lut(m) -> str | None:
    """The .cube turning the media's input colour space into Rec.709, None for Rec.709 itself."""
    space = of(m)["input_space"]
    if space == "rec709":
        return None
    from . import fx
    return fx.cst_lut({"input": fx.CST_ORDER.index(space) + 1, "tone": 1.0})


def superscale(m) -> dict | None:
    """The unsharp filter's settings for Super Scale on this media, None when it's off."""
    a = of(m)
    if a["superscale"] == "off":
        return None
    size = SUPERSCALES[a["superscale"]][1]
    amount = SHARPNESS[a["sharpness"]][1]
    return {"av.luma_msize_x": size, "av.luma_msize_y": size, "av.luma_amount": amount,
            "av.chroma_msize_x": size, "av.chroma_msize_y": size, "av.chroma_amount": round(amount / 2, 3)}


def par(m) -> float:
    """The media's pixel aspect (1.0 = square)."""
    return PARS[of(m)["par"]][1]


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
    if a["par"] != "square":
        out["force_aspect_ratio"] = f"{PARS[a['par']][1]:.6f}"
    return out


def key(m) -> tuple:
    """Part of a producer's cache key: a change of attributes needs a producer of its own."""
    a = of(m)
    extra = (("superscale", a["superscale"], a["sharpness"]),) if a["superscale"] != "off" else ()
    if a["input_space"] != "rec709":
        extra += (("input_space", a["input_space"]),)
    if a["channels"] != "stereo":
        extra += (("channels", a["channels"]),)
    if a["stream"] != 1:
        extra += (("stream", a["stream"]),)
    return tuple(sorted(producer_props(m).items())) + extra


def oriented(m) -> tuple[int, int]:
    """The picture's size as shown: width and height swap when it's turned a quarter."""
    w = int(round(m.width * par(m))) if m.width else m.width    # the stored pixels widened to their shown shape
    return (m.height, w) if of(m)["rotate"] in (90, 270) else (w, m.height)


def common(ms) -> dict:
    """The attributes the media share (None where they differ), for the dialog."""
    out = {}
    for k in DEFAULT:
        values = {of(m)[k] for m in ms}
        out[k] = values.pop() if len(values) == 1 else None
    tcs = {getattr(m, "tc", -1) for m in ms}
    out["timecode"] = (tcs.pop() if len(tcs) == 1 else None)       # source start frame, -1 = none
    return out


def parse_timecode(text: str, rate: float) -> int:
    """The Timecode field: "HH:MM:SS:FF" -> frames at the project's rate; empty = no timecode (-1)."""
    from .interchange import frames_of
    text = (text or "").strip()
    return -1 if not text else frames_of(text, rate)


def _family(p, m) -> list:
    """A file and its subclips (they read the same file)."""
    root = p.media.get(m.parent) if m.kind == "subclip" and m.parent in p.media else m
    return [root] + [x for x in p.media.values() if x.kind == "subclip" and x.parent == root.id]


def set_attrs(p, ids, levels: str | None = None, rotate: int | None = None, deinterlace: bool | None = None,
              par: str | None = None, superscale: str | None = None, sharpness: str | None = None,
              input_space: str | None = None, timecode: str | None = None) -> int:
    """Change the chosen media's attributes (None = leave alone); returns how many media changed."""
    if levels is not None and levels not in LEVELS:
        raise EditError(f"Unknown data levels: {levels}")
    if rotate is not None and int(rotate) % 360 not in ROTATIONS:
        raise EditError("Image orientation turns by quarters: 0, 90, 180 or 270 degrees.")
    if deinterlace is not None and not isinstance(deinterlace, bool):
        raise EditError("Enable Deinterlacing is on or off.")
    if par is not None and par not in PARS:
        raise EditError(f"Unknown pixel aspect ratio: {par}")
    if superscale is not None and superscale not in SUPERSCALES:
        raise EditError(f"Super Scale is off, 2x, 3x or 4x, not {superscale}.")
    if input_space is not None and input_space not in INPUT_SPACES:
        raise EditError(f"Unknown input colour space: {input_space}")
    if sharpness is not None and sharpness not in SHARPNESS:
        raise EditError(f"Super Scale's sharpness is low, medium or high, not {sharpness}.")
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
    tc = parse_timecode(timecode, p.rate) if timecode is not None else None
    changed = 0
    if tc is not None:            # Resolve's Clip Attributes > Timecode: the file's (and its subclips') start timecode
        for m in targets.values():
            if getattr(m, "tc", -1) != tc:
                m.tc = tc
                changed += 1
    for m in targets.values():
        a = of(m)
        if levels is not None:
            a["levels"] = levels
        if rotate is not None:
            a["rotate"] = int(rotate) % 360
        if deinterlace is not None:
            a["deinterlace"] = deinterlace
        if par is not None:
            a["par"] = par
        if superscale is not None:
            a["superscale"] = superscale
        if sharpness is not None:
            a["sharpness"] = sharpness
        if input_space is not None:
            a["input_space"] = input_space
        new = {k: v for k, v in a.items() if v != DEFAULT[k]}
        if new != (m.attrs or {}):
            m.attrs = new
            changed += 1
    return changed
