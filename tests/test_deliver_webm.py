"""WebM on DELIVER (0.200.0): VP9 picture and Opus sound (AV1 also goes in WebM, VP9 / Opus in MKV), each render read
back through MLT: the frames, the codecs, the length and the sound."""
import pytest
from conftest import band, close_to

from pr7ve import build, deliver
from tests.test_deliver import codecs, peak, proj, settings  # noqa: F401  (proj is a fixture)


@pytest.mark.parametrize("fmt", ["webm", "mkv"])
def test_vp9_and_opus_read_back(eng, proj, tmp_path, fmt):
    s = settings(tmp_path, format=fmt, video="vp9", audio="opus", range="inout")
    assert deliver.problem(s, proj, (0, 24)) is None
    deliver.render(job := deliver.make_job(proj, s, (0, 24)))
    assert job.state == "done", job.note
    back = eng.media(tmp_path / f"out{deliver.FORMATS[fmt][1]}")
    assert back.length == 25
    assert codecs(back) == {"video": "vp9", "audio": "opus"}
    timeline = build.Timeline(eng, proj).producer
    for n in (0, 12, 24):                              # the same picture as the timeline (VP9 is near-lossless here)
        assert close_to(back.picture(n).pixel(160, 90), timeline.picture(n).pixel(160, 90)[:3], 8), n
        assert close_to(back.picture(n).pixel(160, 90), band(n), 30), n


def test_quality_and_rate_settings():
    p = deliver.consumer_props(settings("/tmp", format="webm", video="vp9", audio="opus", quality=18), "libvpx-vp9")
    assert p["vcodec"] == "libvpx-vp9" and p["crf"] == 31 and p["b"] == 0 and p["acodec"] == "libopus"
    assert p["f"] == "webm" and "movflags" not in p
    p = deliver.consumer_props(settings("/tmp", format="webm", video="vp9", audio="opus", bitrate=4000),
                               "libvpx-vp9")
    assert p["vb"] == "4000k" and p.get("crf") is None and "b" not in p


def test_webm_takes_only_its_codecs(proj, tmp_path):
    assert "can't hold" in deliver.problem(settings(tmp_path, format="webm", video="h264", audio="opus"), proj)
    assert "can't hold" in deliver.problem(settings(tmp_path, format="webm", video="vp9", audio="aac"), proj)
    assert "can't hold" in deliver.problem(settings(tmp_path, format="mp4", video="vp9", audio="aac"), proj)
    assert deliver.problem(settings(tmp_path, format="webm", video="av1", audio="none"), proj) is None
