"""AAF (Avid's interchange, Resolve's File > Export / Import > Timeline .aaf), no Qt, no MLT.

Written and read with pyaaf2 (MIT, pure Python): a CompositionMob for the timeline, one picture slot per video lane
and one sound slot per audio lane, each a Sequence of Filler / SourceClip / Transition. Every file is a MasterMob
pointing at a file SourceMob whose descriptor carries a NetworkLocator (the file's URL), as Resolve and Media Composer
write for linked (AMA) media. A dissolve is a Transition with a VideoDissolve / MonoAudioDissolve operation, centred on
its cut as the EDL writes it: the outgoing clip runs past the cut by the frames after it, the incoming one starts the
frames before it earlier, and the Transition's length overlaps them (CutPoint = the frames before)."""
from __future__ import annotations

import os
from fractions import Fraction
from pathlib import Path

from .interchange import Item, Parsed, file_url, items_of, url_path
from .project import EditError, Project

KINDS = {"video": "picture", "audio": "sound"}


def _rate(p: Project) -> str:
    n, d = p.fps
    return f"{n}/{d}" if d != 1 else str(n)


def _source(f, it: Item, rate: str, frames: int, video: bool, audio: bool):
    """A file SourceMob (picture slot 1, sound slot 2 as present) and its MasterMob; returns the master and the slot
    ids by kind."""
    src = f.create.SourceMob(it.name)
    if video and audio:
        d = f.create.MultipleDescriptor()
        d["FileDescriptors"].value = [_descriptor(f, "picture", rate, frames), _descriptor(f, "sound", rate, frames)]
    else:
        d = _descriptor(f, "picture" if video else "sound", rate, frames)
    d["SampleRate"].value = rate
    d["Length"].value = frames
    loc = f.create.NetworkLocator()
    loc["URLString"].value = file_url(it.path)
    d["Locator"].append(loc)
    src.descriptor = d
    f.content.mobs.append(src)
    master = f.create.MasterMob(it.name)
    f.content.mobs.append(master)
    slots = {}
    for slot_id, kind, on in ((1, "picture", video), (2, "sound", audio)):
        if on:
            s = src.create_empty_slot(edit_rate=rate, media_kind=kind, slot_id=slot_id)
            s.segment.length = frames
            ms = master.create_timeline_slot(rate, slot_id)
            ms.segment = src.create_source_clip(slot_id, 0, frames)
            slots[kind] = slot_id
    return master, slots


def _descriptor(f, kind: str, rate: str, frames: int):
    if kind == "picture":
        d = f.create.CDCIDescriptor()
        d["ComponentWidth"].value = 8
        d["HorizontalSubsampling"].value = 2
        d["ImageAspectRatio"].value = "16/9"
        d["StoredWidth"].value = 1920
        d["StoredHeight"].value = 1080
        d["FrameLayout"].value = "FullFrame"
        d["VideoLineMap"].value = [42, 0]
    else:
        d = f.create.PCMDescriptor()
        d["AudioSamplingRate"].value = 48000
        d["Channels"].value = 2
        d["QuantizationBits"].value = 16
        d["BlockAlign"].value = 4
        d["AverageBPS"].value = 192000
    d["SampleRate"].value = rate
    d["Length"].value = frames
    return d


def _dissolve(f, kind: str, length: int, cut: int):
    """A Transition of `length` frames with its cut `cut` frames in."""
    auid, name = (("0c3bea41-fc05-11d2-8a29-0050040ef7d2", "VideoDissolve_2") if kind == "picture" else
                  ("0c3bea44-fc05-11d2-8a29-0050040ef7d2", "MonoAudioDissolve"))
    try:
        op = f.dictionary.lookup_operationdef(auid)
    except Exception:
        op = f.create.OperationDef(auid, name)
        op.media_kind = kind
        op["NumberInputs"].value = 2
        f.dictionary.register_def(op)
    group = f.create.OperationGroup(op, length=length)
    group.media_kind = kind
    tr = f.create.Transition(kind, length)
    tr["OperationGroup"].value = group
    tr["CutPoint"].value = cut
    return tr


