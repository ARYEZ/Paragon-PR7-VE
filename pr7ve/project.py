"""The project: media, tracks and clips, and every edit made to them, no Qt and no MLT.

Positions are frames. A clip shows its source from `src_in` to `src_out` (both included) starting at timeline frame
`start`. Clips on a track never overlap: placing or moving a clip overwrites whatever lies under it (Resolve's
overwrite edit), trimming or splitting the clips it lands on. A video clip and its own sound are two clips with the
same `link`, so selecting, moving, splitting or deleting one does the same to the other (linked selection).

A transition belongs to the clip that comes in (`dissolve` frames; what it is in the clip's `tr_*` props, see
transitions.py), on video and audio tracks alike. It sits centred on the cut, or starts or ends on it (`tr_align`), and
needs that much spare source ("handles") past the cut on each side, as in Resolve; `transition_span` shortens it to
what's there.

The window snapshots `to_dict()` before every edit for Undo, and saves the same dict as the .pr7ve file.
"""
from __future__ import annotations

import copy
import itertools
import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import keys as keyframes
from . import speed as retiming
from . import transitions

VERSION = 1
SUFFIX = ".pr7ve"

TRANSFORM = {"zoom": 1.0, "x": 0.0, "y": 0.0, "rotation": 0.0, "crop_l": 0.0, "crop_r": 0.0, "crop_t": 0.0,
             "crop_b": 0.0, "crop_soft": 0.0, "opacity": 100.0,
             # Resolve's Pitch / Yaw: the picture turned in 3D about its middle (degrees; fx.view_corners)
             # (not "pitch": that's SPEED's Pitch Correction)
             "pitch_3d": 0.0, "yaw_3d": 0.0,
             # Resolve's Anchor Point: the point (project pixels from the picture's middle, Y up) that Zoom and
             # Rotation turn about; it stays where it is while the picture grows or turns round it
             "anchor_x": 0.0, "anchor_y": 0.0,
             # Resolve's Zoom X / Zoom Y and their link: linked, `zoom` is both; unlinked, `zoom_y` is the height's
             "zoom_y": 1.0, "zoom_unlinked": False}
# Resolve's Composite Mode (frei0r's cairoblend in build.py): how a clip's picture mixes with what's under it
COMPOSITE = {"composite": "normal", "scaling": "", "flip_h": False, "flip_v": False}   # scaling: scaling.MODES ("" = Fit)
COMPOSITE_MODES = {"normal": "Normal", "add": "Add", "multiply": "Multiply", "screen": "Screen", "overlay": "Overlay",
                   "darken": "Darken", "lighten": "Lighten", "colordodge": "Color Dodge", "colorburn": "Color Burn",
                   "hardlight": "Hardlight", "softlight": "Softlight", "difference": "Difference",
                   "exclusion": "Exclusion", "hslhue": "Hue", "hslsaturation": "Saturation", "hslcolor": "Color",
                   "hslluminosity": "Luminosity",
                   # Resolve's matte modes: the clip isn't shown, it cuts the picture below (white keeps, black hides)
                   "alpha": "Alpha", "inv_alpha": "Inverted Alpha", "lum": "Lum", "inv_lum": "Inverted Lum"}
MATTE_MODES = ("alpha", "inv_alpha", "lum", "inv_lum")
# a clip's sound: level in dB, pan -1 left .. 1 right, fades in frames, volume points ((frame from the clip's start,
# dB), ...): with points the level follows them (straight lines in dB between, held before the first / after the last)
SOUND = {"volume": 0.0, "pan": 0.0, "fade_in": 0, "fade_out": 0, "points": (), "channels": "",
         # the Inspector's clip EQ (Resolve's Audio > EQ): Low Cut Hz (0 = off), then the AUDIO page's four bands
         # (1 low shelf, 2 / 3 bells, 4 high shelf); played before the track's own EQ
         "ceq_hp": 0.0, "ceq1_freq": 100.0, "ceq1_gain": 0.0, "ceq2_freq": 500.0, "ceq2_gain": 0.0,
         "ceq3_freq": 2500.0, "ceq3_gain": 0.0, "ceq4_freq": 8000.0, "ceq4_gain": 0.0,
         # the Inspector's Pitch (Resolve's Audio > Pitch): semitones and cents, the length kept (MLT's rbpitch)
         "pitch_semi": 0.0, "pitch_cents": 0.0,
         # Resolve's fade curves (a fade handle's bend): -1 slow start .. 0 straight .. 1 fast start; the video clip's
         # pair bends its picture fade, the sound clip's its level fade
         "fade_in_curve": 0.0, "fade_out_curve": 0.0}
CLIP_EQ_Q = {1: 0.7, 2: 1.0, 3: 1.0, 4: 0.7}         # the clip EQ's band widths (the track EQ's defaults)
# Clip Attributes > Audio: "" as recorded, "left" / "right" = that channel on both sides, "swap", "mix" = mono mix
CHANNELS = {"": "As recorded", "left": "Mono from left", "right": "Mono from right", "swap": "Swap left and right",
            "mix": "Mono mix"}
# an audio track's mixer strip (the AUDIO page): fader dB, pan, solo, the EQ (high-pass Hz, 0 = off; band 1 low shelf,
# 2 and 3 bells, 4 high shelf: frequency Hz, gain dB, Q) and the compressor (threshold dBFS, ratio, attack / release
# ms, make-up dB). Mute is the track's `hidden`, as on the EDIT page.
MIX = {"fader": 0.0, "pan": 0.0, "solo": False, "solo_safe": False,
       "eq_on": True, "eq_hp": 0.0,
       "eq1_freq": 100.0, "eq1_gain": 0.0, "eq1_q": 0.7,
       "eq2_freq": 500.0, "eq2_gain": 0.0, "eq2_q": 1.0,
       "eq3_freq": 2500.0, "eq3_gain": 0.0, "eq3_q": 1.0,
       "eq4_freq": 8000.0, "eq4_gain": 0.0, "eq4_q": 0.7,
       "comp_on": False, "comp_threshold": -20.0, "comp_ratio": 4.0, "comp_attack": 20.0, "comp_release": 250.0,
       "comp_makeup": 0.0,
       # ducking.py (Resolve's Ducker): the track listened to ("" = off), threshold dBFS, depth dB, times in ms
       "duck_source": "", "duck_threshold": -30.0, "duck_depth": 12.0, "duck_attack": 50.0, "duck_hold": 200.0,
       "duck_release": 500.0,
       # automation.py (Fairlight fader automation): [[timeline frame, dB], ...]; with keys the static fader isn't used
       "auto_fader": (),
       "auto_pan": (),
       "invert": False,
       # Fairlight's track type: "stereo" (as recorded) or "mono" (left and right summed, then panned as one voice)
       "format": "stereo",
       "gang": ""}                # Fairlight's Ø (0.264.0): the track's polarity turned over                 # pan automation (0.260.0): [[timeline frame, pan -1..1], ...]
