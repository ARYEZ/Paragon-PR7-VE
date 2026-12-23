"""Resolve's clip clipboard and edit keys, no Qt, no MLT.

- **Copy / Cut / Paste** (Ctrl+C / X / V): `copy_clips` keeps the clips (deep copies) with their place relative to the
  first one and their track's position among tracks of its kind; `paste` puts them back at a frame, overwriting what
  is there (new ids, links kept between the pasted pieces, a transition kept only where its outgoing clip came along).
  **Paste Insert** (Ctrl+Shift+V) first makes room: every unlocked track is cut at the frame and what follows moves
  later by the pasted length (`make_room`).
- **Paste Attributes** (Alt+V): `paste_attributes` copies chosen groups of settings (`GROUPS`) from the copied clip to
  others; keyframes come along either at the same frames ("maintain timing") or stretched over the new clip.
- **Edit keys** with the media pool's clip: Insert (F9), Overwrite (F10), Replace (F11), Place on Top (F12).
  `source_range` follows Resolve's three-point rule with the timeline's In / Out: In = where it goes, In and Out = how
  long it is; without marks it goes at the playhead, whole.

Every function changes the project it is given; the window runs it inside `MainWindow.edit` (one Undo step, an
`EditError` is said and undone).
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field

from .project import GRADE, TITLE, TITLE_MEDIA, Clip, EditError, Project, Track
from . import markers
from . import keys as keyframes


def _group_params(g: str, params, *clips) -> tuple:
    """A group's keyed values; Effects' are the keyed effect settings of the clips involved."""
    if g != "fx":
        return tuple(params)
    return tuple(sorted({k for c in clips for k in c.props.get("keys") or {} if keyframes.effect_key(k)}))

STILL_SECONDS = 5                  # a picture's length when nothing says otherwise (Resolve's standard still duration)

# Paste Attributes: (group, its name, the track kind it belongs to, the props it carries, the keyframed params in it)
GROUPS = {
    "zoom": ("Zoom", "video", ("zoom", "zoom_y", "zoom_unlinked"), ("zoom", "zoom_y")),
    "position": ("Position", "video", ("x", "y"), ("x", "y")),
    "pitch_shift": ("Pitch", "audio", ("pitch_semi", "pitch_cents"), ()),
    "clip_eq": ("EQ", "audio", ("ceq_hp", "ceq1_freq", "ceq1_gain", "ceq2_freq", "ceq2_gain", "ceq3_freq", "ceq3_gain",
                                "ceq4_freq", "ceq4_gain"), ()),
    "rotation": ("Rotation", "video", ("rotation",), ("rotation",)),
    "pitch_yaw": ("Pitch / Yaw", "video", ("pitch_3d", "yaw_3d"), ()),
    "anchor": ("Anchor Point", "video", ("anchor_x", "anchor_y"), ()),
    "crop": ("Cropping", "video", ("crop_l", "crop_r", "crop_t", "crop_b", "crop_soft"), ()),
    "opacity": ("Opacity", "video", ("opacity",), ("opacity",)),
    "composite": ("Composite mode", "video", ("composite",), ()),
    "scaling": ("Scaling", "video", ("scaling",), ()),
    "flip": ("Flip", "video", ("flip_h", "flip_v"), ()),
    "grade": ("Color grade", "video", (*GRADE, "window", "qualifier", "nodes", "node_label"), ()),
    "dynzoom": ("Dynamic zoom", "video", ("dynamic_zoom",), ()),
    "retime_process": ("Retime process", "video", ("retime_process",), ()),
    "fx": ("Effects", "video", ("fx",), ()),
    "video_fades": ("Fades", "video", ("fade_in", "fade_out", "fade_in_curve", "fade_out_curve"), ()),
    "volume": ("Volume", "audio", ("volume", "points"), ()),
    "pan": ("Pan", "audio", ("pan",), ("pan",)),
    "fades": ("Fades", "audio", ("fade_in", "fade_out", "fade_in_curve", "fade_out_curve"), ()),
    "channels": ("Audio channels", "audio", ("channels",), ()),
    "audio_fx": ("Audio effects", "audio", ("fx",), ()),       # a sound clip's fx list holds only audio effects
}
VIDEO_GROUPS = tuple(k for k, g in GROUPS.items() if g[1] == "video")
AUDIO_GROUPS = tuple(k for k, g in GROUPS.items() if g[1] == "audio")


@dataclass
class Copied:
    """What Ctrl+C keeps: each clip with its track's (kind, position among that kind) and its offset from the first."""
    items: list = field(default_factory=list)        # [(kind, index, offset, Clip)]

    @property
    def length(self) -> int:
        return max((off + c.frames for _k, _i, off, c in self.items), default=0)

    def first(self, kind: str) -> Clip | None:
        """The copied clip Paste Attributes reads for `kind` settings (the earliest on the lowest track)."""
        mine = sorted((i, off, c) for k, i, off, c in self.items if k == kind)
        return mine[0][2] if mine else None

    def __bool__(self):
        return bool(self.items)


def _index(p: Project, t: Track) -> int:
    return [x for x in p.tracks if x.kind == t.kind].index(t)


def copy_clips(p: Project, clip_ids) -> Copied:
    """Ctrl+C: the clips themselves (the window adds the linked ones when linked selection is on)."""
    found = [p.find(i) for i in clip_ids]
    if not found:
        return Copied()
    first = min(c.start for _t, c in found)
    return Copied([(t.kind, _index(p, t), c.start - first, copy.deepcopy(c))
                   for t, c in sorted(found, key=lambda tc: (tc[0].kind, _index(p, tc[0]), tc[1].start))])


def _target(p: Project, kind: str, index: int) -> Track:
    same = [x for x in p.tracks if x.kind == kind]
    while len(same) <= index:                          # pasting onto a track that isn't there: add it (Resolve does)
        same.append(p.add_track(kind))
    return same[index]


def make_room(p: Project, at: int, length: int, also=()) -> None:
    """Insert's first half: cut every track that ripples (unlocked, Auto Track Selector on) and `also` (the tracks
    being edited into) at `at` and move what starts there or later `length` frames on."""
    if length <= 0:
        return
    keep = set(p.ripple_ids(*also))
    tracks = [t for t in p.tracks if t.id in keep]
    markers.note_ripple(p, at, length)
    p.blade(at, {t.id for t in tracks})
    for t in tracks:
        for c in t.clips:
            if c.start >= at:
                c.start += length
                if c.start == at + length:             # the clip after the gap: its transition had nothing to mix
                    c.dissolve = 0


def insert_gap(p: Project, at: int, length: int) -> None:
    """Resolve's Insert Gap: `length` empty frames at `at` on every track that ripples (unlocked, Auto Track Selector
    on), so they stay in sync; clips under the playhead are cut there first."""
    if length <= 0:
        raise EditError("A gap needs at least one frame.")
    if not p.ripple_ids():
        raise EditError("Every track is locked or has Auto Track Selector off: there's nowhere to insert a gap.")
    make_room(p, at, length)


def paste(p: Project, copied: Copied, at: int, insert: bool = False) -> list[str]:
    """Ctrl+V (overwrite) / Ctrl+Shift+V (insert) at timeline frame `at`. Returns the new clips' ids."""
    if not copied:
        raise EditError("nothing has been copied")
    for _k, _i, _o, c in copied.items:
        if c.media == TITLE_MEDIA:
            p.title_media()
        elif c.media not in p.media:
            raise EditError("the copied clips' media isn't in this project")
    targets = [_target(p, k, i) for k, i, _o, _c in copied.items]
    for t in targets:
        p._writable(t)
    if insert:
        make_room(p, at, copied.length, [t.id for t in targets])
    links: dict[str, str] = {}
    made: list[tuple[Track, Clip]] = []
    for (k, i, off, src), t in zip(copied.items, targets):
        c = copy.deepcopy(src)
        c.id = p.new_id("c")
        c.start = at + off
        if c.link:
            c.link = links.setdefault(c.link, p.new_id("l"))
        made.append((t, c))
    for t, c in made:
        p.clear(t, c.start, c.end)
    for t, c in made:
        t.clips.append(c)
        t.sort()
    pasted = {c.id for _t, c in made}
    for t, c in made:                                  # a transition needs its outgoing clip, pasted with it
        if c.dissolve and not any(x.end == c.start and x.id in pasted for x in t.clips):
            c.dissolve = 0
    return [c.id for _t, c in made]


