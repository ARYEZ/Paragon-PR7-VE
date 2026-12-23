"""The Deliver page's engine (no Qt): render settings, Resolve's presets, the FFmpeg settings each one means, and the
render queue.

A job renders a copy of the project as it was when the job was added (Resolve's queue does the same: edits made
afterwards don't change a waiting job). Each render runs on the queue's thread with an MLT engine of its own at the
job's size and frame rate (MLT producers aren't shared between threads), into `<name>.part<ext>`, renamed when it's
complete: a stopped or failed render never leaves a half-written file under the real name.

"Hardware (NVENC) when there": a two-frame test encode with the NVENC encoder says whether this PC can use it (an
NVIDIA card and driver); otherwise the software encoder does the job and the queue says so.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

from . import build, mlt
from .project import Project

FORMATS = {"mp4": ("MP4", ".mp4", "mp4"), "mov": ("QuickTime (MOV)", ".mov", "mov"),
           "mkv": ("Matroska (MKV)", ".mkv", "matroska"), "mxf": ("MXF OP1a", ".mxf", "mxf"),
           "webm": ("WebM", ".webm", "webm"),
           "wav": ("WAVE (audio only)", ".wav", "wav"),
           "aiff": ("AIFF (audio only)", ".aiff", "aiff"),
           "flac": ("FLAC (audio only)", ".flac", "flac"), "mp3": ("MP3 (audio only)", ".mp3", "mp3"),
           "tiff": ("TIFF sequence", ".tif", "image2"), "png": ("PNG sequence", ".png", "image2"),
           "dpx": ("DPX sequence", ".dpx", "image2"), "exr": ("OpenEXR sequence", ".exr", "image2")}
# Resolve's image sequences: a folder "<name>" holding "<name>_00000.<ext>" ... (numbered from 0, one picture per
# frame, no sound). Format -> FFmpeg image encoder. The video codec setting doesn't apply to them.
SEQUENCES = {"tiff": "tiff", "png": "png", "dpx": "dpx", "exr": "exr"}
DIGITS = 5
# pixel formats said where MLT's default goes wrong: DPX left to MLT writes grey; OpenEXR takes float planes only
SEQUENCE_PIX = {"dpx": "rgb24", "exr": "gbrpf32le"}
# OpenEXR as Resolve's default: half floats, ZIP compression per 16 lines (FFmpeg's exr encoder options)
EXR_OPTIONS = {"exr": {"compression": "zip16", "format": "half"}}
VIDEO = {"h264": ("H.264", "libx264", "h264_nvenc"), "h265": ("H.265 (HEVC)", "libx265", "hevc_nvenc"),
         "av1": ("AV1", "libsvtav1", "av1_nvenc"), "vp9": ("VP9", "libvpx-vp9", None),
         "prores_proxy": ("ProRes 422 Proxy", "prores_ks", None), "prores_lt": ("ProRes 422 LT", "prores_ks", None),
         "prores_422": ("ProRes 422", "prores_ks", None), "prores": ("ProRes 422 HQ", "prores_ks", None),
         "prores_4444": ("ProRes 4444", "prores_ks", None),
         "dnxhr_lb": ("DNxHR LB", "dnxhd", None), "dnxhr_sq": ("DNxHR SQ", "dnxhd", None),
         "dnxhr_hq": ("DNxHR HQ", "dnxhd", None), "dnxhr_hqx": ("DNxHR HQX", "dnxhd", None),
         "dnxhr_444": ("DNxHR 444", "dnxhd", None),
         "cineform": ("GoPro CineForm YUV 10-bit", "cfhd", None),
         "cineform_rgb": ("GoPro CineForm RGB 12-bit", "cfhd", None)}
CINEFORM_QUALITY = 3        # FFmpeg cfhd's quality "film2" (Resolve's Film Scan 2): 0 film3+ (best) .. 12 low
# Resolve's intermediate codecs: (FFmpeg profile, pixel format). They have no quality setting (the profile is it).
# "prores" keeps its old meaning (422 HQ) so saved settings and presets still open the same.
INTERMEDIATE = {"prores_proxy": (0, "yuv422p10le"), "prores_lt": (1, "yuv422p10le"), "prores_422": (2, "yuv422p10le"),
                "prores": (3, "yuv422p10le"), "prores_4444": (4, "yuv444p10le"),
                "dnxhr_lb": ("dnxhr_lb", "yuv422p"), "dnxhr_sq": ("dnxhr_sq", "yuv422p"),
                "dnxhr_hq": ("dnxhr_hq", "yuv422p"), "dnxhr_hqx": ("dnxhr_hqx", "yuv422p10le"),
                "dnxhr_444": ("dnxhr_444", "yuv444p10le"),
                "cineform": (CINEFORM_QUALITY, "yuv422p10le"), "cineform_rgb": (CINEFORM_QUALITY, "gbrp12le")}
PRORES = {k for k in INTERMEDIATE if k.startswith("prores")}
DNXHR = {k for k in INTERMEDIATE if k.startswith("dnxhr")}
CINEFORM = {k for k in INTERMEDIATE if k.startswith("cineform")}
AUDIO = {"aac": "AAC", "pcm": "PCM (uncompressed)", "opus": "Opus", "flac": "FLAC (lossless)", "mp3": "MP3",
         "none": "No audio"}
# the formats that hold sound only, and the one codec each takes (DELIVER switches to it with the format)
AUDIO_FORMATS = {"wav": "pcm", "aiff": "pcm", "flac": "flac", "mp3": "mp3"}
FLAC_DEPTHS = {16: "s16", 24: "s32", 32: "s32"}   # FLAC's sample formats: 24-bit is written from 32-bit samples
# Resolve's Deliver > Audio: sample rate, bit depth (PCM), data rate (AAC / Opus) and output channels
SAMPLE_RATES = (44100, 48000, 96000)
BIT_DEPTHS = {16: "pcm_s16le", 24: "pcm_s24le", 32: "pcm_s32le"}
# AIFF stores its samples big-endian (Apple's order): the same depths, the other byte order
BIG_ENDIAN_FORMATS = {"aiff"}
AUDIO_KBPS = (0, 128, 192, 256, 320)          # 0 = Automatic: the codec's own default below
DEFAULT_KBPS = {"aac": 320, "opus": 192, "mp3": 320}
AUDIO_CHANNELS = {2: "Stereo", 1: "Mono", 6: "5.1 (upmixed)"}
# 5.1 from the stereo mix (FFmpeg's channel order FL FR FC LFE BL BR): the fronts as mixed, the centre the two
# sides' sum at -3 dB each, no LFE (nothing is sent to the subwoofer), the rears the sides at -6 dB
SURROUND_EXPRS = "val(0)|val(1)|0.7071*(val(0)+val(1))/2|0|0.5*val(0)|0.5*val(1)"
SURROUND_AUDIO = {"aac", "pcm", "flac"}          # the codecs here that hold six channels
OPUS_RATE = 48000                             # libopus takes 48 / 24 / 16 / 12 / 8 kHz only: Opus is always 48 kHz
SIZES = [(0, 0), (3840, 2160), (2560, 1440), (1920, 1080), (1280, 720), (854, 480)]      # (0, 0) = the timeline's
# which video / audio codecs each container takes (FFmpeg refuses the rest when it opens the file)
TAKES = {"mp4": ({"h264", "h265", "av1"}, {"aac", "none"}),
         "mov": ({"h264", "h265"} | PRORES | DNXHR | CINEFORM, {"aac", "pcm", "none"}),
         "mkv": ({"h264", "h265", "av1", "vp9"} | PRORES | DNXHR | CINEFORM, {"aac", "pcm", "opus", "none"}),
         "webm": ({"vp9", "av1"}, {"opus", "none"}),
         "mxf": (set(DNXHR), {"pcm", "none"}), "wav": (set(), {"pcm"}),
         "aiff": (set(), {"pcm"}), "flac": (set(), {"flac"}), "mp3": (set(), {"mp3"}),
         **{k: (set(VIDEO), set(AUDIO)) for k in SEQUENCES}}


def size_text(w: int, h: int) -> str:
    names = {2160: "UHD", 1440: "QHD", 1080: "HD", 720: "HD", 480: "SD"}
    return f"{w} × {h}" + (f" {names[h]}" if h in names else "")


@dataclass
class Settings:
    name: str = "Untitled"
    folder: str = ""
    format: str = "mp4"
    video: str | None = "h264"        # None: audio only
    width: int = 0                    # 0: the timeline's size
    height: int = 0
    hardware: bool = True             # NVENC when this PC has it
    audio: str = "aac"
    quality: int = 18                 # CRF / CQ: lower is better; ProRes ignores it
    bitrate: int = 0                  # Resolve's "Restrict to X Kb/s": an average video bit rate in kb/s; 0 = Automatic
                                      # (the quality above). Intermediate codecs and sequences ignore it
    range: str = "all"                # "all" | "inout"
    open_after: bool = False
    use_proxies: bool = False         # Resolve's "Use proxy media": off = the camera originals (proxies only stand in
                                      # for originals that are offline, and the job says so)
    burnin: bool = True               # Resolve's "Data burn-in": same as project (True) or none
    chapters: bool = False            # YouTube chapters from the markers: "<name> - chapters.txt" beside the file
    subtitles: str = "off"            # Resolve's Subtitle Settings: "off" | "file" (an .srt beside it) | "burn" (in the picture)
    individual: bool = False          # Resolve's "Individual clips": a file per clip (`clip_jobs`), else a single clip
    handles: int = 0                  # frames of source added before and after each individual clip
    clip_naming: str = "custom"       # individual clips' file names (CLIP_NAMING)
    source_size: bool = False         # individual clips at their source's own frame size (Resolve's option)
    stems: bool = False               # Resolve's audio "Export each track": a WAV per audio track as well (`stem_jobs`)
    levels: str = "auto"              # Resolve's Data Levels: "auto" / "video" = limited (16-235), "full" = 0-255
    keyframes: int = 0                # Resolve's Key Frames: every N frames (0 = Automatic, the encoder's choice)
    reorder: bool = True              # Resolve's Frame reordering (B-frames); off = each frame refers only backwards
    profile: str = "auto"             # Resolve's Encoding Profile (H.264 only): PROFILES
    sample_rate: int = 48000          # Resolve's Sample Rate: SAMPLE_RATES (Opus is always OPUS_RATE)
    bit_depth: int = 24               # Resolve's Bit Depth, PCM only: BIT_DEPTHS
    audio_kbps: int = 0               # Resolve's Data Rate (AAC / Opus) in kb/s: AUDIO_KBPS, 0 = DEFAULT_KBPS
    audio_channels: int = 2           # Resolve's Output Track channels: 2 stereo, 1 mono (the mix folded down)
    network: bool = True              # Resolve's Network Optimization (MP4 / MOV): the index (moov) first, so a web
                                      # player starts before the whole file has arrived (every render did before 0.163)
    gamma_tag: str = ""               # a GAMMA_TAGS key: the transfer the file says it has
    no_sizing: bool = False           # Resolve's Disable sizing and blanking output: the render leaves out the timeline's
                                      # Output Sizing and Output Blanking (the viewer keeps them)
    flat_pass: bool = False           # Resolve's Enable Flat Pass: the render without any colour grade (clips, groups,
                                      # the timeline grade), e.g. for a colourist's turnover
    hdr: str = ""                     # hdr.MODES: HDR10 (PQ) / HLG, Rec.2020; needs 10-bit H.265 / AV1 / VP9
    two_pass: bool = False            # Resolve's Multi-pass encode (H.264 with Restrict to): `can_two_pass`
    ten_bit: bool = False             # Resolve's Main10 (H.265) / 10-bit AV1 and VP9: TEN_BIT
    alpha: bool = False               # Resolve's Export Alpha: a see-through background (ALPHA_VIDEO / ALPHA_SEQUENCES only)
    loudness: str = ""                # Resolve's Normalize Audio: a LOUDNESS key (the render's own range measured
                                      # first, then a gain after MAIN's fader to hit the target), "" = off

    @property
    def ext(self) -> str:
        """The file's extension; "" for an image sequence (its path is a folder)."""
        return "" if self.sequence else FORMATS[self.format][1]

    @property
    def sequence(self) -> bool:
        return self.format in SEQUENCES

    @property
    def path(self) -> Path:
        """The rendered file, or the folder an image sequence's pictures go in."""
        return Path(self.folder) / (self.name + self.ext)

    def frame_name(self, n: int) -> str:
        return f"{self.name}_{n:0{DIGITS}d}{FORMATS[self.format][1]}"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Settings":
        known = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        return cls(**known)


