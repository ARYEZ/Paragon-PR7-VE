"""Resolve's Gamma Tag on DELIVER (0.325.0): only the file's transfer label changes (ffprobe's color_transfer), the
pixels don't. "" keeps the standard's own (BT.709 for HD)."""
import json
import shutil
import subprocess

import pytest

from pr7ve import deliver
from tests.test_deliver import proj, settings  # noqa: F401  (proj is a fixture)


def stream(path):
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)],
                                     capture_output=True, text=True, check=True).stdout)
    return next(s for s in info["streams"] if s["codec_type"] == "video")


def test_props():
    for tag in ("", "gamma22", "iec61966-2-1"):
        p = deliver.consumer_props(settings("/tmp", gamma_tag=tag), "libx264", 1080)
        assert p["color_trc"] == (tag or "bt709")
        assert p["color_primaries"] == "bt709" and p["colorspace"] == 709    # the rest stays the standard's
    assert "gamma_tag" in deliver.PRESET_FIELDS


@pytest.mark.skipif(not shutil.which("ffprobe"), reason="needs ffprobe")
def test_the_file_says_it(eng, proj, tmp_path):
    seen = {}
    for tag in ("", "gamma22"):
        s = settings(tmp_path, name=f"g{tag or 'std'}", gamma_tag=tag, width=1280, height=720)
        deliver.render(job := deliver.make_job(proj, s, None))
        assert job.state == "done", job.note
        seen[tag] = stream(tmp_path / f"g{tag or 'std'}.mp4")
    assert seen[""].get("color_transfer") == "bt709"
    assert seen["gamma22"].get("color_transfer") == "bt470m"           # H.264's code 4 (gamma 2.2), by its old name
    assert seen["gamma22"].get("color_primaries") == "bt709"
    pics = [eng.media(tmp_path / f"g{t}.mp4").picture(10) for t in ("std", "gamma22")]
    back = [pic.pixel(pic.width // 2, pic.height // 2) for pic in pics]
    assert all(len(px) == 4 for px in back)
    assert max(abs(a - b) for a, b in zip(back[0][:3], back[1][:3])) <= 2      # the same pixels
