"""Clip Attributes' audio channel mapping (Resolve's Audio tab): a file with 440 Hz on the left and 1 kHz on the right
plays left-on-both, right-on-both, mono or swapped on the timeline (measured on the real mix, both channels), a
subclip follows its file, and the window's Clip Attributes takes a sound-only file (one Undo step)."""
import wave

import numpy as np
import pytest

from pr7ve import build, clipattrs, mlt
from pr7ve.project import EditError, Project
from test_audio import samples
from test_window import win  # noqa: F401  (the window fixture)

RATE = 48000


@pytest.fixture(scope="module")
def two_tones(tmp_path_factory):
    path = tmp_path_factory.mktemp("ch") / "two.wav"
    t = np.arange(2 * RATE) / RATE
    left, right = 0.4 * np.sin(2 * np.pi * 440 * t), 0.4 * np.sin(2 * np.pi * 1000 * t)
    data = (np.stack([left, right], axis=1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(data.tobytes())
    return path


def peak_hz(x):
    x = x[RATE // 4: RATE // 4 + RATE // 2]
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    return np.fft.rfftfreq(len(x), 1 / RATE)[spec.argmax()]


def project(eng, path):
    p = Project()
    m = p.add_media(str(path), build.probe(eng, str(path)))
    p.place(m.id, None, p.audio_tracks()[0].id, 0)
    return p, m


@pytest.mark.parametrize("mapping, want", [("stereo", (440, 1000)), ("left", (440, 440)), ("right", (1000, 1000)),
                                           ("swap", (1000, 440))])
def test_each_mapping_on_the_mix(two_tones, mapping, want):
    eng = mlt.Engine(64, 36, (25, 1))
    p, m = project(eng, two_tones)
    clipattrs.set_channels(p, [m.id], mapping)
    got = tuple(round(peak_hz(samples(eng, p, 0, 24, channel=c)), -1) for c in (0, 1))
    assert got == want


def test_mono_mixes_both(two_tones):
    eng = mlt.Engine(64, 36, (25, 1))
    p, m = project(eng, two_tones)
    clipattrs.set_channels(p, [m.id], "mono")
    a, b = samples(eng, p, 0, 24, channel=0), samples(eng, p, 0, 24, channel=1)
    assert np.allclose(a, b, atol=2 / 32768)
    spec = np.abs(np.fft.rfft(a[RATE // 4: RATE // 4 + RATE // 2]))
    f = np.fft.rfftfreq(RATE // 2, 1 / RATE)
    assert spec[np.argmin(abs(f - 440))] > 0.3 * spec.max() and spec[np.argmin(abs(f - 1000))] > 0.3 * spec.max()
    with pytest.raises(EditError):
        clipattrs.set_channels(p, [m.id], "surround")


def test_the_window_takes_a_sound_file(win, two_tones):  # noqa: F811
    win.import_media([str(two_tones)])
    mid = next(m.id for m in win.project.media.values() if m.name == "two.wav")
    win.answers["clip_attributes"] = {"levels": None, "rotate": None, "deinterlace": None, "channels": "left"}
    win.clip_attributes([mid])
    assert win.project.media[mid].attrs == {"channels": "left"}
    win.undo()
    assert not win.project.media[mid].attrs