# Resolve's Deliver > Audio > Normalize Audio: standard -> (name, target LUFS, true peak ceiling dBTP)
LOUDNESS = {
    "youtube": ("YouTube", -14.0, -1.0),
    "ebu": ("EBU R128", -23.0, -1.0),
    "atsc": ("ATSC A/85", -24.0, -2.0),
    "netflix": ("Netflix", -27.0, -2.0),
    "podcast": ("Podcast / Apple", -16.0, -1.0),
}


def loudness_gain(measured: dict | None, standard: str) -> tuple[float | None, str]:
    """(dB to add to MAIN, a note for the job) for a measurement (audio.read_loudness's keys) and a LOUDNESS key: the
    distance to the target, lowered so the true peak stays under the standard's ceiling (then said)."""
    name, target, ceiling = LOUDNESS[standard]
    program = (measured or {}).get("program")
    if program is None:
        return None, f"{name}: no sound to measure, left as it was."
    gain = target - program
    peak = (measured or {}).get("max_true_peak")
    if peak is None:
        peak = (measured or {}).get("true_peak")
    note = f"{name}: measured {program:.1f} LUFS, {gain:+.1f} dB."
    if peak is not None and peak + gain > ceiling:
        gain = ceiling - peak
        note = (f"{name}: measured {program:.1f} LUFS; {gain:+.1f} dB keeps the true peak under {ceiling:g} dBTP, "
                f"so it ends at {program + gain:.1f} LUFS.")
    return gain, note


# Resolve's quick-export presets, as the mock-up shows them; CUSTOM keeps whatever is set
PRESETS = {
    "YOUTUBE 1080P": dict(format="mp4", video="h264", width=1920, height=1080, audio="aac", quality=18),
    "YOUTUBE 4K": dict(format="mp4", video="h264", width=3840, height=2160, audio="aac", quality=18),
    "PRORES MASTER": dict(format="mov", video="prores", width=0, height=0, audio="pcm", quality=18),
    "H.265 SMALL": dict(format="mp4", video="h265", width=0, height=0, audio="aac", quality=26),
    "AUDIO ONLY": dict(format="wav", video=None, width=0, height=0, audio="pcm"),
}


# Resolve's Quick Export (File > Quick Export…): a few fixed recipes, the file named by the user
QUICK = {
    "H.264": dict(format="mp4", video="h264", width=0, height=0, audio="aac", quality=18),
    "H.265": dict(format="mp4", video="h265", width=0, height=0, audio="aac", quality=22),
    "PRORES": dict(format="mov", video="prores", width=0, height=0, audio="pcm", quality=18),
    "YOUTUBE": dict(format="mp4", video="h264", width=1920, height=1080, audio="aac", quality=18),
}


