"""Resolve's Sync Bin, no Qt, no MLT: the other files recorded at the same moment as the clip under the playhead.

Every camera and sound recorder on a shoot writes its start timecode (`Media.tc`, a frame count). The clip under the
timeline's playhead gives the moment: its file's timecode plus the source frame shown there. Any other file whose own
timecode range holds that moment was rolling then, and the moment is at frame `moment - its tc` in it, so the source
viewer can open it on the same instant. Files without a timecode, stills and the clip's own file are left out; a clip
with a speed change has no timecode that runs with the timeline."""
from . import edits
from .project import EditError


def moment(p, frame: int, chosen=()) -> tuple:
    """(the clip under the playhead, the timecode there as a frame count). EditError when there's no such moment."""
    c = edits.clip_under(p, frame, chosen)
    if c is None:
        raise EditError("Put the timeline's playhead over a clip from a camera or sound recorder")
    m = p.media.get(c.media)
    base = p.media.get(m.parent) if m is not None and m.kind == "subclip" else m
    if base is None or base.kind != "file" or base.tc < 0:
        raise EditError("The clip under the playhead has no source timecode")
    if c.props.get("retime"):
        raise EditError("The clip under the playhead has a speed change: its timecode doesn't run with the timeline")
    rel = frame - c.start
    src = c.src_in + rel + (m.sub_in if m.kind == "subclip" else 0)
    return c, base.tc + src


def matches(p, frame: int, chosen=()) -> list[tuple[str, int]]:
    """[(media id, its frame at the moment)] for every other file rolling at the playhead's moment, by name."""
    c, tc = moment(p, frame, chosen)
    m = p.media[c.media]
    own = m.parent if m.kind == "subclip" else m.id
    out = []
    for x in p.media.values():
        if x.kind != "file" or x.id == own or x.still or x.tc < 0:
            continue
        at = tc - x.tc
        if 0 <= at < x.frames:
            out.append((x.name.casefold(), x.id, at))
    return [(i, at) for _, i, at in sorted(out)]
