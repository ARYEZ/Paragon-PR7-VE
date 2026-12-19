"""DELIVER's FLAC and MP3 (0.335.0): audio-only files beside WAVE, read back with FFmpeg (codec, bit depth, data
rate, the tone's frequency); the page switches codec with the format."""
import json
import shutil
import subprocess

import numpy as np
import pytest
from test_ducking import wav

from pr7ve import build, deliver
from pr7ve.deliver import Settings
from pr7ve.project import Project

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="needs FFmpeg")


@pytest.fixture(scope="module")
def tone(tmp_path_factory):
    return wav(tmp_path_factory.mktemp("af") / "tone.wav", [(3, -12)], 440)


def stream(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_streams", "-show_format", "-of",
                          "json", str(path)], capture_output=True, text=True, check=True).stdout
    data = json.loads(out)
    return data["streams"][0], data["format"]


def strength(path, freq, rate=48000):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32)
    mid = x[rate // 2: rate // 2 + rate]
    t = np.arange(len(mid)) / rate
    return 2 * abs(np.mean(mid * np.exp(-2j * np.pi * freq * t)))


def render(eng, tone, folder, **kw):
    p = Project(320, 180)
    m = p.add_media(str(tone), build.probe(eng, str(tone)))
    p.place(m.id, None, "a1", 0)
    s = deliver.apply_preset(Settings(name="mix", folder=str(folder), hardware=False), "AUDIO ONLY")
    for k, v in kw.items():
        setattr(s, k, v)
    assert deliver.problem(s, p) is None
    job = deliver.make_job(p, s)
    deliver.render(job)
    assert job.state == "done", job.note
    return folder / f"mix{deliver.FORMATS[s.format][1]}"


def test_flac_is_lossless_at_its_bit_depth(eng, tone, tmp_path):
    for depth, fmt in ((16, "s16"), (24, "s32")):
        path = render(eng, tone, tmp_path, format="flac", audio="flac", bit_depth=depth)
        st, _ = stream(path)
        assert st["codec_name"] == "flac" and st["sample_fmt"] == fmt
        if depth == 24:
            assert st.get("bits_per_raw_sample") == "24"
        assert strength(path, 440) > 0.15 and strength(path, 1000) < 0.003


def test_mp3_at_its_data_rate(eng, tone, tmp_path):
    path = render(eng, tone, tmp_path, format="mp3", audio="mp3", audio_kbps=192)
    st, fmt = stream(path)
    assert st["codec_name"] == "mp3"
    assert abs(int(st["bit_rate"]) - 192000) < 10000
    assert 2.5 < float(fmt["duration"]) < 3.5
    assert strength(path, 440) > 0.15


def test_formats_take_only_their_codec(tmp_path):
    p = Project(320, 180)
    s = Settings(folder=str(tmp_path), format="flac", video=None, audio="aac")
    assert "can't hold" in deliver.problem(s, p)
    s = Settings(folder=str(tmp_path), format="mp4", video="h264", audio="flac")
    assert "can't hold" in deliver.problem(s, p)
    assert deliver.audio_text(Settings(format="flac", video=None, audio="flac", bit_depth=24)).startswith("FLAC · 24-bit")
    assert "320 kb/s" in deliver.audio_text(Settings(format="mp3", video=None, audio="mp3"))


def test_the_page_switches_the_codec_with_the_format(qapp, tmp_path):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w._autosave.stop()
    try:
        page = w.deliver
        page._set(folder=str(tmp_path), format="mp3")
        assert page.settings.video is None and page.settings.audio == "mp3"
        c = page.combos
        assert c["audio_kbps"].isEnabled() and not c["bit_depth"].isEnabled()
        page._set(format="flac")
        assert page.settings.audio == "flac" and c["bit_depth"].isEnabled() and not c["audio_kbps"].isEnabled()
        page._set(video=None)                              # already sound only: the format stays
        assert page.settings.format == "flac"
        page._set(video="h264")
        assert page.settings.format == "mp4" and page.settings.audio == "aac"
        page._set(format="wav")
        assert page.settings.audio == "pcm"
    finally:
        w.close()
