"""A project turned into MLT's timeline (no Qt).

The tractor's tracks, bottom to top: black (so gaps are black, not MLT's white blanks), the video tracks V1, V2 ...,
then the audio tracks. Each video track is composited onto the result below it (`affine`, which honours a clip's
transparency, size and position); each audio track is mixed in (`mix`, summed).

Every clip is its own small playlist holding the cut of its media, with the clip's filters (transform, grade, volume,
pan) attached to that playlist. That wrapper is what keeps the filters through a dissolve: MLT's `mlt_playlist_mix`
re-cuts the two clips from their parent producers, which would drop filters attached to the cuts themselves.

A dissolve of L frames is centred on the cut (Resolve's default): the clip before runs L/2 frames past the cut, the
clip after starts L/2 frames early, and `mlt_playlist_mix` overlaps the two, so the timeline keeps its length.
"""
from __future__ import annotations

from pathlib import Path

from . import audio, grade, keys, mlt, speed
from .project import MAIN, MIX, SOUND, TRANSFORM, Project

STILL_SERVICES = {"qimage", "pixbuf"}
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
                "height": int(p["height"] or p["meta.media.height"] or 0), "video": video, "audio": audio, "still": still}
    finally:
        p.close()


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


def prune(sources: dict, timeline: "Timeline") -> None:
    """Close the title pictures `timeline` doesn't use (each edit of a title's text or look makes a new one).
    Call it after the previous build was closed."""
    for key in [k for k in sources if k[0] == "title" and k not in timeline.title_keys]:
        sources.pop(key).close()


