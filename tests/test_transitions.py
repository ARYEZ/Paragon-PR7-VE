"""Transitions (transitions.py, project.transition_span, build.py), checked on the frames and sound MLT really plays:
handles and alignment, each kind's picture partway through (wipe directions, eased dissolve, dip to colour, push /
slide), the wipe maps themselves, and the three audio cross fades' levels."""
import math
import wave

import numpy as np
import pytest
from conftest import band, close_to

from pr7ve import build, transitions
from pr7ve.project import EditError, Project

RED = (255, 0, 0)
RATE = 48000


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    for key in ("bands", "red", "blue"):
        p.add_media(media[key], build.probe(eng, media[key]))
    p.place("m2", "v1", "a1", 0, 0, 39)            # red 0..39: 20 frames of spare source after the cut
    p.place("m1", "v1", "a1", 40, 20, 59)          # bands 20..59 at 40..79: 20 frames before it
    return p


def cut(p):
    return p.track("v1").clips[1]


def px(eng, p, n, x=160, y=90):
    tl = build.Timeline(eng, p)
    try:
        return tl.producer.picture(n).pixel(x, y)[:3]
    finally:
        tl.close()


def is_red(c):
    return close_to(c, RED)


def away_from_red(c):
    return sum(abs(a - b) for a, b in zip(c, RED))


def test_alignment_and_handles(proj):
    c = cut(proj)
    t = proj.track("v1")
    assert proj.set_transition(c.id, 20) == 20 and proj.transition_span(t, c) == (10, 10)
    proj.set_transition(c.id, align="start")
    assert proj.transition_span(t, c) == (0, 20)            # all after the cut: red plays on 20 frames
    proj.set_transition(c.id, align="end")
    assert proj.transition_span(t, c) == (20, 0)
    assert proj.set_transition(c.id, 50) == 20               # 20 frames of spare source, and half of each clip
    proj.set_transition(c.id, 50, align="center")
    assert proj.transition_span(t, c) == (20, 20)
    proj.place("m3", "v1", None, 80, 0, 29)                  # blue from its first frame: no handle
    blue = proj.track("v1").clips[2]
    assert proj.set_transition(blue.id, 20) == 0
    proj.set_transition(blue.id, 20, align="start")          # all after the cut: bands has frames past 59
    assert proj.transition_span(t, blue) == (0, 15)          # ... but at most half of blue (30 frames)
    with pytest.raises(EditError):
        proj.set_transition(c.id, kind="+3")                 # an audio cross fade on a video track
    with pytest.raises(EditError):
        proj.set_transition(c.id, align="sideways")
    sound = proj.track("a1").clips[1]
    assert proj.set_transition(sound.id, 20, kind="0") == 20  # sound tracks have their own
    with pytest.raises(EditError):
        proj.set_transition(sound.id, kind="edge")
    proj.set_transition(c.id, angle=-90, feather=150)
    assert c.get("tr_angle") == 270 and c.get("tr_feather") == 100
    assert transitions.kind_of(sound, True) == "0" and transitions.kind_of(c, False) == "dissolve"


def test_centred_start_and_end_on_the_frames(eng, proj):
    c = cut(proj)
    proj.set_transition(c.id, 20, kind="edge")
    assert is_red(px(eng, proj, 29)) and close_to(px(eng, proj, 50), band(30))   # 30..49: around the cut
    assert not is_red(px(eng, proj, 49, 300, 90))
    proj.set_transition(c.id, align="start")                 # 40..59: red runs on past the cut
    assert is_red(px(eng, proj, 40, 300, 90)) and close_to(px(eng, proj, 60), band(40))
    proj.set_transition(c.id, align="end")                   # 20..39: bands starts 20 frames early
    assert is_red(px(eng, proj, 19)) and close_to(px(eng, proj, 41), band(21))
    assert close_to(px(eng, proj, 39, 20, 90), band(19))     # the wipe's far end: the early frames of bands