def _stretched(keys: tuple, src_frames: int, dst_frames: int) -> tuple:
    if src_frames <= 1 or dst_frames <= 1:
        return keys
    out = {}
    for f, v, *rest in keys:
        g = int(round(f * (dst_frames - 1) / (src_frames - 1)))
        out[g] = (g, v, *rest)
    return tuple(out[g] for g in sorted(out))


def _fitted(keys: tuple, dst_frames: int) -> tuple:
    return tuple(k for k in keys if 0 <= k[0] < dst_frames)


def paste_attributes(p: Project, copied: Copied, clip_ids, groups, stretch: bool = False) -> int:
    """Alt+V: the chosen `groups` from the copied clip of each kind onto the clips `clip_ids` (video settings onto
    video clips, sound onto audio clips). `stretch` spreads keyframes over the new clip's length (Resolve's "Stretch to
    fit"), else they keep their frames and keys past the clip's end are dropped ("Maintain timing"). Returns how many
    clips changed."""
    unknown = [g for g in groups if g not in GROUPS]
    if unknown:
        raise EditError(f"unknown attributes: {', '.join(unknown)}")
    changed = 0
    for i in clip_ids:
        t, c = p.find(i)
        src = copied.first(t.kind)
        wanted = [g for g in groups if GROUPS[g][1] == t.kind]
        if src is None or not wanted or src is c:
            continue
        p._writable(t)
        keys = dict(c.props.get("keys", {}))
        for g in wanted:
            _name, _kind, props, params = GROUPS[g]
            for k in props:
                if k in src.props:
                    v = copy.deepcopy(src.props[k])
                    if k == "points":
                        v = _stretched(v, src.frames, c.frames) if stretch else _fitted(v, c.frames)
                    if k in ("fade_in", "fade_out"):
                        v = min(int(v), c.frames)
                    if v in ((), 0) and k in ("points", "fade_in", "fade_out"):
                        c.props.pop(k, None)
                    else:
                        c.props[k] = v
                else:
                    c.props.pop(k, None)               # the copied clip has the standard value: so does this one
            for param in _group_params(g, params, src, c):
                theirs = src.props.get("keys", {}).get(param)
                if theirs:
                    keys[param] = (_stretched(theirs, src.frames, c.frames) if stretch
                                   else _fitted(theirs, c.frames)) or theirs[:1]
                else:
                    keys.pop(param, None)
        if keys:
            c.props["keys"] = keys
        else:
            c.props.pop("keys", None)
        changed += 1
    return changed


def rename_media(p: Project, media_id: str, name: str) -> None:
    """The media pool's Rename (Resolve's Clip Name): the name the pool and timeline show; the file stays as it is.
    A timeline keeps timelines.rename's rules (no two alike)."""
    m = p.media.get(media_id)
    if m is None or m.kind in ("title", "subtitle"):
        raise EditError("Only media pool clips can be renamed.")
    name = (name or "").strip()
    if not name:
        raise EditError("A clip needs a name.")
    if m.kind == "timeline":
        from . import timelines
        timelines.rename(p, media_id, name)
    else:
        m.name = name


def remove_attributes(p: Project, clip_ids, groups) -> int:
    """Resolve's Edit > Remove Attributes: the chosen `groups` go back to their standard values (props and their
    keyframes removed) on the clips of the group's kind. Returns how many clips changed."""
    unknown = [g for g in groups if g not in GROUPS]
    if unknown:
        raise EditError(f"unknown attributes: {', '.join(unknown)}")
    changed = 0
    for t, c in _clips(p, clip_ids):
        wanted = [g for g in groups if GROUPS[g][1] == t.kind]
        if not wanted:
            continue
        p._writable(t)
        keys = dict(c.props.get("keys", {}))
        before = repr(c.props)
        for g in wanted:
            _name, _kind, props, params = GROUPS[g]
            for k in props:
                c.props.pop(k, None)
            for param in _group_params(g, params, c):
                keys.pop(param, None)
        if keys:
            c.props["keys"] = keys
        else:
            c.props.pop("keys", None)
        changed += repr(c.props) != before
    return changed


# ---------------------------------------------------------------------- the edit keys (F9 .. F12)
def source_range(p: Project, media_id: str, playhead: int, marks=(None, None),
                 source=(None, None)) -> tuple[int, int, int]:
    """(where it goes, src_in, src_out) by Resolve's three-point rule: the timeline's In / Out (`marks`) and the source
    viewer's In / Out (`source`, frames of the media).

    - Where: the timeline's In, else its Out minus the length (backtimed), else the playhead.
    - How long: the timeline's In + Out when both are set (the fourth point, the source's Out, is then left out, as
      Resolve does without Fit to Fill); else the source's In + Out; else from the source's In to the media's end.
    - Which frames: from the source's In, or backtimed from its Out when only that is set; 0 otherwise.
    A still has no end: its length is the marks', else STILL_SECONDS."""
    m = p.media[media_id]
    a, b = marks
    sa, sb = source
    last = None if m.still else m.frames - 1
    if a is not None and b is not None:
        frames = b - a + 1
        s_in = sa if sa is not None else (sb - frames + 1 if sb is not None else 0)
        if s_in < 0 and not m.still:
            raise EditError(f"{m.name} has only {sb + 1} frames up to the source's Out, the timeline's In / Out "
                            f"ask for {frames}")
    elif sa is not None and sb is not None:
        s_in, frames = sa, sb - sa + 1
    elif m.still:
        s_in, frames = 0, int(round(STILL_SECONDS * p.rate))
    else:
        s_in = sa if sa is not None else 0
        frames = (sb if sb is not None else last) - s_in + 1
    if m.still:
        s_in = 0                                       # a picture is the same frame throughout
    s_in = max(0, s_in)
    s_out = s_in + frames - 1
    if last is not None:
        s_out = min(s_out, last)                        # never longer than the media
    if s_out < s_in:
        raise EditError(f"the source's In / Out leave nothing of {m.name}")
    if a is not None:
        start = a
    elif b is not None:
        start = b - (s_out - s_in)                      # backtimed: it ends on the timeline's Out
    else:
        start = playhead
    if start < 0:
        raise EditError("it would start before the timeline's first frame")
    return start, s_in, s_out


def destination(p: Project, kind: str):
    """Resolve's destination control for `kind` ("video" / "audio"): the patched track (props["patch"] == "on"), None
    when the kind is unplugged (a track holds "off"), else the first unlocked one (nothing chosen yet). A patched
    track that's locked stays the destination: the edit then says so."""
    same = [t for t in p.tracks if t.kind == kind]
    on = next((t for t in same if t.props.get("patch") == "on"), None)
    if on is not None:
        return on
    if any(t.props.get("patch") == "off" for t in same):
        return None
    return next((t for t in same if not t.locked), None)


def set_patch(p: Project, track_id: str) -> None:
    """A click on a track's destination control: it becomes the destination of its kind; on the destination itself
    it unplugs the kind (edits bring none of it) and a further click plugs it in again."""
    t = p.track(track_id)
    if t.kind not in ("video", "audio"):
        raise EditError("Edits don't go onto subtitle tracks.")
    state = t.props.get("patch")
    was = destination(p, t.kind)
    for o in p.tracks:
        if o.kind == t.kind:
            o.props.pop("patch", None)
    t.props["patch"] = "off" if (was is t and state != "off") else "on"


def source_span(m, rate: float, source=(None, None)) -> tuple[int, int]:
    """(src_in, src_out) a source clip with only its own In / Out gives (a drag from the source viewer): In or the start
    to Out or the end; a still STILL_SECONDS long."""
    if m.still:
        return 0, int(round(STILL_SECONDS * rate)) - 1
    s_in = max(0, min(source[0] or 0, m.frames - 1))
    s_out = m.frames - 1 if source[1] is None else max(s_in, min(source[1], m.frames - 1))
    return s_in, s_out


