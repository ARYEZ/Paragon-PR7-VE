"""Resolve's Import Folders and Subfolders into Bins (0.339.0): every media file under a folder, each folder's files
in a bin named after its path, natural order, hidden files and folders with no media left out, one Undo step. Real
files in a temp folder, the real window."""
import os
import shutil

import pytest

from pr7ve import bins, folderimport
from pr7ve.project import EditError, Project
from test_color import win  # noqa: F401  (the window fixture)


@pytest.fixture
def shoot(tmp_path, media):
    d = tmp_path / "Shoot"
    (d / "Day 2" / "Cam A").mkdir(parents=True)
    (d / "Empty").mkdir()
    (d / "Notes").mkdir()
    shutil.copy(media["blue"], d / "Clip 10.mp4")
    shutil.copy(media["red"], d / "Clip 2.mp4")
    (d / ".hidden.mp4").write_bytes(b"")
    (d / "Notes" / "notes.txt").write_text("not media")
    shutil.copy(media["blue"], d / "Day 2" / "Interview.mp4")
    shutil.copy(media["red"], d / "Day 2" / "Cam A" / "A001.mp4")
    return d


def test_plan_names_each_folder_by_its_path(shoot):
    groups = folderimport.plan(str(shoot))
    assert [name for name, _ in groups] == ["Shoot", "Shoot / Day 2", "Shoot / Day 2 / Cam A"]
    assert [os.path.basename(p) for p in groups[0][1]] == ["Clip 2.mp4", "Clip 10.mp4"]
    assert folderimport.count(groups) == 4


def test_plan_refuses_a_folder_without_media(tmp_path):
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "a.txt").write_text("no")
    with pytest.raises(EditError):
        folderimport.plan(str(tmp_path / "x"))
    with pytest.raises(EditError):
        folderimport.plan(str(tmp_path / "missing"))


def test_bin_names_fit_and_never_clash():
    p = Project(320, 180)
    p.bins.append("Shoot")
    assert folderimport.bin_name(p, "Shoot", set()) == "Shoot (2)"
    assert folderimport.bin_name(p, "master", set()) == "Master folder"
    long = "A" * 30 + " / " + "Deep folder name here"
    name = folderimport.bin_name(p, long, set())
    assert len(name) <= bins.LONGEST and name.endswith("Deep folder name here") and name.startswith("…")
    assert bins.check_name(p, name) == name                  # a name the bins rules accept


def test_import_folder_fills_a_bin_per_folder(win, shoot):  # noqa: F811
    before = len(win.project.media)
    added = win.import_folder(str(shoot))
    assert len(added) == 4 and len(win.project.media) == before + 4
    by_bin = {}
    for m in added:
        by_bin.setdefault(m.bin, []).append(m.name)
    assert by_bin == {"Shoot": ["Clip 2.mp4", "Clip 10.mp4"], "Shoot / Day 2": ["Interview.mp4"],
                      "Shoot / Day 2 / Cam A": ["A001.mp4"]}
    assert all(m.frames > 0 for m in added)                  # probed for real
    assert win.pool.bin == "Shoot"
    for name in by_bin:
        assert name in win.project.bins
    win.undo()                                               # one step takes it all back
    assert len(win.project.media) == before and "Shoot" not in win.project.bins


def test_import_folder_says_why_when_empty(win, tmp_path):  # noqa: F811
    (tmp_path / "nothing").mkdir()
    said = []
    win._say = lambda kind, text: said.append(text)
    assert win.import_folder(str(tmp_path / "nothing")) == []
    assert said and "no media" in said[0]
    assert "importfolder" in win.acts