def quick_settings(preset: str, path, marks=(None, None)) -> Settings:
    """The render settings for a Quick Export to `path` (its suffix follows the preset's format); In / Out when both
    are set, else the whole timeline (as Resolve)."""
    p = Path(path)
    s = Settings(name=p.stem if p.suffix.lower() in {f[1] for f in FORMATS.values()} else p.name,
                 folder=str(p.parent), **QUICK[preset])
    s.subtitles, s.chapters, s.individual = "off", False, False
    s.range = "inout" if marks[0] is not None and marks[1] is not None else "all"
    return s


# Resolve's own render presets ("Save As New Preset"): what a preset holds (never the file name or folder)
PRESET_FIELDS = ("format", "video", "width", "height", "hardware", "audio", "quality", "use_proxies", "chapters",
                 "subtitles", "individual", "handles", "loudness", "stems", "levels",
                 "bitrate", "keyframes", "reorder", "profile", "sample_rate", "bit_depth", "audio_kbps",
                 "audio_channels", "network", "alpha", "clip_naming", "flat_pass", "no_sizing", "gamma_tag",
                 "ten_bit", "hdr", "source_size", "two_pass")
# Resolve's "Filename uses" for individual clips: the custom name with the clip's name, the source's name alone, or
# the custom name numbered in timeline order
CLIP_NAMING = {"custom": "Custom name + clip name", "source": "Source name", "number": "Custom name + number"}
# Export Alpha: the codecs and picture files that carry a see-through background (FFmpeg's pixel format for each)
# CineForm RGB carried alpha until 0.461.0: FFmpeg 9.1's cfhd decoder (Windows' engine) crashes reading 12-bit
# CineForm with alpha, its own included, so such a file couldn't even be imported again on Windows
ALPHA_VIDEO = {"prores_4444": "yuva444p10le"}
ALPHA_SEQUENCES = {"png": "rgba", "tiff": "rgba", "exr": "gbrapf32le"}


def can_alpha(s: "Settings") -> bool:
    """Whether these settings can carry an alpha channel (the DELIVER box is greyed otherwise)."""
    if s.sequence:
        return s.format in ALPHA_SEQUENCES
    return s.video in ALPHA_VIDEO and s.format in ("mov", "mkv")


def alpha_on(s: "Settings") -> bool:
    return s.alpha and can_alpha(s)


NETWORK_FORMATS = ("mp4", "mov")                                                        # what Network Optimization touches
PROFILES = {"auto": "Auto", "baseline": "Baseline", "main": "Main", "high": "High"}     # H.264's
GOP_ENCODERS = ("libx264", "libx265", "h264_nvenc", "hevc_nvenc")                       # what Key Frames / reordering touch
KEYFRAMES_MAX = 1000
LEVELS = {"auto": "Auto", "video": "Video", "full": "Full"}
# Resolve's Gamma Tag: only the file's label for its transfer changes, never a pixel ("" = the standard's own:
# Rec.709 / Rec.601). Gamma 2.2 / sRGB are the usual fix for players that show Rec.709 washed out (QuickTime)
GAMMA_TAGS = {"": "Same as standard", "gamma22": "Gamma 2.2", "iec61966-2-1": "sRGB"}
RATE_ENCODERS = ("libx264", "libx265", "libsvtav1", "libvpx-vp9", "h264_nvenc", "hevc_nvenc", "av1_nvenc")
BITRATE_MAX = 400_000                 # kb/s (400 Mb/s: past any delivery format)


def restricted(s: "Settings") -> int:
    """The kb/s a render is held to (Resolve's Restrict to), or 0 for Automatic quality."""
    if s.video is None or s.video in INTERMEDIATE or s.sequence:
        return 0
    return max(0, int(s.bitrate or 0))


def can_two_pass(s: "Settings") -> bool:
    """Resolve's Multi-pass encode: H.264 held to a bit rate. The first pass only measures the picture (x264's stats
    file), the second spends the bits where they're needed. x265 through MLT ignores the pass (measured), so H.265
    isn't offered."""
    return s.video == "h264" and restricted(s) > 0


def full_range(s: Settings) -> bool:
    """Resolve's Data Levels: Auto is the codec's usual range, which for every video codec here is Video (limited);
    Full stores 0-255 and says so in the file (color_range pc), as cameras' and screen recordings' JPEG-range video."""
    return s.levels == "full"


def preset_values(s: Settings) -> dict:
    return {k: getattr(s, k) for k in PRESET_FIELDS}


def user_presets(raw) -> dict:
    """The saved presets ({name: values}) from the setting's JSON text (anything unreadable left out)."""
    import json
    try:
        d = json.loads(raw or "{}")
    except ValueError:
        return {}
    out = {}
    for name, values in (d.items() if isinstance(d, dict) else ()):
        if isinstance(name, str) and isinstance(values, dict):
            known = {k: v for k, v in values.items() if k in PRESET_FIELDS}
            if known.get("format") in FORMATS:
                out[name] = known
    return out


def preset_name_problem(name: str, user: dict, replacing: str | None = None) -> str | None:
    name = name.strip()
    if not name:
        return "Give the preset a name."
    if name.upper() in {*PRESETS, "CUSTOM"}:
        return f"{name.upper()} is one of PR7-VE's own presets: choose another name."
    if name.upper() in {n.upper() for n in user if n != replacing}:
        return f"There's a preset called {name.upper()} already."
    return None


def apply_preset(s: Settings, name: str, user: dict | None = None) -> Settings:
    if name in PRESETS:
        return replace(s, **PRESETS[name])
    if user and name in user:
        return replace(s, **user[name])
    return s


def preset_of(s: Settings, user: dict | None = None) -> str:
    """The preset these settings are, else CUSTOM (a saved preset matches only on every field it holds)."""
    for name, values in list((user or {}).items()) + list(PRESETS.items()):
        if all(getattr(s, k) == v for k, v in values.items()):
            return name
    return "CUSTOM"


def output_size(s: Settings, project: Project) -> tuple[int, int]:
    return (s.width, s.height) if s.width and s.height else (project.width, project.height)


def describe(s: Settings, project: Project) -> str:
    """The queue's second line: "H.264 · 1920 × 1080 · AAC"."""
    if s.video is None:
        return audio_text(s)
    w, h = output_size(s, project)
    return f"{VIDEO[s.video][0]} · {w} × {h}"


def audio_rate(s: Settings) -> int:
    """The sample rate written: Opus is always OPUS_RATE."""
    return OPUS_RATE if s.audio == "opus" else s.sample_rate


def audio_text(s: Settings) -> str:
    """"AAC · 320 kb/s · stereo · 48 kHz", "PCM · 16-bit · mono · 44.1 kHz", "No audio"."""
    if s.audio == "none":
        return AUDIO["none"]
    name = AUDIO[s.audio].split(" (")[0]
    detail = (f"{s.bit_depth}-bit" if s.audio in ("pcm", "flac")
              else f"{s.audio_kbps or DEFAULT_KBPS[s.audio]} kb/s")
    return (f"{name} · {detail} · {AUDIO_CHANNELS.get(s.audio_channels, '?').lower()} · "
            f"{audio_rate(s) / 1000:g} kHz")