def _destinations(p: Project, media_id: str) -> tuple[str | None, str | None]:
    """The destination video / audio tracks for what the media has (`destination`)."""
    m = p.media[media_id]
    v = destination(p, "video") if m.video else None
    a = destination(p, "audio") if m.audio else None
    for t in (v, a):
        if t is not None and t.locked:
            raise EditError(f"{t.name} is locked (it's the destination track)")
    if not v and not a:
        raise EditError("there's no destination track for it (unlocked and plugged in)")
    return (v.id if v else None), (a.id if a else None)


def overwrite(p: Project, media_id: str, playhead: int, marks=(None, None), source=(None, None)) -> list[str]:
    """F10: over whatever is there."""
    start, s_in, s_out = source_range(p, media_id, playhead, marks, source)
    v, a = _destinations(p, media_id)
    return [c.id for c in p.place(media_id, v, a, start, s_in, s_out)]


def insert(p: Project, media_id: str, playhead: int, marks=(None, None), source=(None, None)) -> list[str]:
    """F9: everything from there on (on every unlocked track) moves later to make room."""
    start, s_in, s_out = source_range(p, media_id, playhead, marks, source)
    v, a = _destinations(p, media_id)
    make_room(p, start, s_out - s_in + 1, (v, a))
    return [c.id for c in p.place(media_id, v, a, start, s_in, s_out)]


def replace(p: Project, media_id: str, playhead: int, source_in: int = 0) -> list[str]:
    """F11: the clip under the playhead on the destination track takes the new media, in its place and length (shorter
    when the media is), from the source's In (the media's first frame without one); its linked sound alike. Its look
    (transform, grade, sound settings) stays; speed changes and a title's text don't."""
    m = p.media[media_id]
    v, a = _destinations(p, media_id)
    tid = v or a
    t = p.track(tid)
    old = t.at(playhead)
    if old is None:
        raise EditError(f"there's no clip on {t.name} at the playhead to replace")
    group = [p.find(i) for i in p.linked([old.id])]
    source_in = 0 if m.still else max(0, min(source_in, m.frames - 1))
    frames = old.frames if m.still else min(old.frames, m.frames - source_in)
    changed = []
    for gt, gc in group:
        p._writable(gt)
        if (gt.kind == "video" and not m.video) or (gt.kind == "audio" and not m.audio):
            gt.clips.remove(gc)                        # the new media has no picture / sound for this one
            continue
        gc.media = media_id
        gc.src_in, gc.src_out = source_in, source_in + frames - 1
        for k in ("retime", *TITLE):
            gc.props.pop(k, None)
        Project.fit_sound(gc)
        changed.append(gc.id)
    if not changed:
        raise EditError(f"{m.name} has nothing for {t.name}")
    return changed


def place_on_top(p: Project, media_id: str, playhead: int, marks=(None, None), source=(None, None)) -> list[str]:
    """F12: on the first track above everything there (a new track when every one is taken); its sound likewise on the
    first audio track that's free there."""
    start, s_in, s_out = source_range(p, media_id, playhead, marks, source)
    end = start + s_out - s_in + 1
    m = p.media[media_id]

    def free(kind):
        same = [t for t in p.tracks if t.kind == kind]
        busy = [n for n, t in enumerate(same) if any(c.start < end and c.end > start for c in t.clips)]
        above = (max(busy) + 1) if (kind == "video" and busy) else 0
        for t in same[above:]:
            if not t.locked and not any(c.start < end and c.end > start for c in t.clips):
                return t.id
        return p.add_track(kind).id
    v = free("video") if m.video and destination(p, "video") is not None else None   # an unplugged kind stays out
    a = free("audio") if m.audio and destination(p, "audio") is not None else None
    if not v and not a:
        raise EditError("there's no destination track for it (unlocked and plugged in)")
    return [c.id for c in p.place(media_id, v, a, start, s_in, s_out)]


def source_overwrite(p: Project, media_id: str, playhead: int, marks=(None, None), source=(None, None)) -> list[str]:
    """Resolve's Source Overwrite (the CUT page): the source's In..Out laid on the first free track above the clip
    under the playhead, where its own timecode matches that clip's, so a second camera lines up with the first
    without a sync clap. Both files need a start timecode; the timeline's marks play no part."""
    m = p.media[media_id]
    if m.kind != "file" or m.still:
        raise EditError("Source Overwrite needs a video or sound file from the media pool")
    if m.tc < 0:
        raise EditError(f"{m.name} has no source timecode, so Source Overwrite can't line it up")
    c = clip_under(p, playhead)
    if c is None:
        raise EditError("Put the timeline's playhead over a clip to line the source up with")
    under = p.media.get(c.media)
    base = under
    if under is not None and under.kind == "subclip":
        base = p.media.get(under.parent)
    if base is None or base.kind != "file" or base.tc < 0:
        raise EditError("The clip under the playhead has no source timecode to line up with")
    if c.props.get("retime"):
        raise EditError("The clip under the playhead has a speed change: its timecode doesn't run with the timeline")
    first = base.tc + (under.sub_in if under.kind == "subclip" else 0) + c.src_in   # timecode of the clip's first frame
    s_in = source[0] if source[0] is not None else 0
    s_out = source[1] if source[1] is not None else m.frames - 1
    start = c.start + (m.tc + s_in) - first
    if start < 0:                                       # the source starts before the timeline: cut its head off
        s_in -= start
        start = 0
    if s_in > s_out:
        raise EditError("The source's marked part ends before the timeline starts")
    end = start + s_out - s_in + 1

    def free(kind):
        same = [t for t in p.tracks if t.kind == kind]
        here = next((n for n, t in enumerate(same) if any(x.id == c.id for x in t.clips)), -1)
        for t in same[here + 1 if kind == "video" else 0:]:
            if not t.locked and not any(x.start < end and x.end > start for x in t.clips):
                return t.id
        return p.add_track(kind).id
    v = free("video") if m.video and destination(p, "video") is not None else None
    a = free("audio") if m.audio and destination(p, "audio") is not None else None
    if not v and not a:
        raise EditError("there's no destination track for it (unlocked and plugged in)")
    return [x.id for x in p.place(media_id, v, a, start, s_in, s_out)]


CLOSE_UP_ZOOM = 1.5                  # Resolve's Close Up: the shot over itself, tighter (Studio's face framing aside)


def close_up(p: Project, media_id: str, playhead: int, marks=(None, None), source=(None, None)) -> list[str]:
    """Resolve's Close Up edit: Place on Top, then the new picture zoomed in by CLOSE_UP_ZOOM about its centre, so the
    same shot cuts to a tighter framing over the wide one. Sound-only media have no picture to frame."""
    if not p.media[media_id].video:
        raise EditError("Close Up needs a clip with a picture")
    made = place_on_top(p, media_id, playhead, marks, source)
    for i in made:
        t, c = p.find(i)
        if t.kind == "video":
            c.props["zoom"] = CLOSE_UP_ZOOM
    return made


def fit_to_fill(p: Project, media_id: str, playhead: int, marks=(None, None), source=(None, None)) -> list[str]:
    """Shift+F11: the source's In..Out sped up or slowed down to fill the timeline's In..Out exactly (Resolve needs
    all four points). The clip gets one speed (speed.py's map), so trims, blade and DELIVER treat it as any retimed clip;
    a still simply takes the timeline's length."""
    from . import speed
    if None in marks or None in source:
        raise EditError("Fit to Fill needs In and Out in both the source viewer and the timeline")
    ta, tb = marks
    sa, sb = source
    m = p.media[media_id]
    if not m.still:
        sb = min(sb, m.frames - 1)
    tl_frames, src_frames = tb - ta + 1, sb - sa + 1
    if tl_frames < 1 or src_frames < 1:
        raise EditError("the In / Out leave nothing to fill")
    if m.still or tl_frames == src_frames:
        return overwrite(p, media_id, playhead, marks, (sa, sb) if not m.still else (None, None))
    pct = src_frames / tl_frames * 100
    try:
        speed.check(pct)
    except ValueError as e:
        raise EditError(f"filling {tl_frames} frames with {src_frames} needs {pct:.0f} %: {e}") from None
    v, a = _destinations(p, media_id)
    for tid in (v, a):
        if tid:
            p.clear(p.track(tid), ta, tb + 1)
    short = min(src_frames, tl_frames)
    made = p.place(media_id, v, a, ta, sa, sa + short - 1)
    for c in made:
        c.props["retime"] = ((0, pct, float(sa)),)
        c.src_in, c.src_out = 0, tl_frames - 1
        speed.tidy(c)
    return [c.id for c in made]


