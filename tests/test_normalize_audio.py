"""Normalize Audio Levels (sample peak) on real sound: the clip's peak is measured from the part it shows, its volume set
so the timeline then plays that peak at the target (read back from the built timeline); relative mode gives every clip
one gain; volume points keep their shape; silent clips and the volume's limits are handled."""
import math

import numpy as np
import pytest

from pr7ve import audio, build, mlt, sample
from pr7ve.main_window import MainWindow
from pr7ve.project import Project

from conftest import FPS, H, W


@pytest.fixture(scope="module")
def tone(tmp_path_factory):
    path = tmp_path_factory.mktemp("tone") / "tone.mp4"
    sample.write(path, [("#ff0000", 50)], 440)
    return path


def played_peak_db(eng, p, first, last):
    tl = build.Timeline(eng, p)
    top = 0
    for k in range(first, last + 1):
        s = tl.producer.sound(k)
        top = max(top, int(np.abs(np.frombuffer(s.s16, np.int16)).max()))
    tl.close()
    return audio.db(top / 32768)


def test_gains():
    peaks = {"a": -3.0, "b": -20.0, "c": -math.inf}
    assert audio.normalize_gains(peaks, -9.0) == {"a": -6.0, "b": 11.0}        # silent "c" left out
    assert audio.normalize_gains(peaks, -9.0, "relative") == {"a": -6.0, "b": -6.0}
    assert audio.normalize_gains({"a": -80.0}, -9.0) == {"a": 12.0}             # held at the volume's top
    assert audio.normalize_gains({}, -9.0) == {}


def test_points_keep_their_shape():
    p = Project(W, H, FPS)
    clip = type("C", (), {"get": lambda self, k: {"volume": 0.0, "points": ((0, -6.0), (10, 0.0))}.get(k)})()
    out = audio.normalized(clip, -3.0, at=10)                                   # the peak is where the line is 0
    assert out == {"volume": -3.0, "points": ((0, -9.0), (10, -3.0))}
    assert p is not None


def test_the_timeline_plays_the_peak_at_the_target(eng, tone):
    p = Project(W, H, FPS)
    mid = p.add_media(str(tone), build.probe(eng, str(tone))).id
    video, sound = p.place(mid, "v1", "a1", 0, src_in=5, src_out=44)
    small = mlt.Engine(64, 36, FPS)
    try:
        peak, at = audio.peak_db(small, str(tone), 5, 44)
    finally:
        small.close()
    # AAC decodes a hair past full scale (Windows' FFmpeg: +0.05 dB on this tone): that's what MEASURE_HEADROOM is for,
    # so the measured peak may sit just above 0 dBFS; the check that matters is the played peak below
    assert -30 < peak < 3 and 0 <= at < 40
    gains = audio.normalize_gains({sound.id: peak}, -9.0)
    p.set_props([sound.id], **audio.normalized(p.find(sound.id)[1], gains[sound.id], at))
    assert abs(played_peak_db(eng, p, 0, 39) - -9.0) < 0.3


def test_window_normalize_is_one_undo_step(qapp, tone):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    try:
        w.import_media([str(tone)])
        w.append_media("m1")
        sound = w.project.track("a1").clips[0]
        w.tl.selected = {w.project.track("v1").clips[0].id}               # the picture: its linked sound is used
        asked = []
        w.answers["normalize_audio"] = lambda n: (asked.append(n), {"target": -6.0, "mode": "independent"})[1]
        w.acts["normalizeaudio"].trigger()
        assert asked == [1]
        assert abs(played_peak_db(w.engine, w.project, 0, 49) - -6.0) < 0.3
        assert w.said[-1] == ("info", "Normalized 1 clip to -6 dBFS.")
        w.undo()
        assert w.project.find(sound.id)[1].get("volume") == 0.0
        w.tl.selected = set()
        w.normalize_audio()
        assert "Choose the audio clips" in w.said[-1][1]
    finally:
        w.player.stop()
        w.close()