def problem(s: Settings, project: Project, marks=(None, None)) -> str | None:
    """Why these settings can't be rendered (shown before the job goes in the queue), or None."""
    if s.subtitles == "embed" and (s.format not in EMBED_CODECS or s.video is None or s.sequence):
        return "Embedded captions need an MP4, MOV, MKV or WebM video."
    if s.hdr:
        from . import hdr as _hdr
        if s.hdr not in _hdr.MODES:
            return "Unknown HDR mode."
        if not (can_ten_bit(s) and s.ten_bit):
            return "HDR needs 10-bit H.265, AV1 or VP9 video: tick 10-BIT."
    if not 0 <= s.keyframes <= KEYFRAMES_MAX:
        return f"Key frames: every 1 to {KEYFRAMES_MAX} frames, or Automatic."
    if s.profile not in PROFILES:
        return "Unknown encoding profile."
    if project.stack:
        from . import compound
        project = compound.outermost(project)
    if not s.name.strip():
        return "Give the file a name."
    if any(c in s.name for c in '<>:"/\\|?*'):
        return 'A file name can\'t hold any of < > : " / \\ | ? *'
    unknown = unknown_tokens(s.name)
    if unknown:
        return (f"The name holds %{{{unknown[0]}}}, which isn't a variable PR7-VE knows: use "
                + ", ".join(f"%{{{t}}}" for t in NAME_TOKENS) + ".")
    if not s.folder or not Path(s.folder).is_dir():
        return "Choose a folder that exists for the render."
    videos, audios = TAKES[s.format]
    if s.video is not None and s.video not in videos:
        return f"{FORMATS[s.format][0]} can't hold {VIDEO[s.video][0]}: choose another format."
    if s.sequence and s.video is None:
        return "An image sequence needs a picture: choose a video codec (it's not used for the pictures)."
    if s.video is None and s.format not in AUDIO_FORMATS and s.audio == "none":
        return "Audio only with no audio would be an empty file."
    if s.audio not in audios:
        return f"{FORMATS[s.format][0]} can't hold {AUDIO[s.audio].split(' ·')[0]}: choose another audio setting."
    if s.audio != "none" and not s.sequence:
        if s.sample_rate not in SAMPLE_RATES:
            return "Choose a sample rate of 44.1, 48 or 96 kHz."
        if s.audio_channels not in AUDIO_CHANNELS:
            return "Choose stereo, mono or 5.1 sound."
        if s.audio_channels == 6 and s.audio not in SURROUND_AUDIO:
            return f"{AUDIO[s.audio].split(' (')[0]} can't hold 5.1 here: choose AAC, PCM or FLAC."
        if s.audio in ("pcm", "flac") and s.bit_depth not in BIT_DEPTHS:
            return "Choose a bit depth of 16, 24 or 32 bits."
        if s.audio == "pcm" and s.format == "mxf" and s.bit_depth == 32:
            return "MXF holds 16- or 24-bit PCM: choose another bit depth."
        if s.audio in DEFAULT_KBPS and s.audio_kbps not in AUDIO_KBPS:
            return "Choose an audio data rate from the list."
    if s.bitrate and not 100 <= s.bitrate <= BITRATE_MAX:
        return f"Restrict the bit rate to between 100 and {BITRATE_MAX:,} kb/s (or choose Automatic quality)."
    if project.length <= 0:
        return "The timeline is empty."
    if s.range == "inout" and (marks[0] is None and marks[1] is None):
        return "Set an In or Out point on the timeline first (I / O)."
    return None


def frame_range(s: Settings, project: Project, marks=(None, None)) -> tuple[int, int]:
    last = project.length - 1
    if s.range != "inout":
        return 0, last
    a = 0 if marks[0] is None else max(0, min(marks[0], last))
    b = last if marks[1] is None else max(a, min(marks[1], last))
    return a, b


TIMECODE_FORMATS = ("mov", "mp4", "mxf")      # containers FFmpeg writes a start timecode into (MKV has no such field)


def timecode_props(s: Settings, project: Project, first: int) -> dict:
    """Resolve writes the timeline's timecode of the render's first frame into the file (MOV / MP4: a timecode
    track), so an editor or player that reads it lines up with PR7-VE's. MLT passes `meta.attr.<name>.markup` to
    FFmpeg as the file's metadata, and the muxers turn "timecode" into their own field."""
    if s.sequence or s.video is None or s.format not in TIMECODE_FORMATS:
        return {}
    from . import starttc
    return {"meta.attr.timecode.markup": starttc.at(project, first)}


def colour_tags(height: int, full: bool = False) -> dict:
    """The colour standard, said in the file: HD and up BT.709, SD BT.601 (what MLT converts with). Without the tags a
    player guesses, and Windows' ProRes / DNxHR read SD back as BT.709: greener and brighter (CI, 0.0.1 and 0.131.0)."""
    hd = height >= 720
    return {"colorspace": 709 if hd else 601, "color_primaries": "bt709" if hd else "smpte170m",
            "color_trc": "bt709" if hd else "smpte170m", "color_range": "pc" if full else "tv"}


# 10-bit pixel formats per encoder (Resolve offers Main10 for H.265 and 10-bit AV1 / VP9; H.264 stays 8-bit)
TEN_BIT = {"libx265": "yuv420p10le", "libsvtav1": "yuv420p10le", "libvpx-vp9": "yuv420p10le",
           "hevc_nvenc": "p010le", "av1_nvenc": "p010le"}
TEN_BIT_VIDEO = ("h265", "av1", "vp9")


def hdr_on(s: Settings) -> bool:
    """HDR output asked for, on video that can carry it."""
    return bool(s.hdr) and can_ten_bit(s) and s.ten_bit


def can_ten_bit(s: Settings) -> bool:
    """Whether the 10-bit box applies: H.265, AV1 or VP9 video, not an image sequence."""
    return s.video in TEN_BIT_VIDEO and not getattr(s, "sequence", False)


