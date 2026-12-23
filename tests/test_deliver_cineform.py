"""GoPro CineForm in DELIVER (0.403.0), as Resolve offers it: YUV 10-bit and RGB 12-bit (with alpha) in MOV / MKV.
Renders read back with ffprobe and against the timeline's pictures."""
import json
import subprocess

import pytest
from conftest import band, close_to

from pr7ve import build, deliver
from tests.test_deliver import codecs, proj, settings  # noqa: F401  (proj is a fixture)
from tests.test_deliver_alpha import proj as gap_proj  # noqa: F401  (a fixture: bands, then nothing)


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=codec_name,pix_fmt", "-of", "json", str(path)], capture_output=True, check=True)
    return json.loads(out.stdout)["streams"][0]


@pytest.mark.parametrize("video, fmt, pix", [("cineform", "mov", "yuv422p10le"), ("cineform_rgb", "mkv", "gbrp12le")])
def test_renders_read_back(eng, proj, tmp_path, video, fmt, pix):
    s = settings(tmp_path, format=fmt, video=video, audio="pcm", range="inout")
    assert deliver.problem(s, proj, (0, 24)) is None
    deliver.render(job := deliver.make_job(proj, s, (0, 24)))
    assert job.state == "done", job.note
    out = tmp_path / f"out{deliver.FORMATS[fmt][1]}"
    assert probe(out) == {"codec_name": "cfhd", "pix_fmt": pix}
    back = eng.media(out)
    assert back.length == 25 and codecs(back)["audio"].startswith("pcm_")
    timeline = build.Timeline(eng, proj).producer
    for n in (0, 12, 24):
        assert close_to(back.picture(n).pixel(160, 90), timeline.picture(n).pixel(160, 90)[:3], 6), n
        assert close_to(back.picture(n).pixel(160, 90), band(n), 30), n


def test_rgb_has_no_alpha(eng, gap_proj, tmp_path):
    """Asked for alpha, CineForm RGB still writes 12-bit RGB without it (Windows' FFmpeg can't decode CineForm with
    alpha); the gap is black, as without the box. Read back through MLT, as PR7-VE reads it: Windows' ffmpeg.exe
    crashes turning 12-bit CineForm RGB into rgba."""
    s = settings(tmp_path, format="mov", video="cineform_rgb", audio="none", alpha=True, range="inout")
    assert not deliver.can_alpha(s) and not deliver.can_alpha(settings(tmp_path, format="mov", video="cineform"))
    deliver.render(job := deliver.make_job(gap_proj, s, (95, 115)))
    assert job.state == "done", job.note
    out = tmp_path / "out.mov"
    assert probe(out)["pix_fmt"] == "gbrp12le"
    back = eng.media(out)
    assert back.length == 21
    assert max(back.picture(10).pixel(160, 90)[:3]) <= 3


def test_settings_and_containers(proj, tmp_path):
    p = deliver.consumer_props(settings(tmp_path, format="mov", video="cineform"), "cfhd")
    assert p["vcodec"] == "cfhd" and p["quality"] == deliver.CINEFORM_QUALITY and p["pix_fmt"] == "yuv422p10le"
    assert "can't hold" in deliver.problem(settings(tmp_path, format="mp4", video="cineform", audio="aac"), proj)
    assert "cineform" in deliver.INTERMEDIATE                # no quality / bit rate boxes on the page
