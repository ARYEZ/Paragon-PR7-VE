"""Audio classification (0.418.0), as Resolve 20's: sound files read through MLT and called dialogue / music /
effects (measured: pauses, syllable rhythm, how noise-like the spectrum is); kept in metadata, shown in the pool's
AUDIO TYPE column and found by a smart bin's Audio Type rule. One Undo step."""
import wave

import numpy as np
import pytest

from pr7ve import audioclass, pool, smartbins
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError

R = 16000


def sounds(seconds=6, seed=1):
    """Stand-ins: speech (a gliding pitched voice in syllables ~4 a second, phrases with pauses), music (sustained
    pitched notes, no pauses), noise (rain / wind like), hits (bursts of noise), silence."""
    t = np.arange(R * seconds) / R
    rng = np.random.default_rng(seed)
    f0 = 140 + 20 * np.sin(2 * np.pi * 0.7 * t)
    ph = 2 * np.pi * np.cumsum(f0) / R
    voice = sum(np.sin(k * ph) / k for k in range(1, 12))
    speech = 0.3 * voice * np.clip(np.sin(2 * np.pi * 4 * t), 0, None) ** 2 * ((t % 1.5) < 1.1)
    tt = t[:R]
    music = np.concatenate([0.2 * sum(np.sin(2 * np.pi * n * k * tt) / k for k in range(1, 6))
                            * (0.7 + 0.3 * np.exp(-3 * tt)) for n in (220, 277, 330, 440, 330, 277)[:seconds]])
    noise = 0.2 * rng.standard_normal(len(t)) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.3 * t))
    hits = np.zeros(len(t))
    for s in range(0, len(t) - 800, R // 3):
        hits[s:s + 800] = rng.standard_normal(800) * np.exp(-np.arange(800) / 150)
    return {"speech": speech, "music": music, "noise": noise, "hits": hits, "silence": np.zeros(len(t))}


def write(path, x):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(R)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def test_the_rules():
    got = {k: audioclass.classify(x) for k, x in sounds().items()}
    assert got == {"speech": "dialogue", "music": "music", "noise": "effects", "hits": "effects", "silence": None}
    with pytest.raises(EditError, match="short"):
        audioclass.classify(np.zeros(R // 2))


def test_the_window_classifies_files(qapp, tmp_path):
    files = []
    for name, x in sounds().items():
        write(tmp_path / f"{name}.wav", x)
        files.append(str(tmp_path / f"{name}.wav"))
    w = MainWindow(audio=False)
    w._autosave.stop()
    w.sync = True
    w.analyser.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    try:
        w.import_media(files)
        p = w.project
        ids = {m.name.split(".")[0]: m.id for m in p.media.values() if m.kind == "file"}
        steps = len(w.history.undo_stack)
        w.classify_audio(list(ids.values()))
        p = w.project
        assert {k: p.media[i].meta.get("audio_class") for k, i in ids.items()} == {
            "speech": "dialogue", "music": "music", "noise": "effects", "hits": "effects", "silence": None}
        assert len(w.history.undo_stack) == steps + 1 and "1 silent" in w.said[-1][1]
        assert pool.column_text(p.media[ids["speech"]], "audio_class", p.rate) == "Dialogue"
        sb = {"name": "Talk", "match": "all", "rules": [{"field": "audio_class", "op": "is", "value": "dialogue"}]}
        assert [m.id for m in smartbins.items(p, sb)] == [ids["speech"]]
        w.undo()
        assert not any(m.meta.get("audio_class") for m in w.project.media.values())
    finally:
        w.answers["unsaved"] = "discard"
        w.close()
