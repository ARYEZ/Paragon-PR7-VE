"""Remove Silence on real media: a recording that speaks (a tone) at frames 0-9, 30-39 and 45-54 has a 20-frame pause
and a 5-frame one. With a 12-frame shortest pause and 2 frames kept each side, frames 12..27 go from picture and sound
alike, the short pause stays, and what's left plays the same sound at the new places."""
import numpy as np
import pytest

from pr7ve import build, sample, silence
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError, Project

from conftest import FPS, H, W


@pytest.fixture(scope="module")
def talk(tmp_path_factory):
    path = tmp_path_factory.mktemp("talk") / "talk.mp4"
    sample.write(path, [("#ff0000", 60)], 440, beeps=[(0, 10), (30, 10), (45, 10)])
    return path


def setup(eng, talk):
    p = Project(W, H, FPS)
    m = p.add_media(str(talk), build.probe(eng, str(talk)))
    video, sound = p.place(m.id, "v1", "a1", 0)[:2]
    return p, m, video, sound, {m.id: build.envelope(eng, m.path)}


def loud(eng, p, frames):
    tl = build.Timeline(eng, p)
    out = [int(np.abs(np.frombuffer(tl.producer.sound(k).s16, np.int16)).max()) > 2000 for k in frames]
    tl.close()
    return out


def test_the_long_pause_goes_from_picture_and_sound(eng, talk):
    p, m, video, sound, envs = setup(eng, talk)
    cut = silence.spans(p, [video.id], envs, -40, 12, 2)
    assert len(cut) == 1                                           # the 5-frame pause is too short to count
    a, b = cut[0]
    assert 12 <= a <= 13 and b == 28                               # the encoder's sound runs a frame past a word
    n = b - a
    assert silence.remove(p, [video.id], cut) == n
    assert p.length == 60 - n
    v = [(c.start, c.src_in, c.src_out) for c in p.track("v1").clips]
    s = [(c.start, c.src_in, c.src_out) for c in p.track("a1").clips]
    assert v == s == [(0, 0, a - 1), (a, 28, 59)]                  # picture and sound cut alike: still in step
    heard = loud(eng, p, range(0, 60 - n))
    assert all(heard[:10])                                         # the first words
    assert not any(heard[11:a + 2])                                # what's kept of the pause (2 frames each side)
    assert all(heard[a + 2:a + 12])                                # the next words, n frames earlier
    assert not any(heard[a + 14:a + 17])                           # the short pause, kept


def test_a_pause_counts_only_where_every_chosen_sound_is_quiet(eng, talk):
    p, m, video, sound, envs = setup(eng, talk)
    other = p.add_track("audio")
    q = p.add_media(str(talk), build.probe(eng, str(talk)))
    second = p.place(q.id, None, other.id, 0, src_in=20, src_out=59)[0]   # speaks at timeline 10..19
    envs[q.id] = envs[m.id]
    cut = silence.spans(p, [sound.id, second.id], envs, -40, 12, 2)
    assert cut == []                                                # the second recording talks through the pause
    assert [b for a, b in silence.spans(p, [sound.id], envs, -40, 12, 2)] == [28]


def test_refusals(eng, talk):
    p, m, video, sound, envs = setup(eng, talk)
    with pytest.raises(EditError):
        silence.check(p, [])
    title = p.add_title("text", p.add_track("video").id, 0, 10)
    with pytest.raises(EditError):
        silence.check(p, [title.id])
    p.find(sound.id)[1].props["retime"] = ((0, 50.0, 0),)
    with pytest.raises(EditError):
        silence.check(p, [sound.id])


def test_in_the_window(qapp, talk):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    try:
        w.import_media([str(talk)])
        w.append_media("m1")
        w.tl.selected = {c.id for c in w.project.track("v1").clips}
        w.answers["remove_silence"] = {"threshold": -40.0, "min": 0.5, "pad": 0.08}
        cut = w.remove_silence()
        assert len(cut) == 1 and cut[0][1] == 28
        assert w.project.length == 60 - (28 - cut[0][0]) and "Removed 1 pause" in w.said[-1][1]
        w.answers["remove_silence"] = None
        assert w.remove_silence() is None                          # cancelled: nothing more
        w.undo()
        assert w.project.length == 60                              # one Undo step
    finally:
        w.player.stop()
        w.close()