def ripple_overwrite(p: Project, media_id: str, playhead: int, marks=(None, None), source=(None, None)) -> list[str]:
    """Shift+F10: the timeline's In..Out (else the destination clip under the playhead) is replaced by the source clip
    and everything after it moves by the difference in length (Resolve's Ripple Overwrite)."""
    if marks[0] is not None and marks[1] is not None:
        a, b = marks[0], marks[1] + 1
    else:
        v, au = _destinations(p, media_id)
        t = p.track(v or au)
        old = t.at(playhead)
        if old is None:
            raise EditError(f"there's no clip on {t.name} at the playhead (or In / Out on the timeline) to replace")
        a, b = old.start, old.end
    v, au = _destinations(p, media_id)
    p.delete_range(a, b, p.ripple_ids(v, au))
    return insert(p, media_id, a, (None, None), source)


# ================================================================ Match Frame (F) and Mark Clip (X)
def clips_at(p: Project, playhead: int) -> list[str]:
    """Shift+V (Resolve's Select Clip at Playhead): every clip under the playhead on tracks that aren't locked or
    hidden (captions too: a subtitle track is a track like the others)."""
    out = []
    for t in p.tracks:
        if t.locked or t.hidden:
            continue
        out += [c.id for c in t.clips if c.start <= playhead < c.end]
    return out


def clip_under(p: Project, playhead: int, selected=()) -> Clip | None:
    """The clip Resolve's F / X act on at the playhead: a chosen clip under it first, else the topmost visible video
    track's, else the first audio track's (hidden = muted tracks are skipped, as Resolve's disabled ones are)."""
    def at(t):
        return next((c for c in t.clips if c.start <= playhead < c.end), None)
    for t in p.tracks:
        c = at(t)
        if c is not None and c.id in selected:
            return c
    for t in reversed(p.video_tracks()):
        c = at(t)
        if c is not None and not t.hidden:
            return c
    for t in p.audio_tracks():
        c = at(t)
        if c is not None and not t.hidden:
            return c
    return None


def match_frame(p: Project, playhead: int, selected=()) -> tuple[str, int]:
    """Timeline -> source (F): (media id, the frame of the file the playhead shows), counting speed changes."""
    from . import speed
    c = clip_under(p, playhead, selected)
    if c is None:
        raise EditError("There's no clip under the playhead to match.")
    m = p.media.get(c.media)
    if m is None or m.kind != "file":
        raise EditError(f"{m.name if m else 'This clip'} has no source file to match.")
    w = c.src_in + (playhead - c.start)
    frame = int(round(speed.source_at(c, w))) if speed.retimed(c) else w
    last = int(round(STILL_SECONDS * p.rate)) - 1 if m.still else m.frames - 1
    return m.id, max(0, min(frame, last))


def matching_frames(p: Project, media_id: str, frame: int) -> list[int]:
    """Source -> timeline (F in the source viewer): every timeline frame showing frame `frame` of the media, first
    first (unretimed clips only map exactly, so retimed ones are matched to their nearest frame)."""
    from . import speed
    found = []
    for t in p.tracks:
        for c in t.clips:
            if c.media != media_id:
                continue
            if speed.retimed(c):
                best = min(range(c.src_in, c.src_out + 1), key=lambda w: abs(speed.source_at(c, w) - frame))
                if abs(speed.source_at(c, best) - frame) < 1:
                    found.append(c.start + best - c.src_in)
            elif c.src_in <= frame <= c.src_out:
                found.append(c.start + frame - c.src_in)
    return sorted(set(found))


def clip_marks(p: Project, playhead: int, selected=()) -> tuple[int, int]:
    """Mark Clip (X): the In / Out around the clip under the playhead."""
    c = clip_under(p, playhead, selected)
    if c is None:
        raise EditError("There's no clip under the playhead to mark.")
    return c.start, c.end - 1


# ================================================================ Clip Enable (D), Link Clips (Ctrl+Alt+L), clip colour
CLIP_COLORS = ("pink", "rose", "red", "orange", "amber", "peach", "pearl", "onyx")   # markers.COLORS' names


def set_media_color(p: Project, media_ids, color: str | None) -> int:
    """Resolve's media pool Clip Color: the colour on these pool items (None clears it). Timeline clips of that
    media without a colour of their own show it. Returns how many items changed."""
    if color is not None and color not in CLIP_COLORS:
        raise EditError(f"There's no clip colour called {color}.")
    n = 0
    for mid in media_ids:
        m = p.media.get(mid)
        if m is None or m.kind in ("title", "subtitle"):
            continue
        new = color or ""
        if m.color != new:
            m.color = new
            n += 1
    return n


DUPLICABLE = ("file", "subclip")                    # pool items Duplicate Clip copies (others own an inside by id)


def duplicate_media(p: Project, media_ids) -> list[str]:
    """Resolve's media pool Duplicate Clip: a second pool item for the same file (or subclip), named "<name> Copy",
    in the same bin, with the original's metadata, colour, markers, attributes, proxy link and transcript; nothing on
    the timeline changes. Returns the new ids. EditError when none of them can be copied."""
    made = []
    for mid in media_ids:
        m = p.media.get(mid)
        if m is None or m.kind not in DUPLICABLE:
            continue
        twin = copy.deepcopy(m)
        twin.id = p.new_id("m")
        taken = {x.name for x in p.media.values()}
        name, n = f"{m.name} Copy", 2
        while name in taken:
            name, n = f"{m.name} Copy {n}", n + 1
        twin.name = name
        p.media[twin.id] = twin
        if mid in p.transcripts:
            p.transcripts[twin.id] = copy.deepcopy(p.transcripts[mid])
        made.append(twin.id)
    if not made:
        raise EditError("Only clips of files and subclips can be duplicated.")
    return made


def media_color(p: Project, clip) -> str:
    """A timeline clip's colour as shown: its own, else its media's (the track's comes after both)."""
    own = clip.props.get("clip_color")
    if own:
        return own
    m = p.media.get(clip.media)
    return m.color if m is not None else ""


def on_track(p: Project, track_id: str) -> set:
    """Every clip on one track (Select All Clips on Track)."""
    return {c.id for c in p.track(track_id).clips}


def _clips(p: Project, clip_ids):
    out = []
    for i in clip_ids:
        try:
            out.append(p.find(i))
        except KeyError:
            pass
    return out


def toggle_enabled(p: Project, clip_ids) -> bool:
    """Resolve's D: switch the chosen clips off (a switched-off clip plays nothing; what's under it shows), or on
    again when every one of them is off. Returns whether they are on now."""
    found = [(t, c) for t, c in _clips(p, clip_ids) if t.kind != "subtitle"]
    if not found:
        raise EditError("Choose the clips to switch on or off first.")
    locked = [t.name for t, _c in found if t.locked]
    if locked:
        raise EditError(f"{locked[0]} is locked.")
    on = all(c.props.get("disabled") for _t, c in found)
    for _t, c in found:
        if on:
            c.props.pop("disabled", None)
        else:
            c.props["disabled"] = True
    return on


def link_clips(p: Project, clip_ids) -> bool:
    """Resolve's Link Clips: the chosen clips move, trim and split together (one link). When they are already one
    link, it is undone (Unlink): each clip goes its own way. Returns whether they are linked now."""
    found = [(t, c) for t, c in _clips(p, clip_ids) if t.kind != "subtitle"]
    if not found:
        raise EditError("Choose the clips to link or unlink first.")
    links = {c.link for _t, c in found}
    if len(found) == 1 or (len(links) == 1 and None not in links):
        if all(c.link is None for _t, c in found):
            raise EditError("Choose two or more clips to link.")
        for _t, c in found:
            c.link = None
        return False
    link = p.new_id("l")
    for _t, c in found:
        c.link = link
    return True


