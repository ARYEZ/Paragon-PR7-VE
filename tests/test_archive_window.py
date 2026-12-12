"""Export / Restore Project Archive in the real window (offscreen) on real media: File > Export Project Archive
copies the used file into "<name> Archive", the archive folder moves to another place and the originals go, then
File > Restore Project Archive opens it with nothing offline and the viewer shows the picture."""
import os
import shutil

import pytest

from pr7ve.main_window import MainWindow
from pr7ve.project import Project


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


def test_archive_moves_and_restores(qapp, win, media, tmp_path):
    d = tmp_path / "shoot"
    d.mkdir()
    red = shutil.copy(media["red"], d / media["red"].name)
    blue = shutil.copy(media["blue"], d / media["blue"].name)
    win.import_media([red, blue])
    win.append_media("m1")                                    # blue is in the pool only
    win.path = tmp_path / "Holiday.pr7ve"
    win.save()
    win.answers["archive_folder"] = str(tmp_path / "out")
    win.acts["exportarchive"].trigger()
    folder = tmp_path / "out" / "Holiday Archive"
    assert "Archived the project with 1 file" in win.said[-1][1]
    assert sorted(os.listdir(folder / "Media")) == ["red.mp4"]
    assert win.project.media["m1"].path == str(red)           # the open project still uses the originals
    win.answers["archive_folder"] = str(tmp_path / "out")
    win.acts["exportarchive"].trigger()                       # never over an archive that's there
    assert win.said[-1][0] == "warning" and "already" in win.said[-1][1]

    win._load_project(Project(1920, 1080, (25, 1)))           # closed, then moved to "another PC"
    shutil.move(str(folder), str(tmp_path / "other pc"))
    shutil.rmtree(d)
    win.said.clear()
    win.answers["archive_open"] = str(tmp_path / "other pc")
    win.acts["restorearchive"].trigger()
    assert win.path == tmp_path / "other pc" / "Holiday.pr7ve"
    assert win.project.media["m1"].path == str(tmp_path / "other pc" / "Media" / "red.mp4")
    assert win.pool.offline == {"m2"}                        # blue was never used, so never archived
    assert not [s for s in win.said if s[0] == "warning" and "red" in s[1]]
    assert any(s[0] == "warning" and "blue" in s[1] for s in win.said)   # never archived: said missing
    assert win.modified
    win.seek(5)
    qapp.processEvents()
    r, g, b = centre(win)
    assert r > 200 and g < 60 and b < 60


def test_restore_needs_one_project(win, tmp_path):
    win.restore_archive(str(tmp_path))
    assert "isn't a PR7-VE project archive" in win.said[-1][1]
