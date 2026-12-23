"""A project turned into MLT's timeline (no Qt).

The tractor's tracks, bottom to top: black (so gaps are black, not MLT's white blanks), the video tracks V1, V2 ...,
then the audio tracks. Media with a proxy in use (`proxies`: media id -> file, proxies.chosen) play their pictures
from it; sound stays the original's unless the original is offline. Each video track is composited onto the result below it (`affine`, which honours a clip's
transparency, size and position); each audio track is mixed in (`mix`, summed).

Every clip is its own small playlist holding the cut of its media, with the clip's filters (transform, grade, volume,
pan) attached to that playlist. That wrapper is what keeps the filters through a dissolve: MLT's `mlt_playlist_mix`
re-cuts the two clips from their parent producers, which would drop filters attached to the cuts themselves.

A transition of L frames (transitions.py) sits around the cut: the clip before runs `after` frames past the cut, the
clip after starts `before` frames early (before + after = L; half each when centred), and `mlt_playlist_mix` overlaps
the two through the transition's MLT service (`mix_transition`), so the timeline keeps its length. Kinds that move or
fade one side on its own (push, dip, the audio cross fades) add filters to that clip's wrapper (`out_filters` on the
clip going out, `in_filters` on the one coming in).
"""
from __future__ import annotations

import math
import os
from pathlib import Path

from . import imgseq
from . import audio, automation, auxsends, clipattrs, dustbuster, dynzoom, fx, grade, gradekeys, hwdecode, keys, mlt, nodes, overlays, project_settings, retime, scaling, smoothcut, speed, transitions, vca
from .project import COMPOSITE_MODES, GROUP_GRADE, MATTE_MODES, MAIN, MIX, SOUND, TIMELINE_GRADE, TRANSFORM, Project

PAN_END = 10 ** 7
MONO_SUM = "(val(0)+val(1))/2|(val(0)+val(1))/2"   # a mono track's sum (half each: no louder when both match)
INVERT = "vol -1"                                  # SoX: a gain of -1 turns the wave over                  # pan automation's last panner runs to here (any timeline is shorter)

STILL_SERVICES = {"qimage", "pixbuf"}
TRACK_TAIL = 150                  # frames of map past a tracked clip's end (a transition's tail plays there)
PICTURES = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp", ".tga", ".exr", ".dpx"}
STILL_FRAMES = 25 * 60 * 60          # how long a picture can be on the timeline (an hour at 25 fps)


def probe(engine: mlt.Engine, path) -> dict:
    """What a media file holds, in the engine's frames: the project's `add_media` info."""
    p = engine.media(path)
    try:
        service = p["mlt_service"] or ""
        video = int(p["video_index"] or -1) >= 0 or service in STILL_SERVICES
        audio = int(p["audio_index"] or -1) >= 0
        # a picture: Linux's MLT reads it with its image modules, Windows' engine (no Qt / GDK modules) with FFmpeg
        still = service in STILL_SERVICES or (not audio and Path(path).suffix.lower() in PICTURES)
        return {"frames": STILL_FRAMES if still else p.length, "width": int(p["width"] or p["meta.media.width"] or 0),
                "height": int(p["height"] or p["meta.media.height"] or 0), "video": video, "audio": audio, "still": still,
                "tc": -1 if still else source_tc(p, engine.fps), "streams": len(audio_streams(p)) if audio else 0}
    finally:
        p.close()


def audio_streams(producer) -> list[int]:
    """The file's sound streams as FFmpeg numbers them (MLT's `audio_index` takes these), in order."""
    try:
        n = int(producer["meta.media.nb_streams"] or 0)
    except ValueError:
        n = 0
    return [i for i in range(n) if producer[f"meta.media.{i}.stream.type"] == "audio"]


def native_rate(engine, path) -> float:
    """The frame rate a file was recorded at (0.0 when FFmpeg doesn't say), read after its first frame."""
    try:
        p = engine.media(str(path))
        p.picture(0)
        num, den = p["meta.media.frame_rate_num"], p["meta.media.frame_rate_den"]
        return float(num) / float(den) if num and den and float(den) else 0.0
    except (OSError, ValueError, TypeError, ZeroDivisionError):
        return 0.0


def tc_frames(text, rate: float) -> int:
    """A file's timecode tag ("HH:MM:SS:FF", ";" before the frames for drop frame) -> frames at `rate`, counted as
    Resolve shows it (whole-number base); -1 when it isn't one."""
    import re
    m = re.fullmatch(r"\s*(\d+):(\d\d):(\d\d)[:;.](\d+)\s*", str(text or ""))
    if not m:
        return -1
    h, mi, s, f = (int(x) for x in m.groups())
    base = max(1, round(rate))
    if mi > 59 or s > 59 or f >= base:
        return -1
    return ((h * 60 + mi) * 60 + s) * base + f


def source_tc(producer, rate: float) -> int:
    """The start timecode FFmpeg read from the file: the container's tag, else the first stream that has one."""
    for key in ["meta.attr.timecode.markup"] + [f"meta.attr.{n}.stream.timecode.markup" for n in range(8)]:
        tc = tc_frames(producer[key], rate)
        if tc >= 0:
            return tc
    return -1


def still(engine: mlt.Engine, path: str) -> mlt.Producer:
    """A picture for STILL_FRAMES. FFmpeg (`avformat`, Windows' only picture reader) sees a picture as a one-frame
    video and must only ever be asked for frame 0: asked for another frame first it hands back white, and MLT 7.42's
    (Windows') gives a wrong picture for a later frame at a new size even after frame 0 was read. So the picture is
    its frame 0 played STILL_FRAMES times over (a playlist repeating a one-frame cut). (MLT's `hold` producer isn't
    the answer: asked at a size other than the engine's, as the viewer does, it gives an empty picture.)"""
    p = engine.media(path)
    if (p["mlt_service"] or "") != "avformat":
        p["length"] = STILL_FRAMES
        p["out"] = STILL_FRAMES - 1
        return p
    pl = engine.playlist()
    pl.append(p, 0, 0)
    pl.repeat(0, STILL_FRAMES)
    pl.source = p                      # what it reads (tests)
    return pl


class _All:
    """Every clip: `Timeline(ungraded=ALL)` shows the whole timeline without grades (Bypass Color Grades)."""
    def __contains__(self, _item):
        return True

    def __repr__(self):
        return "ALL"


ALL = _All()


def envelope(engine: mlt.Engine, path: str) -> list[float]:
    """A file's loudness, one peak (0..1) per frame at the engine's rate (multicam's Sync by Sound; the pool's
    waveforms read the same)."""
    import array
    a = engine.media(path)
    try:
        a["video_index"] = -1
        out = []
        for f in range(a.length):
            data = array.array("h", a.sound(f, frequency=8000, channels=1).s16)
            out.append(max((abs(x) for x in data), default=0) / 32768)
        return out
    finally:
        a.close()


ENVELOPES: dict = {}          # (path, frames per second) -> `envelope`: measured once per file for ducking


def cached_envelope(engine: mlt.Engine, path: str) -> list[float]:
    key = (str(path), round(engine.fps, 6))
    if key not in ENVELOPES:
        ENVELOPES[key] = envelope(engine, path)
    return ENVELOPES[key]


def prune(sources: dict, timeline: "Timeline") -> None:
    """Close the title pictures `timeline` doesn't use (each edit of a title's text or look makes a new one) and the
    proxies it doesn't play from (a proxy unlinked, deleted or handling switched: Windows won't delete an open file).
    Call it after the previous build was closed."""
    for key in [k for k in sources if k[0] == "title" and k not in timeline.title_keys]:
        sources.pop(key).close()
    for key in [k for k in sources if ("proxy" in k or "offline" in k) and k not in timeline.proxy_keys]:
        sources.pop(key).close()


def anchor_shift(ax: float, ay: float, zoom: float, rotation: float, zoom_y: float | None = None) -> tuple[float, float]:
    """How far a picture's middle moves (screen pixels, Y down) so the anchor point (ax, ay) from it stays where it
    was while the picture is zoomed by `zoom` and turned `rotation` degrees about its middle (Resolve's positive =
    anticlockwise, as MLT shows it with fix_rotate_x = -rotation): A - turn(zoom x A)."""
    t = math.radians(rotation)
    zx, zy = ax * zoom, ay * (zoom if zoom_y is None else zoom_y)
    rx = zx * math.cos(t) + zy * math.sin(t)
    ry = -zx * math.sin(t) + zy * math.cos(t)
    return ax - rx, ay - ry


# The mask pairs' mask_apply: `distort` so the affine lays the copy over the whole frame. Without it a clip with a
# stretched producer (Scaling's Stretch / Crop, Blanking Fill: frames carrying a forced pixel aspect) got its copy
# fitted into the picture's box, so a power window, Tilt-Shift or the bars' fill did nothing (0.211.0). Fill's frames
# go wrong WITH distort, so it's only for those clips: `mask_apply`.
MASK_APPLY = {"transition.distort": 1}


