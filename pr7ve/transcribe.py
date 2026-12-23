"""Speech to text (Resolve 18.5's Audio Transcription and Timeline > Create Subtitles from Audio), no Qt.

The speech model is OpenAI's Whisper run by faster-whisper (CTranslate2): on the NVIDIA card when CUDA works there,
else on the processor. Models aren't shipped (tiny is 75 MB, large 3 GB): `load` downloads the chosen one into
<data>/Whisper the first time (`model_folder`; PR7VE_WHISPER overrides) and uses it from there afterwards.

`read_sound` gives what Whisper wants: 16 kHz mono float samples, read through MLT (a clip's file, or the timeline
as it plays: mutes, levels and fades included). `transcribe` returns `Segment`s with word times; `captions` cuts
them into subtitle cues the way Resolve's dialog does (characters per line, lines per caption, a gap between
captions). The backend is injectable (`backend=`), so tests run without a model.
"""
from __future__ import annotations

import array
import os
import threading
from dataclasses import dataclass, field
from pathlib import Path

RATE = 16000
MODELS = {                              # name -> (what the menu says, rough download size)
    "tiny": ("Tiny (fastest)", "75 MB"),
    "base": ("Base", "145 MB"),
    "small": ("Small", "480 MB"),
    "medium": ("Medium", "1.5 GB"),
    "large-v3": ("Large (best)", "3 GB"),
}
DEFAULT_MODEL = "small"
LANGUAGES = {"auto": "Auto", "en": "English", "es": "Spanish", "fr": "French", "de": "German", "it": "Italian",
             "pt": "Portuguese", "nl": "Dutch", "pl": "Polish", "ru": "Russian", "ja": "Japanese", "zh": "Chinese",
             "ko": "Korean", "ar": "Arabic", "hi": "Hindi", "tr": "Turkish", "sv": "Swedish"}
CHARS = 42                              # Resolve's default characters per line
LINES = 1                               # and lines per caption ("Single line")
GAP = 0.0                               # seconds kept free between captions (Resolve: "Gap between subtitles")
MIN_CAPTION = 0.7                       # seconds: a short caption is shown at least this long (if room)


class TranscribeError(RuntimeError):
    pass


@dataclass
class Word:
    start: float
    end: float
    text: str


@dataclass
class Segment:
    start: float
    end: float
    text: str
    words: list[Word] = field(default_factory=list)


def model_folder() -> Path:
    env = os.environ.get("PR7VE_WHISPER")
    if env:
        return Path(env)
    base = os.environ.get("PR7VE_DATA") or os.path.join(os.environ.get("APPDATA") or Path.home() / ".config",
                                                       "Paragon", "PR7-VE")
    return Path(base) / "Whisper"


def available() -> bool:
    """Is the speech engine in this build?"""
    try:
        import faster_whisper  # noqa: F401
        return True
    except Exception:  # noqa: BLE001 - a missing or broken engine just means "not here"
        return False


def downloaded(model: str) -> bool:
    """Has `model` been downloaded already (no wait for a download)?"""
    root = model_folder()
    return any(root.glob(f"models--Systran--faster-whisper-{model}/snapshots/*/model.bin"))


# ------------------------------------------------------------------------------------------------ the sound
def read_sound(producer, first: int, last: int, progress=None, stop: threading.Event | None = None):
    """Frames first..last of `producer` as 16 kHz mono float32 samples (numpy), None when stopped."""
    import numpy as np
    out = array.array("h")
    n = last - first + 1
    for i, k in enumerate(range(first, last + 1)):
        if stop is not None and stop.is_set():
            return None
        snd = producer.sound(k, frequency=RATE, channels=1)
        out.frombytes(snd.s16)
        if progress is not None and i % 50 == 0:
            progress(i, n)
    return np.frombuffer(out, dtype=np.int16).astype(np.float32) / 32768.0


# ------------------------------------------------------------------------------------------------ the model
_MODELS: dict = {}
_LOCK = threading.Lock()


def load(model: str = DEFAULT_MODEL):
    """The faster-whisper model (downloaded the first time), on the NVIDIA card when CUDA works, else the
    processor. Kept for the rest of the run."""
    if model not in MODELS:
        raise TranscribeError(f"Unknown model {model}")
    with _LOCK:
        if model in _MODELS:
            return _MODELS[model]
        try:
            from faster_whisper import WhisperModel
        except Exception as e:  # noqa: BLE001
            raise TranscribeError("The speech engine isn't in this build of PR7-VE.") from e
        folder = model_folder()
        folder.mkdir(parents=True, exist_ok=True)
        last = None
        for device, kind in (("cuda", "float16"), ("cpu", "int8")):
            try:
                m = WhisperModel(model, device=device, compute_type=kind, download_root=str(folder))
                m.pr7ve_device = device
                _MODELS[model] = m
                return m
            except Exception as e:  # noqa: BLE001 - no card / no CUDA libraries: the processor
                last = e
        raise TranscribeError(f"The speech model couldn't be loaded: {last}")