def test_wipe_directions(eng, proj):
    c = cut(proj)
    proj.set_transition(c.id, 20, kind="edge")               # 0 degrees: the edge travels to the right
    assert not is_red(px(eng, proj, 40, 30, 90)) and is_red(px(eng, proj, 40, 290, 90))
    proj.set_transition(c.id, reverse=True)
    assert is_red(px(eng, proj, 40, 30, 90)) and not is_red(px(eng, proj, 40, 290, 90))
    proj.set_transition(c.id, reverse=False, angle=90)       # upwards: the bottom first
    assert not is_red(px(eng, proj, 40, 160, 170)) and is_red(px(eng, proj, 40, 160, 10))
    proj.set_transition(c.id, kind="iris", angle=0)
    assert not is_red(px(eng, proj, 40)) and is_red(px(eng, proj, 40, 5, 5))
    proj.set_transition(c.id, kind="barn")
    assert not is_red(px(eng, proj, 40)) and is_red(px(eng, proj, 40, 5, 90)) and is_red(px(eng, proj, 40, 315, 90))
    proj.set_transition(c.id, kind="clock")                  # from twelve o'clock, clockwise: right half first
    assert not is_red(px(eng, proj, 40, 240, 90)) and is_red(px(eng, proj, 40, 80, 90))


def test_eased_wipe_and_dissolve(eng, proj):
    c = cut(proj)
    proj.set_transition(c.id, 20, kind="edge")
    assert not is_red(px(eng, proj, 35, 70, 90))             # a quarter in: linear has passed x=70
    proj.set_transition(c.id, ease="in")                     # ease in starts slowly: not there yet
    assert is_red(px(eng, proj, 35, 70, 90))
    proj.set_transition(c.id, kind="dissolve", ease="linear")
    linear = away_from_red(px(eng, proj, 35))
    proj.set_transition(c.id, ease="in")
    eased = away_from_red(px(eng, proj, 35))
    assert eased < linear * 0.6, (linear, eased)             # ease in: still mostly red a quarter in
    assert close_to(px(eng, proj, 49), band(29), 40) and is_red(px(eng, proj, 30))


def test_dip_to_colour(eng, proj):
    c = cut(proj)
    proj.set_transition(c.id, 20, kind="dip", color="#ffffff")
    assert all(v > 225 for v in px(eng, proj, 40)), px(eng, proj, 40)   # the middle: white
    mid_out = px(eng, proj, 34)
    assert mid_out[0] > 200 and 60 < mid_out[1] < 230               # red turning white
    assert is_red(px(eng, proj, 29)) and close_to(px(eng, proj, 50), band(30))
    proj.set_transition(c.id, color="#000000")
    assert all(v < 30 for v in px(eng, proj, 40))


def test_push_and_slide(eng, proj):
    a = proj.track("v1").clips[0]
    proj.set_props([a.id], zoom=0.5)                         # red: a box in the middle (80..240)
    c = cut(proj)
    proj.set_transition(c.id, 20, kind="slide")              # bands comes in from the right; red stays
    assert is_red(px(eng, proj, 40, 100, 90)) and not is_red(px(eng, proj, 40, 230, 90))
    assert close_to(px(eng, proj, 40, 300, 90), band(30), 40)
    proj.set_transition(c.id, kind="push")                   # red is pushed out to the left with it
    assert close_to(px(eng, proj, 40, 100, 90), (0, 0, 0)) and is_red(px(eng, proj, 40, 40, 90))
    proj.set_transition(c.id, kind="slide", angle=180)       # from the left
    assert close_to(px(eng, proj, 40, 20, 90), band(30), 40) and is_red(px(eng, proj, 40, 230, 90))
    assert close_to(px(eng, proj, 52, 160, 90), band(32), 40)  # after it: bands where it belongs


def test_transform_keys_hold_after_the_last_key(eng, proj):
    a = proj.track("v1").clips[0]
    a.props["keys"] = {"zoom": ((0, 1.0, "linear"), (10, 0.5, "linear"))}
    assert is_red(px(eng, proj, 0, 20, 20))
    for n in (10, 20, 30):                                   # MLT's affine would play the keys back otherwise
        assert close_to(px(eng, proj, n, 20, 20), (0, 0, 0)), n


