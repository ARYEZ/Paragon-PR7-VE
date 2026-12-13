"""Resolve's Data Levels on DELIVER (0.141.0): Auto / Video store video's 16-235, Full stores 0-255 and says so in
the file. Each render is read back raw (no range conversion) and its brightest luma checked."""
import json
import shutil
import subprocess

import pytest

from pr7ve import build, deliver
from pr7ve.project import Project
from tests.test_deliver import settings

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="needs FFmpeg")


@pytest.fixture
def white(eng, tmp_path):
    from PySide6.QtGui import QColor, QImage
    img = QImage(320, 180, QImage.Format.Format_RGB32)
    img.fill(QColor(255, 255, 255))
    path = tmp_path / "white.png"
    assert img.save(str(path))
    p = Project(320, 180)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    p.place(m.id, "v1", None, 0, 0, 9)
    return p


def brightest(path) -> tuple[int, str]:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-frames:v", "1", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)],
                                     capture_output=True, text=True, check=True).stdout)
    st = next(s for s in info["streams"] if s["codec_type"] == "video")
    return max(raw[:320 * 180]), st.get("color_range", "")


@pytest.mark.parametrize("levels,peak,tag", [("auto", 235, "tv"), ("video", 235, "tv"), ("full", 255, "pc")])
def test_white_lands_where_the_levels_say(white, tmp_path, levels, peak, tag):
    s = settings(tmp_path, video="h264", audio="none", levels=levels)
    deliver.render(job := deliver.make_job(white, s, None))
    assert job.state == "done", job.note
    top, rng = brightest(tmp_path / "out.mp4")
    assert abs(top - peak) <= 3 and rng == tag


def test_props_and_presets():
    p = deliver.consumer_props(settings("/tmp", levels="full"), "libx264", 1080)
    assert p["color_range"] == "pc"
    assert deliver.consumer_props(settings("/tmp"), "libx264", 1080)["color_range"] == "tv"
    assert "levels" in deliver.PRESET_FIELDS
    assert deliver.Settings.from_dict({"levels": "full"}).levels == "full"
    assert deliver.Settings.from_dict({}).levels == "auto"                         # old saved settings


def test_the_page_offers_it(white, tmp_path, qapp):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w._autosave.stop()
    w.answers["unsaved"] = "discard"
    try:
        w._load_project(white)
        page = w.deliver
        page._set(name="x", folder=str(tmp_path), format="mp4", video="h264", audio="none", individual=False)
        box = page.combos["levels"]
        assert box.isEnabled() and [box.itemData(i) for i in range(box.count())] == ["auto", "video", "full"]
        box.setCurrentIndex(box.findData("full"))
        assert page.settings.levels == "full"
        page._set(format="dpx")                          # an image sequence: RGB, no levels to choose
        assert not page.combos["levels"].isEnabled()
        page._set(format="mp4", levels="auto")
    finally:
        w.close()