def set_clip_color(p: Project, clip_ids, color: str | None) -> None:
    """Resolve's Clip Color: one of the family's eight, or None for the clip's own colour."""
    if color is not None and color not in CLIP_COLORS:
        raise EditError(f"There's no clip colour called {color}.")
    found = _clips(p, clip_ids)
    if not found:
        raise EditError("Choose the clips to colour first.")
    for _t, c in found:
        if color is None:
            c.props.pop("clip_color", None)
        else:
            c.props["clip_color"] = color


def clips_with_color(p: Project, color: str | None) -> list[str]:
    """Resolve's Timeline > Select Clips with Clip Color: every clip of the open timeline showing that colour (its
    own, else its media pool colour: `media_color`; None = the clips showing none), on tracks that aren't locked (a
    locked track's clips can't be chosen)."""
    if color is not None and color not in CLIP_COLORS:
        raise EditError(f"There's no clip colour called {color}.")
    return [c.id for t in p.tracks if not t.locked for c in t.clips if media_color(p, c) == (color or "")]


def duplicate_move(p: Project, clip_ids, delta: int, track_delta: int = 0) -> list[str]:
    """Resolve's Alt+drag: the clips (and their linked clips) stay where they are and copies land `delta` frames
    later (video copies `track_delta` tracks up), overwriting what's there. The copies get new ids and links; a
    transition stays only on the originals. Returns the copies' ids."""
    if not delta and not track_delta:
        raise EditError("Drag the copy somewhere else: it would land on the clip itself.")
    found = _clips(p, p.linked([c.id for _t, c in _clips(p, clip_ids)])) if clip_ids else []
    if not found:
        raise EditError("Choose the clips to copy first.")
    if any(c.start + delta < 0 for _t, c in found):
        raise EditError("The copy would start before the timeline.")
    links: dict[str, str] = {}
    made = []
    for t, c in found:
        p._writable(t)
        n = copy.deepcopy(c)
        n.id = p.new_id("c")
        if n.link:
            n.link = links.setdefault(n.link, p.new_id("l"))
        t.clips.append(n)
        made.append(n.id)
    p.move(made, delta, track_delta)
    return made


def shuffle_insert(p: Project, clip_ids, delta: int) -> list[str]:
    """Resolve's Ctrl+Shift+drag (shuffle insert): the clips (and their linked clips) come out and the gap closes on
    every rippling track, then they go back in at the edit on their (picture's) track nearest to `delta` frames from
    where they started, pushing what's there on, so the timeline's length and every track's sync stay. Returns the clips' new ids (pasted: new ids, as Ctrl+Shift+V)."""
    found = _clips(p, p.linked([c.id for _t, c in _clips(p, clip_ids)])) if clip_ids else []
    if not found:
        raise EditError("Choose the clips to move first.")
    if not delta:
        raise EditError("Drag the clips somewhere else to move them.")
    for t, _c in found:
        p._writable(t)
    a = min(c.start for _t, c in found)
    b = max(c.end for _t, c in found)
    to = a + delta
    if to < 0:
        raise EditError("The clips would start before the timeline.")
    copied = copy_clips(p, [c.id for _t, c in found])
    lead = next((t for t, _c in found if t.kind == "video"), found[0][0])
    p.delete_range(a, b, p.ripple_ids(*{t.id for t, _c in found}))
    cuts = {0} | {c.start for c in lead.clips} | {c.end for c in lead.clips}
    to = min(sorted(cuts), key=lambda f: (abs(f - to), f))   # Resolve lands it on the nearest edit, never mid-clip
    return paste(p, copied, to, insert=True)


# ================================================================ Swap Clips (Ctrl+Shift+, / .), Delete Gaps
def swap_clips(p: Project, clip_id: str, direction: int) -> None:
    """Resolve's Swap Clips: the clip changes places with the next clip on its track to the left (direction -1,
    Ctrl+Shift+,) or the right (+1, Ctrl+Shift+.); a gap between them stays where it is. Each clip's linked clips
    move with it, so picture and sound stay in sync; refused when one would land on another clip."""
    t, c = p.find(clip_id)
    others = sorted((x for x in t.clips if x is not c), key=lambda x: x.start)
    side = [x for x in others if x.end <= c.start] if direction < 0 else [x for x in others if x.start >= c.end]
    if not side:
        raise EditError(f"There's no clip to the {'left' if direction < 0 else 'right'} of {p.media[c.media].name} "
                        f"on {t.name} to swap with.")
    n = side[-1] if direction < 0 else side[0]
    first, second = (n, c) if direction < 0 else (c, n)            # in timeline order, before the swap
    gap = second.start - first.end
    moves = {second.id: first.start - second.start,                # the later one goes to the earlier's place
             first.id: first.start + second.frames + gap - first.start}
    group: dict[str, int] = {}
    for cid, delta in moves.items():
        for i in p.linked([cid]):
            if i in group and group[i] != delta:
                raise EditError("Those two clips are linked to each other: unlink them first (Ctrl+Alt+L).")
            group[i] = delta
    moving = {i: p.find(i) for i in group}
    for tt, _x in moving.values():
        p._writable(tt)
    spans = {i: (x.start + group[i], x.end + group[i]) for i, (_tt, x) in moving.items()}
    for i, (tt, x) in moving.items():
        a, b = spans[i]
        if a < 0:
            raise EditError("The swap would move a clip before the start of the timeline.")
        for y in tt.clips:
            if y.id in group:
                continue
            if y.start < b and a < y.end:
                raise EditError(f"A linked clip would land on {p.media[y.media].name} on {tt.name}: swap refused.")
        for j, (tt2, _y) in moving.items():
            if j != i and tt2 is tt and spans[j][0] < b and a < spans[j][1]:
                raise EditError("The swapped clips would overlap on another track: swap refused.")
    for i, (_tt, x) in moving.items():
        x.start += group[i]
        x.dissolve = 0                                              # a transition belonged to the old neighbour
    for tt in {id(tt): tt for tt, _x in moving.values()}.values():
        tt.clips.sort(key=lambda x: x.start)


def gaps(p: Project) -> list[tuple[int, int]]:
    """The stretches [a, b) before the timeline's last clip where no rippling track (unlocked, Auto Track Selector
    on) has anything (Delete Gaps)."""
    tracks = [t for t in p.tracks if p.ripples(t)]
    spans = sorted((c.start, c.end) for t in tracks for c in t.clips)
    out, at = [], 0
    for a, b in spans:
        if a > at:
            out.append((at, a))
        at = max(at, b)
    return out


def gap_at(p: Project, track_id: str, frame: int) -> tuple[int, int] | None:
    """The gap on a track at `frame`: (end of the clip before it or 0, start of the clip after it); None on a clip or
    after the track's last clip (nothing to close there)."""
    t = next((x for x in p.tracks if x.id == track_id), None)
    if t is None:
        return None
    a = 0
    for c in sorted(t.clips, key=lambda c: c.start):
        if c.start <= frame < c.end:
            return None
        if c.start > frame:
            return (a, c.start) if c.start > a else None
        a = c.end
    return None


def close_gap(p: Project, track_id: str, a: int, b: int) -> int:
    """Resolve's chosen gap + Delete: the gap closes and what follows moves up on every track that ripples (unlocked,
    Auto Track Selector on) and the gap's own track, so picture and sound stay in sync. Refused when another of those
    tracks has something in that stretch: closing it would cut into that clip. Returns the frames removed."""
    t = next((x for x in p.tracks if x.id == track_id), None)
    if t is None or gap_at(p, track_id, a) != (a, b):
        raise EditError("That gap isn't there any more.")
    if t.locked:
        raise EditError("The track is locked.")
    ids = p.ripple_ids(track_id)
    for other in p.tracks:
        if other.id in ids and other.id != track_id and any(c.start < b and c.end > a for c in other.clips):
            raise EditError(f"{other.name} has a clip in that gap: closing it would cut into the clip. Delete the "
                            "gap on every track with Edit > Delete Gaps, or turn that track's Auto Track Selector off.")
    p.delete_range(a, b, ids)
    return b - a


