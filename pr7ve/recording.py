"""Fairlight's record (no Qt, no MLT): an armed audio track, a microphone's sound written to a WAV take while the
timeline plays, then the take placed on that track where recording started. The window feeds `Writer` from Qt's audio
input; everything here works on plain bytes so the tests can feed it a tone."""
from __future__ import annotations

import os
import wave
from pathlib import Path

import numpy as np

from .project import EditError, Project

RATE = 48000                    # what PR7-VE asks the microphone for (the project's sound rate)
CHANNELS = 2
WIDTH = 2                       # 16-bit samples in the WAV
FORMATS = ("int16", "int32", "float32", "uint8")    # the sample formats Qt's audio input can hand over


def folder(project_path: str | None, chosen: str | None = None) -> Path:
    """Where takes go: the chosen folder (setting record_folder), else "Recordings" beside the project, else
    <data>/Recordings for a project that isn't saved yet."""
    if chosen:
        return Path(chosen)
    if project_path:
        return Path(project_path).parent / "Recordings"
    from .powerbins import data_dir
    return data_dir() / "Recordings"


def take_path(where: Path, track_name: str) -> Path:
    """"<track> Take <n>.wav" with the first n whose file isn't there (never overwrites an earlier take)."""
    safe = "".join(ch if ch.isalnum() or ch in " -_" else "_" for ch in track_name).strip() or "Audio"
    n = 1
    while (where / f"{safe} Take {n}.wav").exists():
        n += 1
    return where / f"{safe} Take {n}.wav"


def to_int16(data: bytes, sample_format: str) -> bytes:
    """Qt's input samples as 16-bit (the device may only offer floats or 32-bit)."""
    if sample_format == "int16":
        return data
    if sample_format == "float32":
        x = np.frombuffer(data[: len(data) // 4 * 4], np.float32)
        return (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()
    if sample_format == "int32":
        return (np.frombuffer(data[: len(data) // 4 * 4], "<i4") >> 16).astype("<i2").tobytes()
    if sample_format == "uint8":
        return ((np.frombuffer(data, np.uint8).astype(np.int16) - 128) << 8).astype("<i2").tobytes()
    raise ValueError(sample_format)


class Writer:
    """A WAV take written as it arrives to "<name>.part" and moved into place by `close` (os.replace, as every file
    PR7-VE writes). Only whole sample frames are written; a part frame waits for the next chunk."""

    def __init__(self, path: Path, rate: int = RATE, channels: int = CHANNELS):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.part = self.path.with_name(self.path.name + ".part")
        self.rate, self.channels = rate, channels
        self._file = open(self.part, "wb")
        self._wav = wave.open(self._file, "wb")
        self._wav.setnchannels(channels)
        self._wav.setsampwidth(WIDTH)
        self._wav.setframerate(rate)
        self._rest = b""
        self.frames = 0

    def write(self, data: bytes):
        data = self._rest + data
        step = WIDTH * self.channels
        whole = len(data) // step * step
        self._rest = data[whole:]
        if whole:
            self._wav.writeframes(data[:whole])
            self.frames += whole // step

    def seconds(self) -> float:
        return self.frames / self.rate

    def close(self) -> Path | None:
        """The finished take, or None when nothing was recorded (the part file is removed)."""
        self._wav.close()
        self._file.close()
        if self.frames == 0:
            self.part.unlink(missing_ok=True)
            return None
        os.replace(self.part, self.path)
        return self.path


def check(p: Project, track_id: str | None):
    """The armed track must be an unlocked audio track of the open timeline."""
    if not track_id:
        raise EditError("Arm an audio track first: right-click its name and choose Arm for Recording.")
    t = next((x for x in p.tracks if x.id == track_id), None)
    if t is None or t.kind != "audio":
        raise EditError("The armed track isn't an audio track of this timeline.")
    if t.locked:
        raise EditError(f"{t.name} is locked.")
    return t


def punch(marks) -> tuple[int, int] | None:
    """Fairlight's punch-in: the timeline's In and Out, when both are set (In first), are where a take starts and
    stops; None records from the playhead until stopped."""
    a, b = (tuple(marks) + (None, None))[:2]
    if a is None or b is None or b < a:
        return None
    return int(a), int(b)


def place(p: Project, track_id: str, frame: int, media_id: str, out: int | None = None):
    """The take on the armed track from where recording started (an overwrite edit, as Fairlight records); `out` =
    the last timeline frame it may cover (a punch-in's Out), the rest of the take left off."""
    check(p, track_id)
    m = p.media[media_id]
    last = m.frames - 1 if out is None else min(m.frames - 1, out - max(0, frame))
    if last < 0:
        raise EditError("The take ends before the punch-in's In")
    return p.place(media_id, None, track_id, max(0, frame), 0, last)
