"""DELIVER's audio options (0.291.0, Resolve's Deliver > Audio): Sample Rate, Bit Depth (PCM), Data Rate (AAC / Opus)
and Channels, read back from the rendered files; checks, presets, the queue's wording and the page's rows."""
import json
import shutil
import subprocess
import wave

import numpy as np
import pytest

from pr7ve import build, deliver
from pr7ve.deliver import Settings
from pr7ve.project import Project
from test_ducking import wav


@pytest.fixture(scope="module")
def tone(tmp_path_factory):
    return wav(tmp_path_factory.mktemp("opts") / "tone.wav", [(2, -6)], 1000)


def project(eng, path):
    p = Project(320, 180)
    m = p.add_media(path, build.probe(eng, path))
    p.place(m.id, "v1", "a1", 0)
    return p


def render(p, folder, name, **kw):
    s = Settings(name=name, folder=str(folder), hardware=False, **{"format": "wav", "video": None, "audio": "pcm",
                                                                    **kw})
    job = deliver.make_job(p, s)
    deliver.render(job)
    assert job.state == "done", job.note
    return job


@pytest.mark.parametrize("rate, depth, channels", [(44100, 16, 1), (96000, 32, 2), (48000, 24, 2)])
def test_wav_files(eng, tone, tmp_path, rate, depth, channels):
    p = project(eng, tone)
    render(p, tmp_path, "out", sample_rate=rate, bit_depth=depth, audio_channels=channels)
    with wave.open(str(tmp_path / "out.wav")) as w:
        assert (w.getframerate(), w.getsampwidth() * 8, w.getnchannels()) == (rate, depth, channels)
        n = w.getnframes()
        raw = w.readframes(n)
    assert abs(n - 2 * rate) <= rate // 10                                  # two seconds at that rate
    b = np.frombuffer(raw, np.uint8).reshape(-1, depth // 8)[::channels]
    top = b[:, -1].astype(np.int8).astype(np.int32)                         # each sample's top byte, signed
    assert np.abs(top).max() > 40                                           # a -6 dBFS tone: about 64 of 127


@pytest.mark.skipif(not shutil.which("ffprobe"), reason="needs ffprobe")
def test_aac_and_opus(eng, tone, tmp_path):
    p = project(eng, tone)
    for name, kw, want in (("a", {"format": "mp4", "video": "h264", "audio": "aac", "sample_rate": 44100,
                                  "audio_channels": 1}, ("aac", 44100, 1)),
                           ("o", {"format": "webm", "video": "vp9", "audio": "opus", "sample_rate": 44100},
                            ("opus", 48000, 2))):                                # Opus stays at 48 kHz
        render(p, tmp_path, name, **kw)
        ext = deliver.FORMATS[kw["format"]][1]
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_streams", "-of", "json",
                              str(tmp_path / f"{name}{ext}")], capture_output=True, text=True, check=True).stdout
        st = json.loads(out)["streams"][0]
        assert (st["codec_name"], int(st["sample_rate"]), st["channels"]) == want


def test_props_checks_presets_and_text(tmp_path):
    s = Settings(folder=str(tmp_path), audio="aac", audio_kbps=128, sample_rate=44100, audio_channels=1)
    p = deliver.consumer_props(s, "libx264", 1080)
    assert (p["ab"], p["frequency"], p["channels"]) == ("128k", 44100, 1)
    assert deliver.consumer_props(Settings(audio="aac"), "libx264")["ab"] == "320k"
    assert deliver.consumer_props(Settings(audio="opus", sample_rate=96000), None)["frequency"] == 48000
    assert deliver.consumer_props(Settings(format="wav", video=None, audio="pcm", bit_depth=16), None)["acodec"] == \
        "pcm_s16le"
    assert deliver.audio_text(s) == "AAC · 128 kb/s · mono · 44.1 kHz"
    assert deliver.audio_text(Settings(audio="pcm", bit_depth=32, sample_rate=96000)) == "PCM · 32-bit · stereo · 96 kHz"
    proj = Project(320, 180)
    for kw, why in (({"sample_rate": 22050}, "sample rate"), ({"audio_channels": 4}, "stereo, mono or 5.1"),
                    ({"audio": "pcm", "format": "mov", "bit_depth": 8}, "bit depth"),
                    ({"audio": "pcm", "format": "mxf", "video": "dnxhr_hq", "bit_depth": 32}, "MXF holds"),
                    ({"audio_kbps": 100}, "data rate")):
        assert why in (deliver.problem(Settings(folder=str(tmp_path), **kw), proj) or ""), kw
    assert {"sample_rate", "bit_depth", "audio_kbps", "audio_channels"} <= set(deliver.PRESET_FIELDS)
    old = Settings.from_dict({})
    assert (old.sample_rate, old.bit_depth, old.audio_kbps, old.audio_channels) == (48000, 24, 0, 2)


def test_page_rows(qapp, tmp_path):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w._autosave.stop()
    try:
        page = w.deliver
        page._set(folder=str(tmp_path), format="mp4", video="h264", audio="aac")
        c = page.combos
        assert c["audio_kbps"].isEnabled() and not c["bit_depth"].isEnabled() and c["sample_rate"].isEnabled()
        c["audio_kbps"].setCurrentIndex(c["audio_kbps"].findData(192))
        c["audio_channels"].setCurrentIndex(c["audio_channels"].findData(1))
        c["sample_rate"].setCurrentIndex(c["sample_rate"].findData(44100))
        assert (page.settings.audio_kbps, page.settings.audio_channels, page.settings.sample_rate) == (192, 1, 44100)
        page._set(format="mov", audio="pcm")
        assert c["bit_depth"].isEnabled() and not c["audio_kbps"].isEnabled()
        page._set(format="webm", video="vp9", audio="opus")
        assert not c["sample_rate"].isEnabled() and c["sample_rate"].currentData() == 48000
        page._set(audio="none")
        assert not c["audio_channels"].isEnabled()
    finally:
        w.answers["unsaved"] = "discard"
        w.close()
