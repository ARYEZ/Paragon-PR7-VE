"""Two-pass H.264 (0.455.0, Resolve's Multi-pass encode): with Restrict to, the first pass writes x264's statistics,
the second uses them; the statistics and the throwaway first file are gone afterwards, the progress runs once to the
end, and the bit rate lands on the target at least as well as one pass does."""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from pr7ve import build, deliver
from pr7ve.project import Project
from tests.test_deliver import settings

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="needs FFmpeg")


@pytest.fixture
def noisy(eng, tmp_path):
    path = tmp_path / "noise.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25:duration=4",
                    "-vf", "noise=alls=60:allf=t", "-c:v", "libx264", "-crf", "4", "-pix_fmt", "yuv420p",
                    str(path)], check=True)
    p = Project(320, 180)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    p.place(m.id, "v1", None, 0, 0, 99)
    return p


def kbps(path) -> float:
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)],
                                     capture_output=True, text=True, check=True).stdout)
    return int(next(s for s in info["streams"] if s["codec_type"] == "video")["bit_rate"]) / 1000


def test_two_passes_hit_the_rate(noisy, tmp_path, monkeypatch):
    made = []
    real = tempfile.mkdtemp
    monkeypatch.setattr(tempfile, "mkdtemp", lambda **kw: made.append(real(**kw)) or made[-1])
    seen = []
    s = settings(tmp_path, video="h264", audio="aac", bitrate=400, two_pass=True, name="two")
    assert deliver.can_two_pass(s)
    deliver.render(job := deliver.make_job(noisy, s, None), progress=lambda j: seen.append(j.done))
    assert job.state == "done", job.note
    assert made and not Path(made[0]).exists()                   # statistics cleaned up
    assert sorted(p.name for p in tmp_path.iterdir()) == ["noise.mp4", "two.mp4"]
    assert seen == sorted(seen) and job.done == job.frames         # one bar over both passes
    two = kbps(tmp_path / "two.mp4")
    deliver.render(deliver.make_job(noisy, settings(tmp_path, video="h264", audio="none", bitrate=400, name="one"),
                                    None))
    one = kbps(tmp_path / "one.mp4")
    assert abs(two - 400) <= abs(one - 400) + 15 and 0.85 * 400 <= two <= 1.15 * 400, (one, two)
    sound = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json",
                                       str(tmp_path / "two.mp4")], capture_output=True, text=True).stdout)
    assert any(st["codec_type"] == "audio" for st in sound["streams"])      # the second pass keeps the sound


def test_only_restricted_h264():
    assert not deliver.can_two_pass(deliver.Settings(video="h264", bitrate=0))
    assert not deliver.can_two_pass(deliver.Settings(video="h265", bitrate=4000))
    assert not deliver.can_two_pass(deliver.Settings(video="prores_422", bitrate=4000))
    assert "two_pass" in deliver.PRESET_FIELDS
