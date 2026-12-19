"""DELIVER's AIFF (0.337.0): an audio-only file in Apple's format, PCM big-endian at the chosen bit depth, read back
with FFmpeg; the page switches to PCM with the format."""
import shutil

import pytest
from test_deliver_audio_formats import render, stream, strength, tone  # noqa: F401 (the fixture)

from pr7ve import deliver
from pr7ve.deliver import Settings

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="needs FFmpeg")


def test_aiff_is_big_endian_pcm_at_its_bit_depth(eng, tone, tmp_path):  # noqa: F811
    for depth in (16, 24, 32):
        path = render(eng, tone, tmp_path, format="aiff", audio="pcm", bit_depth=depth)
        assert path.suffix == ".aiff"
        st, fmt = stream(path)
        assert fmt["format_name"] == "aiff"
        assert st["codec_name"] == f"pcm_s{depth}be"
        assert strength(path, 440) > 0.15 and strength(path, 1000) < 0.003


def test_consumer_props_and_problems(tmp_path):
    s = Settings(name="x", folder=str(tmp_path), format="aiff", video=None, audio="pcm", bit_depth=16)
    assert deliver.consumer_props(s, None)["acodec"] == "pcm_s16be"
    s.format = "wav"
    assert deliver.consumer_props(s, None)["acodec"] == "pcm_s16le"
    assert deliver.AUDIO_FORMATS["aiff"] == "pcm"


def test_page_switches_to_pcm_with_the_format(qapp, tmp_path):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w._autosave.stop()
    try:
        page = w.deliver
        page._set(folder=str(tmp_path), format="flac")
        assert page.settings.audio == "flac"
        page._set(format="aiff")
        assert page.settings.video is None and page.settings.audio == "pcm"
        assert page.combos["bit_depth"].isEnabled()
    finally:
        w.close()


def test_a_video_codec_keeps_the_format_asked_for(qapp, tmp_path):
    """From an audio-only format, asking for a codec and a container in one change keeps both (it used to become
    MP4 / H.264 whatever was asked)."""
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w._autosave.stop()
    try:
        page = w.deliver
        page._set(folder=str(tmp_path), format="aiff")
        page._set(format="mov", video="prores_4444", audio="none")
        s = page.settings
        assert (s.format, s.video, s.audio) == ("mov", "prores_4444", "none")
        page._set(format="aiff")
        page._set(video="h264")                              # a codec alone still picks MP4 / AAC
        assert (page.settings.format, page.settings.audio) == ("mp4", "aac")
    finally:
        w.close()
