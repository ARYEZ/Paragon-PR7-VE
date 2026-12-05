"""The AUDIO page's sound, measured on what MLT really plays (what renders use): clip level, fades and volume points,
the track strip (fader, pan, EQ bands against the curve the page draws, compressor), mute / solo, the MAIN fader and
limiter, the meters, loudness against EBU's own test signal, NORMALIZE, and edits keeping a clip's points in place."""
import math
import wave

import numpy as np
import pytest

from pr7ve import audio, build
from pr7ve.project import Project

RATE = 48000


def tone_wav(path, freq, dbfs, seconds=4.0, channels=2):
    """A sine at `dbfs` (its peak) in every channel, 16-bit."""
    n = int(RATE * seconds)
    x = np.sin(2 * np.pi * freq * np.arange(n) / RATE) * 10 ** (dbfs / 20)
    data = np.repeat((x * 32767).astype("<i2")[:, None], channels, axis=1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(data.tobytes())
    return path


@pytest.fixture(scope="module")
def tones(tmp_path_factory):
    d = tmp_path_factory.mktemp("tones")
    return {k: tone_wav(d / f"{k}.wav", f, lvl) for k, (f, lvl) in
            {"1k": (1000, -12), "50": (50, -12), "8k": (8000, -12), "loud": (1000, -3), "ebu": (1000, -23)}.items()}


@pytest.fixture
def proj(eng, tones):
    p = Project(320, 180)
    for k, path in tones.items():
        m = p.add_media(path, build.probe(eng, path))
        m.key = k
    return p


def media_id(p, key):
    return next(m.id for m in p.media.values() if m.key == key)


def samples(eng, p, first=0, last=None, channel=0):
    """What the timeline plays (frames first..last) as floats in -1..1."""
    tl = build.Timeline(eng, p)
    last = p.length - 1 if last is None else last
    out = []
    for k in range(first, last + 1):
        s = tl.producer.sound(k)
        out.append(np.frombuffer(s.s16, np.int16).reshape(-1, s.channels)[:, channel])
    tl.close()
    return np.concatenate(out) / 32768


def peak_db(eng, p, first, last=None, channel=0):
    return audio.db(np.abs(samples(eng, p, first, first if last is None else last, channel)).max())


def steady_db(eng, p, first, last, channel=0):
    """The peak once filters have settled: playing from `first` starts them from rest (a seek), and their first
    milliseconds ring (EQ) or pass before the detector reacts (compressor), so the first two frames aren't counted."""
    x = samples(eng, p, first - 2, last, channel)
    return audio.db(np.abs(x[2 * RATE // 25:]).max())


SAMPLE_PEAK_8K = audio.db(np.cos(np.pi / 6))      # 8 kHz has 6 samples a cycle: its highest sample is 0.866 of the peak


def test_the_tones_and_their_probe(eng, proj):
    m = proj.media[media_id(proj, "1k")]
    assert m.audio and not m.video and m.frames == 100
    proj.place(m.id, None, "a1", 0)
    assert peak_db(eng, proj, 10) == pytest.approx(-12, abs=0.1)


def test_clip_level_keyframes():
    from pr7ve.project import Clip
    c = Clip("c1", "m1", 0, 0, 99)
    assert audio.clip_level(c) is None
    c.props["volume"] = -6.0
    assert audio.clip_level(c) == "-6"
    c.props.update(points=((10, -12.0), (30, 0.0)))
    assert audio.base_db(c, 0) == -12 and audio.base_db(c, 20) == pytest.approx(-6) and audio.base_db(c, 80) == 0
    keys = audio.clip_level(c, head=5)
    assert keys == "5=-12.000;15=-12.000;35=0.000;104=0.000"        # counted from the playlist's start (a handle)
    c.props["fade_in"] = 4
    assert audio.level_at(c, 0) == audio.FLOOR_DB
    assert audio.level_at(c, 2) == pytest.approx(-12 + audio.db(0.5))
    assert audio.clip_level(c).startswith("0=-90.000;1=")


def test_clip_volume_fades_and_points(eng, proj):
    _, = proj.place(media_id(proj, "1k"), None, "a1", 0)
    c = proj.track("a1").clips[0]
    proj.set_props([c.id], fade_in=20, fade_out=20)
    assert peak_db(eng, proj, 0) < -30                                   # the fade starts in silence
    assert peak_db(eng, proj, 10) == pytest.approx(-12 + audio.db(0.5), abs=0.8)        # half way: half the amplitude
    assert peak_db(eng, proj, 50) == pytest.approx(-12, abs=0.1)
    assert peak_db(eng, proj, 89) == pytest.approx(-12 + audio.db(10 / 20), abs=0.8)
    assert peak_db(eng, proj, 99) < -30
    proj.set_props([c.id], fade_in=0, fade_out=0, points=((20, -24.0), (60, 0.0)))
    assert peak_db(eng, proj, 5) == pytest.approx(-36, abs=0.3)            # held before the first point
    assert peak_db(eng, proj, 40) == pytest.approx(-24, abs=0.5)           # half way between: -12 dB in dB
    assert peak_db(eng, proj, 80) == pytest.approx(-12, abs=0.1)


def test_split_and_trim_keep_points_where_they_are_in_the_sound(proj):
    c, = proj.place(media_id(proj, "1k"), None, "a1", 0)
    proj.set_props([c.id], points=((10, -6.0), (60, -18.0)), fade_in=8, fade_out=8)
    proj.blade(40)
    left, right = proj.track("a1").clips
    assert left.get("points") == ((10, -6.0),) and left.get("fade_in") == 8 and left.get("fade_out") == 0
    assert right.get("points") == ((20, -18.0),) and right.get("fade_in") == 0 and right.get("fade_out") == 8
    proj.trim(right.id, "in", 25)                                      # its head 25 frames later: the point goes
    assert right.get("points") == ()
    proj.trim(left.id, "out", -35)                                     # 5 frames long: the fade in fits it
    assert left.get("fade_in") == 5 and left.get("points") == ()


def test_track_fader_pan_mute_and_solo(eng, proj):
    proj.place(media_id(proj, "1k"), None, "a1", 0)
    a2 = proj.add_track("audio")
    proj.place(media_id(proj, "8k"), None, a2.id, 0)
    both = peak_db(eng, proj, 10)
    proj.set_track_props("a1", fader=-6.0, pan=-1.0)
    left, right = samples(eng, proj, 10, 10, 0), samples(eng, proj, 10, 10, 1)
    proj.set_track_props(a2.id, solo=True)
    assert peak_db(eng, proj, 10) == pytest.approx(-12 + SAMPLE_PEAK_8K, abs=0.1)     # only A2 (solo)
    proj.track(a2.id).hidden = True                                    # muted while soloed: nothing
    assert peak_db(eng, proj, 10) == -math.inf
    proj.track(a2.id).hidden = False
    proj.set_track_props(a2.id, solo=False, fader=-120.0)
    a1 = samples(eng, proj, 10, 10, 0)
    assert audio.db(np.abs(a1).max()) == pytest.approx(-18, abs=0.2)      # -12 tone, -6 fader, panned left
    assert np.abs(samples(eng, proj, 10, 10, 1)).max() < 0.002
    assert both > -12 and np.abs(left).max() > np.abs(right).max()        # A2 is in both, A1 only on the left


@pytest.mark.parametrize("key,freq,props", [
    ("1k", 1000, {"eq2_freq": 1000.0, "eq2_gain": 6.0, "eq2_q": 1.0}),          # a bell on the tone
    ("1k", 1000, {"eq3_freq": 2000.0, "eq3_gain": -9.0, "eq3_q": 0.7}),         # a cut an octave up: some of it
    ("50", 50, {"eq1_freq": 100.0, "eq1_gain": 6.0, "eq1_q": 0.7}),             # the low shelf
    ("8k", 8000, {"eq4_freq": 4000.0, "eq4_gain": -6.0, "eq4_q": 0.7}),         # the high shelf
    ("1k", 1000, {"eq_hp": 2000.0}),                                          # the high-pass
    ("50", 50, {"eq_hp": 80.0, "eq1_gain": 4.0}),                             # several sections at once
])
def test_eq_sounds_as_the_curve_shows(eng, proj, key, freq, props):
    proj.place(media_id(proj, key), None, "a1", 0)
    flat = steady_db(eng, proj, 50, 60)
    proj.set_track_props("a1", **props)
    want = audio.eq_response(proj.track("a1"), [freq])[0]
    assert abs(want) > 0.5
    # 8 kHz: the filter moves the wave against the samples, so its highest sample moves by up to SAMPLE_PEAK_8K
    tol = 0.25 if freq < 8000 else -SAMPLE_PEAK_8K + 0.1
    assert steady_db(eng, proj, 50, 60) - flat == pytest.approx(want, abs=tol)
    proj.set_track_props("a1", eq_on=False)                              # the EQ's bypass
    assert steady_db(eng, proj, 50, 60) == pytest.approx(flat, abs=0.05)


def test_eq_adds_no_delay(eng, proj, tmp_path):
    """SoX's filters act at once: the sound stays with its picture (a click lands on the same sample)."""
    n = RATE * 2
    x = np.zeros((n, 2), "<i2")
    x[RATE] = 20000
    with wave.open(str(tmp_path / "click.wav"), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(x.tobytes())
    m = proj.add_media(tmp_path / "click.wav", build.probe(eng, tmp_path / "click.wav"))
    proj.place(m.id, None, "a1", 0)
    plain = int(np.argmax(np.abs(samples(eng, proj))))
    proj.set_track_props("a1", eq_hp=60.0, eq2_gain=6.0, eq4_gain=-4.0)
    assert int(np.argmax(np.abs(samples(eng, proj)))) == plain == RATE


def test_compressor(eng, proj):
    proj.place(media_id(proj, "loud"), None, "a1", 0)
    proj.set_track_props("a1", comp_on=True, comp_threshold=-20.0, comp_ratio=4.0, comp_attack=5.0,
                         comp_release=100.0)
    want = -3 - audio.gain_reduction(proj.track("a1"), -3)
    assert want == pytest.approx(-15.75)                                # 17 dB over: 12.75 dB off
    assert steady_db(eng, proj, 60, 70) == pytest.approx(want, abs=1.5)    # FFmpeg's soft knee and level detector
    proj.set_track_props("a1", comp_makeup=6.0)
    assert steady_db(eng, proj, 60, 70) == pytest.approx(want + 6, abs=1.5)
    proj.set_track_props("a1", comp_on=False)
    assert steady_db(eng, proj, 60, 70) == pytest.approx(-3, abs=0.1)


def test_main_fader_and_limiter(eng, proj):
    proj.place(media_id(proj, "1k"), None, "a1", 0)
    proj.set_main(fader=-6.0)
    assert peak_db(eng, proj, 50, 60) == pytest.approx(-18, abs=0.1)
    proj.set_main(fader=12.0, limiter=True, ceiling=-3.0)              # 0 dBFS asked for: held at the ceiling
    assert steady_db(eng, proj, 50, 60) == pytest.approx(-3, abs=0.3)
    proj.set_main(limiter=False, fader=6.0)
    assert peak_db(eng, proj, 50, 60) == pytest.approx(-6, abs=0.1)


def test_meters(eng, proj):
    proj.place(media_id(proj, "1k"), None, "a1", 0)
    a2 = proj.add_track("audio")
    proj.place(media_id(proj, "8k"), None, a2.id, 0)
    proj.set_track_props(a2.id, fader=-10.0)
    tl = build.Timeline(eng, proj)
    tl.producer.frame(30, picture=False, levels=True)
    lv = tl.levels()
    assert lv["a1"][0] == pytest.approx(-12, abs=0.2) and lv[a2.id][1] == pytest.approx(-22 + SAMPLE_PEAK_8K, abs=0.2)
    assert -12 < lv["main"][0] < -6                                     # the two summed
    proj.track("a1").hidden = True
    tl = build.Timeline(eng, proj)
    tl.producer.frame(30, picture=False, levels=True)
    assert "a1" not in tl.levels()                                      # muted: no sound, no meter


def test_loudness_of_ebus_test_signal(proj):
    """EBU Tech 3341, case 1: a stereo 1 kHz sine at -23 dBFS reads -23.0 LUFS."""
    proj.place(media_id(proj, "ebu"), None, "a1", 0)
    got = audio.measure(proj.to_dict())
    assert got["program"] == pytest.approx(-23.0, abs=0.2)
    assert got["shortterm"] == pytest.approx(-23.0, abs=0.2) and got["momentary"] == pytest.approx(-23.0, abs=0.2)
    assert got["true_peak"] == pytest.approx(-23.0, abs=0.3)


def test_normalize_reaches_the_target(proj):
    proj.place(media_id(proj, "ebu"), None, "a1", 0)
    measured = audio.measure(proj.to_dict())["program"]
    fader = audio.normalize_gain(measured, -14.0, proj.main_get("fader"))
    assert fader == pytest.approx(9.0, abs=0.2)
    proj.set_main(fader=fader)
    assert audio.measure(proj.to_dict())["program"] == pytest.approx(-14.0, abs=0.2)
    import threading
    stop = threading.Event()
    stop.set()
    assert audio.measure(proj.to_dict(), stop=stop) is None


def test_mixer_settings_are_saved(proj, tmp_path):
    proj.set_track_props("a1", fader=-3.0, eq2_gain=4.0, comp_on=True)
    proj.set_main(target=-23.0, limiter=True)
    c, = proj.place(media_id(proj, "1k"), None, "a1", 0)
    proj.set_props([c.id], points=((5, -6.0),), fade_in=3)
    back = Project.from_dict(proj.to_dict())
    t = back.track("a1")
    assert t.get("fader") == -3.0 and t.get("eq2_gain") == 4.0 and t.get("comp_on") and t.get("eq3_gain") == 0.0
    assert back.main_get("target") == -23.0 and back.main_get("limiter") and back.main_get("fader") == 0.0
    assert back.track("a1").clips[0].get("points") == ((5, -6.0),)
    with pytest.raises(KeyError):
        proj.set_track_props("a1", nonsense=1)
