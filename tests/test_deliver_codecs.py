"""Resolve's intermediate codecs on DELIVER (0.118.0): every ProRes flavour and DNxHR LB ... 444, in MOV, MKV and MXF
OP1a. Each render is read back: the frames, and the profile / pixel format FFprobe reports."""
import json
import shutil
import subprocess

import pytest
from conftest import band, close_to

from pr7ve import deliver
from pr7ve.deliver import INTERMEDIATE, TAKES
from tests.test_deliver import codecs, proj, settings  # noqa: F401  (proj is a fixture)


def stream(path):
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)],
                                     capture_output=True, text=True, check=True).stdout)
    return next(s for s in info["streams"] if s["codec_type"] == "video")


PROFILES = {"prores_proxy": "Proxy", "prores_lt": "LT", "prores_422": "Standard", "prores": "HQ",
            "prores_4444": "4444", "dnxhr_lb": "DNXHR LB", "dnxhr_sq": "DNXHR SQ", "dnxhr_hq": "DNXHR HQ",
            "dnxhr_hqx": "DNXHR HQX", "dnxhr_444": "DNXHR 444"}


def test_every_intermediate_has_its_profile():
    for key in INTERMEDIATE:
        p = deliver.consumer_props(settings("/tmp", format="mov", video=key, audio="pcm"),
                                   deliver.VIDEO[key][1], 1080)
        own = "quality" if key in deliver.CINEFORM else "profile"          # CineForm's level is its quality
        assert p[own] == INTERMEDIATE[key][0] and p["pix_fmt"] == INTERMEDIATE[key][1], key
    assert TAKES["mxf"][0] == deliver.DNXHR and "aac" not in TAKES["mxf"][1]


@pytest.mark.skipif(not shutil.which("ffprobe"), reason="needs ffprobe")
@pytest.mark.parametrize("fmt,video", [("mov", "prores_lt"), ("mov", "prores_4444"), ("mxf", "dnxhr_hq"),
                                       ("mxf", "dnxhr_444"), ("mkv", "dnxhr_sq")])
def test_renders_read_back(eng, proj, tmp_path, fmt, video):
    s = settings(tmp_path, format=fmt, video=video, audio="pcm", range="inout")
    assert deliver.problem(s, proj, (0, 24)) is None
    deliver.render(job := deliver.make_job(proj, s, (0, 24)))
    assert job.state == "done", job.note
    out = tmp_path / f"out{deliver.FORMATS[fmt][1]}"
    back = eng.media(out)
    assert back.length == 25
    assert close_to(back.picture(12).pixel(160, 90), band(12))
    want = "prores" if video.startswith("prores") else "dnxhd"
    assert codecs(back)["video"] == want
    st = stream(out)
    assert st.get("profile") == PROFILES[video], st.get("profile")
    # FFprobe reports ProRes 4444 as 12-bit (the decoder's format); the chroma layout is what was asked for
    want_pix = INTERMEDIATE[video][1]
    assert st["pix_fmt"][:7] == want_pix[:7] if video == "prores_4444" else st["pix_fmt"] == want_pix


def test_problems(proj, tmp_path):
    assert "can't hold" in deliver.problem(settings(tmp_path, format="mxf", video="prores", audio="pcm"), proj)
    assert "can't hold" in deliver.problem(settings(tmp_path, format="mxf", video="dnxhr_hq", audio="aac"), proj)
    assert "can't hold" in deliver.problem(settings(tmp_path, format="mp4", video="dnxhr_hq", audio="aac"), proj)
