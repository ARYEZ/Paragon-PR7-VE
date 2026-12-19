"""Resolve 19's IntelliTrack panning (0.303.0): a clip's sound follows its picture across the frame (or its tracked
power window). The sound's left / right levels are read back from real renders through the engine."""
import numpy as np
import pytest

from pr7ve import build, keys, mlt, nodes, panfollow
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError, Project
from pr7ve.sample import write

SW, SH, FRAMES = 320, 180, 50


@pytest.fixture(scope="module")
def take(tmp_path_factory):
    d = tmp_path_factory.mktemp("panfollow")
    write(d / "take.mp4", [("#806040", FRAMES)], 440)
    return d / "take.mp4"


def project(take):
    eng = mlt.Engine(SW, SH, (25, 1))
    p = Project(SW, SH)
    m = p.add_media(str(take), build.probe(eng, str(take)))
    eng.close()
    v, a = p.place(m.id, "v1", "a1", 0, 0, FRAMES - 1)
    return p, v, a


def sides(p, frame):
    """(left, right) RMS of the timeline's sound at a frame."""
    eng = mlt.Engine(SW, SH, (25, 1))
    try:
        tl = build.Timeline(eng, p)
        tl.producer.sound(max(0, frame - 2))                  # a seek starts filters from rest
        tl.producer.sound(max(0, frame - 1))
        s = np.frombuffer(tl.producer.sound(frame).s16, np.int16).reshape(-1, 2).astype(float)
        tl.close()
        return tuple(np.sqrt((s ** 2).mean(0)))
    finally:
        eng.close()


def test_moving_picture_pans_its_sound(take):
    p, v, a = project(take)
    keys.put(v, "x", 0, -SW / 2)                                 # from the left edge ...
    keys.put(v, "x", FRAMES - 1, SW / 2)                         # ... to the right
    assert panfollow.apply(p, v.id) == [a.id]
    pan = keys.of(a, "pan")
    assert pan[0][1] == -1.0 and pan[-1][1] == 1.0 and len(pan) == 2   # a straight move: two keys
    l0, r0 = sides(p, 2)
    l1, r1 = sides(p, FRAMES - 3)
    assert l0 > 3 * r0 and r1 > 3 * l1


def test_width_and_a_still_picture(take):
    p, v, a = project(take)
    keys.put(v, "x", 0, -SW / 2)
    keys.put(v, "x", FRAMES - 1, SW / 2)
    panfollow.apply(p, v.id, 50)
    assert keys.of(a, "pan")[0][1] == -0.5
    p, v, a = project(take)
    v.props["x"] = SW / 4                                        # halfway to the right, never moving
    panfollow.apply(p, v.id)
    assert not keys.of(a, "pan") and a.props["pan"] == 0.5


def test_a_tracked_window_leads(take):
    p, v, a = project(take)
    v.props["window"] = dict(nodes.WINDOW, x=0.5, track=((0, -0.4, 0.0), (FRAMES - 1, 0.4, 0.0)))
    panfollow.apply(p, v.id)
    pan = keys.of(a, "pan")
    assert abs(pan[0][1] + 0.8) < 0.02 and abs(pan[-1][1] - 0.8) < 0.02


def test_refusals(take):
    p, v, a = project(take)
    with pytest.raises(EditError):
        panfollow.apply(p, a.id)
    p.find(a.id)[0].clips.remove(a)
    with pytest.raises(EditError):
        panfollow.apply(p, v.id)


def test_window_action(qapp, take):
    w = MainWindow(audio=False)
    w.sync = True
    w.analyser.sync = True
    w.answers["unsaved"] = "discard"
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    try:
        w.import_media([str(take)])
        w.append_media("m1")
        v = w.project.video_tracks()[0].clips[0]
        half = w.project.width / 2                              # the window's project is wider than SW
        w.edit(lambda q: (keys.put(q.find(v.id)[1], "x", 0, -half),
                          keys.put(q.find(v.id)[1], "x", FRAMES - 1, half)), "Move")
        w.tl.selected = {v.id}
        w.answers["pan_follow"] = lambda width: 100.0
        w.acts["panfollow"].trigger()
        a = w.project.audio_tracks()[0].clips[0]
        assert keys.of(a, "pan")[0][1] == -1.0
        w.undo()
        assert not keys.of(w.project.audio_tracks()[0].clips[0], "pan")
    finally:
        w.close()