class Timeline:
    """One build of a project: `producer` plays or renders it. Rebuilt after every edit (it's quick: no file is
    read twice, the media producers are kept in `sources` between builds)."""

    _sending = None              # (aux, send dB) while an aux send's copy of a track is built (auxsends.py)

    def __init__(self, engine: mlt.Engine, project: Project, sources: dict | None = None, ungraded=(),
                 meter=False, proxies: dict | None = None, subtitles: bool = True, nested: tuple = (),
                 length: int = 0, burnin: bool = False, peaks=None, output_gain: float = 0.0, alpha: bool = False,
                 outputs: bool = True, surround: str = ""):
        self.engine, self.project = engine, project
        self.surround = surround          # DELIVER's 5.1: aeval expressions making six channels from the mix, last
        engine.rescale = project_settings.resize_mlt(project)     # Image Scaling's resize filter (viewer and renders)
        self.outputs = outputs            # Output Sizing and Output Blanking (DELIVER's Disable sizing and blanking: off)
        self.alpha = alpha                # Export Alpha: a see-through base instead of black (nested builds too)
        self.output_gain = output_gain    # dB after MAIN's fader, before its limiter: DELIVER's Normalize Audio
        self.peaks = peaks                # media id -> peaks per frame (the pool's analyser) or None: ducking's key
        self.burnin = burnin              # Data Burn-In (burnin.py): the viewer's and DELIVER's builds only
        self.min_length = length          # at least this long (a multicam angle that ends before the others)
        self.nested = tuple(nested)       # the compound clips this build plays the inside of (outermost first)
        self.compound_sources: dict[str, mlt.Producer] = {}    # compound media id -> its inside, built for this build
        self.children: list["Timeline"] = []
        self.subtitles = subtitles        # burn the visible subtitle tracks in (the viewer; DELIVER's "burn into video")
        self.proxies = dict(proxies or {})
        self.meter = meter
        self.loudness = None              # MAIN's loudness_meter (meter=True)
        self.track_index: dict[str, int] = {}     # track id -> its index in the tractor (frame levels)
        self.sources = sources if sources is not None else {}
        # clips shown without their grade (the COLOR page's "before"; ALL = Bypass Color Grades)
        self.ungraded = ungraded if ungraded is ALL else set(ungraded)
        self._smoothed: set[str] = set()   # clips whose Smooth Cut was drawn (smoothcut.py)
        self.problems: list[str] = []     # what couldn't be applied (a LUT file gone)
        self.made: list = []              # everything this build made (not the shared sources): closed with it
        self.title_keys: set = set()      # the title pictures this build uses (`prune` closes the others)
        self.proxy_keys: set = set()      # the proxy producers it uses (likewise)
        self.producer = self._build()

    @property
    def length(self) -> int:
        return self.project.length

    def path(self, media_id: str, kind: str) -> str:
        """The file a track kind reads `media_id` from: its proxy for pictures when one's in use, and for sound too
        when the original is offline (proxies carry the sound)."""
        m = self.project.media[media_id]
        proxy = self.proxies.get(media_id)
        if proxy and (kind == "video" or not Path(m.path).exists()):
            return proxy
        return m.path

    def source(self, media_id: str, kind: str, stretch: float | None = None) -> mlt.Producer:
        """One producer per media, track kind and file: the video one decodes no sound, the audio one no pictures.
        `stretch`: a pixel aspect forced on it (scaling.py: the picture then fills the frame), its own producer."""
        m = self.project.media[media_id]
        if m.kind in ("compound", "timeline"):
            return self.compound_source(media_id)
        path = self.path(media_id, kind)
        if not os.path.exists(path):              # Resolve's Media Offline: black and silent, never a failed build
            key = (media_id, kind, "offline")
            if key not in self.sources:
                self.problems.append(f"{m.name} is offline (File > Relink Media finds it): it plays as black")
                self.sources[key] = self.engine.colour("#000000", max(1, m.frames, 10 ** 6 if m.still else 0))
            self.proxy_keys.add(key)
            return self.sources[key]
        key = (media_id, kind) if path == m.path else (media_id, kind, "proxy", path)
        if stretch:
            key += ("stretch", round(stretch, 6))
        if clipattrs.key(m):
            key += ("attrs",) + clipattrs.key(m)
        hw = self.hw_for(m, kind)
        if hw:
            key += ("hw", hw)
        dust = self.dust_for(m, kind, path)
        if dust:
            key += ("dust",) + dustbuster.key(dust)
        if path != m.path:
            self.proxy_keys.add(key)
        if key not in self.sources:
            if m.seq and path == m.path:              # an image sequence: FFmpeg's image2, a picture a frame
                p = self.engine.media(imgseq.resource(path, m.seq, self.project.rate))
            else:
                p = still(self.engine, m.path) if m.still else self.engine.media(hwdecode.resource(path, hw))
            if kind == "video" and m.audio:
                p["audio_index"] = -1
            if kind == "audio" and m.video:
                p["video_index"] = -1
            if stretch:
                p["force_aspect_ratio"] = f"{stretch:.6f}"
                if getattr(p, "source", None) is not None:
                    # a still's playlist: MLT 7.42 reads the aspect from the picture inside it (filters on the clip then
                    # saw the picture at its own shape: Blanking Fill / Tilt-Shift in Fill drew nothing in the bars)
                    p.source["force_aspect_ratio"] = f"{stretch:.6f}"
            if not m.still:
                for k, v in clipattrs.producer_props(m).items():      # Clip Attributes: levels, orientation, aspect
                    if k == "force_aspect_ratio" and stretch:          # scaling's own aspect already holds it
                        continue
                    p[k] = v
                if clipattrs.frame_rate(m):          # Video Frame Rate: MLT keeps the recorded length; ours is longer
                    p["length"] = max(int(p["length"] or 0), m.frames)
                    p["out"] = int(p["length"]) - 1
                sharpen = clipattrs.superscale(m) if kind == "video" else None
                if sharpen:                                            # Super Scale: the enlarged picture sharpened
                    p.attach(self.engine.filter("avfilter.unsharp", **sharpen))
                lut = clipattrs.input_lut(m) if kind == "video" else None
                if lut:                                                # Input Color Space: log -> Rec.709
                    p.attach(self.engine.filter("avfilter.lut3d", **{"av.file": lut, "av.interp": "tetrahedral"}))
                self._channels(p, m, kind)
                for d in dustbuster.entries(dust) if dust else ():   # Dust Buster: a patch on its one frame
                    if not os.path.exists(d["file"]):
                        self.problems.append(f"A Dust Buster repair of {m.name} is missing: frame {d['frame']} plays "
                                             "as shot")
                        continue
                    f = self.engine.filter("watermark", resource=overlays.sequence(d["file"], 1),
                                           transition="composite")
                    f["composite.distort"] = 1
                    f["in"], f["out"] = int(d["frame"]), int(d["frame"])
                    p.attach(f)
            self.sources[key] = p
        return self.sources[key]

    def dust_for(self, m, kind: str, path: str):
        """The file media whose Dust Buster repairs this producer carries (a subclip reads its file's), else None.
        Not on a proxy: the patches are the original's pixels."""
        root = self.project.media.get(m.parent, m) if m.kind == "subclip" else m
        return root if kind == "video" and path == m.path and dustbuster.entries(root) else None

    def hw_for(self, m, kind: str) -> str | None:
        """The hardware decoder for this media's picture producer (hwdecode.py), or None: video files only."""
        hw = self.engine.hwaccel
        return hw if hw and kind == "video" and m.video and not m.still and not m.seq else None

    def mask_apply(self, clip) -> dict:
        """mask_apply's props for a mask pair on this clip: distort on a stretched producer (not Fill)."""
        m = self.project.media.get(clip.media) if clip is not None else None
        if m is None or self.stretch_for(clip, "video") is None:
            return {}
        if scaling.active(clip, m, self.project) == "fill":
            return {}
        return MASK_APPLY

    def stretch_for(self, clip, kind: str) -> float | None:
        """The forced pixel aspect a scaled clip's picture needs (scaling.py), None when it needs none."""
        m = self.project.media.get(clip.media)
        if kind != "video" or m is None:
            return None
        if scaling.active(clip, m, self.project) is None and self.blank_fill(clip) is None:
            return None
        mw, mh = clipattrs.oriented(m)
        # the shown shape's factor, times the pixels' own aspect (Clip Attributes > Pixel Aspect Ratio)
        return scaling.stretch_factor(mw, mh, self.project.width or mw, self.project.height or mh) * clipattrs.par(m)

    def compound_source(self, media_id: str, angle: int | None = None) -> mlt.Producer:
        """A compound clip's inside as a nested timeline (one per build: its inside changes with edits). Its picture
        clip and its sound clip share it: the outer video track hides its sound, the audio track its picture. A
        multicam clip: only `angle`'s tracks (one nested timeline per angle shown)."""
        key = media_id if angle is None else (media_id, angle)
        if key not in self.compound_sources:
            from . import compound, multicam
            m = self.project.media[media_id]
            if media_id in self.nested or media_id not in self.project.compounds:
                self.problems.append(f"{m.name} holds itself: it plays as black")
                src = self.engine.colour("#000000", max(1, m.frames))
                self.made.append(src)
            else:
                inner = (compound.inside(self.project, media_id) if angle is None
                         else multicam.angle_project(self.project, media_id, angle))
                child = Timeline(self.engine, inner, self.sources, self.ungraded, length=m.frames,
                                 proxies=self.proxies, subtitles=False, nested=self.nested + (media_id,),
                                 alpha=self.alpha)
                self.children.append(child)
                self.problems += child.problems
                self.title_keys |= child.title_keys
                self.proxy_keys |= child.proxy_keys
                src = child.producer
            self.compound_sources[key] = src
        return self.compound_sources[key]

    def title_source(self, clip) -> tuple[mlt.Producer, dict]:
        """A title's picture (titles.py draws it at this engine's size), read by FFmpeg as on Windows (whose engine has
        no Qt image module); one producer per picture, shared by builds like the media."""
        from . import titles
        v = titles.values(clip)
        p = self.project
        path = titles.image_file(v, self.engine.width, self.engine.height, p.width, p.height)
        return self.picture(path), v

    def picture(self, path: str) -> mlt.Producer:
        key = ("title", path)
        self.title_keys.add(key)
        if key not in self.sources:
            self.sources[key] = still(self.engine, f"avformat:{path}")
        return self.sources[key]

    def _clip(self, track, clip, head: int, tail: int) -> mlt.Producer:
        m = self.project.media[clip.media]
        if m.kind in ("title", "subtitle"):          # a caption is drawn as a title (subtitles.burn_tracks)
            from . import titles
            v = titles.values(clip)
            n = clip.frames + head + tail
            wrap = self.engine.playlist()
            if v["scroll"]:
                wrap.append(self.scroll(v, n), 0, n - 1)
            elif v.get("animate") == "highlight" and m.kind == "subtitle":
                # animated captions: a picture per lit word over the caption's frames (head frames light the first)
                runs = titles.word_steps(v.get("text") or "", n - head, v.get("word_at") or (), clip.src_in)
                if head:
                    runs = [(runs[0][0], head)] + runs
                p = self.project
                for word, length in runs:
                    look = dict(v, word=word) if word >= 0 else v
                    path = titles.image_file(look, self.engine.width, self.engine.height, p.width, p.height)
                    wrap.append(self.picture(path), 0, length - 1)
            elif v.get("pattern") == "countdown":
                # Countdown: a picture per (seconds left, sweep step), counted from the clip's start
                runs = titles.countdown_steps(n - head, self.project.rate)
                if head:
                    runs = [(runs[0][0], head)] + runs
                p = self.project
                for look, length in runs:
                    path = titles.image_file(dict(v, countdown=list(look)), self.engine.width, self.engine.height,
                                             p.width, p.height)
                    wrap.append(self.picture(path), 0, length - 1)
            elif titles.follow_span(v) > 0:
                # the Follower: a picture per frame while the letters arrive (counted from the clip's start; a
                # transition's head frames before it show the first frame's), then the whole title
                runs = titles.follow_steps(v, n - head)
                if head:
                    runs = [(0, head)] + runs
                p = self.project
                for at, length in runs:
                    look = v if at is None else dict(v, follow_at=at)
                    path = titles.image_file(look, self.engine.width, self.engine.height, p.width, p.height)
                    wrap.append(self.picture(path), 0, length - 1)
            elif int(v.get("write_on") or 0) > 0 and titles.letters(v):
                # Write On: one picture per number of letters shown, each held for its run of frames (counted from
                # the clip's start; a transition's head frames before it show none yet)
                runs = titles.write_on_steps(v, n - head)
                if head:
                    runs = [(0, head)] + runs
                p = self.project
                for shown, length in runs:
                    path = titles.image_file(dict(v, chars=shown), self.engine.width, self.engine.height,
                                             p.width, p.height)
                    wrap.append(self.picture(path), 0, length - 1)
            else:
                src, v = self.title_source(clip)
                wrap.append(src, 0, n - 1)
            self.made.append(wrap)
            for f in self.title_filters(clip, v, head, tail) + self.filters(track.kind, clip, head, length=n):
                wrap.attach(f)
                self.made.append(f)
            return wrap
        if m.kind == "multicam":                     # the angle this clip shows (multicam.py)
            from . import multicam
            src = self.compound_source(clip.media, multicam.angle_of(clip))
        else:
            src = self.source(clip.media, track.kind, self.stretch_for(clip, track.kind))
        if m.still:
            first, last = 0, clip.frames + head + tail - 1
        else:
            first, last = clip.src_in - head, clip.src_out + tail

        def fill(wrap):
            if retime.blends(clip, track.kind, m.still) and m.kind in ("file", "subclip"):
                self.blended(wrap, clip, first, last)
            elif speed.retimed(clip) and not m.still:
                self.retimed(wrap, track.kind, clip, first, last)
            elif track.kind == "video" and not m.still and m.kind in ("file", "subclip") and fx.trails(clip):
                self.trailed(wrap, clip, src, first, last)
            elif track.kind == "video" and not m.still and m.kind in ("file", "subclip") and fx.blur_offsets(clip):
                self.motion_blurred(wrap, clip, m, src, first, last)
            elif track.kind == "video" and not m.still and m.kind in ("file", "subclip") and fx.stop_motion(clip) > 1:
                for frame, run in fx.stop_runs(first, last, fx.stop_motion(clip), clip.src_in):     # Stop Motion
                    wrap.append(src, frame, frame)
                    if run > 1:
                        wrap.repeat(wrap.count - 1, run)
            else:
                wrap.append(src, first, last)

        wrap = self.engine.playlist()
        self.made.append(wrap)
        if track.kind == "video" and gradekeys.active(clip) and clip.id not in self.ungraded:
            self.grade_keyed(wrap, track, clip, head, fill, last - first + 1)
            return wrap
        fill(wrap)
        for f in self.filters(track.kind, clip, head, length=head + clip.frames + tail):
            wrap.attach(f)
            self.made.append(f)
        return wrap

    def grade_keyed(self, wrap, track, clip, head: int, fill, n: int) -> None:
        """Grade keyframes (gradekeys.py): one lane per key, each the clip with that key's grade (and everything else
        but opacity, fades and a matte mode), the later ones laid over the earlier through brightness alpha keys (a
        jump for a static key, a dissolve after a dynamic one); opacity, fades and the matte mode then act once on the
        result, as they would after the grade."""
        import copy as _copy
        eng = self.engine
        tracks = []
        for g, alpha in gradekeys.lanes(clip, head):
            look = clip
            if g is not None:
                look = _copy.copy(clip)
                look.props = {**clip.props, **_copy.deepcopy(g)}
            lane = eng.playlist()
            fill(lane)
            self.made.append(lane)
            fs = self.filters(track.kind, look, head, lane=True, length=n)
            if alpha is not None:
                fs.append(eng.filter("brightness", level=1, alpha=alpha))
            for f in fs:
                lane.attach(f)
                self.made.append(f)
            tracks.append(lane)
        tractor = eng.tractor(tracks)
        for i in range(1, len(tracks)):
            tr = eng.transition("affine", always_active=1, distort=0, fill=1)
            tractor.plant(tr, 0, i)
            self.made.append(tr)
        self.made.append(tractor)
        wrap.append(tractor, 0, n - 1)
        for f in self.lane_finish(clip, head):
            wrap.attach(f)
            self.made.append(f)

    def lane_finish(self, clip, head: int) -> list:
        """Opacity, the fade handles and a matte mode: what `filters` adds around the grade, for grade-keyed lanes."""
        eng, out = self.engine, []
        t = {k: clip.get(k) for k in TRANSFORM}
        if keys.animated(clip, "opacity"):
            out.append(eng.filter("brightness", level=1,
                                  alpha=keys.mlt(keys.of(clip, "opacity"), head, lambda v: v / 100)))
        elif t["opacity"] != TRANSFORM["opacity"]:
            out.append(eng.filter("brightness", level=1, alpha=f"{t['opacity'] / 100:g}"))
        fade = self.fade_filter(clip.frames, head, int(clip.get("fade_in")), int(clip.get("fade_out")),
                                float(clip.get("fade_in_curve") or 0), float(clip.get("fade_out_curve") or 0))
        if fade is not None:
            out.append(fade)
        if clip.get("composite") in MATTE_MODES and not clip.props.get("disabled"):
            out.append(self.matte_filter(str(clip.get("composite"))))
        return out

    def warped(self, media_id: str, kind: str, pct: float, pitch: bool, stretch: float | None = None) -> mlt.Producer:
        """The media at a speed: MLT's timewarp producer (frame n shows source n x speed; backwards, n shows what frame
        length-1-n shows forwards), one per media, kind, speed and pitch, kept with the sources."""
        pitch = bool(pitch) and kind == "audio" and abs(pct) != 100
        path = self.path(media_id, kind)
        m = self.project.media[media_id]
        key = (media_id, kind, float(pct), pitch) + (() if path == m.path else ("proxy", path))
        if stretch:
            key += ("stretch", round(stretch, 6))
        if clipattrs.key(m):
            key += ("attrs",) + clipattrs.key(m)
        hw = self.hw_for(m, kind)
        if hw:
            key += ("hw", hw)
        if path != m.path:
            self.proxy_keys.add(key)
        if key not in self.sources:
            if m.seq and path == m.path:
                p = self.engine.media(f"timewarp:{pct / 100:g}:"
                                      + imgseq.resource(path, m.seq, self.project.rate)[len("avformat:"):])
            else:
                p = self.engine.media(f"timewarp:{pct / 100:g}:{hwdecode.resource(path, hw)}")
            if kind == "video" and m.audio:
                p["audio_index"] = -1
            if kind == "audio" and m.video:
                p["video_index"] = -1
            if pitch:
                p["warp_pitch"] = 1              # rubberband keeps the pitch (Pitch Correction)
            if stretch:
                p["force_aspect_ratio"] = f"{stretch:.6f}"
            if not m.still:
                for k, v in clipattrs.producer_props(m).items():      # Clip Attributes: levels, orientation, aspect
                    if k == "force_aspect_ratio" and stretch:          # scaling's own aspect already holds it
                        continue
                    p[k] = v
                if clipattrs.frame_rate(m):          # Video Frame Rate: MLT keeps the recorded length; ours is longer
                    p["length"] = max(int(p["length"] or 0), m.frames)
                    p["out"] = int(p["length"]) - 1
                self._channels(p, m, kind)
            self.sources[key] = p
        return self.sources[key]

    def _channels(self, p, m, kind: str) -> None:
        """Clip Attributes' sound stream (before any frame is read: MLT opens the stream then) and channel mapping on a
        sound producer (aeval, as the Stereo Fixer)."""
        n = clipattrs.stream(m) if kind == "audio" and m.audio else 1
        if n > 1:
            streams = audio_streams(p)
            if len(streams) >= n:
                p["audio_index"] = streams[n - 1]
            else:
                self.problems.append(f"{m.name}: there's no sound stream {n}; the first one plays")
        exprs = clipattrs.channel_exprs(m) if kind == "audio" and m.audio else ""
        if exprs:
            p.attach(self.engine.filter("avfilter.aeval", **{"av.exprs": exprs, "av.channel_layout": "stereo"}))

    def retimed(self, wrap: mlt.Playlist, kind: str, clip, first: int, last: int) -> None:
        """A retimed clip's retimed frames first..last (speed.py) into `wrap`, a segment at a time. Never asks for a
        frame past the source's last: FFmpeg hands back a wrong picture there (timewarp rounds 99.5 up to 100)."""
        m = self.project.media[clip.media]
        last_src = m.frames - 1
        for a, b, pct, s_a in speed.segments(clip, first, last):
            n = b - a
            if pct == 0:                              # a freeze: that frame held (no sound)
                if kind == "audio":
                    wrap.gap(n)
                    continue
                i = max(0, min(last_src, round(s_a)))
                wrap.append(self.source(clip.media, kind, self.stretch_for(clip, kind)), i, i)
                wrap.repeat(wrap.count - 1, n)
                continue
            if pct == 100:
                i = max(0, min(last_src - n + 1, round(s_a)))
                wrap.append(self.source(clip.media, kind, self.stretch_for(clip, kind)), i, i + n - 1)
                continue
            p = self.warped(clip.media, kind, pct, clip.get("pitch"), self.stretch_for(clip, kind))
            v = abs(pct) / 100
            top = int(last_src / v + 1e-6)            # the last forward frame still inside the source
            f = round(s_a / v)
            if pct > 0:
                i = max(0, min(top - n + 1, f))
            else:
                length = p.length
                i = max(length - 1 - top, min(length - n, length - 1 - f))
            wrap.append(p, i, i + n - 1)

    def trailed(self, wrap: mlt.Playlist, clip, src, first: int, last: int) -> None:
        """Motion Trails (fx.trails): the source's frames first..last over copies of itself `back` frames earlier, each
        laid on black with frei0r's cairoblend Lighten at its opacity, oldest first, the clip itself last (Lighten too:
        its dark parts don't hide the trail). A copy before the source's first frame holds frame 0. Without cairoblend
        the clip plays plain (a problem). The clip's own effects, grade and transform come after, on `wrap`."""
        eng = self.engine
        n = last - first + 1
        try:
            eng.transition("frei0r.cairoblend").close()
        except mlt.EngineMissing:
            self.problems.append("Motion Trails needs frei0r's cairoblend, which this engine lacks: the clip plays "
                                 "without trails")
            wrap.append(src, first, last)
            return
        base = eng.colour("#000000", n)
        self.made.append(base)
        tracks, opacity = [base], []
        for back, op in fx.trails(clip) + [(0, 1.0)]:
            lane = eng.playlist()
            start, end = first - back, last - back
            if start < 0:                                 # before the source starts: its first frame held
                held = min(-start, n)
                lane.append(src, 0, 0)
                if held > 1:
                    lane.repeat(lane.count - 1, held)
                start = 0
            if end >= start:
                lane.append(src, start, end)
            self.made.append(lane)
            tracks.append(lane)
            opacity.append(op)
        tractor = eng.tractor(tracks)
        for i, op in enumerate(opacity, 1):
            tr = eng.transition("frei0r.cairoblend", always_active=1, **{"0": f"{op:.4f}", "1": "lighten"})
            tractor.plant(tr, 0, i)
            self.made.append(tr)
        self.made.append(tractor)
        wrap.append(tractor, 0, n - 1)

    def motion_blurred(self, wrap: mlt.Playlist, clip, m, src, first: int, last: int) -> None:
        """Motion Blur (fx.blur_offsets): one lane per sample, the source's frames first..last moved by that offset
        (the file's first / last frame held past its ends: MLT shows a wrong picture for a frame past the last), laid
        on one another with frei0r's cairoblend Normal at 1 / (k + 1) for the k-th, which leaves each frame the plain
        average of its samples. Without cairoblend the clip plays plain (a problem). The clip's own effects, grade
        and transform come after, on `wrap`."""
        eng = self.engine
        n = last - first + 1
        try:
            eng.transition("frei0r.cairoblend").close()
        except mlt.EngineMissing:
            self.problems.append("Motion Blur needs frei0r's cairoblend, which this engine lacks: the clip plays "
                                 "without blur")
            wrap.append(src, first, last)
            return
        root = self.project.media.get(m.parent, m) if m.kind == "subclip" else m
        end = max(0, root.frames - 1)                 # the file's last frame
        tracks = []
        for d in fx.blur_offsets(clip):
            lane = eng.playlist()
            a, b = first + d, last + d
            if a < 0:                                 # before the file starts: its first frame held
                lane.append(src, 0, 0)
                if min(-a, n) > 1:
                    lane.repeat(lane.count - 1, min(-a, n))
                a = 0
            if b > end:                               # past its end: the last frame held
                b_hold = b - max(end, a - 1)
                b = end
            else:
                b_hold = 0
            if b >= a:
                lane.append(src, a, b)
            if b_hold > 0:
                lane.append(src, end, end)
                if b_hold > 1:
                    lane.repeat(lane.count - 1, b_hold)
            self.made.append(lane)
            tracks.append(lane)
        tractor = eng.tractor(tracks)
        for k in range(1, len(tracks)):
            tr = eng.transition("frei0r.cairoblend", always_active=1, **{"0": f"{1 / (k + 1):.5f}", "1": "normal"})
            tractor.plant(tr, 0, k)
            self.made.append(tr)
        self.made.append(tractor)
        wrap.append(tractor, 0, n - 1)

    def blended(self, wrap: mlt.Playlist, clip, first: int, last: int) -> None:
        """Frame Blend (retime.py): retimed frames first..last as two lanes of single source frames, the upper one
        (frame i + 1) over the lower (frame i) at its share, keyed per frame on brightness's alpha, composited by the
        affine transition (the clip's own transform, grade and effects come after, on `wrap`)."""
        eng = self.engine
        m = self.project.media[clip.media]
        src = self.source(clip.media, "video", self.stretch_for(clip, "video"))
        low, high, weights = retime.lanes(clip, first, last, max(0, m.frames - 1))
        n = last - first + 1
        tracks = []
        for cuts in (low, high):
            lane = eng.playlist()
            for a, b in cuts:
                lane.append(src, a, b)
            self.made.append(lane)
            tracks.append(lane)
        if any(weights):
            f = eng.filter("brightness", level=1, alpha=retime.alpha_keys(weights))
            tracks[1].attach(f)
            self.made.append(f)
        else:
            tracks = tracks[:1]
        tractor = eng.tractor(tracks)
        if len(tracks) > 1:
            tr = eng.transition("affine", always_active=1, distort=0, fill=1)
            tractor.plant(tr, 0, 1)
            self.made.append(tr)
        self.made.append(tractor)
        wrap.append(tractor, 0, n - 1)

    def scroll(self, v: dict, n: int) -> mlt.Producer:
        """A scroll title, `n` frames: its text rises from below the frame until it has left the top. Each frame-sized
        page is a track over a see-through base, there only while it's in view, slid by its own affine filter."""
        from . import titles
        eng, p = self.engine, self.project
        w, h = eng.width, eng.height
        paths, text_h = titles.scroll_files(v, w, h, p.width, p.height)
        speed = (h + text_h) / max(1, n - 1)                     # pixels a frame

        def top(i, t):                                            # page i's top at frame t
            return h + i * h - t * speed

        base = eng.colour("#00000000", n)
        self.made.append(base)
        tracks = [base]
        for i, path in enumerate(paths):
            first = max(0, int(i * h / speed))                    # its top reaches the frame's bottom
            last = min(n - 1, int((i + 2) * h / speed) + 1)       # its bottom has left the frame's top
            if first > last:
                continue
            inner = eng.playlist()
            inner.append(self.picture(path), 0, last - first)
            f = eng.filter("affine", background="color:#00000000")
            f["transition.rect"] = (f"0=0 {top(i, first):g} {w} {h} 1;"     # keys count from the page's first frame
                                    f"{max(1, last - first)}=0 {top(i, max(last, first + 1)):g} {w} {h} 1")
            f["transition.distort"] = 1
            f["transition.fill"] = 1
            inner.attach(f)
            lane = eng.playlist()
            if first:
                lane.gap(first)
            lane.append(inner)
            self.made += [inner, f, lane]
            tracks.append(lane)
        mini = eng.tractor(tracks)
        for i in range(1, len(tracks)):
            tr = eng.transition("affine", always_active=1, distort=0, fill=1)
            mini.plant(tr, 0, i)
            self.made.append(tr)
        mini["out"] = n - 1
        self.made.append(mini)
        return mini

    def title_filters(self, clip, v: dict, head: int, tail: int) -> list:
        """The title's fades (its opacity, keyframed: MLT draws straight lines between keys)."""
        out = []
        f = self.fade_filter(clip.frames, head, int(v["title_in"]), int(v["title_out"]))
        if f is not None:
            out.append(f)
        from . import titleanim
        rect = titleanim.keys(v, clip.frames, head, self.engine.width, self.engine.height)
        if rect is not None:               # the animated templates: the whole see-through picture moves ...
            out.append(self._affine("color:#00000000", rect))
        fade = titleanim.alpha(v, clip.frames, head)
        if fade is not None:               # ... and fades (brightness alpha keys: the affine's opacity does nothing here)
            out.append(self.engine.filter("brightness", level=1, alpha=fade))
        return out

    def fade_filter(self, frames: int, head: int, fi: int, fo: int, ci: float = 0.0, co: float = 0.0):
        """A fade in over `fi` frames and out over `fo` (opacity keys on `brightness`'s alpha, which multiplies the
        clip's own: MLT draws straight lines between keys), or None. Titles' fades and a video clip's fade handles.
        A bent fade (`ci` / `co`, audio.fade_shape) gets a key on every frame of it."""
        if not (fi or fo):
            return None
        keys = {}
        if fi:
            n = min(fi, frames)
            for f in (range(n + 1) if ci else (0, n)):
                keys[head + f] = audio.fade_shape(f / n, ci)
        if fo:
            n = min(fo, frames - 1)
            for f in (range(n + 1) if co else (0, n)):
                at = head + frames - 1 - f
                keys[at] = min(keys.get(at, 1.0), audio.fade_shape(f / n, co)) if n else 0.0
        alpha = ";".join(f"{k}={keys[k]:g}" for k in sorted(keys))
        return self.engine.filter("brightness", level=1, alpha=alpha)

    def crop_filters(self, t: dict) -> list:
        """Resolve's Cropping: the cropped edges made see-through before the transform, so what's under the clip shows
        there and the crop moves and scales with the picture. MLT's `shape` filter multiplies the clip's alpha by a
        rectangle map (nodes.crop_window, drawn at the project's size: edges on whole pixels) stretched over the clip
        at whatever size MLT hands it. FFmpeg's drawbox did this before 0.30.0, but on Windows' engine (FFmpeg 9.1) it
        runs a video in a format with no alpha and painted the strips black."""
        pw, ph = float(self.project.width or 1), float(self.project.height or 1)
        fl, fr = min(1.0, t["crop_l"] / pw), min(1.0, t["crop_r"] / pw)
        ft, fb = min(1.0, t["crop_t"] / ph), min(1.0, t["crop_b"] / ph)
        soft = max(0.0, float(t.get("crop_soft") or 0.0)) / ph          # Softness in project px -> frame heights
        if fl <= 0 and fr <= 0 and ft <= 0 and fb <= 0 and soft <= 0:
            return []
        path = nodes.map_file(nodes.crop_window(fl, fr, ft, fb, soft, pw / ph), int(pw), int(ph), long=0)
        return [self.engine.filter("shape", **{k.split(".", 1)[1]: v for k, v in nodes.SHAPE.items()},
                                   resource=path)]

    def collage_filters(self, e: dict) -> list:
        """Video Collage (fx.collage): the affine that makes the picture cover its cell (MLT's fill keeps the aspect
        by covering, so a tall cell gets a picture wider than itself), then `shape` with the cell as a crop window
        (nodes.crop_window at the project's size): the spill outside the cell becomes see-through."""
        eng = self.engine
        out = [eng.filter("affine", **props) for _, props in fx.collage(e)]
        x, y, w, h = (v / 100 for v in fx.collage_cell(e))
        pw, ph = float(self.project.width or eng.width), float(self.project.height or eng.height)
        path = nodes.map_file(nodes.crop_window(x, max(0.0, 1 - x - w), y, max(0.0, 1 - y - h), 0.0, pw / ph),
                              int(pw), int(ph), long=0)
        out.append(eng.filter("shape", **{k.split(".", 1)[1]: v for k, v in nodes.SHAPE.items()}, resource=path))
        return out

    def composite(self, tractor, track, index: int) -> None:
        """Track `index` composited onto the result below: the affine transition (a clip's own alpha honoured), and
        over a clip with a composite mode, frei0r's cairoblend in that mode for the clip's frames only."""
        eng, p = self.engine, self.project
        spans = []
        for c in sorted(track.clips, key=lambda c: c.start):
            mode = str(c.get("composite") or "normal")
            if mode != "normal" and not c.props.get("disabled") and mode in COMPOSITE_MODES:
                spans.append((c.start, c.end - 1, mode))
        if spans:
            try:
                eng.transition("frei0r.cairoblend").close()
            except mlt.EngineMissing:
                self.problems.append("composite modes need frei0r's cairoblend, which this engine lacks: "
                                     "those clips play as Normal")
                spans = []
        if not spans:
            tr = eng.transition("affine", always_active=1, distort=0, fill=1)
            tractor.plant(tr, 0, index)
            self.made.append(tr)
            return
        at, last = 0, max(p.length, max(b for _a, b, _m in spans) + 1) - 1
        for a, b, mode in spans:
            if a > at:
                tr = eng.transition("affine", distort=0, fill=1, **{"in": at, "out": a - 1})
                tractor.plant(tr, 0, index)
                self.made.append(tr)
            # a matte mode's clip has become a grey matte (`matte_filter`): multiplying keeps the picture below where
            # it is white and makes it black where it is black, Resolve's Alpha / Lum modes
            tr = eng.transition("frei0r.cairoblend", **{"1": "multiply" if mode in MATTE_MODES else mode,
                                                        "in": a, "out": b})
            tractor.plant(tr, 0, index)
            self.made.append(tr)
            at = b + 1
        if at <= last:
            tr = eng.transition("affine", distort=0, fill=1, **{"in": at, "out": last})
            tractor.plant(tr, 0, index)
            self.made.append(tr)

    def adjustments(self, tractor, track) -> None:
        """The track's adjustment clips: their filters planted on the picture made so far (every track below this one,
        composited), limited to the clip's frames; the tracks above are composited over the result."""
        if track.hidden:
            return
        for c in sorted(track.clips, key=lambda c: c.start):
            if not self.project.is_adjustment(c) or c.props.get("disabled"):
                continue
            for f in self.filters("video", c, 0, adjust=True):
                tractor.plant_filter(f, 0)
                f["in"], f["out"] = c.start, c.end - 1    # after planting: MLT's plant sets them to 0 (= always)
                self.made.append(f)

    def filters(self, kind: str, clip, head: int = 0, adjust: bool = False, lane: bool = False,
                length: int = 0) -> list:
        """A clip's own filters (effects, crop, transform, opacity, grade; or volume and pan). `adjust`: an adjustment
        clip's, which act on the whole picture below it: no crop or opacity (they'd make the picture see-through),
        and a moved picture leaves black, as in Resolve."""
        eng, out = self.engine, []
        if kind == "video":
            # the clip's effects (fx.py) first, on its own picture, so they move and scale with it
            scale = self.engine.width / (self.project.width or self.engine.width)
            shadows = []
            from . import sizing                      # COLOR's Input Sizing: the clip's own picture, before its effects
            for service, props in sizing.input_filters(clip, self.project.width, self.project.height):
                out.append(eng.filter(service, **props))
            for service, props in fx.filters(clip, scale, head):
                if service == fx.SHAKE:
                    out.append(self.shake_filter(clip, props, head))
                    continue
                if service == fx.FLICKER:
                    out.append(self.flicker_filter(clip, props, head))
                    continue
                if service == fx.COLOR_STAB:
                    f = self.color_stab_filter(clip, props, head)
                    if f is not None:
                        out.append(f)
                    continue
                if service == fx.MAGIC:
                    f = self.magic_filter(clip, props, head)
                    if f is not None:
                        out.append(f)
                    continue
                if service == fx.PALETTE:
                    f = self.palette_filter(clip, props, head)
                    if f is not None:
                        out.append(f)
                    continue
                if service == fx.REMOVAL:
                    f = self.removal_filter(clip, props, head, length)
                    if f is not None:
                        out.append(f)
                    continue
                if service == fx.DEFLICKER:
                    f = self.deflicker_filter(clip, props, head)
                    if f is not None:
                        out.append(f)
                    continue
                if service == fx.DAMAGE:
                    out.extend(self.damage_filters(props, clip))
                    continue
                if service == fx.MIX:
                    out.extend(self.mix_filters(props, clip))
                    continue
                if service == fx.EDGES:
                    out.extend(self.edge_filters(props, clip))
                    continue
                if service == fx.LENS:
                    out.extend(self.lens_filters(props))
                    continue
                if service == fx.REFRAME:
                    out.extend(eng.filter(s, **p) for s, p in fx.reframe_360(props, eng.width / eng.height))
                    continue
                if service == fx.APERTURE:
                    out.extend(eng.filter(s, **p) for s, p in fx.aperture(props, eng.height))
                    continue
                if service == fx.TILT:
                    out.extend(self.tilt_filters(props, scale, clip))
                    continue
                if service == fx.BLANK_FILL:
                    out.extend(self.blank_fill_filters(clip, props))
                    continue
                if service == fx.SHADOW:
                    shadows.append(props)               # laid on after the transform, below
                    continue
                if service == fx.COLLAGE:
                    out.extend(self.collage_filters(props))
                    continue
                if service == fx.PIN:
                    out.extend(self.pin_filters(props))
                    continue
                if service == fx.MASK:
                    out.append(self.mask_filter(props, clip, head))
                    continue
                if service == fx.OVERLAY:
                    # the drawn picture at the engine's size, stretched over whatever size MLT asks for
                    # transition "composite" named: MLT 7.42 (Windows) made "affine" the default, which lost the
                    # overlay's colours (white lines); 7.22 (Linux) used composite already
                    # a numbered sequence of the one picture (hard links), one per wrapper frame: watermark reads its
                    # picture at the clip's frame, and MLT 7.42 (Windows) gives a plain picture white past frame 0
                    # (CLAUDE.md, Stills); "composite" named: 7.42's default is affine
                    png = overlays.file(props, eng.width, eng.height, scale)
                    out.append(eng.filter("watermark", resource=overlays.sequence(png, length or head + clip.frames + 250),
                                          transition="composite", **{"composite.distort": 1}))
                    continue
                out.append(eng.filter(service, **props))
            # Transform's Flip keys: the picture turned over before cropping and the transform, as in Resolve (so
            # Crop Left still cuts the left of what's shown and Position moves the flipped picture)
            if clip.get("flip_h"):
                out.append(eng.filter("avfilter.hflip"))
            if clip.get("flip_v"):
                out.append(eng.filter("avfilter.vflip"))
            t = {k: clip.get(k) for k in TRANSFORM}
            if t["pitch_3d"] or t["yaw_3d"]:
                # Pitch / Yaw: the picture turned in 3D (perspective + its outline's alpha, Corner Pin's filters),
                # before the crop and the 2D transform so it moves and scales with them
                pw, ph = float(self.project.width or eng.width), float(self.project.height or eng.height)
                out += self.corner_filters(fx.view_corners(float(t["pitch_3d"]), float(t["yaw_3d"]), pw, ph))
            if not adjust:
                out += self.crop_filters(t)
            moving = [k for k in ("zoom", "x", "y") if keys.animated(clip, k)]
            stretched = bool(clip.get("zoom_unlinked"))      # Zoom X / Y apart: the box decides the shape
            if stretched and (keys.animated(clip, "zoom_y") or t["zoom_y"] != t["zoom"]):
                moving.append("zoom_y")
            turning = keys.animated(clip, "rotation")
            m = self.project.media.get(clip.media)
            boxed = m is not None and kind == "video" and scaling.active(clip, m, self.project) in ("fill", "crop")
            if moving or turning or dynzoom.of(clip) is not None or boxed or \
                    any(t[k] != TRANSFORM[k] for k in ("zoom", "x", "y", "rotation")):
                f = eng.filter("affine", background="color:#000000" if adjust else "color:#00000000")
                f["transition.rect"] = self.rect(clip, head)
                f["transition.fix_rotate_x"] = (keys.mlt(keys.of(clip, "rotation"), head, lambda v: -v) if turning
                                                else f"{-t['rotation']:g}")     # Resolve's angle turns anticlockwise
                # a Fill / Crop clip arrives stretched to the frame (scaling.py): its box has the picture's real shape,
                # so distorting into it puts the proportions back
                f["transition.distort"] = 1 if boxed or stretched else 0
                f["transition.fill"] = 1
                f["transition.repeat_off"] = 1        # after the last key: stay (MLT's default plays the keys back)
                out.append(f)
            if not adjust:
                for props in shadows:                   # Drop Shadow: on the transformed picture's outline
                    out.extend(self.shadow_filters(props))
            if adjust or lane:
                pass
            elif keys.animated(clip, "opacity"):
                out.append(eng.filter("brightness", level=1,
                                      alpha=keys.mlt(keys.of(clip, "opacity"), head, lambda v: v / 100)))
            elif t["opacity"] != TRANSFORM["opacity"]:
                # the affine filter's own opacity doesn't reach the track's composite; brightness's alpha does
                # (Shotcut's Opacity filter is the same thing)
                out.append(eng.filter("brightness", level=1, alpha=f"{t['opacity'] / 100:g}"))
            if not adjust and not lane:
                # the fade handles (Resolve's on every clip): the picture fades from / to what's under it
                fade = self.fade_filter(clip.frames, head, int(clip.get("fade_in")), int(clip.get("fade_out")),
                                        float(clip.get("fade_in_curve") or 0), float(clip.get("fade_out_curve") or 0))
                if fade is not None:
                    out.append(fade)
            group = self.project.groups.get(clip.props.get("group") or "")
            if group is not None and f"{GROUP_GRADE}pre:{clip.props['group']}" not in self.ungraded:
                out += self.grade_filters(self.project.group_clip(clip.props["group"], "pre"))     # Pre-Clip
            if clip.id not in self.ungraded:
                # a tracked window's maps count the wrapper's frames: the head, the clip, room for a tail
                out += self.grade_filters(clip, (head, head + clip.frames + TRACK_TAIL))
            if group is not None and f"{GROUP_GRADE}post:{clip.props['group']}" not in self.ungraded:
                out += self.grade_filters(self.project.group_clip(clip.props["group"], "post"))    # Post-Clip
            if not adjust and not lane and clip.get("composite") in MATTE_MODES and not clip.props.get("disabled"):
                out.append(self.matte_filter(str(clip.get("composite"))))
        else:
            # Clip Attributes > Audio channels first (MLT's own channelcopy / mono: FFmpeg's sound filters don't run
            # in MLT 7.22), so volume and pan act on what the clip now plays
            ch = clip.get("channels")
            if ch == "left":
                out.append(eng.filter("channelcopy", **{"from": 0, "to": 1}))
            elif ch == "right":
                out.append(eng.filter("channelcopy", **{"from": 1, "to": 0}))
            elif ch == "swap":
                out.append(eng.filter("channelcopy", **{"from": 0, "to": 1, "swap": 1}))
            elif ch == "mix":
                out.append(eng.filter("mono", channels=2))
            scale = audio.pitch_scale(clip)              # the Inspector's Pitch: rubberband, the length kept
            if scale != 1.0:
                out.append(eng.filter("rbpitch", pitchscale=f"{scale:.8f}"))
            level = audio.clip_level(clip, head)          # volume, fades, points
            if level is not None:
                out.append(eng.filter("volume", level=level))
            for effect in audio.eq_effects(clip, "ceq"):     # the Inspector's clip EQ, after the clip gain
                out.append(eng.filter("sox", effect))
            for service, resource, props in fx.audio_filters(clip):   # Fairlight FX (fx.AUDIO_EFFECTS) after
                if service == fx.LEVELER:                             # the clip gain, as Fairlight runs them
                    lv = self.leveler_level(clip, props, head)
                    if lv is not None:
                        out.append(eng.filter("volume", level=lv))
                    continue
                out.append(eng.filter(service, resource, **props))
            pan = clip.get("pan")
            # `start` (0 left, 0.5 centre, 1 right): documented as deprecated, but MLT 7.22 ignores its
            # replacement `split` (tests/test_build.py::test_volume_pan_and_mute checks both engines)
            if keys.animated(clip, "pan"):
                out += self.pan_filters(clip, head)
            elif pan != SOUND["pan"]:
                out.append(eng.filter("panner", channel=-1, start=f"{(pan + 1) / 2:g}"))
        return out

    def grade_filters(self, clip, span: tuple[int, int] | None = None) -> list:
        """The clip's COLOR nodes (nodes.py): each node's grade as one 3D LUT (grade.py), and a node with a power window
        limited to it: mask_start runs `shape` with the window's map (its luma becomes the alpha), the LUT changes the
        picture, and mask_apply lays the changed picture over the snapshot through that alpha (`affine`)."""
        eng = self.engine
        out = []
        for n in (nodes.stages(clip) if not nodes.simple(clip) else [{"grade": grade.of(clip), "window": None}]):
            if n.get("mix"):                             # parallel nodes: their changes added up, one LUT
                try:
                    out.append(eng.filter("avfilter.lut3d", **{"av.file": grade.mix_lut_file(n["mix"], n.get("layer", "")),
                                                               "av.interp": "tetrahedral"}))
                except grade.CubeError as e:
                    self.problems.append(str(e))
                continue
            try:
                lut = grade.lut_file(n["grade"])
            except grade.CubeError as e:
                self.problems.append(str(e))              # a LUT file gone or unreadable: that node plays ungraded
                continue
            changes = self.spatial_filters(n["grade"])         # the Blur palette, before the node's colour
            if lut:
                changes.append(eng.filter("avfilter.lut3d", **{"av.file": lut, "av.interp": "tetrahedral"}))
            if not changes:
                continue
            q = n.get("qualifier")
            if n["window"] is None and q is None:
                out.extend(changes)
                continue
            sel = nodes.select0r_params(q) if q is not None else None
            if n["window"] is not None:
                if span is not None and nodes.tracked(n["window"]):     # the tracker's window: a map per frame
                    path = nodes.track_maps(n["window"], eng.width, eng.height, *span)
                else:
                    path = nodes.map_file(nodes.at_frame(n["window"], None), eng.width, eng.height)
                out.append(eng.filter("mask_start", filter="shape", **{"filter.resource": path, **nodes.SHAPE}))
                if sel is not None:              # the qualifier's matte on the same picture, keeping the smaller alpha
                    out.append(eng.filter("frei0r.select0r", **{**sel, "9": 0.5}))
            else:
                out.append(eng.filter("mask_start", filter="frei0r.select0r",
                                      **{"filter." + k: v for k, v in sel.items()}))
            if q is not None and nodes.finesse_on(q):     # Matte Finesse: the matte cleaned and softened
                out.append(eng.filter("avfilter.geq", **{"av.lum_expr": "p(X,Y)", "av.a": nodes.finesse_expr(q)}))
            out.extend(changes)
            out.append(eng.filter("mask_apply", transition="affine", **self.mask_apply(clip)))
        return out

    def mask_filter(self, e: dict, clip=None, head: int = 0):
        """Shape Mask: MLT's `shape` with the ellipse / rectangle drawn by nodes.map_file at the project's shape
        (stretched over the clip at whatever size MLT hands it, as Cropping's), its inside kept, the rest see-through.
        A tracked mask is a numbered map sequence (nodes.track_maps, as a tracked power window), read frame by frame
        from the clip wrapper's first frame (`head` = a transition's frames before the clip)."""
        eng = self.engine
        pw, ph = float(self.project.width or eng.width), float(self.project.height or eng.height)
        w = fx.mask_window(e, pw / ph)
        if e.get("keys") and clip is not None:
            # keyed settings: a window per wrapper frame (held before the first key and after the last), tracking too
            frames = [nodes.at_frame(fx.mask_window(fx.mask_at(e, i - head), pw / ph), i - head)
                      for i in range(head + clip.frames + TRACK_TAIL)]
            path = nodes.frame_maps(frames, int(pw), int(ph))
        elif w["track"] and clip is not None:
            path = nodes.track_maps(w, int(pw), int(ph), head, head + clip.frames + TRACK_TAIL)
        else:
            path = nodes.map_file(w, int(pw), int(ph))
        return eng.filter("shape", resource=path, **{k.split(".", 1)[1]: v for k, v in nodes.SHAPE.items()})

    def pin_filters(self, e: dict) -> list:
        return self.corner_filters(fx.pin_corners(e))

    def corner_filters(self, corners) -> list:
        """Corner Pin: FFmpeg's perspective puts the picture's corners where the effect says (sense destination: the
        points are where they go), then MLT's `shape` makes everything outside the pinned outline see-through
        (perspective smears the edge pixels there), as Cropping does, so the track below shows round it."""
        eng = self.engine
        props = {"av.sense": "destination", "av.interpolation": "linear"}
        for i, (x, y) in enumerate(corners):
            props[f"av.x{i}"] = f"W*{x:.5f}"
            props[f"av.y{i}"] = f"H*{y:.5f}"
        path = nodes.map_file(fx.corners_window(corners), int(self.project.width or eng.width),
                              int(self.project.height or eng.height), long=0)
        return [eng.filter("avfilter.perspective", **props),
                eng.filter("shape", resource=path, **{k.split(".", 1)[1]: v for k, v in nodes.SHAPE.items()})]

    def damage_filters(self, e: dict, clip) -> list:
        """Film Damage's marks: per kind a mask pair: mask_start keeps the picture, colorlevels turns the frame white
        (scratches) or black (dust), geq leaves it and sets alpha to the marks (fx.damage_alpha), mask_apply lays them
        over the kept picture. Done this way because geq's own colour sums would differ in RGB and YUV frames."""
        eng = self.engine
        out = []
        for part, levels in (("scratches", {"av.romin": 1, "av.gomin": 1, "av.bomin": 1}),
                             ("dust", {"av.romax": 0, "av.gomax": 0, "av.bomax": 0})):
            if e[part] <= 0:
                continue
            out += [eng.filter("mask_start", filter="brightness", **{"filter.level": 1}),
                    eng.filter("avfilter.colorlevels", **levels),
                    eng.filter("avfilter.geq", **{"av.lum_expr": "p(X,Y)",
                                                  "av.a": fx.damage_alpha(e, part, eng.height)}),
                    eng.filter("mask_apply", transition="affine", **self.mask_apply(clip))]
        return out

    def mix_filters(self, props: dict, clip) -> list:
        """An effect mixed over the original (fx.MIX): mask_start keeps the picture, the effect's filters change the
        frame, geq leaves its picture and sets alpha to Amount everywhere, and mask_apply lays it over the kept one."""
        eng = self.engine
        return ([eng.filter("mask_start", filter="brightness", **{"filter.level": 1})]
                + [eng.filter(service, **p) for service, p in props["filters"]]
                + [eng.filter("avfilter.geq", **{"av.lum_expr": "p(X,Y)",
                                                 "av.a": f"{round(255 * min(1.0, max(0.0, props['amount'])))}"}),
                   eng.filter("mask_apply", transition="affine", **self.mask_apply(clip))])

    def edge_filters(self, e: dict, clip) -> list:
        """Sharpen Edges: mask_start keeps the picture as it is; unsharp sharpens the frame; geq leaves its picture and
        sets alpha from how steep the luma is there (fx.edge_alpha); mask_apply lays the sharpened picture over the kept
        one, so only the edges change."""
        eng = self.engine
        return [eng.filter("mask_start", filter="brightness", **{"filter.level": 1}),
                eng.filter("avfilter.unsharp", **fx.unsharp(e)),
                eng.filter("avfilter.geq", **{"av.lum_expr": "p(X,Y)", "av.a": fx.edge_alpha(e, eng.height)}),
                eng.filter("mask_apply", transition="affine", **self.mask_apply(clip))]

    def lens_filters(self, e: dict) -> list:
        """Lens Blur: a small gblur first (it fills between fx.lens_points, which alone would show the picture several
        times over at a large radius), then geq's average over the disc."""
        eng = self.engine
        sigma = e["radius"] / 100 * fx.LENS_REACH * fx.LENS_FILL * eng.height
        out = []
        if sigma >= 0.5:
            out.append(eng.filter("avfilter.gblur", **{"av.sigma": f"{sigma:.3f}", "av.steps": 2}))
        expr = fx.lens_expr(e)
        out.append(eng.filter("avfilter.geq", **{"av.lum_expr": expr, "av.a": fx.alpha_of(expr)}))
        return out

    def matte_filter(self, mode: str):
        """A matte mode's clip as an opaque grey matte, last of its filters: Lum = its Rec. 709 luma, Alpha = its alpha
        (white where it shows), Inverted = the other way; see-through parts count as no picture (black) before
        inverting, so a fade or a smaller picture cuts more of the picture below."""
        luma = "(0.2126*r(X,Y)+0.7152*g(X,Y)+0.0722*b(X,Y))*alpha(X,Y)/255"
        v = {"lum": luma, "inv_lum": f"255-{luma}", "alpha": "alpha(X,Y)", "inv_alpha": "255-alpha(X,Y)"}[mode]
        return self.engine.filter("avfilter.geq", **{"av.r": v, "av.g": v, "av.b": v, "av.a": "255"})

    def shadow_filters(self, e: dict) -> list:
        """Drop Shadow: mask_start keeps the picture; geq turns the frame into the shadow (black, alpha = the
        picture's moved and softened, none where the picture is: fx.shadow_alpha); mask_apply lays it over the kept
        picture, so the shadow shows only round it. gblur isn't used for the edge: it would also blur the cut-out and
        darken the picture's own edges."""
        eng = self.engine
        return [eng.filter("mask_start", filter="brightness", **{"filter.level": 1}),
                eng.filter("avfilter.geq", **{"av.lum_expr": "16", "av.cb_expr": "128", "av.cr_expr": "128",
                                              "av.a": fx.shadow_alpha(e)}),
                eng.filter("mask_apply", transition="affine")]

    def tilt_filters(self, e: dict, scale: float, clip=None) -> list:
        """Tilt-Shift Blur: the grade windows' mask pair (mask_start with the band's inverted map, FFmpeg's gblur,
        mask_apply through the alpha), so the focus band stays sharp and the blur fades in over Softness."""
        eng = self.engine
        path = nodes.map_file(fx.tilt_window(e), eng.width, eng.height)
        sigma = max(e["blur"] / 100 * fx.TILT_SIGMA * 100 * scale, 0.5)
        # the blur runs as mask_start's own filter (on the copy) and the band's alpha comes after it: gblur blurs the
        # alpha plane too, which turned a hard-edged band into a bell
        shape = {k[len("filter."):]: v for k, v in nodes.SHAPE.items()}
        return [eng.filter("mask_start", filter="avfilter.gblur", **{"filter.av.sigma": f"{sigma:g}",
                                                                      "filter.av.steps": 2}),
                eng.filter("shape", resource=path, **shape),
                eng.filter("mask_apply", transition="affine", **self.mask_apply(clip))]

    def blank_fill(self, clip):
        """A Fit clip's Blanking Fill: (its settings, the bars (left, right, top, bottom) as frame fractions, the zoom
        that covers the frame), or None (no effect on, not a picture file, scaled another way, or no bars)."""
        on = [e for e in fx.of(clip) if e["on"] and e["kind"] == "blanking_fill"]
        m = self.project.media.get(clip.media)
        if (not on or m is None or m.kind not in ("file", "subclip") or not m.video
                or scaling.active(clip, m, self.project) is not None):
            return None
        mw, mh = clipattrs.oriented(m)
        got = fx.fill_bars(mw, mh, self.project.width, self.project.height)
        return None if got is None else (on[0], got[0], got[1])

    def blank_fill_filters(self, clip, e: dict) -> list:
        """ResolveFX Blanking Fill. MLT puts the bars round a picture of another shape only when the track places it
        (our filters see the picture alone), so the clip gets Stretch's producer (`stretch_for`: the picture arrives
        filling the frame) and one FFmpeg geq draws both parts: inside the Fit box the picture at its own shape,
        outside it the picture enlarged to cover the frame. Then the bars alone are blurred and dimmed (mask_start's
        copy, `shape` with the kept box inverted, one engine pixel inside so no seam shows); the picture stays sharp."""
        got = self.blank_fill(clip)
        if got is None:
            return []
        eng = self.engine
        _e, (fl, fr, ft, fb), zoom = got
        bw, bh = 1 - fl - fr, 1 - ft - fb
        cw, ch = bw * zoom, bh * zoom                     # the covering picture's share of the frame (one is 1)
        inside = f"between(X/W,{fl:.6f},{1 - fr:.6f})*between(Y/H,{ft:.6f},{1 - fb:.6f})"
        u = f"if(ld(0),(X/W-{fl:.6f})/{bw:.6f},(X/W-{(1 - cw) / 2:.6f})/{cw:.6f})"
        v = f"if(ld(0),(Y/H-{ft:.6f})/{bh:.6f},(Y/H-{(1 - ch) / 2:.6f})/{ch:.6f})"
        head = f"st(0,{inside});"
        out = [eng.filter("avfilter.geq", **{"av.lum_expr": f"{head}p({u}*W,{v}*H)",
                                             "av.a": f"{head}alpha({u}*W,{v}*H)"})]
        sigma = e["blur"] / 100 * fx.BLANK_SIGMA * eng.height
        level = max(0.0, min(1.0, e["brightness"] / 100))
        steps = []
        if sigma >= 0.5:
            steps.append(("avfilter.gblur", {"av.sigma": f"{sigma:g}", "av.steps": 2}))
        if level < 1:
            steps.append(("avfilter.colorlevels", {f"av.{c}omax": f"{level:.4f}" for c in "rgb"}))
        if not steps:
            return out
        px, py = 1 / eng.width, 1 / eng.height
        win = nodes.crop_window(fl + px if fl else 0.0, fr + px if fr else 0.0, ft + py if ft else 0.0,
                                fb + py if fb else 0.0)
        win["invert"] = True
        path = nodes.map_file(win, eng.width, eng.height, long=0)
        first, props = steps[0]                           # mask_start runs one filter on its copy, the rest follow
        out.append(eng.filter("mask_start", filter=first, **{"filter." + k: v for k, v in props.items()}))
        out += [eng.filter(name, **props) for name, props in steps[1:]]
        shape = {k[len("filter."):]: v for k, v in nodes.SHAPE.items()}
        # distort: the stretched producer's frames carry its pixel aspect and a plain affine would fit the copy into
        # the picture's box only (the bars kept their unblurred fill)
        return out + [eng.filter("shape", resource=path, **shape),
                      eng.filter("mask_apply", transition="affine", **{"transition.distort": 1})]

    def spatial_filters(self, g: dict) -> list:
        """A node's Blur palette RADIUS: FFmpeg's gblur (sigma scaled to the engine's height, so the viewer and a
        render at another size match) or unsharp."""
        eng = self.engine
        sigma, amount = grade.spatial(g)
        out = []
        if sigma > 0:
            out.append(eng.filter("avfilter.gblur", **{"av.sigma": f"{sigma * eng.height:g}", "av.steps": 2}))
        elif amount > 0:
            size = grade.sharpen_size(eng.height)
            out.append(eng.filter("avfilter.unsharp", **{"av.luma_msize_x": size, "av.luma_msize_y": size,
                                                         "av.luma_amount": f"{amount:g}", "av.chroma_msize_x": size,
                                                         "av.chroma_msize_y": size}))
        md = grade.midtone_detail(g)
        if md:                                   # MIDTONE DETAIL: a wide unsharp mask (negative amounts soften)
            size = grade.md_size(eng.height)
            out.append(eng.filter("avfilter.unsharp", **{"av.luma_msize_x": size, "av.luma_msize_y": size,
                                                         "av.luma_amount": f"{md:g}", "av.chroma_msize_x": size,
                                                         "av.chroma_msize_y": size, "av.chroma_amount": f"{md:g}"}))
        return out

    def timeline_grade(self, tractor) -> None:
        """Resolve's Timeline node graph: the project's timeline grade on the tractor itself, so it sees every track
        composited (clip grades, titles, adjustment clips) and changes the whole picture. Bypass / the COLOR page's
        before frame leave it out through `ungraded` like a clip's."""
        if TIMELINE_GRADE in self.ungraded or nodes.neutral(self.project.timeline_clip()):
            return
        for f in self.grade_filters(self.project.timeline_clip()):
            tractor.attach(f)
            self.made.append(f)

    def output_sizing(self, tractor) -> None:
        """Resolve's Output Sizing: the whole picture flipped, zoomed, moved and turned after the timeline grade and
        before blanking. The clip transform's own `rect` places it (sizing.clip is a stand-in clip)."""
        from . import sizing
        if not sizing.active(self.project):
            return
        eng = self.engine
        v = sizing.values(self.project)
        out = []
        if v["flip_h"]:
            out.append(eng.filter("avfilter.hflip"))
        if v["flip_v"]:
            out.append(eng.filter("avfilter.vflip"))
        if any(v[k] != sizing.DEFAULTS[k] for k in ("zoom", "x", "y", "rotation")):
            f = eng.filter("affine", background="color:#00000000" if self.alpha else "color:#000000")
            f["transition.rect"] = self.rect(sizing.clip(self.project))
            f["transition.fix_rotate_x"] = f"{-v['rotation']:g}"    # anticlockwise, as a clip's rotation
            f["transition.distort"] = 0
            f["transition.fill"] = 1
            f["transition.repeat_off"] = 1
            out.append(f)
        for f in out:
            tractor.attach(f)
            self.made.append(f)

    def output_space(self, tractor) -> None:
        """Project Settings' Output color space (outspace.py): one lut3d over the whole picture."""
        from . import outspace
        path = outspace.lut_file(getattr(self.project, "output_space", outspace.DEFAULT), grade.lut_folder())
        if path:
            f = self.engine.filter("avfilter.lut3d", **{"av.file": path, "av.interp": "tetrahedral"})
            tractor.attach(f)
            self.made.append(f)

    def blanking(self, tractor) -> None:
        """Resolve's Output Blanking: black outside the timeline's picture shape, over everything (after the timeline
        grade). The windowed-grade mask: `shape` with the bars' map, `brightness` 0 inside it, laid back by `affine`."""
        from . import blanking
        eng = self.engine
        w = blanking.window(self.project.blanking, eng.width, eng.height)
        if w is None:
            return
        path = nodes.map_file(w, eng.width, eng.height, long=0)
        for f in (eng.filter("mask_start", filter="shape", **{"filter.resource": path, **nodes.SHAPE}),
                  eng.filter("brightness", level=0),
                  eng.filter("mask_apply", transition="affine")):
            tractor.attach(f)
            self.made.append(f)

    def burn_in(self, tractor) -> None:
        """Resolve's Data Burn-In over everything (blanking included): one drawtext per field, a clip's fields limited
        to its frames by the filter's in / out (set after attaching)."""
        from . import burnin
        eng = self.engine
        for props, span in burnin.specs(self.project):
            f = eng.filter("avfilter.drawtext", **props)
            tractor.attach(f)
            if span is not None:
                f["in"], f["out"] = span
            self.made.append(f)

    def pan_filters(self, clip, head: int = 0) -> list:
        """Pan keys. MLT 7.22's panner reads `start` as one number (not keyframes), but it moves from `start` to `end`
        across its own in..out: so one panner per stretch between keys, an eased stretch in 4-frame straight pieces."""
        ks = keys.of(clip, "pan")
        pos = (lambda v: (v + 1) / 2)
        spans = []                                      # (first frame, last frame, from, to)
        if ks[0][0] > 0:
            spans.append((0, ks[0][0] - 1, ks[0][1], ks[0][1]))
        for (f0, v0, e), (f1, v1, _e) in zip(ks, ks[1:]):
            step = (f1 - f0) if e == "linear" else 4
            for a in range(f0, f1, step):
                b = min(f1, a + step)
                spans.append((a, b - 1, keys.value_at(clip, "pan", a), keys.value_at(clip, "pan", b)))
        last = ks[-1]
        spans.append((last[0], clip.frames + 2 * head + 1000, last[1], last[1]))
        return [self.engine.filter("panner", channel=-1, start=f"{pos(a):g}", end=f"{pos(b):g}",
                                   **{"in": f0 + head, "out": f1 + head}) for f0, f1, a, b in spans]

    def shake_filter(self, clip, e: dict, head: int = 0):
        """Camera Shake (fx.py): an affine filter keyed on every frame, the picture drawn shake_zoom bigger and moved /
        turned along fx.shake_path; frames from the playlist's start, `head` = a dissolve's handle, and a few seconds
        past the end for the next clip's transition (after the last key it stays: repeat_off)."""
        eng = self.engine
        w, h = eng.width, eng.height
        num, den = self.project.fps if isinstance(self.project.fps, (tuple, list)) else (self.project.fps, 1)
        rate = num / den
        n = head + clip.frames + int(4 * rate)
        path = fx.shake_path(e, fx.shake_seed(clip), [(g - head) / rate for g in range(n)])
        z = fx.shake_zoom(e, w / h)
        zw, zh = w * z, h * z
        rects, turns = [], []
        for g, (dx, dy, deg) in enumerate(path):
            rects.append(f"{g}={(w - zw) / 2 + dx * h:.2f} {(h - zh) / 2 + dy * h:.2f} {zw:.2f} {zh:.2f} 1")
            turns.append(f"{g}={-deg:.4f}")
        f = eng.filter("affine", background="color:#00000000")
        f["transition.rect"] = ";".join(rects)
        f["transition.fix_rotate_x"] = ";".join(turns)
        f["transition.distort"] = 0
        f["transition.fill"] = 1
        f["transition.repeat_off"] = 1
        return f

    def flicker_filter(self, clip, e: dict, head: int = 0):
        """Flicker Addition (fx.py): `brightness` with its level keyed on every frame along fx.flicker_levels (frames
        from the playlist's start, `head` = a dissolve's handle, a few seconds past the end for a transition)."""
        eng = self.engine
        num, den = self.project.fps if isinstance(self.project.fps, (tuple, list)) else (self.project.fps, 1)
        rate = num / den
        n = head + clip.frames + int(4 * rate)
        levels = fx.flicker_levels(e, fx.shake_seed(clip), [(g - head) / rate for g in range(n)])
        return eng.filter("brightness", level=";".join(f"{g}={v:.4f}" for g, v in enumerate(levels)))

    def color_stab_filter(self, clip, e: dict, head: int = 0):
        """Color Stabilizer (colorstab.py): `lift_gamma_gain` with gain_r / _g / _b keyed per frame from the file's
        measured mean colours; files and subclips only (None for anything else, or when nothing changes)."""
        from . import colorstab, deflicker
        m = self.project.media.get(clip.media)
        if m is None or m.kind not in ("file", "subclip") or not m.video or m.still:
            return None
        try:
            means = colorstab.cached(self.engine, self.path(clip.media, "video"))
        except OSError:
            return None
        frames = [means[i] if 0 <= i < len(means) else (0.0, 0.0, 0.0)
                  for i in deflicker.source_frames(clip)]
        keys = colorstab.keys(colorstab.gains(frames, e), head)
        return None if keys is None else self.engine.filter("lift_gamma_gain", **keys)

    def deflicker_filter(self, clip, e: dict, head: int = 0):
        """Deflicker (deflicker.py): `brightness` keyed per frame from the file's measured brightness; files and
        subclips only (None for anything else, or when nothing changes)."""
        from . import deflicker
        m = self.project.media.get(clip.media)
        if m is None or m.kind not in ("file", "subclip") or not m.video or m.still:
            return None
        try:
            means = deflicker.cached(self.engine, self.path(clip.media, "video"))
        except OSError:
            return None
        keys = deflicker.level(deflicker.gains(deflicker.clip_means(clip, means), e), head)
        return None if keys is None else self.engine.filter("brightness", level=keys)

    def magic_filter(self, clip, e: dict, head: int = 0):
        """Magic Mask (magicmask.py): the clip's per-frame mattes as a map sequence for MLT's `shape` (as a tracked
        Shape Mask), read from the wrapper's first frame. Files and subclips with a picture; a file that can't be read
        plays unmasked and is a problem."""
        from . import deflicker, magicmask
        m = self.project.media.get(clip.media)
        if m is None or m.kind not in ("file", "subclip") or not m.video:
            return None
        stamp = self.path(clip.media, "video")
        read = imgseq.open_path(m, self.engine.fps) if stamp == m.path else stamp
        try:
            path = magicmask.maps(self.engine, read, deflicker.source_frames(clip), e, head, TRACK_TAIL,
                                  nodes._cache_dir(), nodes.write_matte, stamp)
        except (OSError, ValueError) as err:
            self.problems.append(f"Magic Mask on {m.name} couldn't read the file: {err}")
            return None
        return self.engine.filter("shape", resource=path, **{k.split(".", 1)[1]: v for k, v in nodes.SHAPE.items()})

    def palette_filter(self, clip, e: dict, head: int = 0):
        """Color Palette (colorpalette.py): the clip's swatch strips as a picture sequence (file i = wrapper frame i)
        laid over it by watermark. Files and subclips with a picture; a file that can't be read plays without it
        and is a problem."""
        from . import colorpalette, deflicker
        m = self.project.media.get(clip.media)
        if m is None or m.kind not in ("file", "subclip") or not m.video:
            return None
        stamp = self.path(clip.media, "video")
        read = imgseq.open_path(m, self.engine.fps) if stamp == m.path else stamp
        try:
            res = colorpalette.frames(self.engine, read, deflicker.source_frames(clip), e, head,
                                      transitions._cache_dir(), overlays.write_png, stamp)
        except (OSError, ValueError) as err:
            self.problems.append(f"Color Palette on {m.name} couldn't read the file: {err}")
            return None
        f = self.engine.filter("watermark", resource=res, transition="composite")
        f["composite.distort"] = 1
        return f

    def removal_filter(self, clip, e: dict, head: int = 0, length: int | None = None):
        """Object Removal (objremove.py): the clip's clean plate inside the box, laid on with watermark as the
        overlays are (a picture sequence: MLT 7.42 reads a lone picture as white past frame 0). Files and subclips
        with a picture only; a file that can't be read plays as shot and is a problem."""
        from . import deflicker, objremove
        m = self.project.media.get(clip.media)
        if m is None or m.kind not in ("file", "subclip") or not m.video or m.still:
            return None
        sources = objremove.sample_frames(deflicker.source_frames(clip))
        try:
            png = objremove.file(self.engine, self.path(clip.media, "video"), sources, e, overlays._folder(),
                                 overlays.write_png)
        except (OSError, ValueError) as err:
            self.problems.append(f"Object Removal on {m.name} couldn't read the file: {err}")
            return None
        return self.engine.filter("watermark", resource=overlays.sequence(png, length or head + clip.frames + 250),
                                  transition="composite", **{"composite.distort": 1})

    def rect(self, clip, head: int = 0) -> str:
        """The affine filter's rect for a clip's zoom and position, keyframed when they're animated. One rect holds
        all three, so keys at the same frames with the same ease become the same keys in MLT (eased by MLT itself);
        keys at different frames are written for every frame between the first and the last key."""
        eng = self.engine
        w, h = eng.width, eng.height
        sx = w / (self.project.width or w)        # X / Y are in the project's pixels: a render at
        sy = h / (self.project.height or h)       # another size (or the viewer's) scales them

        bw, bh = float(w), float(h)               # the picture's box before zoom: the frame (Fit), or scaling.py's
        m = self.project.media.get(clip.media)
        sc = scaling.active(clip, m, self.project) if m is not None else None
        if sc in ("fill", "crop"):
            _l, _t, bw, bh = scaling.box(sc, *clipattrs.oriented(m), w, h, self.project.width or w,
                                         self.project.height or h)

        ax, ay = clip.get("anchor_x") * sx, -clip.get("anchor_y") * sy      # on screen, from the middle, Y down

        def at(f) -> str:
            z, z_y = keys.zoom_xy(clip, f)
            zw, zh = bw * z, bh * z_y
            left = (w - zw) / 2 + keys.value_at(clip, "x", f) * sx
            top = (h - zh) / 2 - keys.value_at(clip, "y", f) * sy          # Resolve's Y goes up
            if ax or ay:                          # the anchor stays put: the middle moves by A - turn(z A)
                dx, dy = anchor_shift(ax, ay, z, keys.value_at(clip, "rotation", f), z_y)
                left, top = left + dx, top + dy
            return f"{left:g} {top:g} {zw:g} {zh:g} 1"

        moving = [k for k in ("zoom", "x", "y") if keys.animated(clip, k)]
        if clip.get("zoom_unlinked") and keys.animated(clip, "zoom_y"):
            moving.append("zoom_y")
        if (ax or ay) and keys.animated(clip, "rotation"):
            moving.append("rotation")             # the turn moves the middle round the anchor: keyed with it
        d = dynzoom.of(clip)
        if d is not None:                         # Resolve's Dynamic Zoom: the box first, then the Transform
            last = max(1, clip.frames - 1)

            def framed(f) -> str:
                box = dynzoom.box_at(d, f / last)
                r = dynzoom.transformed(dynzoom.framed(box, w, h), keys.value_at(clip, "zoom", f),
                                        keys.value_at(clip, "x", f) * sx, -keys.value_at(clip, "y", f) * sy, w, h)
                return " ".join(f"{v:g}" for v in r) + " 1"

            if not moving:                        # two keys, eased by MLT (the same sinusoids as keys.eased)
                return f"{head}{keys.MLT_OP[d['ease']]}={framed(0)};{last + head}={framed(last)}"
            return ";".join(f"{f + head}={framed(f)}" for f in range(0, last + 1))
        if not moving:
            return at(0)
        sets = {tuple((f, e) for f, _v, e in keys.of(clip, k)) for k in moving}
        if len(sets) == 1:                        # the same frames and eases: MLT's own keys
            return ";".join(f"{f + head}{keys.MLT_OP[e]}={at(f)}" for f, e in sets.pop())
        fs = keys.frames(clip, moving)
        return ";".join(f"{f + head}={at(f)}" for f in range(fs[0], fs[-1] + 1))

    def _track(self, track) -> mlt.Playlist:
        pl = self.engine.playlist()
        self.made.append(pl)
        # a switched-off clip (Resolve's Clip Enable, D) is a gap: what's under it shows, its sound is silent
        clips = sorted((c for c in track.clips if not c.props.get("disabled") and not self.project.is_adjustment(c)),
                       key=lambda c: c.start)        # an adjustment clip is a gap too: `adjustments` plants it
        cursor = 0
        prev = None                                    # (clip, its wrapper, its head) of the clip before
        for i, c in enumerate(clips):
            if c.start > cursor:
                pl.gap(c.start - cursor)
            before, after = self.project.transition_span(track, c)
            nxt = clips[i + 1] if i + 1 < len(clips) else None
            nb, na = self.project.transition_span(track, nxt) if nxt and nxt.start == c.end else (0, 0)
            wrap = self._clip(track, c, before, na)
            extra = []
            if before + after:
                extra += self.in_filters(track, c, before + after)
                if track.kind == "video" and transitions.kind_of(c, False) == smoothcut.KIND:
                    extra += self.smooth_filters(prev, c, wrap, before, before + after)
            if nb + na:                                # the next clip's transition starts nb frames before our end
                extra += self.out_filters(track, nxt, before + c.frames - nb, nb + na)
            for f in extra:
                wrap.attach(f)
                self.made.append(f)
            pl.append(wrap)
            if before + after:
                tr = self.mix_transition(track, c, before + after)
                pl.mix(pl.count - 2, before + after, tr)
                self.made.append(tr)
            prev = (c, wrap, before)
            cursor = c.end
        # 1 = no picture, 2 = no sound, 3 = neither: each track carries only its own kind
        if track.kind == "video":
            hide = 3 if track.hidden else 2
        else:
            hide = 1 if self.project.audible(track) else 3
            if hide == 1:
                for f in self.mixer(track):
                    pl.attach(f)
                    self.made.append(f)
        pl["hide"] = hide
        return pl

    # ------------------------------------------------------------------------------------------- transitions
    def _rect(self, x: float = 0.0, y: float = 0.0, o: float = 1.0) -> str:
        return f"{x:g} {y:g} {self.engine.width} {self.engine.height} {o:g}"

    def _scaled(self, s: float) -> str:
        """The whole frame scaled by s about its middle, as an affine rect."""
        w, h = self.engine.width * s, self.engine.height * s
        return f"{(self.engine.width - w) / 2:g} {(self.engine.height - h) / 2:g} {w:g} {h:g} 1"

    def _affine(self, background: str, rect: str):
        f = self.engine.filter("affine", background=background)
        f["transition.rect"] = rect
        f["transition.distort"] = 0
        f["transition.fill"] = 1
        f["transition.repeat_off"] = 1
        return f

    def smooth_filters(self, prev, c, wrap, before: int, n: int) -> list:
        """Smooth Cut (smoothcut.py): the morphed frames from what the clip before and this one show over the
        transition, laid over this clip's first n frames. [] (a cross dissolve) with no clip right before."""
        if prev is None or prev[0].end != c.start:
            return []
        a, a_wrap, a_head = prev
        first = a_head + a.frames - before               # where the transition starts in the clip before's wrapper
        eng = self.engine
        w, h = eng.width, eng.height
        media = [self.project.media.get(x.media) for x in (a, c)]
        k = smoothcut.key([repr(a), repr(c), [(m.path, smoothcut.stamp(m.path)) if m and m.path else None
                                             for m in media], w, h, n, before])
        try:
            res = smoothcut.file(k, lambda i: smoothcut.rgba(a_wrap.picture(first + i, w, h)),
                                 lambda i: smoothcut.rgba(wrap.picture(i, w, h)), n, c.get("tr_ease"))
        except Exception as e:                           # never stop a build: a dissolve instead
            self.problems.append(f"Smooth Cut couldn't be drawn ({e}): it plays as a cross dissolve")
            return []
        f = eng.filter("watermark", resource=res, transition="composite")   # as the overlays: 7.42's default is affine
        f["composite.distort"] = 1
        f["in"], f["out"] = 0, n - 1
        self._smoothed.add(c.id)
        return [f]

    def mix_transition(self, track, c, n: int):
        """The MLT transition `mlt_playlist_mix` runs over the n overlapping frames (A = the clip going out)."""
        eng = self.engine
        if track.kind == "audio":
            return eng.transition("mix", start=1, sum=1)       # both sides added; their levels are in the filters
        kind, how = transitions.kind_of(c, False), c.get("tr_ease")
        op = keys.MLT_OP.get(how, "")
        if kind == smoothcut.KIND and c.id in self._smoothed:     # the drawn frames are on B: show B whole
            return eng.transition("affine", rect=self._rect(), fill=1, distort=0)
        if kind in transitions.WIPES:
            return eng.transition("luma", transitions.map_file(kind, c.get("tr_angle"), how, c.get("tr_reverse")),
                                  softness=f"{c.get('tr_feather') / 100:g}")
        if kind in transitions.SPLITS:                    # B (cut out to the opening by its geq) over A's halves
            return eng.transition("affine", rect=self._rect(), fill=1, distort=0)
        if kind in transitions.SPINS:                     # B turns and grows in over A
            t = eng.transition("affine", rect=f"0{op}={self._scaled(transitions.SPIN_START)};{n - 1}={self._rect()}",
                               fill=1, distort=0, repeat_off=1)
            t["fix_rotate_x"] = f"0{op}={transitions.spin_turn(bool(c.get('tr_reverse'))):g};{n - 1}=0"
            return t
        if kind in transitions.MOVES:
            angle = c.get("tr_angle") + (180 if c.get("tr_reverse") else 0)
            dx, dy = transitions.offset(angle)
            rect = f"0{op}={self._rect(dx * eng.width, dy * eng.height)};{n - 1}={self._rect()}"
            return eng.transition("affine", rect=rect, fill=1, distort=0, repeat_off=1)
        if kind in transitions.BLENDS:
            try:
                return eng.transition("frei0r.cairoblend", **{"1": transitions.BLENDS[kind]})
            except mlt.EngineMissing:
                self.problems.append(f"{transitions.KINDS[kind]} needs frei0r's cairoblend, which this engine "
                                     "lacks: it plays as a dissolve")
                return eng.transition("luma")
        if kind in ("dissolve", "blur") + transitions.ZOOMS and how != "linear":  # luma's dissolve is a straight line: fade B in
            rect = f"0{op}={self._rect(o=0)};{n - 1}={self._rect()}"
            return eng.transition("affine", rect=rect, fill=1, distort=0, repeat_off=1)
        return eng.transition("luma")

    def out_filters(self, track, c, first: int, n: int) -> list:
        """What the clip going out needs for the transition into `c`, which starts at `first` in its wrapper."""
        eng, kind = self.engine, transitions.kind_of(c, track.kind == "audio")
        if track.kind == "audio":
            return [eng.filter("volume", level=self._levels(kind, first, n, 0))]
        op = keys.MLT_OP.get(c.get("tr_ease"), "")
        if kind == "dip":
            rect = f"{first}{op}={self._rect()};{first + n // 2}={self._rect(o=0)}"
            return [self._affine("color:" + c.get("tr_color"), rect)]
        if kind in transitions.BLENDS:                   # full for the first half, then down to black
            rect = f"{first + n // 2}{op}={self._rect()};{first + n - 1}={self._rect(o=0)}"
            return [self._affine("color:#000000", rect)]
        if kind == "flash":                              # A burns out to white by the middle, then stays white
            level = f"{first}{op}=1;{first + n // 2}={transitions.FLASH:g}"
            rect = f"{first}{op}={self._rect()};{first + n // 2}={self._rect(o=0)}"
            return [eng.filter("brightness", level=level), self._affine("color:#FFFFFF", rect)]
        if kind == "blur":                               # A blurs from nothing to BLUR as it goes
            r = transitions.BLUR * eng.height
            radius = f"{first}{op}=0;{first + n - 1}={r:g}"
            return [eng.filter("box_blur", hradius=radius, vradius=radius)]
        if kind in transitions.ZOOMS:                   # A grows (or shrinks) about the middle as it fades
            (a0, a1), _b = transitions.zoom_scales(bool(c.get("tr_reverse")))
            rect = f"{first}{op}={self._scaled(a0)};{first + n - 1}={self._scaled(a1)}"
            return [self._affine("color:#000000", rect)]
        if kind in transitions.SPLITS:                   # A's halves slide apart
            return self.split_filters(c, first, n, False)
        if kind == "push":
            angle = c.get("tr_angle") + (180 if c.get("tr_reverse") else 0)
            dx, dy = transitions.offset(angle)
            rect = f"{first}{op}={self._rect()};{first + n - 1}={self._rect(-dx * eng.width, -dy * eng.height)}"
            return [self._affine("color:#00000000", rect)]
        return []

    def in_filters(self, track, c, n: int) -> list:
        """What the clip coming in needs for its own transition (its first n frames in its wrapper)."""
        eng, kind = self.engine, transitions.kind_of(c, track.kind == "audio")
        if track.kind == "audio":
            return [eng.filter("volume", level=self._levels(kind, 0, n, 1))]
        if kind == "dip":
            op = keys.MLT_OP.get(c.get("tr_ease"), "")
            rect = f"{n // 2}{op}={self._rect(o=0)};{n - 1}={self._rect()}"
            return [self._affine("color:" + c.get("tr_color"), rect)]
        if kind == "flash":                              # B white until the middle, then back to itself
            op = keys.MLT_OP.get(c.get("tr_ease"), "")
            level = f"{n // 2}{op}={transitions.FLASH:g};{n - 1}=1"
            rect = f"{n // 2}{op}={self._rect(o=0)};{n - 1}={self._rect()}"
            return [eng.filter("brightness", level=level), self._affine("color:#FFFFFF", rect)]
        if kind == "blur":                               # B comes in blurred and sharpens
            op = keys.MLT_OP.get(c.get("tr_ease"), "")
            radius = f"0{op}={transitions.BLUR * eng.height:g};{n - 1}=0"
            return [eng.filter("box_blur", hradius=radius, vradius=radius)]
        if kind in transitions.ZOOMS:                   # B settles to full size from smaller (or larger)
            op = keys.MLT_OP.get(c.get("tr_ease"), "")
            _a, (b0, b1) = transitions.zoom_scales(bool(c.get("tr_reverse")))
            return [self._affine("color:#000000", f"0{op}={self._scaled(b0)};{n - 1}={self._scaled(b1)}")]
        if kind in transitions.SPLITS:                   # B only in the opening between A's halves
            return self.split_filters(c, 0, n, True)
        if kind in transitions.BLENDS:                   # up from black over the first half, then full
            op = keys.MLT_OP.get(c.get("tr_ease"), "")
            return [self._affine("color:#000000", f"0{op}={self._rect(o=0)};{n // 2}={self._rect()}")]
        return []

    def split_filters(self, c, first: int, n: int, opening: bool) -> list:
        """Split's geq (RGB) over the transition's n frames from `first`: A's halves moved apart along
        transitions.split_dir by progress x split_reach (`opening` False), or B see-through outside the opening."""
        eng = self.engine
        dx, dy = transitions.split_dir(c.get("tr_angle"))
        reach = transitions.split_reach(c.get("tr_angle"), eng.width, eng.height) / eng.width   # in frame widths
        prog = transitions.split_progress(c.get("tr_ease"), eng.fps, n)
        lead = f"st(0,(X-W/2)*{dx:.6f}+(Y-H/2)*{dy:.6f});st(1,{prog}*{reach:.6f}*W);"
        if opening:
            props = {"av.r": "r(X,Y)", "av.g": "g(X,Y)", "av.b": "b(X,Y)",
                     "av.a": lead + "if(lt(abs(ld(0)),ld(1)),alpha(X,Y),0)"}
        else:
            src = lead + "st(2,if(gte(ld(0),0),ld(1),-ld(1)));{ch}(X-ld(2)*" + f"{dx:.6f}" + ",Y-ld(2)*" + f"{dy:.6f})"
            props = {"av.r": src.format(ch="r"), "av.g": src.format(ch="g"), "av.b": src.format(ch="b"),
                     "av.a": src.format(ch="alpha")}
        f = eng.filter("avfilter.geq", **props)
        f["in"], f["out"] = first, first + n - 1
        return [f]

    @staticmethod
    def _levels(kind: str, first: int, n: int, side: int) -> str:
        """A volume filter's keys (dB, a key a frame) for one side of an audio cross fade over n frames from `first`,
        at full level outside it."""
        out = [] if first == 0 else [f"{first - 1}=0"]
        for i in range(n):
            g = transitions.gains(kind, (i + 0.5) / n)[side]
            out.append(f"{first + i}={transitions.db(g):.3f}")
        if side == 1:
            out.append(f"{first + n}=0")
        return ";".join(out)

    def mixer(self, track) -> list:
        """An audio track's strip: EQ (SoX), compressor, fader, pan, then its meter."""
        eng, out = self.engine, []
        if track.get("invert"):                         # Fairlight's input Ø: polarity first, before everything
            out.append(eng.filter("sox", INVERT))
        if track.get("format") == "mono":               # a mono track: one voice, the same in both channels
            out.append(eng.filter("avfilter.aeval", **{"av.exprs": MONO_SUM, "av.channel_layout": "stereo"}))
        for effect in audio.eq_effects(track):
            out.append(eng.filter("sox", effect))
        comp = audio.compressor(track)
        if comp:
            out.append(eng.filter("avfilter.acompressor", **comp))
        duck = self.duck_level(track)
        if duck:
            out.append(eng.filter("volume", level=duck))
        for service, resource, props in fx.audio_filters(track):     # Fairlight track FX: inserts before the fader
            if service == fx.LEVELER:
                continue
            out.append(eng.filter(service, resource, **props))
        auto = automation.level(track)                 # Fairlight automation: the keys replace the static fader
        if auto:
            out.append(eng.filter("volume", level=auto))
        elif track.get("fader") != MIX["fader"]:
            out.append(eng.filter("volume", level=f"{track.get('fader'):g}"))
        master = vca.gain_db(self.project, track)
        if master:                                      # a VCA master: on top of the fader and its automation
            out.append(eng.filter("volume", level=f"{master:g}"))
        spans = automation.pan_spans(track, PAN_END)
        if spans:                                       # pan automation: one panner per stretch between keys
            for a, b, v0, v1 in spans:
                out.append(eng.filter("panner", channel=-1, start=f"{(v0 + 1) / 2:g}", end=f"{(v1 + 1) / 2:g}",
                                      **{"in": a, "out": b}))
        elif track.get("pan") != MIX["pan"]:
            out.append(eng.filter("panner", channel=-1, start=f"{(track.get('pan') + 1) / 2:g}"))
        if self._sending is not None:                   # an aux send's copy (auxsends.py): send level, aux FX, aux level
            aux, level = self._sending
            if level:
                out.append(eng.filter("volume", level=f"{level:g}"))
            for service, resource, props in auxsends.effect_filters(aux):
                out.append(eng.filter(service, resource, **props))
            if float(aux.get("level", 0.0)):
                out.append(eng.filter("volume", level=f"{float(aux['level']):g}"))
            return out
        out.append(eng.filter("audiolevel", dbpeak=1, iec_scale=0))
        out.extend(self.bus_filters(track))
        return out

    def duck_level(self, track) -> str | None:
        """Resolve's Ducker on this track (ducking.py): its gain while the listened-to track has sound, as volume
        keys. The key track's files are read from the analyser's peaks, else measured once (`cached_envelope`)."""
        from . import ducking
        p = self.project
        src = track.get("duck_source") or ""
        if not src or not any(t.id == src for t in p.tracks):
            return None
        env = {}
        for c in p.track(src).clips:
            if c.media in env or p.media[c.media].kind != "file" or not p.media[c.media].audio:
                continue
            got = self.peaks(c.media) if self.peaks else None
            if not got:
                try:
                    got = cached_envelope(self.engine, self.path(c.media, "audio"))
                except OSError:
                    got = None
            env[c.media] = got
        return ducking.curve(p, track, env, max(p.length, self.min_length))

    def leveler_level(self, clip, e: dict, head: int) -> str | None:
        """The Dialogue Leveler's volume keys for a clip (leveler.py), from its file's peaks."""
        from . import leveler
        m = self.project.media.get(clip.media)
        if m is None or m.kind != "file" or not m.audio:
            return None
        got = self.peaks(clip.media) if self.peaks else None
        if not got:
            try:
                got = cached_envelope(self.engine, self.path(clip.media, "audio"))
            except OSError:
                return None
        return leveler.curve(clip, got, self.project.rate, e, head)

    def bus_filters(self, track) -> list:
        """The submix bus the track feeds (busses.py): its level (dB) or mute, after the track's own strip and meter.
        A bus is a sum, so its level applied to each of its tracks is the same sound; MLT 7.22's field doesn't run an
        audio filter planted on a track of its own (tried: no effect). Compound clips' insides mix straight down."""
        from . import busses
        if self.nested:
            return []
        bus = busses.find(self.project, busses.of(self.project, track))
        if bus is None:
            return []
        if bus.get("mute"):
            return [self.engine.filter("volume", gain="0")]
        if float(bus.get("level", 0.0)):
            return [self.engine.filter("volume", level=f"{float(bus['level']):g}")]
        return []

    def main(self, tractor: mlt.Producer):
        """The MAIN bus on the tractor's mixed sound."""
        eng, p = self.engine, self.project
        fs = []
        if p.main_get("fader") != MAIN["fader"]:
            fs.append(eng.filter("volume", level=f"{p.main_get('fader'):g}"))
        if self.output_gain:
            fs.append(eng.filter("volume", level=f"{self.output_gain:g}"))
        lim = audio.limiter(p.main_get)
        if lim:
            fs.append(eng.filter("avfilter.alimiter", **lim))
        fs.append(eng.filter("audiolevel", dbpeak=1, iec_scale=0))
        for f in fs:
            tractor.attach(f)
            self.made.append(f)
        if self.meter is True:
            self.loudness = eng.filter("loudness_meter", calc_range=1, calc_true_peak=1)
            tractor.attach(self.loudness)
            self.made.append(self.loudness)
        elif self.meter:                 # the window's own meter: it keeps measuring across rebuilds
            self.loudness = self.meter
            tractor.attach(self.loudness)
        if self.surround:                # last: the render asks for six channels and these fill them
            f = eng.filter("avfilter.aeval", **{"av.exprs": self.surround, "av.channel_layout": "5.1"})
            tractor.attach(f)
            self.made.append(f)

    def _build(self) -> mlt.Producer:
        eng, p = self.engine, self.project
        n = max(p.length, self.min_length)
        black = eng.colour("#00000000" if self.alpha else "#000000", max(1, n))
        self.made.append(black)
        tracks = [black]
        videos, audios = p.video_tracks(), p.audio_tracks()
        if self.subtitles:                           # captions over every picture, ST1 lowest (Resolve's)
            from . import subtitles
            videos = videos + subtitles.burn_tracks(p)
        for t in videos + audios:
            self.track_index[t.id] = len(tracks)
            tracks.append(self._track(t))
        sends = 0
        if not self.nested:                          # Fairlight aux sends: one more audio track per send
            for aux, members in auxsends.active(p):
                for t, level in members:
                    self._sending = (aux, level)
                    try:
                        tracks.append(self._track(t))
                    finally:
                        self._sending = None
                    sends += 1
        tractor = eng.tractor(tracks)
        for i, t in enumerate(videos, start=1):
            self.composite(tractor, t, i)
            self.adjustments(tractor, t)
        for i in range(1 + len(videos), 1 + len(videos) + len(audios) + sends):
            tr = eng.transition("mix", always_active=1, sum=1)
            tractor.plant(tr, 0, i)
            self.made.append(tr)
        tractor["out"] = max(0, n - 1)
        if not self.nested:                          # the MAIN bus and the timeline grade are the outermost's only
            self.timeline_grade(tractor)
            if self.outputs:
                self.output_sizing(tractor)
                self.blanking(tractor)
            self.output_space(tractor)
            if self.burnin:
                self.burn_in(tractor)
            self.main(tractor)
        return tractor

    def levels(self) -> dict:
        """The last frame's peaks (the producer's `levels`) by track id, plus "main"."""
        lv = self.producer.levels
        out = {tid: lv[i] for tid, i in self.track_index.items() if i in lv}
        if "main" in lv:
            out["main"] = lv["main"]
        return out

    def close(self):
        """Let go of this build (MLT counts references: what the new build shares, the sources, stays)."""
        self.producer.close()
        for x in reversed(self.made):
            x.close()
        self.made.clear()
        for child in self.children:
            child.close()
        self.children.clear()
