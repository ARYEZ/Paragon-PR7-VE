"""Ducking (Resolve's Fairlight Dynamics Ducker): a music track turns down while a dialogue track has sound, measured
on the meters MLT fills for each track while it plays."""
import wave

import numpy as np
import pytest

from pr7ve import build, ducking
from pr7ve.project import Project

RATE = 48000


def wav(path, parts, freq=1000):
    """(seconds, peak dBFS or None for silence) pieces of a 16-bit sine."""
    chunks = []
    for secs, dbfs in parts:
        n = int(RATE * secs)
        x = np.zeros(n) if dbfs is None else np.sin(2 * np.pi * freq * np.arange(n) / RATE) * 10 ** (dbfs / 20)
        chunks.append(x)
    x = (np.concatenate(chunks) * 32767).astype("<i2")
    data = np.repeat(x[:, None], 2, axis=1)            # stereo: MLT plays a mono file 3 dB lower in each channel
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(data.tobytes())
    return path


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    d = tmp_path_factory.mktemp("duck")
    return {"music": wav(d / "music.wav", [(4, -12)], 1000),
            "talk": wav(d / "talk.wav", [(1, None), (1, -6), (2, None)], 300)}   # sound from 1 s to 2 s


@pytest.fixture
def proj(eng, files):
    p = Project(320, 180)
    music = p.add_media(files["music"], build.probe(eng, files["music"]))
    talk = p.add_media(files["talk"], build.probe(eng, files["talk"]))
    p.place(music.id, None, "a1", 0)
    a2 = p.add_track("audio")
    p.place(talk.id, None, a2.id, 0)
    return p, a2.id


def music_db(eng, p, frame, **kw):
    tl = build.Timeline(eng, p, **kw)
    tl.producer.frame(frame, picture=False, levels=True)
    lv = tl.levels()["a1"][0]
    tl.close()
    return lv


def test_gain_curve():
    s = dict(ducking.DEFAULTS, duck_depth=12.0, duck_attack=0.0, duck_hold=200.0, duck_release=500.0)
    sig = [0.0] * 10 + [0.5] * 10 + [0.0] * 30
    g = ducking.gains(sig, 25, s)
    assert g[:10] == [0.0] * 10 and g[10] == -12 and g[19] == -12
    assert g[24] == -12                               # held 200 ms = 5 frames after the last loud one (19)
    assert -12 < g[25] < g[30] < 0 and g[38] == 0     # then 500 ms (12.5 frames) back up
    assert all(b >= a for a, b in zip(g[24:], g[25:]))
    lv = ducking.level(g)
    assert lv.startswith("0=0.000;9=0.000;10=-12.000") and lv.endswith(f"{len(g) - 1}=0.000")
    assert ducking.level([0.0] * 5) is None
    slow = ducking.gains(sig, 25, dict(s, duck_attack=200.0))      # 5 frames down
    assert slow[10] == pytest.approx(-2.4) and slow[14] == pytest.approx(-12)
    assert ducking.gains(sig, 25, dict(s, duck_depth=0)) == [0.0] * len(sig)


def test_check(proj):
    p, a2 = proj
    v = ducking.check(p, "a1", {"duck_source": a2, "duck_depth": 99, "duck_threshold": -200})
    assert v["duck_depth"] == 40 and v["duck_threshold"] == -60
    for bad in ("a1", "v1", "nope"):
        with pytest.raises(ValueError):
            ducking.check(p, "a1", {"duck_source": bad})
    assert ducking.check(p, "a1", {})["duck_source"] == ""


def test_music_ducks_under_the_talk(eng, proj):
    p, a2 = proj
    assert music_db(eng, p, 37) == pytest.approx(-12, abs=0.3)        # no ducker: as it is
    p.track("a1").props.update(duck_source=a2, duck_depth=12.0, duck_attack=0.0, duck_hold=0.0,
                               duck_release=0.0)
    build.ENVELOPES.clear()
    assert music_db(eng, p, 10) == pytest.approx(-12, abs=0.3)        # before the talk
    assert music_db(eng, p, 37) == pytest.approx(-24, abs=0.3)        # under it
    assert music_db(eng, p, 70) == pytest.approx(-12, abs=0.3)        # after
    talk = p.media[p.track(a2).clips[0].media].path
    assert [k[0] for k in build.ENVELOPES] == [str(talk)]               # the talk measured once, then cached
    p.track(a2).clips[0].props["volume"] = -40.0                       # the talk too quiet for the threshold
    assert music_db(eng, p, 37) == pytest.approx(-12, abs=0.3)
    del p.track(a2).clips[0].props["volume"]
    p.track(a2).hidden = True                                          # a muted key: nothing to listen to
    assert music_db(eng, p, 37) == pytest.approx(-12, abs=0.3)
    p.track(a2).hidden = False
    p.track(a2).clips[0].start = 50                                    # moved: the ducking follows the edit
    assert music_db(eng, p, 37) == pytest.approx(-12, abs=0.3)
    assert music_db(eng, p, 87) == pytest.approx(-24, abs=0.3)


def test_peaks_from_the_analyser_are_used(eng, proj):
    p, a2 = proj
    p.track("a1").props.update(duck_source=a2, duck_attack=0.0, duck_hold=0.0, duck_release=0.0)
    talk = p.track(a2).clips[0].media
    quiet = {talk: [0.0] * 100}
    assert music_db(eng, p, 37, peaks=quiet.get) == pytest.approx(-12, abs=0.3)   # what the analyser says wins
    loud = {talk: [1.0] * 100}
    assert music_db(eng, p, 10, peaks=loud.get) == pytest.approx(-24, abs=0.3)


def test_track_menu_sets_it_with_undo(qapp, proj):
    from pr7ve.main_window import MainWindow
    p, a2 = proj
    w = MainWindow(audio=False)
    w.answers["unsaved"] = "discard"
    w.answers["say"] = lambda kind, text: None          # messages are kept in `said`, never shown
    w._autosave.stop()
    try:
        w._load_project(p)
        w.answers["ducking"] = dict(ducking.DEFAULTS, duck_source=a2, duck_depth=18.0)
        w.track_action("a1", "ducking")
        t = w.project.track("a1")
        assert t.get("duck_source") == a2 and t.get("duck_depth") == 18.0
        assert Project.from_dict(w.project.to_dict()).track("a1").get("duck_source") == a2
        w.undo()
        assert w.project.track("a1").get("duck_source") == ""
        w.answers["ducking"] = dict(ducking.DEFAULTS, duck_source="a1")    # itself: refused, said why
        w.track_action("a1", "ducking")
        assert w.project.track("a1").get("duck_source") == "" and w.said
    finally:
        w.close()


def test_dialog(qapp, proj):
    from pr7ve.ducking_dialog import DuckingDialog
    p, a2 = proj
    d = DuckingDialog(None, "A1", [(a2, "A2")], dict(ducking.DEFAULTS, duck_source=a2, duck_hold=300.0))
    v = d.value()
    assert v["duck_source"] == a2 and v["duck_hold"] == 300.0 and v["duck_depth"] == 12.0
    d.source.setCurrentIndex(0)
    assert d.value()["duck_source"] == ""
