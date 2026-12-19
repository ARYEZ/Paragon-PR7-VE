"""Fairlight's Noise Reduction and Voice Isolation (0.297.0): a voice-range tone in steady hiss, hiss alone around
it. After cleaning, the hiss must be far down and the tone kept, measured on what MLT really plays from the new file;
the original file never changes, Undo and Restore Original Sound bring it back."""
import hashlib
import wave

import numpy as np
import pytest
from test_audio_fx import RATE, played

from pr7ve import denoise
from pr7ve.main_window import MainWindow


def noisy(path, seconds=6.0, freq=300, extra=()):
    """Hiss throughout (-30 dBFS RMS), a tone at -12 dBFS from 2 s to 4 s; `extra` = (Hz, dBFS) tones throughout."""
    n = int(RATE * seconds)
    rng = np.random.default_rng(3)
    x = rng.standard_normal(n) * 10 ** (-30 / 20)
    t = np.arange(n) / RATE
    on = (t >= 2) & (t < 4)
    x[on] += np.sin(2 * np.pi * freq * t[on]) * 10 ** (-12 / 20) * np.sqrt(2)
    for f, db in extra:
        x += np.sin(2 * np.pi * f * t) * 10 ** (db / 20) * np.sqrt(2)
    data = np.repeat((np.clip(x, -1, 1) * 32767).astype("<i2")[:, None], 2, axis=1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(data.tobytes())
    return path


def rms_db(x):
    return 20 * np.log10(float(np.sqrt(np.mean(np.asarray(x, float) ** 2))) + 1e-12)


def level_at(x, freq):
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x)))) / len(x) * 4
    f = np.fft.rfftfreq(len(x), 1 / RATE)
    return 20 * np.log10(float(spec[(f > freq - 15) & (f < freq + 15)].max()) + 1e-12)


def noise_part(x):
    return x[int(RATE * 4.5):int(RATE * 5.8)]


def tone_part(x):
    return x[int(RATE * 2.5):int(RATE * 3.8)]


def test_clean_takes_hiss_and_keeps_the_tone(tmp_path):
    path = noisy(tmp_path / "a.wav")
    with wave.open(str(path)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, 2)[:, 0] / 32768
    y = denoise.clean(x, 24.0)
    assert len(y) == len(x)
    assert rms_db(noise_part(y)) < rms_db(noise_part(x)) - 12
    assert level_at(tone_part(y), 300) > level_at(tone_part(x), 300) - 2
    assert np.allclose(denoise.clean(x, 0.0), x)                         # no reduction: the sound as it was


def test_voice_isolation_cuts_outside_the_voice(tmp_path):
    path = noisy(tmp_path / "b.wav", extra=((40, -20), (14000, -24)))  # rumble and a whine, steady throughout
    with wave.open(str(path)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, 2)[:, 0] / 32768
    plain = denoise.clean(x, 24.0, 0.0)
    voice = denoise.clean(x, 24.0, 1.0)
    for f in (40, 14000):
        assert level_at(tone_part(voice), f) < level_at(tone_part(x), f) - 15, f
    assert level_at(tone_part(voice), 300) > level_at(tone_part(x), 300) - 2
    assert rms_db(noise_part(voice)) <= rms_db(noise_part(plain)) + 0.5


def test_out_paths_never_overwrite(tmp_path):
    a = denoise.out_path(tmp_path, "take.wav", False)
    assert a.name == "take (noise reduced).wav"
    a.write_bytes(b"x")
    assert denoise.out_path(tmp_path, "take.wav", False).name == "take (noise reduced) 2.wav"
    assert denoise.out_path(tmp_path, "take.wav", True).name == "take (voice).wav"


@pytest.fixture
def win(qapp, tmp_path):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w.resize(1400, 900)
    w.show()
    w.import_media([str(noisy(tmp_path / "take.wav"))])
    w.append_media("m1")
    qapp.processEvents()
    yield w
    w.player.stop()
    w.close()


def test_window_cleans_swaps_and_goes_back(win, eng, tmp_path):
    original = (tmp_path / "take.wav").read_bytes()
    clip = win.project.audio_tracks()[0].clips[0]
    before = played(eng, win.project, 0, 149)
    win.tl.selected = {clip.id}
    asked = []
    win.answers["clean_audio"] = lambda a: asked.append(a) or {**a, "reduction": 24.0}
    win.acts["noisereduction"].trigger()
    assert asked and asked[0]["isolate"] is False
    c = win.project.audio_tracks()[0].clips[0]
    assert c.props.get("cleaned_from") and win.project.media[c.media].path.endswith("take (noise reduced).wav")
    after = played(eng, win.project, 0, 149)
    assert rms_db(noise_part(after)) < rms_db(noise_part(before)) - 12
    assert level_at(tone_part(after), 300) > level_at(tone_part(before), 300) - 2
    assert (tmp_path / "take.wav").read_bytes() == original              # the original file is never touched
    win.acts["restoresound"].trigger()
    c = win.project.audio_tracks()[0].clips[0]
    assert not c.props.get("cleaned_from") and win.project.media[c.media].path.endswith("take.wav")
    win.undo()
    assert win.project.audio_tracks()[0].clips[0].props.get("cleaned_from")
    win.undo()
    assert not win.project.audio_tracks()[0].clips[0].props.get("cleaned_from")


def test_nothing_chosen_says_so(win):
    win.tl.selected = set()
    win.answers["clean_audio"] = lambda a: pytest.fail("not asked without clips")
    win.acts["voiceisolation"].trigger()
    assert "Choose the audio clips" in win.said[-1][1]
