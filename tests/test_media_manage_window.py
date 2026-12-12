"""Relink Media and Media Management in the real window (offscreen) on real media: a moved file shows MEDIA OFFLINE
and plays black, Relink finds it and the viewer shows it again; Media Management copies / moves the used files and the
project then plays from the new ones; an Undo afterwards keeps the new paths."""
import os
import shutil

import pytest

from pr7ve.main_window import MainWindow


@pytest.fixture
def win(qapp):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    w.resize(1400, 900)
    w.show()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def centre(win):
    img = win.viewer.image
    c = img.pixelColor(img.width() // 2, img.height() // 2)
    return c.red(), c.green(), c.blue()


@pytest.fixture
def own(media, tmp_path):
    """Copies of the test media this test may move about."""
    d = tmp_path / "shoot" / "Day 1"
    d.mkdir(parents=True)
    return {k: shutil.copy(media[k], d / media[k].name) for k in ("red", "blue")}


def move_shoot(win, tmp_path):
    """The folder moves while the project is closed (Windows won't move files a program has open): the project is
    closed, the folder renamed, the project opened again from its saved dict."""
    from pr7ve.project import Project
    d = win.project.to_dict()
    win._load_project(Project(1920, 1080, (25, 1)))
    os.rename(tmp_path / "shoot", tmp_path / "moved")
    win._load_project(Project.from_dict(d))


def test_offline_then_relinked(qapp, win, own, tmp_path):
    win.import_media([own["red"], own["blue"]])        # m1 red, m2 blue
    win.append_media("m1")
    win.seek(5)
    qapp.processEvents()
    assert centre(win)[0] > 200
    move_shoot(win, tmp_path)                           # the drive letter changed, say
    win.append_media("m2")                              # an edit made while offline: its Undo snapshot holds old paths
    assert win.pool.offline == {"m1", "m2"} and win.tl.offline == {"m1", "m2"}
    win.answers["relink_folder"] = str(tmp_path / "moved")
    win.acts["relink"].trigger()
    assert win.pool.offline == set() and win.tl.offline == set()
    assert win.project.media["m1"].path == str(tmp_path / "moved" / "Day 1" / "red.mp4")
    assert win.modified
    win.seek(6)
    qapp.processEvents()
    r, g, b = centre(win)
    assert r > 200 and g < 60 and b < 60
    assert "Relinked 2 of 2" in win.said[-1][1]
    win.undo()                                          # the second append undone; the paths stay the found ones
    assert len(win.project.tracks[0].clips) == 1
    assert win.project.media["m1"].path == str(tmp_path / "moved" / "Day 1" / "red.mp4")


def test_relink_says_what_is_still_missing(win, own, tmp_path):
    win.import_media([own["red"]])
    move_shoot(win, tmp_path)
    empty = tmp_path / "empty"
    empty.mkdir()
    win.answers["relink_folder"] = str(empty)
    win.relink_media()
    assert win.said[-1][0] == "warning" and "red.mp4" in win.said[-1][1]


def test_nothing_offline(win, own):
    win.import_media([own["red"]])
    win.relink_media()
    assert "Every file" in win.said[-1][1]


@pytest.mark.parametrize("move", [False, True])
def test_media_management_used_files(qapp, win, own, tmp_path, move):
    win.import_media([own["red"], own["blue"]])
    win.append_media("m1")                              # only red is used
    seen = {}
    win.answers["media_management"] = lambda counts: (seen.update(counts),
                                                      {"dest": str(tmp_path / "out"), "used_only": True,
                                                       "move": move})[1]
    win.acts["mediamanagement"].trigger()
    assert seen["used"][0] == 1 and seen["all"][0] == 2
    new = tmp_path / "out" / "red.mp4"
    assert new.exists()
    assert win.project.media["m1"].path == str(new)
    assert win.project.media["m2"].path == str(own["blue"])
    assert os.path.exists(own["red"]) is (not move)
    win.seek(5)
    qapp.processEvents()
    assert centre(win)[0] > 200
    assert ("Moved" if move else "Copied") in win.said[-1][1]


def test_project_opened_with_a_missing_file_plays_black(qapp, win, own, tmp_path):
    """A project whose file is gone when it opens still builds (Resolve's Media Offline): black, said as a problem."""
    from pr7ve.project import Project
    win.import_media([own["red"]])
    win.append_media("m1")
    move_shoot(win, tmp_path)
    win.seek(5)
    qapp.processEvents()
    assert max(centre(win)) < 30
    assert any("offline" in x for x in win.timeline.problems)
    win.answers["relink_folder"] = str(tmp_path / "moved")
    win.acts["relink"].trigger()
    win.seek(6)
    qapp.processEvents()
    assert centre(win)[0] > 200


def test_media_management_with_its_progress_box(qapp, win, own, tmp_path):
    """The real app's path (no `sync`: Resolve's progress box). 0.27.0 - 0.47.0 crashed here: `sync` only existed in
    tests."""
    win.sync = False
    win.import_media([own["red"]])
    win.append_media("m1")
    win.answers["media_management"] = {"dest": str(tmp_path / "out"), "used_only": True, "move": False}
    win.acts["mediamanagement"].trigger()
    assert (tmp_path / "out" / "red.mp4").exists()
    assert "Copied" in win.said[-1][1]