def consumer_props(s: Settings, encoder: str | None, height: int = 1080) -> dict:
    """MLT's avformat consumer settings (FFmpeg's names) for these settings, the video encoder chosen and the
    picture's height."""
    if s.sequence:
        # one picture per frame, numbered from 0. DPX needs its pixel format said: left to MLT it writes grey
        return {"f": "image2", "vcodec": SEQUENCES[s.format], "an": 1, "start_number": 0, "threads": 0,
                "pix_fmt": SEQUENCE_PIX.get(s.format),
                **EXR_OPTIONS.get(s.format, {}),
                "acodec": None, "crf": None, "preset": None, "frequency": None, "channels": None,
                **({"pix_fmt": ALPHA_SEQUENCES[s.format], "mlt_image_format": "rgba"} if alpha_on(s) else {})}
    p = {"f": FORMATS[s.format][2], "threads": 0, "frequency": audio_rate(s), "channels": s.audio_channels}
    if s.video is None:
        p["vn"] = 1
    else:
        p["vcodec"] = encoder
        p.update(colour_tags(height, full_range(s)))
        if s.gamma_tag in GAMMA_TAGS and s.gamma_tag:
            p["color_trc"] = s.gamma_tag
        if hdr_on(s):
            from . import hdr
            p.update(hdr.tags(s.hdr, encoder))
        rate = restricted(s)
        if rate and encoder in RATE_ENCODERS:
            # an average rate with a ceiling, as Resolve's Restrict to: maxrate 1.5 x and a 2 s buffer keep the
            # peaks in check without starving hard scenes
            # crf None: Producer.render's own default (CRF 20) would otherwise win over the rate
            p.update(vb=f"{rate}k", maxrate=f"{rate * 3 // 2}k", bufsize=f"{rate * 2}k", crf=None)
        if encoder in GOP_ENCODERS and not s.sequence:
            if s.keyframes:
                # a key frame every N: the GOP fixed, scene-cut key frames off so the spacing holds (x264 / x265)
                p.update(g=s.keyframes, keyint_min=s.keyframes)
                if encoder.startswith("lib"):
                    p["sc_threshold"] = 0
            if not s.reorder:
                p["bf"] = 0
            if s.profile != "auto" and encoder in ("libx264", "h264_nvenc"):
                p["profile"] = s.profile
        if encoder in ("libx264", "libx265"):
            p.update(preset="medium", pix_fmt="yuv420p")
            if not rate:
                p["crf"] = s.quality
            if encoder == "libx265":
                p["tag"] = "hvc1"          # Apple players and Windows' Photos need the hvc1 tag in MP4 / MOV
        elif encoder == "libsvtav1":
            p.update(preset=8, pix_fmt="yuv420p")
            if not rate:
                p["crf"] = min(63, s.quality + 10)
        elif encoder == "libvpx-vp9":
            # constant quality needs the bit rate 0 (else VP9 caps it at its 256 kb/s default); "good" + cpu-used 4
            # is libvpx's usual speed / quality balance, row-mt spreads one frame over every core
            p.update(deadline="good", **{"cpu-used": 4, "row-mt": 1}, pix_fmt="yuv420p")
            if not rate:
                p.update(crf=min(63, s.quality + 13), b=0)
        elif encoder and encoder.endswith("_nvenc"):
            p.update(rc="vbr", preset="p5", pix_fmt="yuv420p")
            if not rate:
                p.update(cq=s.quality, b=0)
        if s.ten_bit and can_ten_bit(s) and encoder in TEN_BIT:
            p["pix_fmt"] = TEN_BIT[encoder]
            if encoder == "hevc_nvenc":
                p["profile"] = "main10"
        if encoder == "prores_ks":
            profile, pix = INTERMEDIATE.get(s.video, INTERMEDIATE["prores"])
            p.update(profile=profile, vendor="apl0", pix_fmt=pix)              # 0 Proxy ... 3 422 HQ, 4 4444
            if alpha_on(s):
                # MLT hands FFmpeg RGBA frames only when asked: its default (YUV 4:2:2) has no alpha plane
                p.update(pix_fmt=ALPHA_VIDEO[s.video], mlt_image_format="rgba")
        elif encoder == "dnxhd":
            profile, pix = INTERMEDIATE.get(s.video, INTERMEDIATE["dnxhr_hq"])
            p.update(profile=profile, pix_fmt=pix)
        elif encoder == "cfhd":
            quality, pix = INTERMEDIATE.get(s.video, INTERMEDIATE["cineform"])
            p.update(quality=quality, pix_fmt=pix)
            if alpha_on(s):
                p.update(pix_fmt=ALPHA_VIDEO[s.video], mlt_image_format="rgba")
    if s.audio == "none":
        p["an"] = 1
    elif s.audio == "aac":
        p.update(acodec="aac", ab=f"{s.audio_kbps or DEFAULT_KBPS['aac']}k")
    elif s.audio == "mp3":
        p.update(acodec="libmp3lame", ab=f"{s.audio_kbps or DEFAULT_KBPS['mp3']}k")
    elif s.audio == "flac":
        p.update(acodec="flac", sample_fmt=FLAC_DEPTHS.get(s.bit_depth, "s16"))
        if s.bit_depth == 24:
            p["bits_per_raw_sample"] = 24
    elif s.audio == "opus":
        # MLT sets libopus' frame_duration itself (40000: out of range, so libopus warns and keeps its own 20 ms)
        p.update(acodec="libopus", ab=f"{s.audio_kbps or DEFAULT_KBPS['opus']}k")
    else:
        p["acodec"] = BIT_DEPTHS.get(s.bit_depth, "pcm_s24le")
        if s.format in BIG_ENDIAN_FORMATS:
            p["acodec"] = p["acodec"][:-2] + "be"
    if s.network and s.format in NETWORK_FORMATS:
        p["movflags"] = "+faststart"            # the muxer writes the file, then moves its index to the front
    return p


_HARDWARE: dict[str, bool] = {}
_HW_LOCK = threading.Lock()


def probe_command(encoder: str) -> list[str]:
    """The command that tries `encoder`: the frozen exe answers --probe-encoder (app.py), else this module."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--probe-encoder", encoder]
    return [sys.executable, "-m", "pr7ve.deliver", encoder]


def hardware_works(encoder: str) -> bool:
    """Can this PC encode with `encoder` (an NVENC one)? Asked of a separate process, because without an NVIDIA
    card FFmpeg fails to open the encoder and MLT can crash on it (a segfault: nothing Python could catch).
    Remembered for the rest of the run."""
    with _HW_LOCK:
        if encoder not in _HARDWARE:
            try:
                r = subprocess.run(probe_command(encoder), capture_output=True, timeout=60,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                _HARDWARE[encoder] = r.returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                _HARDWARE[encoder] = False
        return _HARDWARE[encoder]


def try_encoder(encoder: str) -> bool:
    """Two grey frames through `encoder`, read back: run in the probe process only."""
    eng = mlt.Engine(256, 144, (25, 1))
    d = tempfile.mkdtemp(prefix="pr7ve-hw-")
    out = os.path.join(d, "probe.mp4")
    try:
        c = eng.colour("#808080", 2)
        c["out"] = 1
        c.render(out, vcodec=encoder, an=1, f="mp4", pix_fmt="yuv420p", crf=None,
                 preset="p4" if encoder.endswith("_nvenc") else "veryfast")       # each encoder's own preset names
        c.close()
        if not os.path.exists(out) or os.path.getsize(out) == 0:
            return False
        back = eng.media(out)
        ok = back.length >= 1 and int(back["meta.media.nb_streams"] or 0) >= 1
        back.close()
        return ok
    except (OSError, mlt.EngineMissing):
        return False
    finally:
        eng.close()
        # Windows can hold the file a moment after MLT closes it: a failed clean-up must not turn a working encoder
        # into "doesn't work" (0.71.0's install check failed this way). What's left is in the temp folder.
        for f in Path(d).glob("*"):
            try:
                f.unlink()
            except OSError:
                pass
        try:
            os.rmdir(d)
        except OSError:
            pass


@dataclass
class Job:
    settings: Settings
    project: dict                     # the project as it was when the job was added
    first: int
    last: int
    title: str = ""
    detail: str = ""
    state: str = "waiting"            # waiting | rendering | done | failed | stopped
    done: int = 0                     # frames written
    started: float = 0.0
    took: float = 0.0
    encoder: str = ""
    note: str = ""                    # "software encoder: no NVENC here", an error
    loudness_gain: float = 0.0        # dB Normalize Audio added after MAIN's fader (measured when the render starts)
    quick: bool = False               # a Quick Export: the window says when it's ready
    hwaccel: str = ""                 # the hardware decoder (hwdecode.py) the render reads with, "" = software
    id: int = field(default_factory=lambda: next(_ids))

    @property
    def frames(self) -> int:
        return self.last - self.first + 1

    @property
    def fraction(self) -> float:
        return 1.0 if self.state == "done" else self.done / max(1, self.frames)

    @property
    def fps(self) -> float:
        t = time.monotonic() - self.started if self.state == "rendering" else self.took
        return self.done / t if t > 0 else 0.0

    @property
    def left(self) -> float | None:
        """Seconds still to go, once there's a pace to judge by."""
        f = self.fps
        return (self.frames - self.done) / f if self.state == "rendering" and f > 0 and self.done > 5 else None


def _counter():
    n = 0
    while True:
        n += 1
        yield n


_ids = _counter()


NAME_TOKENS = ("Project Name", "Timeline Name", "Date", "Time", "Resolution", "Frame Rate", "Start TC")
_TOKEN = None