def delete_gaps(p: Project) -> int:
    """Resolve's Edit > Delete Gaps: every stretch where nothing plays on any unlocked track is closed up, so
    picture and sound stay in sync. Returns the frames removed."""
    found = gaps(p)
    if not found:
        raise EditError("There are no gaps to delete.")
    ids = p.ripple_ids()
    for a, b in reversed(found):                                    # from the end: earlier frames don't move first
        p.delete_range(a, b, ids)
    return sum(b - a for a, b in found)


# ================================================================ Trim Start / End to the playhead, Select Clips Forward
def trim_to_playhead(p: Project, frame: int, side: str, ripple: bool, clip_ids=None) -> int:
    """Resolve's Trim Start (Shift+[) / Trim End (Shift+]) and their ripple forms (Ctrl+Shift+[ / ]): the clips under
    the playhead (the chosen ones, else those on every unlocked track) lose the part before ("start") or after
    ("end") the playhead. Ripple keeps the clip's start and moves everything after it on every unlocked track, so
    nothing goes out of sync; otherwise a gap is left. Linked clips trim alike. Returns how many were trimmed."""
    from . import trims
    chosen = set(clip_ids) if clip_ids else None
    done: set[str] = set()
    count = 0
    while True:
        todo = [(t, c) for t in p.tracks if not t.locked and (chosen is not None or p.ripples(t)) for c in t.clips
                if c.start < frame < c.end and c.id not in done and (chosen is None or c.id in chosen)]
        if not todo:
            break
        t, c = todo[0]
        group = p.linked([c.id])
        done.update(group)
        if side == "start":
            delta = frame - c.start
            moved = trims.ripple_trim(p, c.id, "in", delta) if ripple else p.trim(c.id, "in", delta)
        else:
            delta = frame - c.end
            moved = trims.ripple_trim(p, c.id, "out", delta) if ripple else p.trim(c.id, "out", delta)
        count += bool(moved)
    if not count:
        raise EditError("There's no clip under the playhead to trim (the playhead must be inside a clip, not on "
                        "its first frame).")
    return count


def fade_to_playhead(p: Project, frame: int, side: str, clip_ids=None) -> int:
    """Resolve's Fade In to Playhead / Fade Out from Playhead: the clips under the playhead (the chosen ones, else
    those on every unlocked video and audio track) fade in from their start to the playhead ("in") or out from the
    playhead to their end ("out"). The other fade is shortened when the two would overlap. Captions and adjustment
    clips are left alone. Returns how many clips changed."""
    chosen = set(clip_ids) if clip_ids else None
    count = 0
    for t in p.tracks:
        if t.locked or t.kind not in ("video", "audio") or (chosen is None and not p.ripples(t)):
            continue
        for c in t.clips:
            if not (c.start < frame < c.end) or (chosen is not None and c.id not in chosen) or p.is_adjustment(c):
                continue
            n = c.end - c.start
            if side == "in":
                c.props["fade_in"] = frame - c.start
                if c.get("fade_out") > n - c.props["fade_in"]:
                    c.props["fade_out"] = n - c.props["fade_in"]
            else:
                c.props["fade_out"] = c.end - frame
                if c.get("fade_in") > n - c.props["fade_out"]:
                    c.props["fade_in"] = n - c.props["fade_out"]
            count += 1
    if not count:
        raise EditError("There's no clip under the playhead to fade (the playhead must be inside a clip, not on its "
                        "first frame).")
    return count


def clips_from(p: Project, frame: int, forward: bool, track_id: str | None = None) -> list[str]:
    """Resolve's Select Clips Forward (Y) / Backward (Ctrl+Y), on every track or one (Alt+Y / Ctrl+Alt+Y): the clips
    from the playhead on (a clip under it included), or up to it."""
    out = []
    for t in p.tracks:
        if track_id is not None and t.id != track_id:
            continue
        if track_id is None and t.props.get("auto") == "off":       # Auto Track Selector off: left out
            continue
        for c in t.clips:
            if (c.end > frame) if forward else (c.start <= frame):
                out.append(c.id)
    return sorted(out)


# ================================================================ Auto Align Clips (based on waveform)
def align_groups(p: Project, ids) -> list[list[str]]:
    """The chosen clips as groups that move together: each clip with what's linked to it. The first group is the one
    that stays put (Resolve's reference): the one with a picture, else the earliest."""
    groups, seen = [], set()
    for i in sorted(ids, key=lambda i: (p.find(i)[1].start, i)):
        if i in seen:
            continue
        g = p.linked([i])
        seen.update(g)
        groups.append(g)
    groups.sort(key=lambda g: (not any(p.find(i)[0].kind == "video" for i in g), min(p.find(i)[1].start for i in g)))
    return groups


def sound_clip(p: Project, group) -> Clip:
    """The clip whose sound a group is aligned by: its audio clip, else its first clip."""
    found = [p.find(i) for i in group]
    return next((c for t, c in found if t.kind == "audio"), found[0][1])


def auto_align(p: Project, ids, envelopes: dict, most: int | None = None) -> dict[str, int]:
    """Resolve's Clip > Auto Align Clips > Based on Waveform: slide every chosen group (a clip and what's linked to
    it) so its sound lines up with the reference group's. `envelopes` = {media id: loudness per media frame}.
    Returns {group's sound clip id: frames moved}. Where a group lands is overwritten, as a drag would."""
    from .multicam import offsets_by_sound
    groups = align_groups(p, ids)
    if len(groups) < 2:
        raise EditError("choose at least two clips that aren't linked to each other")
    clips = [sound_clip(p, g) for g in groups]
    for c in clips:
        m = p.media[c.media]
        if m.kind != "file" or not m.audio or not envelopes.get(c.media):
            raise EditError(f"{p.media[c.media].name} has no sound to align by")
        if c.props.get("retime"):
            raise EditError(f"{p.media[c.media].name} has a speed change: align it before retiming")
    ref = clips[0]
    moved = {}
    for g, c in zip(groups[1:], clips[1:]):
        lag = offsets_by_sound([envelopes[ref.media], envelopes[c.media]], most)[1]
        # the moving media's frame b sounds like the reference media's frame b + lag
        delta = (ref.start - ref.src_in + lag + c.src_in) - c.start
        if delta:
            p.move(g, delta)
        moved[c.id] = delta
    return moved


# ================================================================ Change Clip Duration (Ctrl+D)
def change_duration(p, ids, frames: int, ripple: bool) -> dict[str, int]:
    """Resolve's Change Clip Duration: each chosen clip (with its linked ones, once per link) gets `frames` frames by
    moving its tail. Ripple: later clips on every unlocked track move with it (`trims.ripple_trim`); else the tail
    stops at the next clip on the track (`Project.trim`). Captions and stills / titles may grow freely; file clips stop
    at their source's end. Returns {clip id: frames it has now} for the clips asked about."""
    from . import trims
    if frames < 1:
        raise EditError("A clip needs at least one frame.")
    done, out = set(), {}
    for i in ids:
        if i in done:
            continue
        group = p.linked([i])
        done.update(group)
        c = p.find(i)[1]
        delta = frames - c.frames
        if delta:
            if ripple:
                trims.ripple_trim(p, i, "out", delta)
            else:
                p.trim(i, "out", delta)
        out[i] = p.find(i)[1].frames
    return out


# ================================================================ Delete Track / Delete Empty Tracks / Mark Selection
def _renumber(p):
    """V1, V2 ... / A1 ... / ST1 ... again in track order (Resolve renumbers after a delete); a renamed track keeps
    its name."""
    import re
    n = {"video": 0, "audio": 0, "subtitle": 0}
    letters = {"video": "V", "audio": "A", "subtitle": "ST"}
    for t in p.tracks:
        n[t.kind] += 1
        if re.fullmatch(r"(V|A|ST)\d+", t.name):
            t.name = f"{letters[t.kind]}{n[t.kind]}"