def test_luma_maps(tmp_path, monkeypatch):
    monkeypatch.setenv("PR7VE_LUMAS", str(tmp_path))
    path = transitions.map_file("edge", 45, "in", True)
    assert path == transitions.map_file("edge", 45, "in", True) and len(list(tmp_path.iterdir())) == 1
    with open(path, "rb") as f:
        assert f.read(17) == b"P5\n640 360\n65535\n"
    v = transitions.luma_map("edge", size=(100, 10))
    assert v[5, 0] < 0.01 and v[5, -1] > 0.99
    eased = transitions.luma_map("edge", how="in", size=(100, 10))
    t = eased[5, 50]                                         # the middle turns when ease-in reaches 0.5
    assert transitions.ease(t, "in") == pytest.approx(0.5, abs=0.01) and t > 0.6
    assert transitions.split("center", 21) == (10, 10) and transitions.offset(45) == pytest.approx((1, 1))


# ------------------------------------------------------------------------------------------------- sound
def tone_wav(path, freq, seconds=4.0):
    n = int(RATE * seconds)
    x = np.sin(2 * np.pi * freq * np.arange(n) / RATE) * 10 ** (-12 / 20)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(np.repeat((x * 32767).astype("<i2")[:, None], 2, axis=1).tobytes())
    return path


@pytest.fixture
def sounds(eng, tmp_path):
    p = Project(320, 180)
    for f in (1000, 500):
        path = tone_wav(tmp_path / f"{f}.wav", f)
        p.add_media(path, build.probe(eng, path))
    p.place("m1", None, "a1", 0, 0, 39)
    p.place("m2", None, "a1", 40, 20, 59)
    return p


def left(eng, p, n):
    tl = build.Timeline(eng, p)
    try:
        s = tl.producer.sound(n)
        return np.frombuffer(s.s16, np.int16).reshape(-1, s.channels)[:, 0] / 32768
    finally:
        tl.close()


def rms(eng, p, n):
    return float(np.sqrt(np.mean(left(eng, p, n) ** 2)))


def tone(eng, p, n, freq):
    """One tone's amplitude in frame n (a frame is 1920 samples: both tones fit it in whole cycles)."""
    x = left(eng, p, n)
    return 2 * abs(np.fft.rfft(x)[round(freq * len(x) / RATE)]) / len(x)


@pytest.mark.parametrize("kind, middle_db", [("+3", 0.0), ("0", -3.0), ("-3", -9.0)])
def test_audio_cross_fades(eng, sounds, kind, middle_db):
    full = rms(eng, sounds, 10)
    c = sounds.track("a1").clips[1]
    assert sounds.set_transition(c.id, 20, kind=kind) == 20
    # two tones of the same level, uncorrelated: the middle's power is the sum of each side's gain squared
    g = transitions.gains(kind, 0.5)
    assert 20 * math.log10(math.hypot(*g)) == pytest.approx(middle_db, abs=0.1)
    mid = (rms(eng, sounds, 39) + rms(eng, sounds, 40)) / 2
    assert 20 * math.log10(mid / full) == pytest.approx(middle_db, abs=0.6)
    assert rms(eng, sounds, 25) == pytest.approx(full, rel=0.02)      # before it: the first clip at full level
    assert rms(eng, sounds, 55) == pytest.approx(full, rel=0.02)      # after it: the second
    a, b = tone(eng, sounds, 25, 1000), tone(eng, sounds, 55, 500)      # each at full level
    for n in (32, 40, 47):                                               # each side follows its curve
        ga, gb = transitions.gains(kind, (n - 30 + 0.5) / 20)
        assert tone(eng, sounds, n, 1000) == pytest.approx(a * ga, abs=0.01 + 0.05 * a * ga), n
        assert tone(eng, sounds, n, 500) == pytest.approx(b * gb, abs=0.01 + 0.05 * b * gb), n


def test_audio_cross_fade_ends_on_the_edit(eng, sounds):
    c = sounds.track("a1").clips[1]
    sounds.set_transition(c.id, 20, align="end")                       # 20..39
    full = rms(eng, sounds, 10)
    assert rms(eng, sounds, 15) == pytest.approx(full, rel=0.02)
    assert rms(eng, sounds, 45) == pytest.approx(full, rel=0.02)
    mid = rms(eng, sounds, 30)
    assert mid == pytest.approx(full, rel=0.1)                         # +3 dB: no dip in the middle