# the MAIN bus: fader dB, the limiter (its ceiling in dBFS) and the loudness target (LUFS) NORMALIZE aims for
MAIN = {"fader": 0.0, "limiter": False, "ceiling": -1.0, "target": -14.0}
# the COLOR page's grade (grade.py explains each value; grade.DEFAULT is this table)
# a title clip (titles.py draws it): its text (lines split by \n), font, style (titles.STYLES), colour, size and
# tracking (project pixels / per cent of the size), line spacing, align (left / center / right), the anchor tx / ty
# (project pixels from the centre, Y up), two_tone (lines after the first in sub_colour at sub_size of the size), the
# background box (bg = its opacity in per cent, 0 = none; bg_colour, corner radius), rule (the family-gradient bar),
# drop shadow (distance, softness; 0 = none), card (a full-frame colour under it, "" = none), scroll (credits rolling
# up over the clip), and fades (frames; the title's opacity, as Resolve's fade handles).
TITLE = {"kind": "text", "text": "Title", "font": "Inter", "style": "SemiBold", "color": "#FFFFFF", "size": 96.0,
         "tracking": 0.0, "line_spacing": 1.1, "align": "center", "tx": 0.0, "ty": 0.0, "two_tone": False,
         "sub_color": "#F4B49A", "sub_size": 0.55, "bg": 0.0, "bg_color": "#0C0A0C", "corner": 4.0, "rule": False,
         "shadow": 0.0, "softness": 8.0, "card": "",
         # Resolve's Text drop shadow: its colour, direction (degrees anticlockwise from pointing right; -45 = down and
         # right, the old fixed place) and opacity (%; 66.7 = the old fixed alpha 170)
         "shadow_color": "#000000", "shadow_angle": -45.0, "shadow_opacity": 66.7,
         "glow": 0.0, "glow_color": "#FF7A1A", "glow_strength": 100.0,
         "animate": "", "word_color": "#FF7A1A",
         "spans": (),
         "word_at": (),                                   # animated captions: each word's first source frame                                     # Text+ character level styling: ((first, end, colour), ...)          # animated captions (subtitles.ANIMATIONS): the spoken word's colour   # Text+'s glow: radius (project px), 0 = off
         # Resolve's Text: Underline / Strikeout (the font's own lines, in the text colour, stroked and shadowed alike)
         "underline": False, "strikeout": False, "scroll": False, "title_in": 0, "title_out": 0,
         # GENERATORS' patterns (titles.render): "" | "grey_scale" | "steps" | "gradient" (card -> card_end at angle)
         # | "radial" (card in the middle -> card_end at the corners)
         # | "four_color" (Resolve's Four Color Gradient: card top left, card_end top right, card_bl / card_br below)
         "pattern": "", "card_end": "#DE0639", "angle": 0.0, "card_bl": "#CD6619", "card_br": "#F4B49A",
         # Resolve's Text: Stroke (an outline round every letter, its width in the project's pixels; 0 = none)
         "stroke": 0.0, "stroke_color": "#1A1214",
         # Resolve's Write On: the letters appear one after another over this many frames from the clip's start
         # (0 = all at once); the layout is the whole text's, so nothing moves as letters arrive
         "write_on": 0,
         # Fusion's Follower (titles.follow_*): each letter arrives on its own ("" = off; fade / rise / drop / grow),
         # over `follow_frames`, the next one `follow_delay` frames later; the layout is the whole text's
         "follow": "", "follow_frames": 10, "follow_delay": 2,
         # Resolve's animated Text+ templates (titleanim.py): how the title arrives and leaves ("" = it just appears),
         # each over its own number of frames
         "anim_in": "", "anim_out": "", "anim_in_frames": 15, "anim_out_frames": 15,
         # Fusion's Rectangle / Ellipse (titles.shape): "" = none, else a shape filled with `color`, outlined by
         # `stroke` / `stroke_color`, `corner` rounding a rectangle; its size in the project's pixels, placed at tx / ty
         "shape": "", "shape_w": 640.0, "shape_h": 360.0,
         # Fusion's Text+ Circle layout (titles.circle_*): the lines set round a circle of `circle` project px (0 = a
         # straight line), the first line's middle at `circle_angle` degrees (anticlockwise from pointing right: 90 =
         # the top), each further line on a smaller circle inside it
         "circle": 0.0, "circle_angle": 90.0,
         # Text+ gradient fill (titles.fill_brush): "" = the plain colour, else the letters run from their own colour
         # to `fill_end` across the whole text block, in the direction `fill_angle` (degrees anticlockwise from
         # pointing right: -90 = top to bottom)
         "fill_end": "", "fill_angle": -90.0,
         # Fusion's Fast Noise (titles.fast_noise, pattern "noise"): soft clouds from `card` (dark) to `card_end`
         # (light); `noise_detail` = the size of the larger blobs in project px, `noise_seed` picks another pattern
         "noise_detail": 120.0, "noise_seed": 1}
# the Effects library's TITLES: each kind's own values (positions as fractions of the frame: `title_preset` turns them
# into the project's pixels)
TITLE_KINDS = {
    "text": {"text": "Title", "size": 96.0, "shadow": 4.0},
    "scroll": {"text": "Directed by\nA. Filmmaker\n\nMusic\nThe Band\n\nThank you for watching", "size": 54.0,
               "scroll": True, "line_spacing": 1.3},
    "lower_left": {"text": "Name\nSecond line", "size": 58.0, "align": "left", "two_tone": True, "bg": 75.0,
                   "rule": True, "tx": -0.43, "ty": -0.30},
    "lower_middle": {"text": "Name\nSecond line", "size": 58.0, "align": "center", "two_tone": True, "bg": 75.0,
                     "tx": 0.0, "ty": -0.30},
    "lower_right": {"text": "Name\nSecond line", "size": 58.0, "align": "right", "two_tone": True, "bg": 75.0,
                    "rule": True, "tx": 0.43, "ty": -0.30},
    "card": {"text": "Our day", "size": 120.0, "card": "#1A1214", "rule": True},
    "solid": {"text": "", "card": "#1A1214"},              # GENERATORS' solid colour: a card with no text
    "grey_scale": {"text": "", "pattern": "grey_scale"},   # Resolve's Grey Scale: black to white, left to right
    "ten_step": {"text": "", "pattern": "steps"},           # Resolve's 10 Step: ten flat greys, 0 to 100 %
    "countdown": {"text": "", "pattern": "countdown"},      # Resolve's Countdown: a leader counting the clip's seconds
    "gradient": {"text": "", "pattern": "gradient", "card": "#1A1214", "card_end": "#DE0639"},
    "radial": {"text": "", "pattern": "radial", "card": "#DE0639", "card_end": "#1A1214"},
    "four_color": {"text": "", "pattern": "four_color", "card": "#1A1214", "card_end": "#DE0639",
                   "card_bl": "#CD6619", "card_br": "#F4B49A"},
    "fast_noise": {"text": "", "pattern": "noise", "card": "#1A1214", "card_end": "#CD6619"},
    # animated templates (titleanim.py), as Resolve's Text+ ones: a look and the way it moves
    "slide_lower": {"text": "Name\nSecond line", "size": 58.0, "align": "left", "two_tone": True, "bg": 75.0,
                    "rule": True, "tx": -0.43, "ty": -0.30, "anim_in": "slide_right", "anim_out": "slide_left"},
    "rise_title": {"text": "Title", "size": 110.0, "shadow": 4.0, "anim_in": "rise", "anim_out": "rise",
                   "anim_in_frames": 20, "anim_out_frames": 20},
    "pop_title": {"text": "Title", "size": 120.0, "shadow": 4.0, "anim_in": "shrink", "anim_out": "grow",
                  "anim_in_frames": 12, "anim_out_frames": 12},
    "rectangle": {"text": "", "shape": "rect", "color": "#DE0639", "shape_w": 640.0, "shape_h": 360.0, "corner": 0.0},
    "ellipse": {"text": "", "shape": "ellipse", "color": "#CD6619", "shape_w": 400.0, "shape_h": 400.0},
    "circle_title": {"text": "PARAGON · PR7-VE · PARAGON · PR7-VE ·", "size": 60.0, "shadow": 4.0,
                     "circle": 300.0, "circle_angle": 90.0, "tracking": 4.0},
    "adjustment": {"text": ""},     # Resolve's Adjustment Clip: its effects, grade, transform act on the tracks below
}
TITLE_NAMES = {"text": "Text", "scroll": "Scroll", "lower_left": "Lower third · left",
               "lower_middle": "Lower third · middle", "lower_right": "Lower third · right", "card": "Title card",
               "solid": "Solid color", "grey_scale": "Grey scale", "ten_step": "10 step", "countdown": "Countdown", "gradient": "Gradient",
               "radial": "Radial gradient", "four_color": "Four color gradient", "fast_noise": "Fast noise", "slide_lower": "Lower third · slide",
               "rise_title": "Rising title", "pop_title": "Pop title", "circle_title": "Circle title", "rectangle": "Rectangle",
               "ellipse": "Ellipse",
               "adjustment": "Adjustment clip"}