def delete_tracks(p, ids) -> int:
    """Delete these tracks and their clips (Resolve's Delete Track). A clip linked to one on a deleted track keeps
    going on its own. At least one video and one audio track stay; locked tracks are refused."""
    ids = set(ids)
    gone = [t for t in p.tracks if t.id in ids]
    for t in gone:
        p._writable(t)
    for kind, word in (("video", "video"), ("audio", "audio")):
        left = [t for t in p.tracks if t.kind == kind and t.id not in ids]
        if not left and any(t.kind == kind for t in gone):
            raise EditError(f"The timeline keeps at least one {word} track.")
    links = {c.link for t in gone for c in t.clips} - {None}
    p.tracks = [t for t in p.tracks if t.id not in ids]
    for link in links:                                    # a link left with one clip is no link
        left = [c for t in p.tracks for c in t.clips if c.link == link]
        if len(left) == 1:
            left[0].link = None
    _renumber(p)
    return len(gone)


def empty_tracks(p) -> list[str]:
    """Unlocked tracks with no clips, leaving the first video and the first audio track."""
    out = []
    for kind in ("video", "audio", "subtitle"):
        ts = [t for t in p.tracks if t.kind == kind]
        keep = 1 if kind in ("video", "audio") and not any(t.clips for t in ts) else 0
        empty = [t for t in ts if not t.clips and not t.locked]
        out += [t.id for t in empty[keep:]]
    return out


def selection_marks(p, ids) -> tuple[int, int]:
    """Shift+A (Mark Selection): In at the first chosen clip's start, Out at the last one's last frame."""
    clips = [p.find(i)[1] for i in ids]
    if not clips:
        raise EditError("Choose the clips to mark first.")
    return min(c.start for c in clips), max(c.end for c in clips) - 1


# ================================================================ Auto Track Selector
def set_auto(p: Project, track_id: str, on: bool | None = None) -> bool:
    """Resolve's Auto Track Selector (the box in the track head): switch it on / off (None = toggle). Returns the new
    state."""
    t = p.track(track_id)
    if t.kind == "subtitle":
        raise EditError("Subtitle tracks have no Auto Track Selector.")
    on = (t.props.get("auto") == "off") if on is None else on
    if on:
        t.props.pop("auto", None)
    else:
        t.props["auto"] = "off"
    return on


# ================================================================ Move clips up / down a track (Alt+Up / Alt+Down)
def move_track(p, ids, up: bool) -> list[str]:
    """Resolve's Alt+Up / Alt+Down: each chosen clip goes one track up or down the screen at the same time (picture:
    V1 -> V2 is up; sound: A2 -> A1 is up, since audio tracks are listed downwards). Only the chosen clips move (choose
    the sound too to move it), the landing is overwritten as a drag would, and a transition into a moved clip is dropped
    (its cut stays behind). Refused when a clip has no track there, a track is locked, or a caption is chosen. Returns
    the moved clips' ids."""
    found = [p.find(i) for i in dict.fromkeys(ids)]
    if not found:
        raise EditError("Choose the clips to move first.")
    plan = []
    for t, c in found:
        if t.kind == "subtitle":
            raise EditError("Captions stay on their subtitle track.")
        same = [x for x in p.tracks if x.kind == t.kind]
        step = (1 if up else -1) if t.kind == "video" else (-1 if up else 1)
        i = same.index(t) + step
        if not 0 <= i < len(same):
            raise EditError(f"There's no {t.kind} track {'above' if up else 'below'} {t.name}.")
        to = same[i]
        p._writable(t)
        p._writable(to)
        plan.append((t, c, to))
    moving = {c.id for _t, c, _to in plan}
    for t, c, _to in plan:
        t.clips.remove(c)
    for _t, c, to in plan:
        c.dissolve = 0
        p.clear(to, c.start, c.end, keep=moving)
        to.clips.append(c)
        to.sort()
    return [c.id for _t, c, _to in plan]


# ================================================================ the track head's menu (Resolve's)
def screen_order(p: Project) -> list:
    """The tracks as the EDIT timeline draws them, top to bottom (TimelineView.lanes)."""
    subs = [t for t in p.tracks if t.kind == "subtitle"]
    return list(reversed(subs)) + list(reversed(p.video_tracks())) + p.audio_tracks()


def move_track_order(p: Project, track_id: str, up: bool) -> None:
    """Resolve's Move Track Up / Down: swap the track with its neighbour of the same kind on screen (a video track
    above another plays over it), then V1 / A1 / ST1 are numbered again in the new order. Clips go with their track."""
    t = p.track(track_id)
    same = [x for x in screen_order(p) if x.kind == t.kind]
    i = same.index(t)
    j = i - 1 if up else i + 1
    if not 0 <= j < len(same):
        word = {"video": "video", "audio": "audio", "subtitle": "subtitle"}[t.kind]
        raise EditError(f"{t.name} is already the {'top' if up else 'bottom'} {word} track.")
    a, b = p.tracks.index(t), p.tracks.index(same[j])
    p.tracks[a], p.tracks[b] = p.tracks[b], p.tracks[a]
    _renumber(p)


def rename_track(p: Project, track_id: str, name: str) -> None:
    """Resolve's track name (double-click it, or Change Track Name): any words up to 32 letters; empty is refused."""
    name = " ".join(str(name).split())
    if not name:
        raise EditError("A track needs a name.")
    if len(name) > 32:
        raise EditError("Track names can be at most 32 letters long.")
    p.track(track_id).name = name


def set_track_color(p: Project, track_id: str, color: str | None) -> None:
    """Resolve's Change Track Color: clips on the track without a clip colour of their own take it (None: none)."""
    if color is not None and color not in CLIP_COLORS:
        raise EditError(f"There's no track colour called {color}.")
    t = p.track(track_id)
    if color is None:
        t.props.pop("track_color", None)
    else:
        t.props["track_color"] = color


def add_track_next_to(p: Project, track_id: str, above: bool = True):
    """Resolve's Add Track on a track's head: a new empty track of the same kind just above (or below) it on screen,
    numbered in order with the others."""
    ref = p.track(track_id)
    t = p.add_track(ref.kind)
    p.tracks.remove(t)
    i = p.tracks.index(ref)
    later = (ref.kind != "audio") == above          # video / subtitles go up the list as they go up the screen
    p.tracks.insert(i + 1 if later else i, t)
    _renumber(p)
    return t


def duplicate_track(p: Project, track_id: str):
    """Resolve's Duplicate Track (a track head's menu): a copy of the track, its settings and every clip on it, just
    above it on screen (audio: just below, as its tracks go down the screen). The copies get new ids; a copy linked to
    a clip on another track loses the link (the original keeps it), links between the track's own clips are kept as
    new links. A renamed track's copy is called "<name> Copy". Locked tracks can't be copied onto, but copying from
    one is fine: the copy starts unlocked."""
    import re
    ref = p.track(track_id)
    t = add_track_next_to(p, track_id, above=ref.kind != "audio")
    t.hidden = ref.hidden
    t.props = copy.deepcopy({k: v for k, v in ref.props.items() if k != "patch"})
    if not re.fullmatch(r"(V|A|ST)\d+", ref.name):
        t.name = f"{ref.name} Copy"
    counts: dict = {}
    for c in ref.clips:
        if c.link:
            counts[c.link] = counts.get(c.link, 0) + 1
    links: dict = {}
    for c in ref.clips:
        n = copy.deepcopy(c)
        n.id = p.new_id("c")
        if n.link:
            n.link = links.setdefault(n.link, p.new_id("l")) if counts[n.link] > 1 else None
        t.clips.append(n)
    t.clips.sort(key=lambda c: c.start)
    return t


