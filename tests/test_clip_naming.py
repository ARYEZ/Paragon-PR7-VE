"""Individual clips' file names (0.312.0, Resolve's "Filename uses"): the custom name with each clip's name (as
before), the source's name alone, or the custom name numbered in timeline order; names stay unique; the DELIVER page's
FILENAME box sets it and is greyed for a single clip; presets keep it."""
import json

import pytest

from pr7ve import build, deliver
from pr7ve.deliver import Settings
from pr7ve.project import Project


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    for key in ("bands", "red"):
        p.add_media(media[key], build.probe(eng, media[key]))
    p.place("m1", "v1", "a1", 0, 10, 39)
    p.place("m2", "v1", None, 40, 0, 9)
    p.place("m1", "v1", "a1", 50, 60, 69)
    return p


def titles(proj, tmp_path, naming):
    s = Settings(name="reel", folder=str(tmp_path), hardware=False, individual=True, clip_naming=naming)
    return [j.title for j in deliver.clip_jobs(proj, s)]


def test_the_three_rules(proj, tmp_path):
    assert titles(proj, tmp_path, "custom") == ["reel_bands.mp4", "reel_red.mp4", "reel_bands_2.mp4"]
    assert titles(proj, tmp_path, "source") == ["bands.mp4", "red.mp4", "bands_2.mp4"]
    assert titles(proj, tmp_path, "number") == ["reel_0001.mp4", "reel_0002.mp4", "reel_0003.mp4"]


def test_a_taken_name_moves_on(proj, tmp_path):
    (tmp_path / "red.mp4").write_bytes(b"")
    assert titles(proj, tmp_path, "source")[1] == "red_2.mp4"


def test_presets_keep_it(tmp_path):
    s = Settings(name="reel", folder=str(tmp_path), clip_naming="number")
    assert deliver.preset_values(s)["clip_naming"] == "number"


def test_the_page_sets_it(qapp, tmp_path):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w._autosave.stop()
    try:
        page = w.deliver
        page.individual.setChecked(True)
        assert page.clip_naming.isEnabled()
        page.clip_naming.setCurrentIndex(page.clip_naming.findData("source"))
        assert page.settings.clip_naming == "source"
        page.single.setChecked(True)
        assert not page.clip_naming.isEnabled()
    finally:                                        # DELIVER remembers its settings: leave them as they were
        page.clip_naming.setCurrentIndex(page.clip_naming.findData("custom"))
        w.answers["unsaved"] = "discard"
        w.close()