def _token_re():
    global _TOKEN
    if _TOKEN is None:
        import re
        _TOKEN = re.compile(r"%\{([^{}]*)\}")
    return _TOKEN


def unknown_tokens(name: str) -> list[str]:
    """The %{...} variables in a render name that PR7-VE doesn't know."""
    return [t for t in _token_re().findall(name) if t.strip().casefold() not in {k.casefold() for k in NAME_TOKENS}]


def token_values(project, now=None) -> dict:
    """What each of Resolve's render name variables stands for now (file-safe: no < > : " / \\ | ? *)."""
    import datetime
    from . import starttc, timelines
    now = now or datetime.datetime.now()
    fps = project.fps[0] / project.fps[1]
    try:
        tl = timelines.current(project).name
    except Exception:                       # noqa: BLE001  (a bare project in tests: no timeline media)
        tl = "Timeline 1"
    values = {"Project Name": project.name, "Timeline Name": tl, "Date": now.strftime("%Y-%m-%d"),
              "Time": now.strftime("%H%M"), "Resolution": f"{project.width}x{project.height}",
              "Frame Rate": f"{fps:.3f}".rstrip("0").rstrip("."),
              "Start TC": starttc.text(project.start_tc, fps).replace(":", "-")}
    return {k.casefold(): "".join("_" if ch in '<>:"/\\|?*' else ch for ch in str(v)) for k, v in values.items()}


def expand_name(name: str, project, now=None) -> str:
    """Resolve's render file name with variables: each %{Project Name}, %{Timeline Name}, %{Date}, %{Time},
    %{Resolution}, %{Frame Rate}, %{Start TC} replaced (any case); unknown ones are left as typed."""
    if "%{" not in name:
        return name
    values = token_values(project, now)
    return _token_re().sub(lambda m: values.get(m.group(1).strip().casefold(), m.group(0)), name)


def named(s: "Settings", project, now=None) -> "Settings":
    """The settings with the render name's variables filled in (what a queued job is called)."""
    return replace(s, name=expand_name(s.name, project, now))


def names_timeline(name: str) -> bool:
    return any(t.strip().casefold() == "timeline name" for t in _token_re().findall(name))


def make_job(project: Project, s: Settings, marks=(None, None)) -> Job:
    if project.stack:                              # a compound clip open in the editor: the whole timeline renders
        from . import compound
        project = compound.outermost(project)
    first, last = frame_range(s, project, marks)
    return Job(replace(s), project.to_dict(), first, last, s.path.name, describe(s, project))


def _unique(folder: Path, name: str, ext: str, taken: set) -> str:
    stem, n = name, 2
    while stem.casefold() in taken or (folder / (stem + ext)).exists():
        stem, n = f"{name}_{n}", n + 1
    taken.add(stem.casefold())
    return stem


def clip_name(s: Settings, label: str, number: int) -> str:
    """An individual clip's file name before `_unique`: by `s.clip_naming` (CLIP_NAMING), `number` counting the
    clips from 1 in the order they're queued."""
    if s.clip_naming == "source":
        return label
    if s.clip_naming == "number":
        return f"{s.name}_{number:04d}"
    return f"{s.name}_{label}"


def source_size(project: Project, clip) -> tuple[int, int] | None:
    """Resolve's "Render at source resolution": the clip's file's picture size (a subclip's file), rounded down to
    even numbers (encoders need them), or None for clips with no picture size of their own (titles, generators,
    compound clips, sound)."""
    m = project.media.get(clip.media)
    if m is not None and m.kind == "subclip":
        m = project.media.get(m.parent)
    if m is None or m.kind != "file":
        return None
    w, h = m.width or 0, m.height or 0
    if w < 16 or h < 16:
        return None
    return w // 2 * 2, h // 2 * 2


def clip_jobs(project: Project, s: Settings, marks=(None, None)) -> list[Job]:
    """Resolve's Individual clips: one job per clip of the timeline (picture clips with their linked sound, then sound
    clips with no picture; captions, adjustment clips and switched-off clips left out; with an In / out range only the
    clips inside it), each rendered on its own (`render_place.isolated` keeping its linked clips) and whole, with
    `handles` more frames of its source at each end where the source has them. Named by `clip_name`."""
    from . import render_place, speed, subtitles
    if project.stack:
        from . import compound
        project = compound.outermost(project)
    first, last = frame_range(s, project, marks)
    folder, taken, jobs, done = Path(s.folder), set(), [], set()
    order = [t for t in project.tracks if t.kind == "video"] + [t for t in project.tracks if t.kind == "audio"]
    for t in order:
        for c in sorted(t.clips, key=lambda c: c.start):
            if c.id in done or c.media == subtitles.SUBTITLE_MEDIA or project.is_adjustment(c) \
                    or c.props.get("disabled") or c.end <= first or c.start > last:
                continue
            group = project.linked([c.id])
            done.update(group)
            if s.video is not None and t.kind == "audio":
                continue                              # sound with no picture: nothing to see in a video file
            q = Project.from_dict(project.to_dict())
            for qt in q.tracks:
                qt.clips = [x for x in qt.clips if x.id in group]
                if qt.clips:
                    qt.hidden = False
            q.stack, q.markers = [], {}
            lead = q.find(c.id)[1]
            lead.dissolve = 0
            for gid in group:
                q.find(gid)[1].props.pop("disabled", None)
                q.find(gid)[1].dissolve = 0
            if s.handles > 0 and not speed.retimed(lead):
                for qt in q.tracks:                   # room before it on the timeline for the head handle
                    for x in qt.clips:
                        x.start += s.handles
                q.trim(c.id, "in", -s.handles)
                q.trim(c.id, "out", s.handles)
            kept = [x for qt in q.tracks for x in qt.clips]
            a, b = min(x.start for x in kept), max(x.end for x in kept) - 1
            m = project.media.get(c.media)
            label = Path(m.name).stem if m is not None else c.media
            label = "".join("_" if ch in '<>:"/\\|?*' else ch for ch in label)
            one = replace(s, name=_unique(folder, clip_name(s, label, len(jobs) + 1), s.ext, taken), individual=False,
                          chapters=False, subtitles="burn" if s.subtitles == "burn" else "off")
            size = source_size(project, c) if s.source_size and s.video is not None else None
            if size is not None:
                one = replace(one, width=size[0], height=size[1], source_size=False)
            jobs.append(Job(one, q.to_dict(), a, b, one.path.name, describe(one, project)))
    return jobs


def stem_jobs(project: Project, s: Settings, marks=(None, None)) -> list[Job]:
    """Resolve's "Export each track" (audio stems): beside the main render, one 24-bit WAV per audio track that
    holds clips and isn't muted, over the same range, named "<name>_<track name>" (unique in the folder). Each comes
    from a copy of the project with only that track soloed, so its EQ, dynamics, Track FX, fader and pan apply and
    the MAIN bus's level and limiter too (the stems add up to the mix); Normalize Audio isn't applied to them."""
    if project.stack:
        from . import compound
        project = compound.outermost(project)
    first, last = frame_range(s, project, marks)
    folder, taken, jobs = Path(s.folder), {s.name.casefold()}, []
    for t in project.audio_tracks():
        if t.hidden or not any(c.end > first and c.start <= last and not c.props.get("disabled") for c in t.clips):
            continue
        q = Project.from_dict(project.to_dict())
        for qt in q.audio_tracks():
            qt.props.pop("solo", None)
        q.track(t.id).props["solo"] = True
        label = "".join("_" if ch in '<>:"/\\|?*' else ch for ch in t.name)
        one = replace(s, format="wav", video=None, audio="pcm", individual=False, chapters=False, subtitles="off",
                      loudness="", stems=False, open_after=False)
        one.name = _unique(folder, f"{s.name}_{label}", one.ext, taken)
        jobs.append(Job(one, q.to_dict(), first, last, one.path.name, describe(one, q)))
    return jobs


