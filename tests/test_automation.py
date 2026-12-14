"""Fader automation (Resolve's Fairlight Touch): the keys' maths, and the level MLT plays, read on the track's meter."""
import wave

import numpy as np
import pytest

from pr7ve import automation, build
from pr7ve.project import Project

RATE = 48000


def tone(path, secs=4, dbfs=-12):
    n = int(RATE * secs)
    x = np.sin(2 * np.pi * 1000 * np.arange(n) / RATE) * 10 ** (dbfs / 20)
    data = np.repeat((x * 32767).astype("<i2")[:, None], 2, axis=1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(data.tobytes())
    return path


class T:
    def __init__(self, keys=(), fader=0.0):
        self.props = {"auto_fader": [list(k) for k in keys]}
        self.fader = fader

    def get(self, key):
        return self.fader if key == "fader" else None


def test_value_at_holds_the_ends_and_runs_straight_between():
    t = T([(10, -6.0), (20, 0.0)])
    assert automation.value_at(t, 0) == -6.0
    assert automation.value_at(t, 15) == pytest.approx(-3.0)
    assert automation.value_at(t, 50) == 0.0
    assert automation.value_at(T(fader=-4.0), 7) == -4.0           # no keys: the static fader
    assert automation.level(t) == "0=-6.000;10=-6.000;20=0.000"


def test_touch_keeps_the_old_level_round_the_take():
    old = [(0, 0.0), (100, 0.0)]
    take = [(40, -10.0), (41, -10.0), (42, -10.0), (50, -10.0), (50, -12.0)]   # a later value wins on its frame
    keys = automation.record(old, 0.0, take)
    assert keys[0] == [0, 0.0] and keys[-1] == [100, 0.0]
    assert [39, 0.0] in keys and [51, 0.0] in keys                 # guards: the old level either side
    assert [40, -10.0] in keys and [50, -12.0] in keys
    assert [41, -10.0] not in keys                                 # a straight run thinned to its ends
    # no keys before: guards from the static fader
    assert automation.record([], -3.0, [(10, -9.0)]) == [[9, -3.0], [10, -9.0], [11, -3.0]]
    # stopped on an automated track: the key under the playhead only
    assert automation.record([(0, 0.0), (20, -6.0)], 0.0, [(20, -2.0)], guard=False) == [[0, 0.0], [20, -2.0]]


def test_thin_keeps_bends():
    pts = [(0, 0.0), (1, -1.0), (2, -2.0), (3, -3.0), (4, -1.0), (5, 1.0)]
    assert automation.thin(pts) == [(0, 0.0), (3, -3.0), (5, 1.0)]


@pytest.fixture
def proj(eng, tmp_path):
    f = tone(tmp_path / "tone.wav")
    p = Project(320, 180)
    m = p.add_media(f, build.probe(eng, f))
    p.place(m.id, None, "a1", 0)
    return p


def db(eng, p, frame):
    tl = build.Timeline(eng, p)
    tl.producer.frame(frame, picture=False, levels=True)
    lv = tl.levels()["a1"][0]
    tl.close()
    return lv


def test_the_track_plays_its_keys(eng, proj):
    assert db(eng, proj, 30) == pytest.approx(-12, abs=0.3)
    t = proj.track("a1")
    t.props["fader"] = -20.0                                       # the static fader is ignored once there are keys
    t.props["auto_fader"] = [[0, 0.0], [25, 0.0], [50, -12.0], [75, -12.0]]
    assert db(eng, proj, 10) == pytest.approx(-12, abs=0.3)
    assert db(eng, proj, 60) == pytest.approx(-24, abs=0.3)
    assert db(eng, proj, 90) == pytest.approx(-24, abs=0.3)       # held after the last key
    assert db(eng, proj, 38) == pytest.approx(-18, abs=0.8)        # half way down the ramp
    t.props["auto_fader"] = ()
    assert db(eng, proj, 60) == pytest.approx(-32, abs=0.3)        # cleared: the static fader again
    q = Project.from_dict(proj.to_dict())                          # saved with the project
    assert q.track("a1").get("auto_fader") in ((), [])
