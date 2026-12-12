"""Audio effects on sound clips (Resolve's Fairlight FX: fx.AUDIO_EFFECTS), measured on what MLT really plays: an echo
and a reverb leave sound after a burst has stopped, a noise gate silences a quiet clip and passes a loud one,
modulation makes the level rise and fall, an effect switched off plays the clip untouched, and audio effects only go
on sound clips (video effects only on pictures)."""
import wave

import numpy as np
import pytest

from pr7ve import audio, build, fx
from pr7ve.project import EditError, Project

RATE = 48000
FRAME = RATE // 25


def wav(path, dbfs, on_s, total_s, freq=1000):
    """A sine at `dbfs` for `on_s` seconds, then silence up to `total_s`; stereo 16-bit."""
    n, on = int(RATE * total_s), int(RATE * on_s)
    x = np.zeros(n)
    x[:on] = np.sin(2 * np.pi * freq * np.arange(on) / RATE) * 10 ** (dbfs / 20)
    data = np.repeat((x * 32767).astype("<i2")[:, None], 2, axis=1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(data.tobytes())
    return path


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    d = tmp_path_factory.mktemp("afx")
    return {"burst": wav(d / "burst.wav", -6, 0.4, 3.0), "tone": wav(d / "tone.wav", -12, 3.0, 3.0)}


def project(eng, path, **props):
    p = Project(320, 180)
    m = p.add_media(path, build.probe(eng, path))
    c = p.place(m.id, None, "a1", 0)
    c = c if not isinstance(c, list) else c[0]
    clip = next(cl for t in p.audio_tracks() for cl in t.clips)
    clip.props.update(props)
    return p, clip


def played(eng, p, first=0, last=None):
    tl = build.Timeline(eng, p)
    last = p.length - 1 if last is None else last
    x = np.concatenate([np.frombuffer(tl.producer.sound(k).s16, np.int16).reshape(-1, 2)[:, 0]
                        for k in range(first, last + 1)]) / 32768
    tl.close()
    return x


def db_of(x):
    return audio.db(float(np.abs(x).max()) + 1e-9)


def test_echo_and_reverb_leave_sound_after_the_burst(eng, files):
    p, clip = project(eng, files["burst"])
    dry = played(eng, p, 0, 40)
    assert db_of(dry[12 * FRAME:]) < -80                        # the burst ends at frame 10: silence after
    fx.add(p, clip.id, "echo")
    fx.change(p, clip.id, 0, delay=300, feedback=60, mix=80)
    echo = played(eng, p, 0, 40)
    # the first repeat comes 300 ms (7.5 frames) after the sound: frames 12..17 hold it
    assert db_of(echo[12 * FRAME:18 * FRAME]) > -30
    assert db_of(echo[:10 * FRAME]) <= db_of(dry[:10 * FRAME]) + 0.5   # no clipping: gain-out keeps it in range
    fx.remove(p, clip.id, 0)
    fx.add(p, clip.id, "reverb")
    fx.change(p, clip.id, 0, amount=90, room=100, wet=0)
    rev = played(eng, p, 0, 40)
    assert db_of(rev[14 * FRAME:24 * FRAME]) > -45              # the room keeps ringing after the burst
    assert clip.props["fx"][0]["kind"] == "reverb"


def test_noise_gate_silences_quiet_sound_and_passes_loud(eng, files):
    p, clip = project(eng, files["tone"])
    fx.add(p, clip.id, "gate")
    fx.change(p, clip.id, 0, threshold=-30)
    assert db_of(played(eng, p, 20, 40)) == pytest.approx(-12, abs=1.0)     # -12 dB is over -30: it passes
    clip.props["volume"] = -25.0                                            # clip gain first: -37 dB into the gate
    assert db_of(played(eng, p, 20, 40)) < -70
    fx.change(p, clip.id, 0, on=False)                                      # switched off: the clip as it is
    assert db_of(played(eng, p, 20, 40)) == pytest.approx(-37, abs=1.0)


def test_effects_run_in_order_one_after_another(eng, files):
    p, clip = project(eng, files["burst"])
    fx.add(p, clip.id, "tremolo")
    fx.change(p, clip.id, 0, speed=4, depth=100)
    fx.add(p, clip.id, "echo")
    fx.change(p, clip.id, 1, delay=300, feedback=60, mix=80)
    x = played(eng, p, 0, 40)
    assert db_of(x[12 * FRAME:18 * FRAME]) > -30               # the echo still follows the modulated burst
    fx.move(p, clip.id, 1, 0)
    assert [e["kind"] for e in clip.props["fx"]] == ["echo", "tremolo"]


def test_modulation_moves_the_level(eng, files):
    p, clip = project(eng, files["tone"])
    fx.add(p, clip.id, "tremolo")
    fx.change(p, clip.id, 0, speed=2, depth=100)
    x = np.abs(played(eng, p, 10, 59))
    per = [x[i:i + FRAME].max() for i in range(0, len(x), FRAME)]          # one peak a frame over two seconds
    assert max(per) > 0.2 and min(per) < 0.05                               # loud and nearly silent in turn


def test_effects_go_on_their_own_kind_of_clip(eng, files, tmp_path):
    p, clip = project(eng, files["tone"])
    with pytest.raises(EditError, match="video effect"):
        fx.add(p, clip.id, "blur")
    q = Project(320, 180)
    from pr7ve import sample
    path = tmp_path / "red.mkv"
    sample.write(path, [("#c02020", 25)])
    m = q.add_media(path, build.probe(eng, path))
    q.place(m.id, "v1", None, 0)
    v = next(c for t in q.video_tracks() for c in t.clips)
    with pytest.raises(EditError, match="audio effect"):
        fx.add(q, v.id, "echo")
    assert fx.audio_filters(clip) == []
    fx.add(p, clip.id, "echo")
    assert fx.filters(clip) == []                       # build.py's video list never sees an audio effect
    service, line, _props = fx.audio_filters(clip)[0]
    assert service == "sox" and line.startswith("echo ")