def device_of(model) -> str:
    return getattr(model, "pr7ve_device", "cpu")


def transcribe(samples, model: str = DEFAULT_MODEL, language: str = "auto", progress=None,
               stop: threading.Event | None = None, backend=None) -> list[Segment] | None:
    """Whisper over `samples` (16 kHz mono): segments with word times in seconds from the first sample. `backend`
    stands in for the model (tests): an object with faster-whisper's `transcribe(samples, **options)` ->
    (segments, info). None when stopped."""
    m = backend if backend is not None else load(model)
    total = len(samples) / RATE
    segments, _info = m.transcribe(samples, language=None if language == "auto" else language,
                                   word_timestamps=True, vad_filter=True, beam_size=5,
                                   condition_on_previous_text=False)
    out = []
    for s in segments:                  # a generator: the work happens as it's read
        if stop is not None and stop.is_set():
            return None
        words = [Word(float(w.start), float(w.end), str(w.word)) for w in (getattr(s, "words", None) or [])]
        out.append(Segment(float(s.start), float(s.end), str(s.text).strip(), words))
        if progress is not None and total > 0:
            progress(int(min(s.end, total) * 1000), int(total * 1000))
    return out


# ------------------------------------------------------------------------------------------------ captions
def _words_of(segments: list[Segment]) -> list[Word]:
    """Every word with its time; a segment without word times shares its own time between its words."""
    out = []
    for s in segments:
        if s.words:
            out += [Word(w.start, w.end, w.text.strip()) for w in s.words if w.text.strip()]
            continue
        parts = s.text.split()
        step = (s.end - s.start) / max(1, len(parts))
        out += [Word(s.start + i * step, s.start + (i + 1) * step, t) for i, t in enumerate(parts)]
    return out


def _lines(words: list[str], chars: int) -> list[str]:
    lines, line = [], ""
    for w in words:
        if line and len(line) + 1 + len(w) > chars:
            lines.append(line)
            line = w
        else:
            line = f"{line} {w}" if line else w
    if line:
        lines.append(line)
    return lines


def captions(segments: list[Segment], chars: int = CHARS, lines: int = LINES, gap: float = GAP,
             offset: float = 0.0) -> list[tuple[float, float, str]]:
    """Subtitle cues (start, end, text) in seconds + `offset`: words gathered until another would need more than
    `lines` lines of `chars` characters, or a sentence ends, or the speaker pauses past a second; captions never
    overlap and keep `gap` seconds apart."""
    return timed_captions(segments, chars, lines, gap, offset)[0]


def timed_captions(segments: list[Segment], chars: int = CHARS, lines: int = LINES, gap: float = GAP,
                   offset: float = 0.0) -> tuple[list[tuple[float, float, str]], list[list[float]]]:
    """`captions` plus, per cue, when each of its words starts (seconds + `offset`): animated captions light the
    word being spoken (subtitles.import_srt's `word_starts`)."""
    words = _words_of(segments)
    groups: list[list[Word]] = []
    cur: list[Word] = []
    for w in words:
        if cur:
            text = [x.text for x in cur] + [w.text]
            too_long = len(_lines(text, chars)) > lines
            pause = w.start - cur[-1].end > 1.0
            ended = cur[-1].text.endswith((".", "?", "!", "…"))       # a sentence ends its caption
            if too_long or pause or ended:
                groups.append(cur)
                cur = []
        cur.append(w)
    if cur:
        groups.append(cur)
    cues, starts = [], []
    for i, g in enumerate(groups):
        start, end = g[0].start, g[-1].end
        nxt = groups[i + 1][0].start - gap if i + 1 < len(groups) else None
        if end - start < MIN_CAPTION:
            end = start + MIN_CAPTION
        if nxt is not None:
            end = min(end, nxt)
        if end <= start:
            continue
        cues.append((round(start + offset, 3), round(end + offset, 3), "\n".join(_lines([w.text for w in g], chars))))
        starts.append([round(w.start + offset, 3) for w in g])
    return cues, starts


def text_of(segments: list[Segment]) -> str:
    """The transcript as plain text, one segment a line."""
    return "\n".join(s.text for s in segments if s.text)
