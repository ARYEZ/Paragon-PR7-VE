"""Auto Pan (0.395.0, Fairlight's Auto Pan): the sound swings between left and right with a sine at RATE, equal
power (the middle keeps the level); DEPTH is how far it goes; left out at depth 0. Measured on what MLT plays."""
import math

import numpy as np
import pytest
from test_audio_fx import project, wav

from pr7ve import build, effects, fx


@pytest.fixture(scope="module")
def tone(tmp_path_factory):
    return wav(tmp_path_factory.mktemp("autopan") / "t.wav", -6, 6.0, 6.0, freq=1000)


def both(eng, p, first, last):
    tl = build.Timeline(eng, p)
    x = np.concatenate([np.frombuffer(tl.producer.sound(k).s16, np.int16).reshape(-1, 2)
                        for k in range(first, last + 1)]) / 32768
    tl.close()
    return x


def rms(x):
    return float(np.sqrt(np.mean(np.square(x))))


def test_the_sound_swings_left_and_right(eng, tone):
    p, clip = project(eng, tone)
    fx.change(p, clip.id, fx.add(p, clip.id, "autopan"), rate=0.5, depth=100.0)
    fps = p.rate
    x = both(eng, p, 0, int(2 * fps))                # one whole swing (2 s at 0.5 Hz)
    hop = int(48000 / 10)
    pos = []
    for i in range(0, len(x) - hop, hop):
        lft, rgt = rms(x[i:i + hop, 0]), rms(x[i:i + hop, 1])
        pos.append((i / 48000 + hop / 96000, lft, rgt))
    e = {"rate": 0.5, "depth": 100.0}
    for t, lft, rgt in pos:
        want = math.pi / 4 * (1 + fx.autopan_position(e, t))
        level = 10 ** (-6 / 20) / math.sqrt(2)
        assert lft == pytest.approx(level * math.sqrt(2) * math.cos(want), abs=0.03)
        assert rgt == pytest.approx(level * math.sqrt(2) * math.sin(want), abs=0.03)
    power = [lft ** 2 + rgt ** 2 for _, lft, rgt in pos]
    assert max(power) / min(power) < 1.15            # equal power: the level stays as it swings
    assert max(r for _, _, r in pos) > 5 * min(r for _, _, r in pos)


def test_depth_and_off(eng, tone):
    p, clip = project(eng, tone)
    i = fx.add(p, clip.id, "autopan")
    fx.change(p, clip.id, i, rate=0.5, depth=0.0)
    assert fx.audio_filters(p.find(clip.id)[1]) == []
    fx.change(p, clip.id, i, depth=40.0)
    assert fx.autopan_position(fx.of(p.find(clip.id)[1])[0], 0.5) == pytest.approx(0.4)
    assert "fx.autopan" in effects.TABS["AUDIO FX"]