TITLE_MEDIA = "title"            # the built-in media every title clip uses (a picture with no file: any length)
# a clip's speed (speed.py: the retime map is props["retime"]); pitch = keep the sound's pitch (Pitch Correction)
SPEED = {"pitch": True, "retime_process": ""}
# a clip's transition in from the clip before it (transitions.py)
TRANSITION = transitions.DEFAULTS
GRADE = {"lift": (0.0, 0.0, 0.0), "gamma": (1.0, 1.0, 1.0), "gain": (1.0, 1.0, 1.0), "offset": (0.0, 0.0, 0.0),
         "contrast": 1.0, "pivot": 0.435, "saturation": 1.0, "temperature": 0.0, "tint": 0.0,
         "curve_y": (), "curve_r": (), "curve_g": (), "curve_b": (),
         "curve_hue_hue": (), "curve_hue_sat": (), "curve_hue_lum": (), "curve_lum_sat": (), "curve_sat_sat": (),
         "curve_sat_lum": (),
         "log_shadow": (0.0, 0.0, 0.0), "log_midtone": (0.0, 0.0, 0.0), "log_highlight": (0.0, 0.0, 0.0),
         "log_low": 0.333, "log_high": 0.55,
         "cst_in": "", "cst_tone": "simple",
         # RGB Mixer (grade.rgb_mixer): output channel <- input channel gains, Monochrome, Preserve Luminance
         "mix_rr": 1.0, "mix_rg": 0.0, "mix_rb": 0.0, "mix_gr": 0.0, "mix_gg": 1.0, "mix_gb": 0.0,
         "mix_br": 0.0, "mix_bg": 0.0, "mix_bb": 1.0, "mix_mono": 0.0, "mix_preserve": 0.0,
         # Resolve's primaries bar (grade.adjustments): Color Boost / Shadows / Highlights -1..1, Hue in turns
         "color_boost": 0.0, "shadows": 0.0, "highlights": 0.0, "hue": 0.0,
         # Resolve's LUM MIX (grade.lgg): 0..1, how much the wheels' master rings move luma only (1) rather than R, G
         # and B alike (0); 0 by default so grades made before it look the same
         "lum_mix": 0.0,
         # Resolve's Blur palette RADIUS (grade.spatial): 0.5 = untouched, above blurs, below sharpens; not in the LUT
         "blur_radius": 0.5,
         # Resolve's primaries bar MIDTONE DETAIL (grade.midtone_detail): -1..1, local contrast; not in the LUT
         "midtone_detail": 0.0,
         # Resolve's Custom Curves SOFT CLIP (grade.soft_clip): clip levels 0..1 and their soft knees (0 = a hard clip)
         "soft_low": 0.0, "soft_high": 1.0, "soft_low_soft": 0.0, "soft_high_soft": 0.0,
         # Resolve's Color Slice (grade.color_slice): per colour range HUE / SAT / DENSITY (-1..1), all neutral at 0
         **{f"slice_{name}_{part}": 0.0 for name in ("red", "skin", "yellow", "green", "cyan", "blue", "magenta")
            for part in ("hue", "sat", "den")},
         # Resolve's HDR palette (grade.hdr_zones): per brightness zone EXPOSURE (stops) and SAT (-1..1), and GLOBAL
         **{f"hdr_{zone}_{part}": 0.0 for zone in ("global", "black", "dark", "shadow", "light", "highlight",
                                                   "specular") for part in ("exp", "sat")},
         # Resolve's Color Warper (grade.color_warper): the hue / saturation mesh's moved points,
         # (hue column, ring, hue turn, saturation change); an empty tuple = no warp
         "warper": (),
         "lut": ""}


@dataclass
class Media:
    id: str
    path: str
    name: str
    frames: int                    # length at the project's frame rate
    width: int = 0
    height: int = 0
    video: bool = True
    audio: bool = True
    still: bool = False            # a picture: any length
    bin: str = "MASTER"
    kind: str = "file"             # "title" / "subtitle": built-in (no file; not in the pool); "compound":
    #                                compound.py; "timeline": timelines.py; "multicam": multicam.py
    proxy: str = ""                # its proxy file (proxies.py), "" = none linked
    parent: str = ""               # a subclip (kind "subclip", subclips.py): the file media it's a part of ...
    sub_in: int = 0                # ... from this frame, `frames` long
    meta: dict = field(default_factory=dict)   # Resolve's clip metadata (metadata.py): scene, shot, take ...
    attrs: dict = field(default_factory=dict)  # Resolve's Clip Attributes (clipattrs.py): data levels, orientation
    poster: int = -1               # Resolve's Set Poster Frame: the file frame the pool's thumbnail shows (-1 = auto)
    tc: int = -1                   # the file's own start timecode in frames at the project's rate (-1 = none written)
    color: str = ""                # Resolve's media pool Clip Color (edits.CLIP_COLORS); timeline clips without their
    #                                own colour show it
    markers: list = field(default_factory=list)  # source clip markers (srcmarkers.py): [{frame (of the file), name,
    #                                note, color, frames}], copied onto clips edited in from it
    seq: dict = field(default_factory=dict)      # an image sequence (imgseq.py): {pattern, start, count, digits};
    #                                `path` is its first file
    streams: int = 1               # how many sound streams the file has (Clip Attributes' AUDIO STREAM offers them)
    dust: list = field(default_factory=list)     # Dust Buster repairs (dustbuster.py): [{frame (of the file), box
    #                                [x, y, w, h] frame shares, from -1 | 1, file (the patch PNG)}]


@dataclass
class Clip:
    id: str
    media: str
    start: int
    src_in: int
    src_out: int
    link: str | None = None
    dissolve: int = 0              # frames of transition from the clip before (the name from 0.1's cross dissolve)
    props: dict = field(default_factory=dict)

    @property
    def frames(self) -> int:
        return self.src_out - self.src_in + 1

    @property
    def end(self) -> int:          # the first frame after the clip
        return self.start + self.frames

    def get(self, key):
        for table in (TRANSFORM, COMPOSITE, SOUND, GRADE, TITLE, SPEED, TRANSITION):
            if key in table:
                return self.props.get(key, table[key])
        return self.props.get(key)


@dataclass
class Track:
    id: str
    kind: str                      # "video" | "audio"
    name: str
    clips: list[Clip] = field(default_factory=list)
    hidden: bool = False           # video: eye off; audio: muted
    locked: bool = False
    props: dict = field(default_factory=dict)     # audio: the mixer strip (MIX)

    def get(self, key):
        return self.props.get(key, MIX.get(key))

    def at(self, frame: int) -> Clip | None:
        for c in self.clips:
            if c.start <= frame < c.end:
                return c
        return None

    def sort(self):
        self.clips.sort(key=lambda c: c.start)

    @property
    def end(self) -> int:
        return max((c.end for c in self.clips), default=0)


class EditError(ValueError):
    """An edit that can't be made (a locked track, nothing there): the window says why."""


TIMELINE_GRADE = "timeline-grade"     # the timeline grade's stand-in clip id (Project.timeline_clip)
GROUP_GRADE = "group-"                 # + "pre:" / "post:" + group id: a colour group's grade (Project.group_clip)


