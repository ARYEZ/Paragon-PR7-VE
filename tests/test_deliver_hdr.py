"""HDR delivery (0.390.0, Resolve's Rec.2020 ST2084 / HLG): the curves (PQ: 203 nits white, 100 nits = 0.508; HLG:
white at 0.75); a render's file is tagged bt2020 / smpte2084 or arib-std-b67 and its picture is the mapped one (a
grey card read back); refused without 10-bit."""
import json
import subprocess

import numpy as np
import pytest

from pr7ve import deliver, hdr
from pr7ve import build
from pr7ve.project import Project
from tests.test_deliver import settings

GREY = 0x80


@pytest.fixture
def grey_project(eng, tmp_path):
    src = tmp_path / "grey.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=0x{GREY:02X}{GREY:02X}{GREY:02X}:"
                    "s=320x180:r=25:d=1", "-pix_fmt", "yuv420p", "-c:v", "libx264", str(src)], check=True)
    p = Project(320, 180)
    p.add_media(str(src), build.probe(eng, str(src)))
    p.place("m1", "v1", None, 0, 0, 9)
    grey = float(np.median(np.array(eng.media(str(src)).picture(3).pixel(160, 90)[:3]))) / 255
    return p, grey


def render(p, folder, name, **kw):
    s = settings(folder, name=name, audio="none", **kw)
    assert deliver.problem(s, p) is None
    deliver.render(job := deliver.make_job(p, s, None))
    assert job.state == "done", job.note
    return folder / f"{name}.{kw['format']}"


def test_curves():
    assert abs(hdr.pq_nits(hdr.pq(np.array(100.0))) - 100) < 1e-6
    assert abs(float(hdr.pq(np.array(100.0))) - 0.5081) < 1e-3
    white = hdr.convert("hdr10", np.array([1.0, 1.0, 1.0]))
    assert np.allclose(hdr.pq_nits(white), 203, atol=0.5)
    assert np.allclose(hdr.convert("hlg", np.array([1.0, 1.0, 1.0])), 0.75, atol=1e-3)
    red = hdr.convert("hdr10", np.array([1.0, 0.0, 0.0]))
    assert red[0] > red[1] > 0 and red[2] > 0          # Rec.709 red sits inside Rec.2020: some green / blue in it
    t = hdr.table("hlg")
    assert t.shape == (33, 33, 33, 3) and t.min() >= 0 and t.max() <= 1


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=color_primaries,color_transfer,color_space,pix_fmt", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)["streams"][0]


def middle_y(path):
    """The first frame's luma signal 0..1 (10-bit studio range read straight from the Y plane)."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt",
                          "yuv420p10le", "-"], capture_output=True, check=True).stdout
    y = np.frombuffer(raw, "<u2")[:320 * 180]
    return (float(np.median(y)) - 64) / 876


@pytest.mark.parametrize("mode, trc", [("hdr10", "smpte2084"), ("hlg", "arib-std-b67")])
def test_render_is_tagged_and_mapped(tmp_path, mode, trc, grey_project):
    p, grey = grey_project
    sdr = render(p, tmp_path, "sdr", format="mp4", video="h265", ten_bit=True)
    got = render(p, tmp_path, "hdr", format="mp4", video="h265", ten_bit=True, hdr=mode)
    info = probe(got)
    assert info["color_primaries"] == "bt2020" and info["color_transfer"] == trc
    assert info["color_space"] == "bt2020nc" and "10" in info["pix_fmt"]
    assert probe(sdr)["color_transfer"] not in ("smpte2084", "arib-std-b67")   # SD here: BT.601
    # the grey's luma signal follows the table
    want = float(np.dot([0.2627, 0.6780, 0.0593], hdr.convert(mode, np.array([grey] * 3))))
    y = middle_y(got)
    assert abs(y - want) < 0.03, (y, want)
    assert abs(middle_y(sdr) - grey) < 0.03 and abs(y - grey) > 0.03


def test_refused_without_ten_bit(grey_project, tmp_path):
    p, _ = grey_project
    s = settings(tmp_path, name="x", format="mp4", video="h265", hdr="hdr10")
    assert "10-bit" in deliver.problem(s, p)
    s.ten_bit = True
    assert deliver.problem(s, p) is None
    assert deliver.consumer_props(s, "libx265")["color_trc"] == "smpte2084"