def export_aaf(p: Project, path, name: str) -> list[str]:
    """Write the open timeline as AAF (through `<name>.part` then os.replace); returns what was left out."""
    import aaf2
    items, left = items_of(p)
    rate = _rate(p)
    target = Path(path)
    part = target.with_name(target.name + ".part")
    try:
        part.unlink()
    except OSError:
        pass
    masters: dict[str, tuple] = {}
    with aaf2.open(str(part), "w") as f:
        for it in items:
            if it.path in masters:
                continue
            m = next((m for m in p.media.values() if m.path == it.path), None)
            uses = [i for i in items if i.path == it.path]
            frames = max([m.frames if m else 0] + [i.src_out + 1 + i.dissolve for i in uses])
            video = (m.video if m else False) or any(i.kind == "video" for i in uses)
            audio = (m.audio if m else False) or any(i.kind == "audio" for i in uses)
            masters[it.path] = _source(f, it, rate, frames, video, audio)
        comp = f.create.CompositionMob(name)
        comp.usage = "Usage_TopLevel"
        f.content.mobs.append(comp)
        for kind in ("video", "audio"):
            lanes = len(p.video_tracks() if kind == "video" else p.audio_tracks())
            mk = KINDS[kind]
            for lane in range(1, lanes + 1):
                slot = comp.create_empty_sequence_slot(rate, media_kind=mk)
                slot.name = f"{'V' if kind == 'video' else 'A'}{lane}"
                comps = slot.segment.components
                at, last = 0, None
                for it in sorted((i for i in items if i.kind == kind and i.lane == lane), key=lambda i: i.start):
                    before, after = it.dissolve // 2, it.dissolve - it.dissolve // 2
                    joined = bool(it.dissolve) and last is not None and last.start + last.frames == it.start \
                        and it.src_in - before >= 0
                    if it.start > at:
                        comps.append(f.create.Filler(mk, it.start - at))
                    master, slots = masters[it.path]
                    if joined:
                        prev = comps[-1]
                        prev.length = prev.length + after
                        comps.append(_dissolve(f, mk, it.dissolve, before))
                        comps.append(master.create_source_clip(slots[mk], it.src_in - before, it.frames + before))
                    else:
                        comps.append(master.create_source_clip(slots[mk], it.src_in, it.frames))
                    at, last = it.start + it.frames, it
    os.replace(part, target)
    return left


def _path_of(clip) -> str:
    """The file a timeline SourceClip's MasterMob reaches (master -> file SourceMob -> locator), '' when none."""
    mob = clip.mob
    for _ in range(4):
        if mob is None:
            return ""
        d = getattr(mob, "descriptor", None)
        if d is not None:
            for loc in (d["Locator"].value or []) if "Locator" in d.keys() else []:
                url = loc["URLString"].value if "URLString" in loc.keys() else ""
                if url:
                    return url_path(url)
            return ""
        try:
            seg = mob.slot_at(clip.slot_id).segment
        except (IndexError, AttributeError):
            return ""
        nxt = getattr(seg, "mob", None)
        if nxt is None and hasattr(seg, "components"):
            nxt = next((c.mob for c in seg.components if hasattr(c, "mob")), None)
        mob = nxt
    return ""


def parse_aaf(path, fps: float) -> Parsed:
    """The first top-level CompositionMob's picture and sound slots as Items (one lane per slot of a kind)."""
    import aaf2
    try:
        f = aaf2.open(str(path), "r")
    except Exception:
        raise EditError("That isn't an AAF file PR7-VE can read.")
    with f:
        comps = list(f.content.toplevel()) or list(f.content.compositionmobs())
        if not comps:
            raise EditError("That AAF file holds no timeline.")
        comp = comps[0]
        out = Parsed(comp.name or Path(path).stem)
        lanes = {"video": 0, "audio": 0}
        for slot in comp.slots:
            mk = str(slot.media_kind or "").lower()
            kind = "video" if mk == "picture" else "audio" if mk == "sound" else None
            if kind is None:
                continue
            ratio = float(fps) / float(Fraction(str(slot.edit_rate))) if slot.edit_rate else 1.0
            seg = slot.segment
            parts = list(seg.components) if hasattr(seg, "components") else [seg]
            lanes[kind] += 1
            at, cut_in, prev = 0, 0, None
            for c in parts:
                name = type(c).__name__
                n = int(c.length or 0)
                if name == "Transition":
                    cp = int(c["CutPoint"].value or 0) if "CutPoint" in c.keys() else n // 2
                    at -= n
                    if prev is not None:
                        prev.frames -= round((n - cp) * ratio)
                    cut_in = (n, cp)
                    continue
                if name == "SourceClip" and c.mob is not None:
                    start, frames, src = at, n, int(c.start or 0)
                    dissolve = 0
                    if cut_in:
                        tn, cp = cut_in
                        start, frames, src, dissolve = at + cp, n - cp, src + cp, tn
                    item = Item(kind, lanes[kind], round(start * ratio), round(src * ratio), round(frames * ratio),
                                c.mob.name or "Clip", _path_of(c), dissolve=round(dissolve * ratio))
                    if item.frames > 0:
                        out.items.append(item)
                        prev = item
                elif name != "Filler":
                    out.skipped.append(f"{name} at {round(at * ratio)}")
                    prev = None
                at += n
                cut_in = 0
    return out