class Timeline:
    """One build of a project: `producer` plays or renders it. Rebuilt after every edit (it's quick: no file is
    read twice, the media producers are kept in `sources` between builds)."""

    def __init__(self, engine: mlt.Engine, project: Project, sources: dict | None = None, ungraded=(),
                 meter=False):
        self.engine, self.project = engine, project
        self.meter = meter
        self.loudness = None              # MAIN's loudness_meter (meter=True)
        self.track_index: dict[str, int] = {}     # track id -> its index in the tractor (frame levels)
        self.sources = sources if sources is not None else {}
        self.ungraded = set(ungraded)     # clips shown without their grade (the COLOR page's "before")
        self.problems: list[str] = []     # what couldn't be applied (a LUT file gone)
        self.made: list = []              # everything this build made (not the shared sources): closed with it
        self.title_keys: set = set()      # the title pictures this build uses (`prune` closes the others)
        self.producer = self._build()

    @property
    def length(self) -> int:
        return self.project.length

    def source(self, media_id: str, kind: str) -> mlt.Producer:
        """One producer per media and track kind: the video one decodes no sound, the audio one no pictures."""
        key = (media_id, kind)
        if key not in self.sources:
            m = self.project.media[media_id]
            p = still(self.engine, m.path) if m.still else self.engine.media(m.path)
            if kind == "video" and m.audio:
                p["audio_index"] = -1
            if kind == "audio" and m.video:
                p["video_index"] = -1
            self.sources[key] = p
        return self.sources[key]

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
        if m.kind == "title":
            from . import titles
            v = titles.values(clip)
            n = clip.frames + head + tail
            wrap = self.engine.playlist()
            if v["scroll"]:
                wrap.append(self.scroll(v, n), 0, n - 1)
            else:
                src, v = self.title_source(clip)
                wrap.append(src, 0, n - 1)
            self.made.append(wrap)
            for f in self.title_filters(clip, v, head, tail) + self.filters(track.kind, clip, head):
                wrap.attach(f)
                self.made.append(f)
            return wrap
        src = self.source(clip.media, track.kind)
        if m.still:
            first, last = 0, clip.frames + head + tail - 1
        else:
            first, last = clip.src_in - head, clip.src_out + tail
        wrap = self.engine.playlist()
        if speed.retimed(clip) and not m.still:
            self.retimed(wrap, track.kind, clip, first, last)
        else:
            wrap.append(src, first, last)
        self.made.append(wrap)
        for f in self.filters(track.kind, clip, head):
            wrap.attach(f)
            self.made.append(f)
        return wrap

    def warped(self, media_id: str, kind: str, pct: float, pitch: bool) -> mlt.Producer:
        """The media at a speed: MLT's timewarp producer (frame n shows source n x speed; backwards, n shows what frame
        length-1-n shows forwards), one per media, kind, speed and pitch, kept with the sources."""
        pitch = bool(pitch) and kind == "audio" and abs(pct) != 100
        key = (media_id, kind, float(pct), pitch)
        if key not in self.sources:
            m = self.project.media[media_id]
            p = self.engine.media(f"timewarp:{pct / 100:g}:{m.path}")
            if kind == "video" and m.audio:
                p["audio_index"] = -1
            if kind == "audio" and m.video:
                p["video_index"] = -1
            if pitch:
                p["warp_pitch"] = 1              # rubberband keeps the pitch (Pitch Correction)
            self.sources[key] = p
        return self.sources[key]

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
                wrap.append(self.source(clip.media, kind), i, i)
                wrap.repeat(wrap.count - 1, n)
                continue
            if pct == 100:
                i = max(0, min(last_src - n + 1, round(s_a)))
                wrap.append(self.source(clip.media, kind), i, i + n - 1)
                continue
            p = self.warped(clip.media, kind, pct, clip.get("pitch"))
            v = abs(pct) / 100
            top = int(last_src / v + 1e-6)            # the last forward frame still inside the source
            f = round(s_a / v)
            if pct > 0:
                i = max(0, min(top - n + 1, f))
            else:
                length = p.length
                i = max(length - 1 - top, min(length - n, length - 1 - f))
            wrap.append(p, i, i + n - 1)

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
        eng, out = self.engine, []
        fi, fo = int(v["title_in"]), int(v["title_out"])
        if fi or fo:
            keys = {}
            if fi:
                keys[head] = 0.0
                keys[head + min(fi, clip.frames)] = 1.0
            if fo:
                keys[head + clip.frames - 1 - min(fo, clip.frames - 1)] = 1.0
                keys[head + clip.frames - 1] = 0.0
            alpha = ";".join(f"{k}={keys[k]:g}" for k in sorted(keys))
            out.append(eng.filter("brightness", level=1, alpha=alpha))
        return out

    def filters(self, kind: str, clip, head: int = 0) -> list:
        eng, out = self.engine, []
        if kind == "video":
            t = {k: clip.get(k) for k in TRANSFORM}
            moving = [k for k in ("zoom", "x", "y") if keys.animated(clip, k)]
            turning = keys.animated(clip, "rotation")
            if moving or turning or any(t[k] != TRANSFORM[k] for k in ("zoom", "x", "y", "rotation")):
                f = eng.filter("affine", background="color:#00000000")      # outside the picture: see-through
                f["transition.rect"] = self.rect(clip, head)
                f["transition.fix_rotate_x"] = (keys.mlt(keys.of(clip, "rotation"), head, lambda v: -v) if turning
                                                else f"{-t['rotation']:g}")     # Resolve's angle turns anticlockwise
                f["transition.distort"] = 0
                f["transition.fill"] = 1
                out.append(f)
            if keys.animated(clip, "opacity"):
                out.append(eng.filter("brightness", level=1,
                                      alpha=keys.mlt(keys.of(clip, "opacity"), head, lambda v: v / 100)))
            elif t["opacity"] != TRANSFORM["opacity"]:
                # the affine filter's own opacity doesn't reach the track's composite; brightness's alpha does
                # (Shotcut's Opacity filter is the same thing)
                out.append(eng.filter("brightness", level=1, alpha=f"{t['opacity'] / 100:g}"))
            if clip.id not in self.ungraded:
                try:
                    lut = grade.lut_file(grade.of(clip))      # the whole grade as one 3D LUT (grade.py)
                except grade.CubeError as e:
                    self.problems.append(str(e))              # a LUT file gone or unreadable: the clip plays ungraded
                    lut = None
                if lut:
                    out.append(eng.filter("avfilter.lut3d", **{"av.file": lut, "av.interp": "tetrahedral"}))
        else:
            level = audio.clip_level(clip, head)          # volume, fades, points
            if level is not None:
                out.append(eng.filter("volume", level=level))
            pan = clip.get("pan")
            # `start` (0 left, 0.5 centre, 1 right): documented as deprecated, but MLT 7.22 ignores its
            # replacement `split` (tests/test_build.py::test_volume_pan_and_mute checks both engines)
            if keys.animated(clip, "pan"):
                out += self.pan_filters(clip, head)
            elif pan != SOUND["pan"]:
                out.append(eng.filter("panner", channel=-1, start=f"{(pan + 1) / 2:g}"))
        return out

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

    def rect(self, clip, head: int = 0) -> str:
        """The affine filter's rect for a clip's zoom and position, keyframed when they're animated. One rect holds
        all three, so keys at the same frames with the same ease become the same keys in MLT (eased by MLT itself);
        keys at different frames are written for every frame between the first and the last key."""
        eng = self.engine
        w, h = eng.width, eng.height
        sx = w / (self.project.width or w)        # X / Y are in the project's pixels: a render at
        sy = h / (self.project.height or h)       # another size (or the viewer's) scales them

        def at(f) -> str:
            z = keys.value_at(clip, "zoom", f)
            zw, zh = w * z, h * z
            left = (w - zw) / 2 + keys.value_at(clip, "x", f) * sx
            top = (h - zh) / 2 - keys.value_at(clip, "y", f) * sy          # Resolve's Y goes up
            return f"{left:g} {top:g} {zw:g} {zh:g} 1"

        moving = [k for k in ("zoom", "x", "y") if keys.animated(clip, k)]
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
        clips = sorted(track.clips, key=lambda c: c.start)
        cursor = 0
        for i, c in enumerate(clips):
            if c.start > cursor:
                pl.gap(c.start - cursor)
            head = self.project.dissolve_frames(track, c) // 2
            nxt = clips[i + 1] if i + 1 < len(clips) else None
            tail = self.project.dissolve_frames(track, nxt) // 2 if nxt and nxt.start == c.end else 0
            pl.append(self._clip(track, c, head, tail))
            if head:
                pl.dissolve(pl.count - 2, head * 2)
                self.made.append(pl.keep[-1])          # the luma transition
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

    def mixer(self, track) -> list:
        """An audio track's strip: EQ (SoX), compressor, fader, pan, then its meter."""
        eng, out = self.engine, []
        for effect in audio.eq_effects(track):
            out.append(eng.filter("sox", effect))
        comp = audio.compressor(track)
        if comp:
            out.append(eng.filter("avfilter.acompressor", **comp))
        if track.get("fader") != MIX["fader"]:
            out.append(eng.filter("volume", level=f"{track.get('fader'):g}"))
        if track.get("pan") != MIX["pan"]:
            out.append(eng.filter("panner", channel=-1, start=f"{(track.get('pan') + 1) / 2:g}"))
        out.append(eng.filter("audiolevel", dbpeak=1, iec_scale=0))
        return out

    def main(self, tractor: mlt.Producer):
        """The MAIN bus on the tractor's mixed sound."""
        eng, p = self.engine, self.project
        fs = []
        if p.main_get("fader") != MAIN["fader"]:
            fs.append(eng.filter("volume", level=f"{p.main_get('fader'):g}"))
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

    def _build(self) -> mlt.Producer:
        eng, p = self.engine, self.project
        black = eng.colour("#000000", max(1, p.length))
        self.made.append(black)
        tracks = [black]
        videos, audios = p.video_tracks(), p.audio_tracks()
        for t in videos + audios:
            self.track_index[t.id] = len(tracks)
            tracks.append(self._track(t))
        tractor = eng.tractor(tracks)
        for i, t in enumerate(videos, start=1):
            tr = eng.transition("affine", always_active=1, distort=0, fill=1)
            tractor.plant(tr, 0, i)
            self.made.append(tr)
        for i, t in enumerate(audios, start=1 + len(videos)):
            tr = eng.transition("mix", always_active=1, sum=1)
            tractor.plant(tr, 0, i)
            self.made.append(tr)
        tractor["out"] = max(0, p.length - 1)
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