def timeline_jobs(project: Project, s: Settings, timeline_ids) -> tuple[list[Job], list[str]]:
    """Resolve's render queue with several timelines: one job per chosen timeline, each rendered whole from its own
    copy of the project switched to it (so the open one isn't touched), named "<name>_<timeline name>" (unique in the
    folder). Returns (jobs, names of empty timelines left out)."""
    from . import timelines
    folder, taken, jobs, empty = Path(s.folder), set(), [], []
    base = project.to_dict()
    for mid in timeline_ids:
        q = Project.from_dict(base)
        m = q.media.get(mid)
        if m is None or m.kind != timelines.KIND:
            continue
        timelines.switch(q, mid)
        if q.length <= 0:
            empty.append(m.name)
            continue
        label = "".join("_" if ch in '<>:"/\\|?*' else ch for ch in m.name)
        name = expand_name(s.name, q) if names_timeline(s.name) else f"{expand_name(s.name, q)}_{label}"
        one = replace(s, name=_unique(folder, name, s.ext, taken), individual=False, range="all")
        jobs.append(Job(one, q.to_dict(), 0, q.length - 1, one.path.name, describe(one, q)))
    return jobs, empty


SUBTITLE_MODES = {"off": "Off", "file": "Export as a separate file (.srt)", "vtt": "Export as a separate file (.vtt)",
                  "ttml": "Export as a separate file (.ttml)",
                  "embed": "Embed as captions", "burn": "Burn into video"}
SUBTITLE_EXTS = {"file": ".srt", "vtt": ".vtt", "ttml": ".ttml"}     # the modes that write a file beside the video
EMBED_CODECS = {"mp4": "mov_text", "mov": "mov_text", "mkv": "srt", "webm": "webvtt"}   # Resolve's embedded captions


def ffmpeg_program() -> str | None:
    """FFmpeg's own program for remuxing (embedded captions): the bundled engine's on Windows, else PATH's."""
    root = mlt.engine_dir()
    if root is not None:
        for name in ("ffmpeg.exe", "ffmpeg"):
            if (root / "bin" / name).is_file():
                return str(root / "bin" / name)
    return shutil.which("ffmpeg")


def embed_captions(project, final: Path, fmt: str, first: int, end: int) -> int:
    """Each subtitle track with captions in the render's range becomes a caption stream in `final` (stream copy of
    the rest: nothing is encoded again), named after the track; written to "<name>.part<ext>" then os.replace. Returns
    how many streams went in (0 = nothing to embed, the file untouched)."""
    from . import subtitles
    tracks = [(t, subtitles.cues(project, t.id, first, end)) for t in subtitles.tracks(project) if t.clips]
    tracks = [(t, c) for t, c in tracks if c]
    if not tracks:
        return 0
    exe = ffmpeg_program()
    if exe is None:
        raise OSError("Embedding captions needs FFmpeg's program, which wasn't found")
    part = final.with_name(final.stem + ".part" + final.suffix)
    with tempfile.TemporaryDirectory(prefix="pr7ve-captions-") as tmp:
        args = [exe, "-v", "error", "-y", "-i", str(final)]
        for i, (t, cues) in enumerate(tracks):
            srt = Path(tmp) / f"{i}.srt"
            srt.write_text(subtitles.to_srt(cues), encoding="utf-8")
            args += ["-i", str(srt)]
        # picture and sound only: MLT's MP4 carries a data stream FFmpeg won't copy into another MP4 (the file's
        # timecode travels as metadata, which the muxer writes again)
        args += ["-map", "0:v", "-map", "0:a?", "-map_metadata", "0"]
        args += [x for i in range(len(tracks)) for x in ("-map", str(i + 1))]
        args += ["-c", "copy", "-c:s", EMBED_CODECS[fmt]]
        for i, (t, _c) in enumerate(tracks):
            args += [f"-metadata:s:s:{i}", f"title={t.name}",         # MKV / WebM show the title,
                     f"-metadata:s:s:{i}", f"handler_name={t.name}"]  # MP4 / MOV the handler's name
            if subtitles.language(t):                                  # players list the stream by its language
                args += [f"-metadata:s:s:{i}", f"language={subtitles.LANGUAGE_3[subtitles.language(t)]}"]
        if fmt in ("mp4", "mov"):
            args += ["-movflags", "+faststart"]
        args.append(str(part))
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        done = subprocess.run(args, capture_output=True, text=True, creationflags=flags)
        if done.returncode != 0 or not part.exists():
            part.unlink(missing_ok=True)
            raise OSError("The captions couldn't be embedded: " + (done.stderr.strip().splitlines() or ["FFmpeg failed"])[-1])
    os.replace(part, final)
    return len(tracks)


def subtitle_files(project, final: Path, ext: str = ".srt") -> list[tuple[str, Path]]:
    """(track id, file) per subtitle track with captions: "<name>.srt" for the first, "<name> - ST2.srt" ... after
    (players and YouTube pick up an .srt / .vtt named like the video). A track with a language is "<name>.<code>.srt"
    (the form players and YouTube read the language from); a second track with the same language adds its name."""
    from . import subtitles
    out, taken = [], set()
    for t in subtitles.tracks(project):
        if t.clips:
            code = subtitles.language(t)
            if code and code not in taken:
                name = f"{final.stem}.{code}{ext}"
            elif code:
                name = f"{final.stem} - {t.name}.{code}{ext}"
            else:
                name = final.stem + ext if not out else f"{final.stem} - {t.name}{ext}"
            taken.add(code)
            out.append((t.id, final.with_name(name)))
    return out


def chapters_file(final: Path) -> Path:
    """Where DELIVER writes the YouTube chapters for a render: beside it, "<name> - chapters.txt"."""
    return final.with_name(final.stem + " - chapters.txt")


def _settle_sequence(s: Settings, part: Path, final: Path, frames: int):
    """Move a finished sequence's pictures from "<name>.part" into "<name>" (same names replaced, other files in that
    folder left alone, as Resolve does), then remove the empty part folder."""
    made = sorted(part.glob(f"{s.name}_*{FORMATS[s.format][1]}"))
    if len(made) != frames or any(f.stat().st_size == 0 for f in made):
        raise OSError(f"FFmpeg wrote {len(made)} of {frames} pictures")
    final.mkdir(parents=True, exist_ok=True)
    for f in made:
        os.replace(f, final / f.name)
    shutil.rmtree(part, ignore_errors=True)


