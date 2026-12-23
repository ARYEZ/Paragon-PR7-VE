"""Fairlight's Dialogue Matcher (Timeline > Dialogue Matcher: Learn Reference / Match to Reference): a dull, quiet take
is given a bright, louder reference's tone and level, measured on the WAV it then plays; pauses don't pull the match;
the change is one Undo step and Restore Original Sound goes back."""
import wave

import numpy as np
import pytest

from pr7ve import matcher
from test_window import win  # noqa: F401  (the window fixture)

RATE = 48000


def noise(seconds=3.0, seed=1):
    return np.random.default_rng(seed).standard_normal(int(seconds * RATE)).astype(np.float32) * 0.1


def dull(x, cutoff=2000.0, level=0.3):
    X = np.fft.rfft(x)
    X[np.fft.rfftfreq(len(x), 1 / RATE) > cutoff] *= 0.1
    return (np.fft.irfft(X, len(x)) * level).astype(np.float32)


def tilt(prof) -> float:
    return prof["bands"][-3] - prof["bands"][5]               # ~10 kHz against ~160 Hz


def test_tone_and_level_follow_the_reference():
    ref, take = noise(), dull(noise(seed=2))
    target = matcher.profile(ref)
    out = matcher.profile(matcher.match(take, target))
    assert abs(tilt(matcher.profile(take)) - tilt(target)) > 15        # very different before
    assert abs(tilt(out) - tilt(target)) < 2.5
    assert out["rms"] == pytest.approx(target["rms"], abs=0.5)


def test_pauses_do_not_count():
    ref = noise()
    gappy = ref.copy()
    gappy[RATE // 2:RATE * 2] *= 0.0005                                # a long pause in the middle
    a, b = matcher.profile(ref), matcher.profile(gappy)
    assert b["rms"] == pytest.approx(a["rms"], abs=1.0)


def wav(path, x):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())
    return path


def test_the_window_learns_and_matches(win, tmp_path):  # noqa: F811
    from pr7ve import denoise, mlt
    win.sync = True
    ref = wav(tmp_path / "ref.wav", noise())
    take = wav(tmp_path / "take.wav", dull(noise(seed=2)))
    win.import_media([str(ref), str(take)])
    win.append_media("m1")
    win.append_media("m2")
    a1 = win.project.audio_tracks()[0]
    first, second = a1.clips[0], a1.clips[1]
    win.tl.selected = {first.id}
    win.learn_dialogue()
    assert win.dialogue_ref["name"] == "ref.wav"
    win.tl.selected = {second.id}
    win.match_dialogue()
    c = win.project.find(second.id)[1]
    assert c.media != "m2" and c.props.get("cleaned_from")
    eng = mlt.Engine(64, 36, win.project.fps)
    got = matcher.profile(denoise.read(eng, win.project.media[c.media].path, c.src_in, c.src_out))
    assert abs(tilt(got) - tilt(win.dialogue_ref["profile"])) < 3
    win.undo()
    assert win.project.find(second.id)[1].media == "m2"