class Project:
    def __init__(self, width=1920, height=1080, fps=(25, 1), name="Untitled"):
        self.width, self.height, self.fps = width, height, tuple(fps)
        self.name = name
        self.media: dict[str, Media] = {}
        self.bins = ["MASTER"]
        self.smart_bins: list[dict] = []           # smartbins.py: [{"name", "match", "rules"}]
        self.bin_colors: dict[str, str] = {}        # bins.py: bin name -> markers.COLORS name (Resolve's bin colour)
        self.adr: list[dict] = []                  # adr.py: Fairlight's ADR cue list
        self.vcas: dict = {}                       # vca.py: VCA master -> dB
        self.stills: list[dict] = []               # gallery.py: the COLOR page's stills
        self.albums: list[dict] = []               # albums.py: the gallery's albums ([] = "Stills 1" alone)
        self.memories: dict = {}                   # memories.py: the COLOR page's Memories A..H (letter -> grade)
        self.transcripts: dict = {}                # transcripts.py: media id -> {"model", "language", "words"}
        # Resolve's Timeline node graph: the open timeline's own grade (props shaped like a clip's: GRADE keys,
        # "window", "nodes" ...), laid over the whole picture after every clip's grade; other timelines keep theirs
        # in compounds[mid]["grade"] (timelines.py)
        self.timeline_grade: dict = {}
        self.burnin: dict = {}                     # burnin.py: Data Burn-In (project-wide)
        self.start_tc: int = 0                      # the open timeline's Starting Timecode, in frames (Resolve's)
        self.drop_frame: bool = False               # drop-frame timecode at 29.97 / 59.94 (dropframe.py)
        self.notes: str = ""                        # File > Project Notes (Resolve's): free text kept with the project
        self.blanking: float | None = None         # blanking.py: the open timeline's Output Blanking (None = off)
        self.resize_filter = "bilinear"           # project_settings.RESIZE_FILTERS (Image Scaling)
        self.mismatch = "fit"                     # scaling.MISMATCH: Mismatched resolution files
        self.output_space = "rec709"              # outspace.SPACES (Color Management's output color space)
        self.offline_refs: dict = {}              # {timeline id: {media, offset}}: offline reference clips (offline.py)
        self.output_sizing: dict = {}              # sizing.py: the open timeline's Output Sizing (non-defaults)
        # Resolve's colour groups (groups.py): id -> {"name", "pre": props, "post": props}; a clip's props["group"]
        # names its group. Pre-Clip runs before the clip's own grade, Post-Clip after it.
        self.groups: dict[str, dict] = {}
        self.busses: list[dict] = []           # Fairlight submix busses (busses.py); a track's props["bus"] routes it
        self.auxes: list[dict] = []            # Fairlight aux busses (auxsends.py); a track's props["sends"] feeds them
        self.tracks: list[Track] = [Track("v1", "video", "V1"), Track("a1", "audio", "A1")]
        self.markers: dict[int, str] = {}
        self.main: dict = {}                       # the MAIN bus (MAIN's keys; missing = the default)
        # compound clips (compound.py): media id -> {"tracks": [track dicts], "markers": {...}}; `stack` = the
        # timelines a compound clip was opened from, outermost first: [{"media", "tracks", "markers", "at"}]
        self.compounds: dict[str, dict] = {}
        self.stack: list[dict] = []
        self._ids = itertools.count(1)
        # timelines (timelines.py): media of kind "timeline"; `timeline` = the one in `tracks`, the others wait in
        # `compounds` as a compound clip's inside does
        self.timeline = "t1"
        self.media["t1"] = Media("t1", "", "Timeline 1", 1, width, height, audio=False, kind="timeline")

    def main_get(self, key):
        return self.main.get(key, MAIN[key])

    # ------------------------------------------------------------------ ids, lookup
    def new_id(self, prefix: str) -> str:
        while True:
            i = f"{prefix}{next(self._ids)}"
            # (links too: after Undo or Open the count starts again, and a link name used twice would tie
            # separate pieces together, so a click on one selected, moved or deleted the others)
            if i not in self.media and not any(i in (c.id, c.link) for t in self.tracks for c in t.clips) \
                    and not any(i == t.id for t in self.tracks) and i not in self._stored_ids() \
                    and not any(i == s["id"] for s in self.stills) \
                    and not any(i == c["id"] for c in self.adr):
                return i

    def _stored_ids(self) -> set:
        """Ids in the tracks kept as dicts (compound clips' insides, the timelines a compound was opened from): a
        new id must not meet them when they come back (Decompose in Place, closing a compound clip)."""
        if not self.compounds and not self.stack:
            return set()
        out = set()
        for d in list(self.compounds.values()) + self.stack:
            for t in d["tracks"]:
                out.add(t["id"])
                for c in t["clips"]:
                    out.update((c["id"], c.get("link")))
        return out

    @property
    def rate(self) -> float:
        return self.fps[0] / self.fps[1]

    @property
    def length(self) -> int:
        return max((t.end for t in self.tracks), default=0)

    def track(self, track_id: str) -> Track:
        for t in self.tracks:
            if t.id == track_id:
                return t
        raise KeyError(track_id)

    def video_tracks(self) -> list[Track]:
        return [t for t in self.tracks if t.kind == "video"]

    def audio_tracks(self) -> list[Track]:
        return [t for t in self.tracks if t.kind == "audio"]

    def timeline_clip(self) -> Clip:
        """The timeline grade as a clip spanning the timeline (its props ARE `timeline_grade`), so the COLOR page's
        node code reads and changes it as it does a clip's."""
        return Clip(TIMELINE_GRADE, "", 0, 0, max(0, self.length - 1), props=self.timeline_grade)

    def group_clip(self, group_id: str, part: str) -> Clip:
        """A colour group's Pre-Clip ("pre") or Post-Clip ("post") grade as a stand-in clip (props ARE the group's)."""
        g = self.groups[group_id]
        return Clip(f"{GROUP_GRADE}{part}:{group_id}", "", 0, 0, max(0, self.length - 1), props=g.setdefault(part, {}))

    def find(self, clip_id: str) -> tuple[Track, Clip]:
        if clip_id == TIMELINE_GRADE:
            return Track(TIMELINE_GRADE, "video", "TIMELINE"), self.timeline_clip()
        if clip_id.startswith(GROUP_GRADE):
            part, _, gid = clip_id[len(GROUP_GRADE):].partition(":")
            if gid in self.groups and part in ("pre", "post"):
                return Track(clip_id, "video", "GROUP"), self.group_clip(gid, part)
        for t in self.tracks:
            for c in t.clips:
                if c.id == clip_id:
                    return t, c
        raise KeyError(clip_id)

    def linked(self, clip_ids) -> list[str]:
        """The clips and everything linked to them (linked selection)."""
        ids = set(clip_ids)
        links = {self.find(i)[1].link for i in ids} - {None}
        for t in self.tracks:
            for c in t.clips:
                if c.link in links:
                    ids.add(c.id)
        return sorted(ids)

    def add_track(self, kind: str) -> Track:
        n = len([t for t in self.tracks if t.kind == kind]) + 1
        prefix, name = {"video": ("v", "V"), "audio": ("a", "A"), "subtitle": ("s", "ST")}[kind]
        t = Track(self.new_id(prefix), kind, f"{name}{n}")
        self.tracks.append(t)
        return t

    def _writable(self, t: Track):
        if t.locked:
            raise EditError(f"{t.name} is locked")

    # ------------------------------------------------------------------ media
    def add_media(self, path: str, info: dict, bin: str = "MASTER") -> Media:
        """`info` is what the engine read from the file (`build.probe`)."""
        m = Media(self.new_id("m"), str(path), Path(path).name, int(info["frames"]), int(info.get("width", 0)),
                  int(info.get("height", 0)), bool(info.get("video", True)), bool(info.get("audio", False)),
                  bool(info.get("still", False)), bin)
        m.tc = int(info.get("tc", -1))
        m.streams = max(1, int(info.get("streams", 1) or 1))
        if info.get("seq"):                          # an image sequence: one clip, named plate.[1001-1240].png
            m.seq = dict(info["seq"])
            m.name = info.get("name") or m.name
        if bin not in self.bins:
            self.bins.append(bin)
        self.media[m.id] = m
        return m

    # ------------------------------------------------------------------ titles
    def title_media(self) -> Media:
        """The built-in title media, made the first time a title is placed."""
        if TITLE_MEDIA not in self.media:
            self.media[TITLE_MEDIA] = Media(TITLE_MEDIA, "", "Title", 25 * 60 * 60, self.width, self.height, True,
                                            False, True, "MASTER", "title")
        return self.media[TITLE_MEDIA]

    def title_preset(self, kind: str) -> dict:
        """A new title's values: the kind's own (positions from fractions of the frame to project pixels)."""
        if kind not in TITLE_KINDS:
            raise EditError(f"no title called {kind}")
        v = dict(TITLE_KINDS[kind], kind=kind)
        for key, size in (("tx", self.width), ("ty", self.height)):
            if key in v:
                v[key] = round(v[key] * size, 1)
        if "size" in v:                    # a generator (solid colour) has no text
            v["size"] = round(v["size"] * self.height / 1080, 1)
        return v

    def add_title(self, kind: str, track_id: str, start: int, frames: int | None = None) -> Clip:
        """A title on a video track (overwrite edit), five seconds unless told (Resolve's default)."""
        t = self.track(track_id)
        if t.kind != "video":
            raise EditError("titles go on video tracks")
        self._writable(t)
        m = self.title_media()
        n = int(round(5 * self.rate)) if frames is None else max(1, int(frames))
        c = Clip(self.new_id("c"), m.id, start, 0, n - 1, props=self.title_preset(kind))
        self.clear(t, c.start, c.end)
        t.clips.append(c)
        t.sort()
        return c

    def is_title(self, c: Clip) -> bool:
        m = self.media.get(c.media)
        return m is not None and m.kind == "title"

    def is_adjustment(self, c: Clip) -> bool:
        """Resolve's Adjustment Clip: no picture of its own; its effects, grade and transform change everything on
        the video tracks below it, for its frames (build.py plants them on the composite)."""
        return self.is_title(c) and c.props.get("kind") == "adjustment"

    def span(self, c: Clip) -> int:
        """How many frames the clip's media gives (retimed frames for a retimed clip: speed.py)."""
        m = self.media[c.media]
        if m.still:
            return 10 ** 9
        return retiming.total(c, m.frames) if retiming.retimed(c) else m.frames

    def files(self) -> list[Media]:
        """The media files (not the built-in title media, not compound clips)."""
        return [m for m in self.media.values() if m.kind == "file"]

    def pool_items(self) -> list[Media]:
        """What the media pool shows: the files, subclips, compound clips and timelines."""
        clips = [m for m in self.media.values() if m.kind in ("file", "subclip", "compound", "multicam")]
        return clips + [m for m in self.media.values() if m.kind == "timeline"]

    # ------------------------------------------------------------------ a clip's sound after an edit
    @staticmethod
    def fit_sound(c: Clip, shift: int = 0, fade_in: bool = True, fade_out: bool = True) -> None:
        """After its head moved `shift` frames later (or its length changed): volume points keep their place in the
        sound (points off either end are dropped), fades fit the clip; `fade_in` / `fade_out` False drops one (the
        new edges of a split). Keyframes keep their place in the picture (`keys.fit`)."""
        keyframes.fit(c, shift)
        pts = c.props.get("points")
        if pts:
            kept = tuple((f - shift, v) for f, v in pts if 0 <= f - shift < c.frames)
            if kept:
                c.props["points"] = kept
            else:
                c.props.pop("points", None)
        for key, keep in (("fade_in", fade_in), ("fade_out", fade_out)):
            if key in c.props:
                c.props[key] = min(int(c.props[key]), c.frames) if keep else 0
                if not c.props[key]:
                    del c.props[key]

    # ------------------------------------------------------------------ overwrite
    def clear(self, t: Track, a: int, b: int, keep: set[str] = frozenset()) -> None:
        """Make [a, b) empty on a track: clips there are trimmed, split or removed (an overwrite's first half)."""
        out = []
        for c in t.clips:
            if c.id in keep or c.end <= a or c.start >= b:
                out.append(c)
                continue
            if c.start < a:                              # keep the head
                head = copy.deepcopy(c)
                head.src_out = c.src_in + (a - c.start) - 1
                self.fit_sound(head, 0, fade_out=c.end <= b)
                out.append(head)
            if c.end > b:                                # keep the tail, as a new clip
                tail = copy.deepcopy(c)
                tail.id = c.id if c.start >= a else self.new_id("c")
                tail.src_in = c.src_in + (b - c.start)
                tail.start = b
                tail.dissolve = 0
                if c.link and c.start < a:               # the tail is a new piece: a new link of its own
                    tail.link = f"{c.link}~{b}"
                self.fit_sound(tail, b - c.start, fade_in=c.start >= a)
                out.append(tail)
        t.clips = out
        t.sort()

    def place(self, media_id: str, video_track: str | None, audio_track: str | None, start: int,
              src_in: int = 0, src_out: int | None = None) -> list[Clip]:
        """Put a media clip on the timeline (overwrite edit); its picture and sound are linked."""
        m = self.media[media_id]
        if m.kind in ("compound", "timeline", "multicam"):
            from . import compound
            compound.check_placeable(self, media_id)
        if src_out is None:
            src_out = m.frames - 1
        if not (0 <= src_in <= src_out) or (not m.still and src_out >= m.frames):
            raise EditError("that range isn't in the clip")
        link = self.new_id("l") if (m.video and m.audio and video_track and audio_track) else None
        made = []
        for tid, wanted in ((video_track, m.video), (audio_track, m.audio)):
            if not tid or not wanted:
                continue
            t = self.track(tid)
            self._writable(t)
            c = Clip(self.new_id("c"), media_id, start, src_in, src_out, link)
            self.clear(t, c.start, c.end)
            t.clips.append(c)
            t.sort()
            made.append(c)
        if not made:
            raise EditError("nothing to place there")
        if m.markers and m.kind == "file":           # the file's own markers come along as the clip's markers
            from . import srcmarkers
            carried = srcmarkers.for_clip(m, src_in, src_out)
            if carried:
                made[0].props["markers"] = carried
        return made

    def move(self, clip_ids, delta: int, track_delta: int = 0) -> None:
        """Move clips (and their linked clips) by `delta` frames; video clips `track_delta` tracks up. Where they
        land is overwritten."""
        ids = self.linked(clip_ids)
        moving = [self.find(i) for i in ids]
        if any(c.start + delta < 0 for _t, c in moving):
            raise EditError("a clip would start before the timeline")
        targets = []
        for t, c in moving:
            self._writable(t)
            same = [x for x in self.tracks if x.kind == t.kind]
            to = same[same.index(t) + track_delta] if t.kind == "video" and track_delta else t
            if t.kind == "video" and track_delta and not (0 <= same.index(t) + track_delta < len(same)):
                raise EditError("no track there")
            self._writable(to)
            targets.append((t, c, to))
        for t, c, _to in targets:
            t.clips.remove(c)
        for t, c, to in targets:
            c.start += delta
            c.dissolve = 0 if delta or to is not t else c.dissolve
            self.clear(to, c.start, c.end, keep={x.id for _a, x, _b in targets})
            to.clips.append(c)
            to.sort()

    def trim(self, clip_id: str, edge: str, delta: int, ripple: bool = False) -> int:
        """Move a clip's head ("in") or tail ("out") by `delta` frames, as far as its source and its neighbours allow
        (ripple: later clips on the track move with the tail instead). Linked clips trim alike. Returns the frames
        actually moved."""
        t, c = self.find(clip_id)
        m = self.media[c.media]
        group = [self.find(i) for i in self.linked([clip_id])]
        for gt, _gc in group:
            self._writable(gt)
        limit = delta
        for gt, gc in group:
            others = [x for x in gt.clips if x is not gc]
            if edge == "in":
                low = max([x.end for x in others if x.end <= gc.start] + [0])
                lo = max(-gc.src_in if not m.still else -gc.start, low - gc.start)
                hi = gc.frames - 1
            else:
                nxt = min([x.start for x in others if x.start >= gc.end] + [10 ** 9])
                lo = -(gc.frames - 1)
                room = 10 ** 9 if m.still else self.span(gc) - 1 - gc.src_out
                hi = room if ripple else min(room, nxt - gc.end)
            limit = max(lo, min(hi, limit))
        for gt, gc in group:
            if edge == "in":
                gc.start += limit
                gc.src_in += limit
                gc.dissolve = min(gc.dissolve, gc.frames)
                self.fit_sound(gc, limit)
            else:
                old_end = gc.end
                gc.src_out += limit
                self.fit_sound(gc)
                if ripple:
                    for x in gt.clips:
                        if x is not gc and x.start >= old_end:
                            x.start += limit
        return limit

    def ripples(self, t: Track) -> bool:
        """Resolve's Auto Track Selector: an unlocked track with it on (the default) moves with ripple edits, inserts
        and Delete Gaps, and Select Clips Forward / Backward looks at it; switched off it stays where it is."""
        return not t.locked and t.props.get("auto") != "off"

    def ripple_ids(self, *extra) -> list[str]:
        """The tracks that ripple, plus `extra` track ids (the ones being edited: they must make room or close up)."""
        keep = {x for x in extra if x}
        return [t.id for t in self.tracks if self.ripples(t) or t.id in keep]

    def blade(self, frame: int, track_ids=None) -> list[str]:
        """Split every clip under `frame` (on the given tracks, else all unlocked ones); linked pieces stay linked
        pairwise. Returns the new right-hand clips."""
        made = []
        relink: dict[str, str] = {}
        for t in self.tracks:
            if (track_ids is not None and t.id not in track_ids) or t.locked:
                continue
            c = t.at(frame)
            if c is None or c.start == frame:
                continue
            right = copy.deepcopy(c)
            right.id = self.new_id("c")
            right.start = frame
            right.src_in = c.src_in + (frame - c.start)
            right.dissolve = 0
            c.src_out = right.src_in - 1
            self.fit_sound(right, frame - c.start, fade_in=False)
            self.fit_sound(c, 0, fade_out=False)
            if self.is_title(c):                       # a title's fades stay on its outside edges, not at the cut
                right.props.pop("title_in", None)
                c.props.pop("title_out", None)
                right.props.pop("anim_in", None)      # and its animations: it arrives once and leaves once
                c.props.pop("anim_out", None)
            if c.link:
                right.link = relink.setdefault(c.link, self.new_id("l"))
            t.clips.append(right)
            t.sort()
            made.append(right.id)
        return made

    def delete(self, clip_ids, ripple: bool = False) -> None:
        """Remove clips (and their linked clips); ripple closes each gap on its own track."""
        ids = self.linked(clip_ids)
        for i in ids:
            t, c = self.find(i)
            self._writable(t)
        for i in ids:
            t, c = self.find(i)
            t.clips.remove(c)
            if ripple:
                for x in t.clips:
                    if x.start >= c.end:
                        x.start -= c.frames
            nxt = [x for x in t.clips if x.start == c.end]
            for x in nxt:
                x.dissolve = 0

    # ------------------------------------------------------------------ the RANGE and GLUE tools (PR7-S's 2 and 4)
    def lift_range(self, a: int, b: int, track_ids) -> None:
        """Empty [a, b) on the range's tracks, leaving the gap (RANGE + Backspace: Delete)."""
        tracks = [t for t in self.tracks if t.id in set(track_ids)]
        for t in tracks:
            self._writable(t)
        for t in tracks:
            self.clear(t, a, b)

    def delete_range(self, a: int, b: int, track_ids) -> None:
        """Remove [a, b) from the range's tracks and close the gap: what came after moves up (RANGE + Delete /
        Shift+Backspace: Delete Time)."""
        tracks = [t for t in self.tracks if t.id in set(track_ids)]
        for t in tracks:
            self._writable(t)
        from . import markers
        markers.note_ripple(self, a, a - b, a)
        for t in tracks:
            self.clear(t, a, b)
            for c in t.clips:
                if c.start >= b:
                    c.start -= b - a
            for c in t.clips:                            # the clip that now meets the gap's left side: no dissolve
                if c.start == a:
                    c.dissolve = 0

    def _glue_partner(self, t: Track, c: Clip) -> Clip | None:
        """The clip that can be glued onto `c`: the next one on its track, starting where c ends, from the same
        recording carrying straight on (a cut glued back), with the same settings apart from the sound's edges."""
        nxt = next((x for x in t.clips if x.start == c.end), None)
        if nxt is None or nxt.media != c.media or nxt.src_in != c.src_out + 1:
            return None
        edges = ("fade_in", "fade_out", "points", "keys")
        same = {k: v for k, v in c.props.items() if k not in edges} == \
            {k: v for k, v in nxt.props.items() if k not in edges}
        return nxt if same else None

    def glue(self, clip_id: str, linked: bool = True, all_after: bool = False) -> int:
        """Join a clip to the next one on its track (GLUE; with `all_after`, to every one after it that can be);
        its linked clip is glued alike. Only a cut put back can be glued: the same recording carrying straight on,
        with the same settings. Returns how many joins were made."""
        joins = 0
        while True:
            ids = self.linked([clip_id]) if linked else [clip_id]
            pairs = []
            for i in ids:
                t, c = self.find(i)
                nxt = self._glue_partner(t, c)
                if nxt is None:
                    if joins:
                        return joins
                    raise EditError("only a clip and the piece cut from it right after it (the same recording, "
                                    "carrying straight on, with the same settings) can be glued")
                self._writable(t)
                pairs.append((t, c, nxt))
            links = {nxt.link for _t, _c, nxt in pairs}
            if len(pairs) > 1 and (None in links or len(links) != 1):
                raise EditError("the linked clips don't continue together, so they can't be glued")
            for t, c, nxt in pairs:
                pts = tuple(c.props.get("points") or ()) + tuple((f + c.frames, v) for f, v in nxt.props.get("points") or ())
                keyframes.join(c, nxt)
                c.src_out = nxt.src_out
                if pts:
                    c.props["points"] = pts
                c.props.pop("fade_out", None)
                if nxt.props.get("fade_out"):
                    c.props["fade_out"] = nxt.props["fade_out"]
                t.clips.remove(nxt)
            joins += 1
            if not all_after:
                return joins

    def set_transition(self, clip_id: str, frames: int | None = None, **options) -> int:
        """A transition into this clip from the one before it (they must touch): `frames` long (None keeps the length)
        and `options` = tr_* props (kind, align, ease, angle, feather, color, reverse). Shortened to the handles both
        clips have; returns the length it can have (0 = none possible)."""
        t, c = self.find(clip_id)
        self._writable(t)
        if not [x for x in t.clips if x.end == c.start]:
            raise EditError("the clip doesn't touch one before it")
        checked = {}
        for k, v in options.items():
            k = k if k.startswith("tr_") else "tr_" + k
            if k not in TRANSITION:
                raise EditError(f"unknown transition setting {k}")
            if k == "tr_kind" and v not in (transitions.AUDIO_KINDS if t.kind == "audio" else transitions.KINDS):
                raise EditError(f"{v} isn't a transition for {t.kind} tracks")
            if k == "tr_align" and v not in transitions.ALIGNS:
                raise EditError(f"unknown alignment {v}")
            if k == "tr_ease" and v not in transitions.EASES:
                raise EditError(f"unknown ease {v}")
            if k == "tr_feather":
                v = max(0.0, min(100.0, float(v)))
            if k == "tr_angle":
                v = float(v) % 360
            if k == "tr_color" and not (isinstance(v, str) and len(v) == 7 and v.startswith("#")):
                raise EditError(f"{v} isn't a colour")
            if k == "tr_reverse":
                v = bool(v)
            checked[k] = v
        c.props.update(checked)
        if frames is not None:
            c.dissolve = max(0, int(frames))
        before, after = self.transition_span(t, c)
        c.dissolve = before + after
        return c.dissolve

    def set_dissolve(self, clip_id: str, frames: int) -> int:
        """A transition `frames` long into this clip (its own kind, a cross dissolve unless set otherwise)."""
        return self.set_transition(clip_id, frames)

    def remove_transition(self, clip_id: str) -> None:
        t, c = self.find(clip_id)
        self._writable(t)
        c.dissolve = 0

    def transition_span(self, t: Track, c: Clip) -> tuple[int, int]:
        """The transition into `c` as it can be made now (after other edits it may have shrunk or gone): (frames
        before the cut, frames after it). Each side lies in one clip's half (so a clip's two transitions never meet)
        and within the spare source past the cut: the clip going out plays on past it, the one coming in starts early."""
        if not c.dissolve or c.props.get("disabled"):
            return 0, 0
        prev = [x for x in t.clips if x.end == c.start]
        if not prev or prev[0].props.get("disabled"):      # a switched-off clip plays nothing to mix with
            return 0, 0
        a = prev[0]
        ma, mb = self.media[a.media], self.media[c.media]
        room_a = 10 ** 6 if ma.still else self.span(a) - 1 - a.src_out     # source left after the cut
        room_b = 10 ** 6 if mb.still else c.src_in                          # source before the cut
        align = c.get("tr_align")
        before, after = transitions.split(align, c.dissolve)
        if align not in ("start", "end"):
            h = max(0, min(before, room_a, room_b, a.frames // 2, c.frames // 2))
            return h, h
        return max(0, min(before, room_b, a.frames // 2)), max(0, min(after, room_a, c.frames // 2))

    def dissolve_frames(self, t: Track, c: Clip) -> int:
        """The transition's whole length as it can be made now."""
        return sum(self.transition_span(t, c))

    def set_props(self, clip_ids, **props) -> None:
        for i in clip_ids:
            t, c = self.find(i)
            self._writable(t)
            c.props.update(props)
            if props.get("nodes"):                   # a shared node changed here: the other clips follow
                from . import shared
                shared.propagate(self, c.props["nodes"])
            if c.props.get("remote_grade"):
                from . import remotegrade                # a remote grade changed: the file's other remote clips follow
                if any(k in props for k in remotegrade.FOLLOW_KEYS):
                    remotegrade.follow(self, c)

    # ------------------------------------------------------------------ keyframes (keys.py)
    def _key_clip(self, clip_id: str):
        t, c = self.find(clip_id)
        self._writable(t)
        return c

    def set_value(self, clip_ids, param: str, value: float, frame: int) -> None:
        """The inspector's change at timeline frame `frame`: an animated value gets a key there (made, or moved to the
        new value: Resolve's), any other value changes for the whole clip."""
        for i in clip_ids:
            c = self._key_clip(i)
            if keyframes.animated(c, param):
                keyframes.put(c, param, frame - c.start, value)
            else:
                c.props[param] = value

    def toggle_key(self, clip_id: str, param: str, frame: int) -> bool:
        """◆: a key at timeline frame `frame` (the value playing there), or take the one there away. True = added."""
        c = self._key_clip(clip_id)
        rel = max(0, min(c.frames - 1, frame - c.start))
        if keyframes.key_at(c, param, rel):
            keyframes.remove(c, param, rel)
            return False
        keyframes.put(c, param, rel)
        return True

    def remove_key(self, clip_id: str, param: str, rel: int) -> None:
        keyframes.remove(self._key_clip(clip_id), param, rel)

    def set_key_ease(self, clip_id: str, param: str, rel: int, ease: str) -> None:
        if param == "volume":
            raise EditError("volume keys are straight lines in dB")
        keyframes.set_ease(self._key_clip(clip_id), param, rel, ease)

    def move_key(self, clip_id: str, param: str, rel: int, to: int) -> int:
        return keyframes.move(self._key_clip(clip_id), param, rel, to)

    def set_key_value(self, clip_id: str, param: str, rel: int, value: float) -> None:
        """The curve editor's vertical drag: the key at the clip's frame `rel` takes `value`."""
        try:
            keyframes.set_key_value(self._key_clip(clip_id), param, rel, value)
        except ValueError as e:
            raise EditError(str(e)) from None

    # ------------------------------------------------------------------ speed (speed.py)
    RETIME_OPS = {"segment": retiming.set_segment, "reverse": retiming.reverse_segment,
                  "freeze": retiming.freeze_segment, "add_point": retiming.add_point,
                  "remove_point": retiming.remove_point, "move_point": retiming.move_point,
                  "ramp": retiming.ramp, "source_point": retiming.set_point_source}

    def retime(self, clip_id: str, op: str, frame: int, *args, ripple: bool = True) -> int:
        """A retime control on the clip at timeline frame `frame` (its segment / speed point there), done to its linked
        sound alike. The clip gets longer or shorter: with `ripple` what follows on its tracks moves with its end
        (Resolve's Ripple Sequence), else it may only grow into the space after it (it shows less of its footage
        then). Returns the frames it grew."""
        group = [self.find(i) for i in self.linked([clip_id])]
        for t, c in group:
            self._writable(t)
            if self.media[c.media].still:
                raise EditError("a picture or a title has no speed to change")
            if self.media[c.media].kind in ("compound", "timeline", "multicam"):
                raise EditError("a compound clip's speed can't change: change its clips' speed inside it")
        fn = self.RETIME_OPS[op]
        before = {c.id: (copy.deepcopy(c.props), c.src_in, c.src_out) for _t, c in group}
        grew = 0
        for _t, c in group:
            try:
                out = fn(c, frame - c.start, *args)
            except ValueError as e:                 # a speed out of timewarp's range
                raise EditError(str(e)) from None
            if op in ("segment", "remove_point", "ramp"):
                grew = out
        if op in ("move_point", "source_point"):
            return 0
        return self._settle(group, before, grew, ripple)

    def change_speed(self, clip_id: str, pct: float, reverse: bool = False, freeze_frame: int | None = None,
                     ripple: bool = True, pitch: bool | None = None) -> int:
        """Change Clip Speed (R): the whole clip at one speed (its segments become one), or with `freeze_frame` (a
        timeline frame) that frame held for the clip's length. Linked sound alike; ripple as `retime`."""
        group = [self.find(i) for i in self.linked([clip_id])]
        for t, c in group:
            self._writable(t)
            if self.media[c.media].still:
                raise EditError("a picture or a title has no speed to change")
            if self.media[c.media].kind in ("compound", "timeline", "multicam"):
                raise EditError("a compound clip's speed can't change: change its clips' speed inside it")
        before = {c.id: (copy.deepcopy(c.props), c.src_in, c.src_out) for _t, c in group}
        grew = 0
        for t, c in group:
            m = self.media[c.media]
            if freeze_frame is not None:                    # a held frame (its sound: silence, build.py)
                retiming.set_clip(c, 100, False, m.frames, freeze_rel=freeze_frame - c.start)
            else:
                try:
                    grew = retiming.set_clip(c, pct, reverse, m.frames)
                except ValueError as e:
                    raise EditError(str(e)) from None
            if pitch is not None:
                c.props["pitch"] = bool(pitch)
        return self._settle(group, before, grew, ripple)

    def _settle(self, group, before, grew: int, ripple: bool) -> int:
        """After a retime: the clips' ends moved by `grew`. Ripple moves what follows; else a longer clip stops at the
        next clip (it shows less of its footage)."""
        for _t, c in group:
            c.src_out = min(c.src_out, self.span(c) - 1)
        grew = min(c.frames - (before[c.id][2] - before[c.id][1] + 1) for _t, c in group)
        old_end = {c.id: c.start + before[c.id][2] - before[c.id][1] + 1 for _t, c in group}
        if ripple:
            for t, c in group:
                for x in t.clips:
                    if x is not c and x.start >= old_end[c.id]:
                        x.start += grew
        else:
            room = min(min([x.start for x in t.clips if x is not c and x.start >= old_end[c.id]] + [10 ** 9])
                       - old_end[c.id] for t, c in group)
            grew = min(grew, room)
        for _t, c in group:                        # every linked clip the same length
            c.src_out = c.src_in + (before[c.id][2] - before[c.id][1] + 1) + grew - 1
            self.fit_sound(c)
        return grew

    def set_track_props(self, track_id: str, **props) -> None:
        """An audio track's mixer strip (MIX keys)."""
        t = self.track(track_id)
        unknown = set(props) - set(MIX)
        if unknown:
            raise KeyError(", ".join(sorted(unknown)))
        t.props.update(props)

    def set_main(self, **props) -> None:
        unknown = set(props) - set(MAIN)
        if unknown:
            raise KeyError(", ".join(sorted(unknown)))
        self.main.update(props)

    def soloed(self) -> set[str]:
        return {t.id for t in self.audio_tracks() if t.get("solo")}

    def audible(self, t: Track) -> bool:
        """Muted tracks are silent; while any track is soloed, only soloed ones play (Resolve's solo), and the ones set
        Solo Safe (Fairlight's: a reference, a click track): soloing never silences them."""
        solo = self.soloed()
        return not t.hidden and (not solo or t.id in solo or bool(t.get("solo_safe")))

    # ------------------------------------------------------------------ files
    def to_dict(self) -> dict:
        return {"pr7ve": VERSION, "name": self.name, "width": self.width, "height": self.height,
                "fps": list(self.fps), "bins": list(self.bins), "smart_bins": copy.deepcopy(self.smart_bins),
                "bin_colors": dict(self.bin_colors),
                "adr": copy.deepcopy(self.adr), "vcas": dict(self.vcas),
                "stills": copy.deepcopy(self.stills), "albums": copy.deepcopy(self.albums), "memories": copy.deepcopy(self.memories),
                "transcripts": copy.deepcopy(self.transcripts),
                "timeline_grade": copy.deepcopy(self.timeline_grade), "blanking": self.blanking, "output_sizing": dict(self.output_sizing), "resize_filter": self.resize_filter, "mismatch": self.mismatch, "output_space": self.output_space, "offline_refs": copy.deepcopy(self.offline_refs), "start_tc": self.start_tc, "drop_frame": self.drop_frame, "notes": self.notes, "burnin": copy.deepcopy(self.burnin),
                "groups": copy.deepcopy(self.groups), "busses": copy.deepcopy(self.busses),
                "auxes": copy.deepcopy(self.auxes),
                "markers": {str(k): v for k, v in self.markers.items()},
                "main": dict(self.main),
                "media": [asdict(m) for m in self.media.values()],
                "tracks": [track_dict(t) for t in self.tracks],
                "compounds": copy.deepcopy(self.compounds), "stack": copy.deepcopy(self.stack),
                "timeline": self.timeline}

    @classmethod
    def from_dict(cls, d: dict) -> "Project":
        if d.get("pr7ve") != VERSION:
            raise ValueError("not a PR7-VE project (or a newer one)")
        p = cls(d["width"], d["height"], tuple(d["fps"]), d.get("name", "Untitled"))
        p.bins = list(d.get("bins", ["MASTER"]))
        p.smart_bins = copy.deepcopy(d.get("smart_bins", []))
        p.bin_colors = {k: v for k, v in dict(d.get("bin_colors", {})).items() if k in p.bins}
        p.adr = copy.deepcopy(d.get("adr", []))
        p.vcas = dict(d.get("vcas", {}))
        p.stills = copy.deepcopy(d.get("stills", []))
        p.albums = copy.deepcopy(d.get("albums", []))
        p.memories = copy.deepcopy(d.get("memories", {}))
        p.transcripts = copy.deepcopy(d.get("transcripts", {}))
        p.timeline_grade = copy.deepcopy(d.get("timeline_grade", {}))
        from . import blanking
        p.blanking = blanking.normal(d.get("blanking"))
        from . import sizing
        p.output_sizing = sizing.normal(d.get("output_sizing"))
        from .project_settings import RESIZE_FILTERS, DEFAULT_RESIZE
        p.resize_filter = d.get("resize_filter") if d.get("resize_filter") in RESIZE_FILTERS else DEFAULT_RESIZE
        from .scaling import MISMATCH
        p.mismatch = d.get("mismatch") if d.get("mismatch") in MISMATCH else "fit"
        from .outspace import normal as _space
        p.output_space = _space(d.get("output_space"))
        p.offline_refs = dict(d.get("offline_refs") or {})
        p.start_tc = max(0, int(d.get("start_tc", 0) or 0))
        p.drop_frame = bool(d.get("drop_frame", False))
        p.notes = str(d.get("notes") or "")
        p.burnin = dict(d.get("burnin") or {})
        p.groups = copy.deepcopy(d.get("groups", {}))
        p.busses = copy.deepcopy(d.get("busses", []))
        p.auxes = copy.deepcopy(d.get("auxes", []))
        p.markers = {int(k): v for k, v in d.get("markers", {}).items()}
        p.media = {m["id"]: Media(**m) for m in d["media"]}
        p.tracks = [track_from(t) for t in d["tracks"]]
        p.main = dict(d.get("main", {}))
        p.compounds = copy.deepcopy(d.get("compounds", {}))
        p.stack = copy.deepcopy(d.get("stack", []))
        p.timeline = d.get("timeline", "")
        from . import timelines
        timelines.ensure(p)                            # a project from before 0.14: its timeline is Timeline 1
        return p

    def save(self, path) -> None:
        """Written next to the target first, then swapped in: a crash never leaves half a project."""
        path = Path(path)
        tmp = path.with_name(path.name + ".part")
        tmp.write_text(json.dumps(self.to_dict(), indent=1), encoding="utf-8")
        os.replace(tmp, path)

    @classmethod
    def load(cls, path) -> "Project":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def track_dict(t: Track) -> dict:
    """A track as the .pr7ve file (and Undo, and a compound clip's insides) keep it."""
    return {"id": t.id, "kind": t.kind, "name": t.name, "hidden": t.hidden, "locked": t.locked,
            "props": copy.deepcopy(t.props), "clips": [copy.deepcopy(asdict(c)) for c in t.clips]}


def track_from(t: dict) -> Track:
    clips = []
    for c in t["clips"]:
        c = copy.deepcopy(c)
        props = c.pop("props", {})
        for k in ("lift", "gamma", "gain", "offset", "log_shadow", "log_midtone", "log_highlight"):
            if k in props:
                props[k] = tuple(props[k])
        for k in ("points", "curve_y", "curve_r", "curve_g", "curve_b", "curve_hue_hue", "curve_hue_sat",
                  "curve_hue_lum", "curve_lum_sat", "curve_sat_sat", "curve_sat_lum", "warper"):
            if k in props:
                props[k] = tuple(tuple(x) for x in props[k])
        if "retime" in props:
            props["retime"] = tuple(tuple(x) for x in props["retime"])
        if "keys" in props:
            props["keys"] = {p: tuple(tuple(x) for x in ks) for p, ks in props["keys"].items()}
        clips.append(Clip(**c, props=props))
    return Track(t["id"], t["kind"], t["name"], clips, t.get("hidden", False), t.get("locked", False),
                 dict(t.get("props", {})))


class History:
    """Undo / redo as whole-project snapshots (a project is small: a few kB of JSON)."""

    LIMIT = 200

    def __init__(self, project: Project):
        self.project = project
        self.undo_stack: list[dict] = []
        self.redo_stack: list[dict] = []

    @staticmethod
    def _keep_proxies(old: Project, new: Project) -> Project:
        """Proxy links follow the files on disk, not the edits: Undo / Redo keep today's links (an undone import or
        trim shouldn't unlink a proxy made since)."""
        for mid, m in new.media.items():
            if mid in old.media:
                m.proxy = old.media[mid].proxy
        return new

    # Each snapshot carries LABEL = the name of the step that left it (Resolve's Undo History lists those names):
    # an undone step's name goes with the snapshot onto the redo stack and back, so the names stay with their
    # steps however the stacks are trimmed or popped. Project.from_dict ignores the key.
    LABEL = "_label"
    FIRST = "Project opened"            # the History window's first row: the state before every step

    def before(self, label: str = "Edit") -> None:
        snap = self.project.to_dict()
        snap[self.LABEL] = str(label or "Edit")
        self.undo_stack.append(snap)
        del self.undo_stack[:-self.LIMIT]
        self.redo_stack.clear()

    def undo(self) -> Project | None:
        if not self.undo_stack:
            return None
        snap = self.undo_stack.pop()
        here = self.project.to_dict()
        here[self.LABEL] = snap.get(self.LABEL, "Edit")
        self.redo_stack.append(here)
        self.project = self._keep_proxies(self.project, Project.from_dict(snap))
        return self.project

    def redo(self) -> Project | None:
        if not self.redo_stack:
            return None
        snap = self.redo_stack.pop()
        here = self.project.to_dict()
        here[self.LABEL] = snap.get(self.LABEL, "Edit")
        self.undo_stack.append(here)
        self.project = self._keep_proxies(self.project, Project.from_dict(snap))
        return self.project

    def steps(self) -> list[tuple[str, bool]]:
        """Resolve's Undo History, oldest first: (name, done). Row 0 is the state before every step kept (FIRST);
        row n is the state after step n. The done rows end at `position()`."""
        done = [(s.get(self.LABEL, "Edit"), True) for s in self.undo_stack]
        undone = [(s.get(self.LABEL, "Edit"), False) for s in reversed(self.redo_stack)]
        return [(self.FIRST, True)] + done + undone

    def position(self) -> int:
        """The row of the state shown now (= how many steps are done)."""
        return len(self.undo_stack)

    def go(self, row: int) -> int:
        """Undo or redo until the state after row `row` is shown; returns how many steps it moved (0 = none)."""
        row = max(0, min(row, len(self.undo_stack) + len(self.redo_stack)))
        moved = 0
        while len(self.undo_stack) > row and self.undo():
            moved += 1
        while len(self.undo_stack) < row and self.redo():
            moved += 1
        return moved
