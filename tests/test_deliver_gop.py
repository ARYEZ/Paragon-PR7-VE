"""Resolve's H.264 / H.265 advanced settings on DELIVER (0.156.0): Key Frames every N, Frame reordering and Encoding
Profile, each read back from the rendered file with ffprobe."""
import json
import shutil
import subprocess

import pytest

from pr7ve import deliver
from pr7ve.project import Project
from tests.test_deliver import settings
from tests.test_deliver_bitrate import noisy  # noqa: F401  (fixture)

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="needs FFmpeg")


def frames(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_frames", "-show_entries",
                          "frame=key_frame,pict_type", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)["frames"]


def profile(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_streams", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)["streams"][0].get("profile", "")


@pytest.mark.parametrize("video", ["h264", "h265"])
def test_key_frames_and_reordering(noisy, tmp_path, video):
    s = settings(tmp_path, video=video, audio="none", keyframes=10, reorder=False, name="gop")
    deliver.render(job := deliver.make_job(noisy, s, None))
    assert job.state == "done", job.note
    f = frames(tmp_path / "gop.mp4")
    keys = [i for i, x in enumerate(f) if x["key_frame"]]
    assert keys == list(range(0, len(f), 10))
    assert all(x["pict_type"] != "B" for x in f)
    s = settings(tmp_path, video=video, audio="none", name="auto")            # Automatic, with reordering
    deliver.render(job := deliver.make_job(noisy, s, None))
    f = frames(tmp_path / "auto.mp4")
    assert any(x["pict_type"] == "B" for x in f)


def test_profile(noisy, tmp_path):
    for key, expected in (("baseline", "Baseline"), ("high", "High"), ("main", "Main")):
        s = settings(tmp_path, video="h264", audio="none", profile=key, name=key)
        deliver.render(job := deliver.make_job(noisy, s, None))
        assert job.state == "done", job.note
        assert expected in profile(tmp_path / f"{key}.mp4")


def test_props_problems_presets_and_page(noisy, tmp_path, qapp):
    p = deliver.consumer_props(settings("/tmp", keyframes=48, reorder=False, profile="high"), "libx264", 1080)
    assert p["g"] == 48 and p["bf"] == 0 and p["profile"] == "high" and p["sc_threshold"] == 0
    assert "profile" not in deliver.consumer_props(settings("/tmp", video="h265", profile="high"), "libx265", 1080)
    assert "g" not in deliver.consumer_props(settings("/tmp", format="mov", video="prores", keyframes=5),
                                             "prores_ks", 1080)
    assert {"keyframes", "reorder", "profile"} <= set(deliver.PRESET_FIELDS)
    old = deliver.Settings.from_dict({})
    assert old.keyframes == 0 and old.reorder and old.profile == "auto"
    assert "Key frames" in deliver.problem(settings("/tmp", keyframes=-1), Project(320, 180))
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w._autosave.stop()
    w.answers["unsaved"] = "discard"
    try:
        w._load_project(noisy)
        page = w.deliver
        page._set(name="x", folder=str(tmp_path), format="mp4", video="h264", audio="none", individual=False,
                  keyframes=0, reorder=True, profile="auto")
        assert page.key_every.isEnabled() and not page.keyframes.isEnabled() and page.reorder.isChecked()
        page.key_every.setChecked(True)
        page.keyframes.setValue(12)
        page.reorder.setChecked(False)
        page.combos["profile"].setCurrentIndex(page.combos["profile"].findData("main"))
        assert (page.settings.keyframes, page.settings.reorder, page.settings.profile) == (12, False, "main")
        page._set(video="h265")
        assert not page.combos["profile"].isEnabled() and page.key_every.isEnabled()
        page._set(format="mov", video="prores")
        assert not page.key_every.isEnabled() and not page.reorder.isEnabled()
    finally:
        w.close()
