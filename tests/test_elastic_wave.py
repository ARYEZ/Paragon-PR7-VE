"""Fairlight's Elastic Wave (Timeline > Elastic Wave): a click recorded 1.0 s into a sound file is moved to 1.6 s
inside its clip on the timeline. The clip keeps its start and end, the click is heard at 1.6 s in the real render (a
tone keeps its pitch through the stretch), and Reset plays the recording again."""
import wave

import numpy as np
import pytest

from pr7ve import build, elastic, mlt
from pr7ve.project import EditError, Project
from test_window import win  # noqa: F401  (the window fixture)

RATE = 48000


@pytest.fixture(scope="module")
def click(tmp_path_factory):
    """Three seconds of a quiet tone with a loud click at exactly 1.0 s."""
    path = tmp_path_factory.mktemp("elastic") / "click.wav"
    n = 3 * RATE
    x = 0.02 * np.sin(2 * np.pi * 220 * np.arange(n) / RATE)
    x[RATE:RATE + 480] = 0.9
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((x * 32767).astype(np.int16).tobytes())
    return path


def project(click):
    eng = mlt.Engine(320, 180, (25, 1))
    p = Project(320, 180)
    m = p.add_media(str(click), build.probe(eng, str(click)))
    a1 = p.audio_tracks()[0]
    p.place(m.id, None, a1.id, 0, 0, 74)
    return eng, p, a1.clips[0]


def loudest(eng, p) -> float:
    """When the click is heard in the timeline's render, in seconds."""
    tl = build.Timeline(eng, p)
    x = np.concatenate([np.frombuffer(tl.producer.sound(k).s16, np.int16).reshape(-1, 2)[:, 0]
                        for k in range(p.length)])
    return float(np.argmax(np.abs(x.astype(int)))) / RATE


def warp(eng, p, c, at, to, folder):
    """What the window does, inline: render from the original sound with the new anchor and swap it in."""
    from pr7ve import denoise
    marks = elastic.add_anchor(c, p.rate, at - c.start, to - c.start)
    mid, first, last = elastic.original(p, c)
    x = denoise.read(eng, p.media[mid].path, first, last)
    out = denoise.write_wav(folder / f"elastic{len(marks)}.wav", elastic.render(x, [tuple(m) for m in marks]))
    info = build.probe(eng, str(out))
    elastic.apply(p, c.id, p.add_media(str(out), info).id, info["frames"], marks)
    return p.find(c.id)[1]


def tone_pitch(x) -> float:
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    return float(np.argmax(spec)) * RATE / len(x)


def test_stretch_keeps_length_and_pitch():
    t = np.arange(RATE) / RATE
    x = (0.5 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)[:, None]
    for length in (RATE // 2, RATE * 2):
        y = elastic.stretch(x, length)
        assert y.shape == (length, 1)
        assert tone_pitch(y[2000:-2000, 0]) == pytest.approx(440, abs=4)       # the same note, not an octave off
        assert 0.3 < np.abs(y[2000:-2000]).max() < 0.6


def test_a_moment_moves_and_the_ends_stay(click, tmp_path):
    eng, p, c = project(click)
    assert loudest(eng, p) == pytest.approx(1.0, abs=0.02)
    c = warp(eng, p, c, 25, 40, tmp_path)                              # 1.0 s -> 1.6 s
    assert (c.start, c.end) == (0, 75) and len(c.props["elastic"]) == 1
    assert loudest(eng, p) == pytest.approx(1.6, abs=0.03)            # on time: no Rubber Band delay
    c = warp(eng, p, c, 40, 30, tmp_path)                              # warped again: 1.6 s -> 1.2 s
    assert len(c.props["elastic"]) == 1 and loudest(eng, p) == pytest.approx(1.2, abs=0.03)
    assert elastic.reset(p, c.id) and not p.find(c.id)[1].props.get("elastic")
    assert p.find(c.id)[1].media == "m1" and loudest(eng, p) == pytest.approx(1.0, abs=0.02)
    with pytest.raises(EditError):
        elastic.add_anchor(p.find(c.id)[1], p.rate, 25, 80)            # past the clip's end


def test_only_audio_clips_stretch(click):
    _eng, p, c = project(click)
    v = p.add_track("video")
    with pytest.raises(EditError):
        elastic.clip_at(p, 90)
    assert elastic.clip_at(p, 30) == c.id
    c.props["retime"] = ((0, 50.0, 0.0),)
    with pytest.raises(EditError):
        elastic.audio_clip(p, c.id)
    assert v.kind == "video"


def test_the_window_moves_in_to_the_playhead(win, click):  # noqa: F811
    win.sync = True                                                  # the render job inline
    win.import_media([str(click)])
    win.append_media("m1")
    a = win.project.audio_tracks()[0].clips[0]
    win.marks[:] = [25, None]
    win.seek(40)
    win.elastic_wave()
    c = win.project.find(a.id)[1]
    assert c.props["elastic"] and (c.start, c.end) == (a.start, a.end) and c.media != "m1"
    win.reset_elastic_wave()
    assert win.project.find(a.id)[1].media == "m1"
    win.undo()
    assert win.project.find(a.id)[1].props.get("elastic")

