"""DELIVER's 5.1 (upmixed): the stereo mix written as six channels in FFmpeg's order (FL FR FC LFE BL BR): the fronts
as mixed, the centre both sides at -3 dB, no LFE, the rears the sides at -6 dB; WAV and AAC hold it, MP3 / Opus are
refused. Measured on the rendered files (440 Hz left, 1 kHz right)."""
import shutil
import subprocess

import numpy as np
import pytest

from pr7ve import deliver
from pr7ve.deliver import Settings
from test_channel_mapping import RATE, peak_hz, project, two_tones  # noqa: F401  (fixture)
from test_deliver_audio_options import render


def channels_of(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le", "-ac", "6", "-ar", str(RATE), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16).reshape(-1, 6).astype(np.float64) / 32768


def rms(x):
    return float(np.sqrt((x[RATE // 4: RATE] ** 2).mean()))


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
@pytest.mark.parametrize("fmt, audio, ext", [("wav", "pcm", "wav"), ("mp4", "aac", "mp4")])
def test_six_channels(eng, two_tones, tmp_path, fmt, audio, ext):
    p, _m = project(eng, two_tones)
    kw = {"format": fmt, "audio": audio, "audio_channels": 6}
    if fmt == "mp4":
        kw["video"] = "h264"
    render(p, tmp_path, "s", **kw)
    out = tmp_path / f"s.{ext}"
    info = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=channels",
                           "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout.strip()
    assert info == "6"
    a = channels_of(out)
    fl, fr, fc, lfe, bl, br = (a[:, i] for i in range(6))
    assert peak_hz(fl) == pytest.approx(440, abs=5) and peak_hz(fr) == pytest.approx(1000, abs=5)
    assert peak_hz(bl) == pytest.approx(440, abs=5) and peak_hz(br) == pytest.approx(1000, abs=5)
    assert rms(lfe) < 1e-3
    assert 20 * np.log10(rms(bl) / rms(fl)) == pytest.approx(-6, abs=1)
    assert 20 * np.log10(rms(fc) / rms(fl)) == pytest.approx(-6, abs=1.5)   # half of each side, at -3 dB


def test_codecs_that_cant_hold_it(eng, two_tones, tmp_path):
    p, _m = project(eng, two_tones)
    for audio, fmt in (("mp3", "mp3"), ("opus", "webm")):
        s = Settings(folder=str(tmp_path), format=fmt, video=None if fmt == "mp3" else "vp9", audio=audio,
                     audio_channels=6)
        assert "5.1" in (deliver.problem(s, p) or "")
    assert deliver.AUDIO_CHANNELS[6].startswith("5.1")
