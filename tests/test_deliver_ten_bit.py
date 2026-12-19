"""10-bit renders on DELIVER (0.331.0), as Resolve's Encoding Profile Main10 for H.265 and its 10-bit AV1 / VP9: the
file really is 10-bit (ffprobe's pixel format and profile) and still shows the timeline's picture; codecs without a
10-bit choice here ignore the box."""
import json
import subprocess

import pytest
from conftest import close_to

from pr7ve import build, deliver
from pr7ve.project import Project
from tests.test_deliver import settings


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=pix_fmt,profile", "-of", "json", str(path)], capture_output=True, text=True)
    return json.loads(out.stdout)["streams"][0]


@pytest.mark.parametrize("video,fmt,profile", [("h265", "mp4", "Main 10"), ("av1", "mkv", None),
                                               ("vp9", "webm", "Profile 2")])
def test_ten_bit_files(eng, media, tmp_path, video, fmt, profile):
    p = Project(320, 180)
    p.add_media(media["red"], build.probe(eng, media["red"]))
    p.place("m1", "v1", "a1", 0, 0, 9)
    for ten in (False, True):
        s = settings(tmp_path, name=f"{video}{int(ten)}", format=fmt, video=video, audio="none", ten_bit=ten)
        assert deliver.problem(s, p) is None
        deliver.render(job := deliver.make_job(p, s, None))
        assert job.state == "done", job.note
    path = tmp_path / f"{video}1.{fmt}"
    assert probe(tmp_path / f"{video}0.{fmt}")["pix_fmt"] == "yuv420p"
    got = probe(path)
    assert got["pix_fmt"] == "yuv420p10le"
    if profile:
        assert got["profile"] == profile
    eight, ten = (eng.media(tmp_path / f"{video}{n}.{fmt}").picture(5) for n in (0, 1))
    a, b = (pic.pixel(pic.width // 2, pic.height // 2) for pic in (eight, ten))
    assert close_to(b, (255, 0, 0)), (video, b)               # still the red clip
    assert max(abs(x - y) for x, y in zip(a[:3], b[:3])) <= 6, (a, b)   # and as the 8-bit file shows it


def test_props_and_where_it_applies():
    s = deliver.Settings(video="h264", ten_bit=True)
    assert not deliver.can_ten_bit(s)
    assert deliver.consumer_props(s, "libx264")["pix_fmt"] == "yuv420p"
    s = deliver.Settings(format="mp4", video="h265", ten_bit=True)
    assert deliver.can_ten_bit(s)
    assert deliver.consumer_props(s, "libx265")["pix_fmt"] == "yuv420p10le"
    p = deliver.consumer_props(s, "hevc_nvenc")
    assert p["pix_fmt"] == "p010le" and p["profile"] == "main10"
    assert deliver.consumer_props(deliver.Settings(format="mp4", video="h265"), "libx265")["pix_fmt"] == "yuv420p"
    assert "ten_bit" in deliver.PRESET_FIELDS
