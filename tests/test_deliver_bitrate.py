"""Resolve's Restrict to X Kb/s on DELIVER (0.144.0): the video is held to an average bit rate instead of a quality.
A noisy source (where CRF would spend far more) is rendered at two rates and each file's video bit rate read back."""
import json
import shutil
import subprocess

import pytest

from pr7ve import build, deliver
from pr7ve.project import Project
from tests.test_deliver import settings

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="needs FFmpeg")


@pytest.fixture
def noisy(eng, tmp_path):
    if not shutil.which("ffmpeg"):     # the fixture is shared: other modules' tests skip too
        pytest.skip("needs FFmpeg to write the test file")
    path = tmp_path / "noise.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=25:duration=3",
                    "-vf", "noise=alls=60:allf=t", "-c:v", "libx264", "-crf", "4", "-pix_fmt", "yuv420p",
                    str(path)], check=True)
    p = Project(640, 360)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    p.place(m.id, "v1", None, 0, 0, 74)
    return p


def video_kbps(path) -> float:
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json",
                                      str(path)], capture_output=True, text=True, check=True).stdout)
    st = next(s for s in info["streams"] if s["codec_type"] == "video")
    return int(st.get("bit_rate") or info["format"]["bit_rate"]) / 1000


@pytest.mark.parametrize("video", ["h264", "h265"])
def test_the_render_keeps_to_the_rate(noisy, tmp_path, video):
    rates = {}
    for kbps in (300, 3000):
        s = settings(tmp_path, video=video, audio="none", bitrate=kbps, name=f"r{kbps}")
        deliver.render(job := deliver.make_job(noisy, s, None))
        assert job.state == "done", job.note
        rates[kbps] = video_kbps(tmp_path / f"r{kbps}.mp4")
    for kbps, got in rates.items():
        assert 0.6 * kbps <= got <= 1.4 * kbps, rates
    s = settings(tmp_path, video=video, audio="none", quality=18, name="auto")         # Automatic: far above both
    deliver.render(job := deliver.make_job(noisy, s, None))
    assert video_kbps(tmp_path / "auto.mp4") > 2 * rates[3000]


def test_props_problems_and_presets():
    p = deliver.consumer_props(settings("/tmp", bitrate=5000), "libx264", 1080)
    assert p["vb"] == "5000k" and p["maxrate"] == "7500k" and p.get("crf") is None
    assert "crf" in deliver.consumer_props(settings("/tmp"), "libx264", 1080)
    n = deliver.consumer_props(settings("/tmp", bitrate=5000), "h264_nvenc", 1080)
    assert n["vb"] == "5000k" and "cq" not in n and n.get("crf") is None
    # intermediate codecs and sequences have no rate to restrict
    assert "vb" not in deliver.consumer_props(settings("/tmp", format="mov", video="prores", bitrate=5000),
                                              "prores_ks", 1080)
    assert deliver.restricted(settings("/tmp", format="dpx", bitrate=5000)) == 0
    assert "bitrate" in deliver.PRESET_FIELDS
    assert deliver.Settings.from_dict({}).bitrate == 0                                   # old saved settings
    p = Project(320, 180)
    assert "between 100" in deliver.problem(settings("/tmp", bitrate=5), p)


def test_the_page_offers_it(noisy, tmp_path, qapp):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w._autosave.stop()
    w.answers["unsaved"] = "discard"
    try:
        w._load_project(noisy)
        page = w.deliver
        page._set(name="x", folder=str(tmp_path), format="mp4", video="h264", audio="none", individual=False,
                  bitrate=0)
        assert page.restrict.isEnabled() and not page.restrict.isChecked()
        assert page.quality.isEnabled() and not page.bitrate.isEnabled()
        page.restrict.setChecked(True)
        assert page.settings.bitrate == page.bitrate.value() and not page.quality.isEnabled()
        page.bitrate.setValue(8000)
        assert page.settings.bitrate == 8000
        page.restrict.setChecked(False)
        assert page.settings.bitrate == 0 and page.quality.isEnabled()
        page._set(format="mov", video="prores")
        assert not page.restrict.isEnabled()
        page._set(format="mp4", video="h264")
    finally:
        w.close()