# ================================================================ Show Duplicate Frames (Resolve's View menu)
def duplicate_frames(p: Project) -> dict:
    """{clip id: [(first, last timeline frame, colour name), ...]}: the parts of video clips on the open timeline whose
    source frames are also used by another video clip (the same file, overlapping In..Out). Each file with duplicates
    gets its own colour (markers.COLORS in turn), so the two uses show as a pair. Switched-off, retimed, still, title
    and nested clips are left out (their frames aren't a file's frames one to one)."""
    from . import speed
    uses: dict = {}
    for t in p.video_tracks():
        for c in t.clips:
            m = p.media.get(c.media)
            if m is None or c.props.get("disabled") or speed.retimed(c):
                continue
            if m.kind == "subclip":
                key, off = m.parent, m.sub_in
            elif m.kind == "file" and not m.still:
                key, off = m.id, 0
            else:
                continue
            uses.setdefault(key, []).append((c, c.src_in + off, c.src_out + off))
    colours, n, out = list(markers.COLORS), 0, {}
    for key in sorted(uses, key=lambda k: min(c.start for c, _, _ in uses[k])):
        found = False
        lst = sorted(uses[key], key=lambda u: (u[0].start, u[0].id))
        for i, (a, a0, a1) in enumerate(lst):
            for b, b0, b1 in lst[i + 1:]:
                lo, hi = max(a0, b0), min(a1, b1)
                if lo > hi:
                    continue
                found = True
                colour = colours[n % len(colours)]
                for c, s0 in ((a, a0), (b, b0)):
                    out.setdefault(c.id, []).append((c.start + lo - s0, c.start + hi - s0, colour))
        n += found
    for cid, spans in out.items():                     # a clip repeated by several others: one bar per stretch
        merged = []
        for first, last, colour in sorted(spans):
            if merged and first <= merged[-1][1] + 1:
                merged[-1] = (merged[-1][0], max(merged[-1][1], last), colour)
            else:
                merged.append((first, last, colour))
        out[cid] = merged
    return out


# ================================================================ Clip > Audio level keys (Resolve's Ctrl+Alt+= / -)
LEVEL_MIN, LEVEL_MAX = -60.0, 12.0          # the inspector's volume range


def change_level(p, clip_ids, db: float) -> int:
    """Raise / lower the sound of the chosen clips by `db`: their audio clips, and the audio linked to a chosen video
    clip (so Ctrl+Alt+= on a picture works with linked selection off, as in Resolve). A clip with volume points has
    every point moved; each value clamped to LEVEL_MIN..LEVEL_MAX. Locked tracks refuse; returns the clips changed."""
    ids = set(clip_ids)
    links = {p.find(i)[1].link for i in ids} - {None}
    changed = 0
    for t in p.audio_tracks():
        for c in t.clips:
            if c.id not in ids and (c.link is None or c.link not in links):
                continue
            p._writable(t)
            clamp = lambda v: round(max(LEVEL_MIN, min(LEVEL_MAX, v + db)), 1)
            pts = c.props.get("points")
            if pts:
                c.props["points"] = tuple((f, clamp(v)) for f, v in pts)
            else:
                c.props["volume"] = clamp(float(c.get("volume")))
            changed += 1
    if not changed:
        raise EditError("Choose clips with sound to change their level.")
    return changed


def set_zoom_link(p, ids, linked: bool) -> int:
    """Resolve's chain between Zoom X and Zoom Y on video clips. Unlinking starts Zoom Y where Zoom X is (its keys
    copied), so nothing moves; linking again drops Zoom Y and the clip is `zoom` both ways. Returns clips changed."""
    n = 0
    for t in p.video_tracks():
        for c in t.clips:
            if c.id not in ids or bool(c.get("zoom_unlinked")) == (not linked):
                continue
            ks = dict(c.props.get("keys") or {})
            if linked:
                c.props.pop("zoom_unlinked", None)
                c.props.pop("zoom_y", None)
                ks.pop("zoom_y", None)
            else:
                c.props["zoom_unlinked"] = True
                c.props["zoom_y"] = float(c.get("zoom"))
                if "zoom" in ks:
                    ks["zoom_y"] = ks["zoom"]
            if ks:
                c.props["keys"] = ks
            else:
                c.props.pop("keys", None)
            n += 1
    if not n:
        raise EditError("Choose a video clip to link or unlink its zoom.")
    return n


def set_poster(p, media_ids, frame: int | None) -> int:
    """Resolve's Set Poster Frame (a file frame) / Clear Poster Frame (None) for the pool's thumbnails: video files and
    subclips only (pictures, titles, compound clips and timelines keep theirs). Returns how many changed."""
    n = 0
    for mid in media_ids:
        m = p.media.get(mid)
        if m is None or m.kind not in ("file", "subclip") or not m.video or m.still:
            continue
        if frame is None:
            new = -1
        else:
            lo = m.sub_in if m.kind == "subclip" else 0
            new = max(lo, min(lo + m.frames - 1, int(frame)))
        if m.poster != new:
            m.poster = new
            n += 1
    if not n:
        raise EditError("Choose a video clip to set its poster frame." if frame is not None
                        else "None of the chosen clips has a poster frame.")
    return n


# ================================================================ Join Clip (Alt+\)
def join_at(p, frame: int, track_ids=None) -> int:
    """Resolve's Join Clip: on each track (the given ones, else every unlocked one) the cut at `frame` is put back
    when it is a through edit: the clip ending there and the one starting there come from the same recording carrying
    straight on, with the same settings (Project.glue's rule). Returns how many cuts were joined."""
    joins = 0
    for t in p.tracks:
        if t.locked or (track_ids is not None and t.id not in track_ids):
            continue
        c = next((x for x in t.clips if x.end == frame), None)
        if c is not None and p._glue_partner(t, c) is not None:
            joins += p.glue(c.id, linked=False)
    if not joins:
        raise EditError("there's no through edit at the playhead to join (only a cut put back: the same recording "
                        "carrying straight on, with the same settings)")
    return joins


# ================================================================ the CUT page's Smart Insert
def nearest_edit(p, frame: int) -> int:
    """The edit point nearest a frame (Resolve's Smart Insert lands there, never mid-clip): the timeline's start and
    every clip's start and end on unlocked video and audio tracks; a tie goes to the earlier one."""
    cuts = {0}
    for t in p.tracks:
        if t.kind in ("video", "audio") and not t.locked:
            for c in t.clips:
                cuts.add(c.start)
                cuts.add(c.end)
    return min(sorted(cuts), key=lambda f: (abs(f - frame), f))


def split_sound(p: Project, ids, audio_marks) -> None:
    """Resolve's split edit (0.322.0): the source viewer's own Audio In / Out move the sound placed with a picture
    (`ids`, the clips an edit key just made) so it starts / ends on other frames than the picture: an Audio In before
    the picture's In starts the sound early (a J cut), an Audio Out after its Out lets it run on (an L cut). The
    sound keeps the picture's sync (source frame f lands where the picture's frame f is) and overwrites what's on its
    track there. A mark left unset follows the picture's."""
    ai, ao = audio_marks
    if ai is None and ao is None:
        return
    for cid in list(ids):
        t, v = p.find(cid)
        if t.kind != "video" or not v.link:
            continue
        m = p.media[v.media]
        for aid in [i for i in ids if i != cid]:
            at, a = p.find(aid)
            if at.kind != "audio" or a.link != v.link:
                continue
            s_in = v.src_in if ai is None else ai
            s_out = v.src_out if ao is None else ao
            if not m.still:
                s_out = min(s_out, m.frames - 1)
            if s_in > s_out:
                raise EditError("the Audio In is after the Audio Out")
            start = v.start + (s_in - v.src_in)
            if start < 0:
                raise EditError(f"the sound would start {-start} frames before the timeline does: put the picture "
                                "later or the Audio In nearer the In")
            at.clips.remove(a)
            new = Clip(a.id, a.media, start, s_in, s_out, a.link)
            new.props = a.props
            p.clear(at, new.start, new.end)
            at.clips.append(new)
            at.sort()


# ================================================================ Lock / show every track of a kind (0.417.0)
TRACK_FLAGS = ("locked", "hidden")


def set_all_tracks(p: Project, kind: str, flag: str, on: bool) -> int:
    """Every track of `kind` (video / audio / subtitle) locked / hidden (muted for sound) or not; how many changed."""
    if flag not in TRACK_FLAGS or kind not in ("video", "audio", "subtitle"):
        raise EditError(f"Can't set {flag} on {kind} tracks.")
    changed = 0
    for t in p.tracks:
        if t.kind == kind and getattr(t, flag) != bool(on):
            setattr(t, flag, bool(on))
            changed += 1
    return changed