def render(job: Job, stop: threading.Event | None = None, progress=None):
    """Render one job here and now (the queue calls it on its thread). Sets the job's state."""
    s = job.settings
    project = Project.from_dict(job.project)
    w, h = output_size(s, project)
    encoder = None
    if s.video is not None:
        soft, hard = VIDEO[s.video][1], VIDEO[s.video][2]
        encoder = soft
        if s.hardware and hard:
            if hardware_works(hard):
                encoder = hard
            else:
                job.note = "Software encoder: this PC has no NVENC."
    two_pass = s.two_pass and can_two_pass(s)
    if two_pass and encoder != VIDEO[s.video][1]:     # NVENC has no stats file to share: the software encoder
        encoder = VIDEO[s.video][1]
        job.note = "Two passes: the software encoder."
    job.encoder = encoder or "audio"
    if s.sequence:
        job.encoder = SEQUENCES[s.format]
    final = s.path
    part = final.with_name(final.stem + ".part" + final.suffix)
    if s.sequence:                                    # pictures into "<name>.part/", moved into "<name>/" when done
        part = final.with_name(final.name + ".part")
        shutil.rmtree(part, ignore_errors=True)
        part.mkdir(parents=True)
    eng = mlt.Engine(w, h, project.fps)
    eng.hwaccel = job.hwaccel or None
    tl = None
    job.state, job.started, job.done = "rendering", time.monotonic(), 0
    try:
        from . import proxies
        used = proxies.chosen(project, "prefer" if s.use_proxies else "originals")
        if used and not s.use_proxies:
            names = ", ".join(project.media[m].name for m in used)
            job.note = (job.note + " " if job.note else "") + f"From proxies (originals offline): {names}."
        if s.loudness in LOUDNESS and s.audio != "none" and not s.sequence:
            from . import audio
            got = audio.measure(project.to_dict(), stop=stop, first=job.first, last=job.last)
            if got is None:
                job.state = "stopped"
                return
            gain, note = loudness_gain(got, s.loudness)
            job.note = (job.note + " " if job.note else "") + note
            job.loudness_gain = gain or 0.0
        def built():
            t = build.Timeline(eng, project, proxies=used, subtitles=s.subtitles == "burn", burnin=s.burnin,
                               output_gain=job.loudness_gain, alpha=alpha_on(s),
                               ungraded=build.ALL if s.flat_pass else (), outputs=not s.no_sizing,
                               surround=SURROUND_EXPRS if s.audio != "none" and s.audio_channels == 6 else "")
            t.producer.set_range(job.first, job.last)
            if hdr_on(s):                     # Rec.709 -> Rec.2020 PQ / HLG after everything else (hdr.py)
                from . import grade as _grade, hdr
                t.producer.attach(eng.filter("avfilter.lut3d", **{"av.file": hdr.lut_file(s.hdr, _grade.lut_folder()),
                                                                    "av.interp": "tetrahedral"}))
            return t

        tl = built()

        passes = {"first": 0}                         # frames counted before this pass (the bar runs once over both)

        def step(done, total):
            job.done = (passes["first"] + done) // (2 if two_pass else 1)
            if progress:
                progress(job)

        target = part / f"{s.name}_%0{DIGITS}d{FORMATS[s.format][1]}" if s.sequence else part
        props = dict(consumer_props(s, encoder, h), **timecode_props(s, project, job.first))
        stats = None
        if two_pass:                                  # pass 1: picture only, into a throwaway file
            stats = Path(tempfile.mkdtemp(prefix="pr7ve-pass-"))
            first = dict(props, an=1, acodec=None, **{"pass": 1, "passlogfile": str(stats / "x264")})
            measured = tl.producer.render(str(stats / ("pass1" + final.suffix)), progress=step, stop=stop, **first)
            if not measured or not (stats / "x264").exists():
                shutil.rmtree(stats, ignore_errors=True)
                if not measured:
                    job.state = "stopped"
                    return
                raise OSError("The first pass wrote no statistics.")
            passes["first"] = job.frames
            tl.close()
            for src in tl.sources.values():
                src.close()
            tl = built()
            props = dict(props, **{"pass": 2, "passlogfile": str(stats / "x264")})
        try:
            finished = tl.producer.render(str(target), progress=step, stop=stop, **props)
        finally:
            if stats is not None:
                shutil.rmtree(stats, ignore_errors=True)
        def nothing_written():
            if s.sequence:
                return not any(part.iterdir())
            return not part.exists() or part.stat().st_size == 0

        if finished and nothing_written():
            # now and then (on a busy machine: the full test runs here and on CI's Linux runner) the render ends at
            # once with nothing written, pictures or a movie alike; the second try starts from a fresh build (the
            # same producer tried again once hung on CI's Linux runner)
            if not s.sequence and part.exists():
                part.unlink()
            tl.close()
            for src in tl.sources.values():
                src.close()
            tl = built()
            finished = tl.producer.render(str(target), progress=step, stop=stop, **props)
        if not finished:
            job.state = "stopped"
            return
        if s.sequence:
            _settle_sequence(s, part, final, job.frames)
        else:
            if not part.exists() or part.stat().st_size == 0:
                raise OSError("FFmpeg wrote nothing")
            os.replace(part, final)
        if s.chapters and not s.sequence:
            from . import markers
            text = markers.chapters(project, job.first, job.last + 1)
            chapters_file(final).write_text(text, encoding="utf-8", newline="\r\n")
            problems = markers.chapter_problems(project, job.first, job.last + 1)
            if problems:
                job.note = (job.note + " " if job.note else "") + " ".join(problems)
        if s.subtitles == "embed" and not s.sequence:
            embed_captions(project, final, s.format, job.first, job.last + 1)
        if s.subtitles in SUBTITLE_EXTS and not s.sequence:
            from . import subtitles
            for tid, path in subtitle_files(project, final, SUBTITLE_EXTS[s.subtitles]):
                subtitles.write_file(project, tid, path, job.first, job.last + 1)
        job.done, job.state = job.frames, "done"
    except (OSError, mlt.EngineMissing) as e:
        job.state, job.note = "failed", str(e)
    finally:
        job.took = time.monotonic() - job.started
        if tl is not None:
            tl.close()
            for p in tl.sources.values():
                p.close()
        eng.close()
        if job.state != "done" and part.exists():
            try:
                if part.is_dir():
                    shutil.rmtree(part)
                else:
                    part.unlink()
            except OSError:
                pass
        if progress:
            progress(job)


class Queue:
    """Jobs rendered one at a time on a thread. `changed(job)` is called (from that thread) as they go; `sync = True`
    renders inline (tests)."""

    def __init__(self):
        self.jobs: list[Job] = []
        self.sync = False
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.current: Job | None = None
        self.hwaccel = ""                 # the window's hardware decoder: given to each job added

    def changed(self, job: Job):          # the window points this at its repaint
        pass

    def add(self, job: Job):
        job.hwaccel = job.hwaccel or self.hwaccel
        self.jobs.append(job)
        self.changed(job)

    def remove(self, job: Job):
        if job is not self.current:
            self.jobs.remove(job)
            self.changed(job)

    def clear_done(self):
        self.jobs = [j for j in self.jobs if j.state not in ("done", "failed", "stopped") or j is self.current]
        self.changed(None)

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive() or (self.sync and self.current is not None)

    def waiting(self) -> list[Job]:
        return [j for j in self.jobs if j.state == "waiting"]

    def start(self, retry: bool = True):
        """Render every waiting job (stopped / failed ones again too, as Resolve's Render All; `retry` False leaves
        them: a Quick Export starts only what's waiting)."""
        for j in self.jobs:
            if retry and j.state in ("stopped", "failed"):
                j.state, j.note, j.done = "waiting", "", 0
        if self.running:
            return
        self._stop.clear()
        if self.sync:
            self._run()
        else:
            self._thread = threading.Thread(target=self._run, name="pr7ve-render", daemon=True)
            self._thread.start()

    def _run(self):
        while not self._stop.is_set():
            todo = self.waiting()
            if not todo:
                break
            self.current = todo[0]
            render(self.current, self._stop, self.changed)
            self.current = None
        self.current = None
        self.changed(None)

    def stop(self):
        """Stop the job being rendered (its half-written file goes); the rest wait."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
            self._thread = None


if __name__ == "__main__":            # probe_command's process: exit 0 when the encoder works
    sys.exit(0 if len(sys.argv) > 1 and try_encoder(sys.argv[1]) else 1)
