"""Fairlight's transient detection (Timeline > Detect Transients): hits at known times in a real WAV are found to the
frame, quiet noise and a steady tone are not, the clip gets orange "Transient" markers that Shift+Down walks through,
and running it again replaces them (one Undo step)."""
import wave

import numpy as np
import pytest

from pr7ve import clipmarkers, transients
from test_window import win  # noqa: F401  (the window fixture)

RATE = 48000
HITS = (0.5, 1.2, 2.04)            # seconds


def signal():
    n = 3 * RATE
    rng = np.random.default_rng(3)
    x = 0.003 * rng.standard_normal(n) + 0.05 * np.sin(2 * np.pi * 220 * np.arange(n) / RATE)   # noise and a hum
    for h in HITS:
        k = int(h * RATE)
        decay = np.exp(-np.arange(4800) / 900)
        x[k:k + 4800] += 0.7 * decay * np.sin(2 * np.pi * 1500 * np.arange(4800) / RATE)
    return x.astype(np.float32)


def test_onsets_are_found_to_the_frame():
    got = transients.frames(signal(), 25)
    assert got == [int(h * 25) for h in HITS]             # 12, 30, 51
    assert transients.frames(signal()[: int(0.45 * RATE)], 25) == []            # hum and noise alone: nothing


@pytest.fixture
def hits(tmp_path):
    path = tmp_path / "hits.wav"
    x = signal()
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((x * 32767).astype(np.int16).tobytes())
    return path


def test_the_window_marks_and_walks_them(win, hits):  # noqa: F811
    win.sync = True
    win.import_media([str(hits)])
    win.append_media("m1")
    c = win.project.audio_tracks()[0].clips[0]
    win.tl.selected = {c.id}
    win.detect_transients()
    c = win.project.find(c.id)[1]
    marks = [m for m in clipmarkers.of(c) if m["name"] == "Transient"]
    assert [m["frame"] for m in marks] == [12, 30, 51] and {m["color"] for m in marks} == {"orange"}
    assert clipmarkers.all_frames(win.project) == [12, 30, 51]
    win.detect_transients()                                    # again: replaced, not doubled
    assert len(clipmarkers.of(win.project.find(c.id)[1])) == 3
    win.undo()
    win.undo()
    assert clipmarkers.of(win.project.find(c.id)[1]) == []
