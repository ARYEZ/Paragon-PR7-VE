"""Clip Attributes > Audio channels: a microphone recorded on one side, put on both (or swapped, or mixed)."""
import wave

import numpy as np
import pytest

from pr7ve import build, edits, mlt
from pr7ve.project import CHANNELS, Project

RATE = 48000


def left_only(path):
    """A 1 kHz tone at half scale on the left, silence on the right."""
    n = RATE * 2
    left = 0.5 * np.sin(2 * np.pi * 1000 * np.arange(n) / RATE)
    data = (np.stack([left, np.zeros(n)], 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(data.tobytes())
    return path


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(320, 180, (25, 1))
    yield e
    e.close()


def peaks(eng, p):
    tl = build.Timeline(eng, p)
    out = []
    for k in range(5, 30):
        s = tl.producer.sound(k)
        out.append(np.frombuffer(s.s16, np.int16).reshape(-1, s.channels))
    y = np.concatenate(out) / 32768
    return float(np.abs(y[:, 0]).max()), float(np.abs(y[:, 1]).max())


def project(tmp_path, eng, mode):
    p = Project(320, 180)
    path = left_only(tmp_path / "lav.wav")
    m = p.add_media(path, build.probe(eng, path))
    p.place(m.id, None, "a1", 0, 0, 49)
    clip = p.audio_tracks()[0].clips[0]
    if mode:
        p.set_props([clip.id], channels=mode)
    return p


@pytest.mark.parametrize("mode, left, right", [
    ("", 0.5, 0.0), ("left", 0.5, 0.5), ("right", 0.0, 0.0), ("swap", 0.0, 0.5), ("mix", 0.5, 0.5)])
def test_each_mode_plays_the_right_sides(tmp_path, eng, mode, left, right):
    l, r = peaks(eng, project(tmp_path, eng, mode))
    assert l == pytest.approx(left, abs=0.02)
    assert r == pytest.approx(right, abs=0.02)


def test_saved_and_pasted(tmp_path, eng):
    p = project(tmp_path, eng, "left")
    q = Project.from_dict(p.to_dict())
    assert q.audio_tracks()[0].clips[0].get("channels") == "left"
    assert "channels" in edits.GROUPS and set(CHANNELS) == {"", "left", "right", "swap", "mix"}


def test_inspector_sets_it_on_the_chosen_clip(tmp_path, qapp):
    from pr7ve.main_window import MainWindow
    win = MainWindow(audio=False)
    win.analyser.sync = True
    win.sync = True
    win.answers["unsaved"] = "discard"
    win.said = []
    win.answers["say"] = lambda kind, text: win.said.append((kind, text))
    try:
        path = left_only(tmp_path / "lav.wav")
        mid = win.import_media([str(path)])[0].id
        win.edit(lambda p: p.place(mid, None, "a1", 0, 0, 49), "Place")
        assert not win.said, win.said
        clip = win.project.audio_tracks()[0].clips[0]
        win.tl.selected = {clip.id}
        win.set_channels("left")
        assert win.project.audio_tracks()[0].clips[0].get("channels") == "left"
        win.inspector.channel_mode.setCurrentIndex(win.inspector.channel_mode.findData("swap"))   # the combo too
        assert win.project.audio_tracks()[0].clips[0].get("channels") == "swap"
        win.undo()
        win.undo()
        assert not win.project.audio_tracks()[0].clips[0].get("channels")
    finally:
        win.player.stop()
        win.close()
