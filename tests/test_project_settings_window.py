"""Project Settings (Shift+9), Live Save and Project Backups in the real window (offscreen): a new resolution rebuilds
the engine at that size with positions kept, a locked frame rate is refused, Live Save saves after a change, backups
are written when due and one opens in place of the project."""
import pytest

from pr7ve import backups, settings
from pr7ve.main_window import MainWindow
from pr7ve.project import Project


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w._autosave.stop()                       # the tests call autosave_tick themselves, with their own clock
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"]), str(media["red"])])   # m1, m2
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def answer(win, **changes):
    def a(payload):
        p = payload["project"]
        v = {"width": p.width, "height": p.height, "fps": p.fps, **payload["save"]}
        v.update(changes)
        return v
    win.answers["project_settings"] = a


def test_shift9_new_resolution_rebuilds_at_that_size(qapp, win):
    win.append_media("m2")
    c = win.project.video_tracks()[0].clips[0]
    win.edit(lambda p: p.set_value([c.id], "x", 192.0, 0), "x")
    answer(win, width=1080, height=1920)
    win.acts["projectsettings"].trigger()
    assert win.acts["projectsettings"].shortcut().toString() == "Shift+9"
    assert (win.project.width, win.project.height) == (1080, 1920)
    assert (win.engine.width, win.engine.height) == (1080, 1920)
    assert win.project.find(c.id)[1].props["x"] == pytest.approx(192.0 * 1080 / 1920)
    assert win.modified
    win.seek(5)
    qapp.processEvents()
    assert win.viewer.image.height() > win.viewer.image.width()       # the viewer shows a vertical frame


def test_locked_frame_rate_is_refused(win):
    win.append_media("m2")
    answer(win, fps=(30, 1))
    win.project_settings()
    assert win.project.fps == (25, 1)
    assert win.said and "frame rate" in win.said[-1][1]


def test_empty_timeline_takes_a_new_rate(win):
    answer(win, fps=(50, 1))
    before = win.project.media["m1"].frames
    win.project_settings()
    assert win.project.fps == (50, 1)
    assert win.project.media["m1"].frames == before * 2
    assert win.player.fps == pytest.approx(50.0)


def test_save_options_are_remembered(win):
    answer(win, live_save=True, backups=False, minutes=3, keep=7)
    win.project_settings()
    assert win.save_options() == {"live_save": True, "backups": False, "minutes": 3, "keep": 7}


def test_live_save(tmp_path, win):
    path = tmp_path / "film.pr7ve"
    win.answers["save_path"] = str(path)
    assert win.save()
    settings.set("live_save", True)
    settings.set("backups", False)
    win.append_media("m2")
    assert win.modified
    win.autosave_tick(now=1000.0)
    assert not win.modified
    assert len(Project.load(path).video_tracks()[0].clips) == 1


def test_backups_when_due_and_opened(win):
    settings.set("live_save", False)
    settings.set("backups", True)
    settings.set("backup_minutes", 10)
    key = backups.key_for(None, win._untitled)
    win.autosave_tick(now=1000.0)                              # the import is a change: the first backup
    assert len(backups.listing(key)) == 1
    win.autosave_tick(now=1000.0 + 60 * 60)
    assert len(backups.listing(key)) == 1                     # nothing changed since: none, however long
    win.append_media("m2")
    win.autosave_tick(now=1000.0 + 61 * 60)
    assert len(backups.listing(key)) == 2
    win.append_media("m1")
    win.autosave_tick(now=1000.0 + 66 * 60)                   # changed, but not due yet
    assert len(backups.listing(key)) == 2
    win.autosave_tick(now=1000.0 + 71 * 60)
    got = backups.listing(key)
    assert len(got) == 3
    clips_now = len(win.project.video_tracks()[0].clips)
    assert clips_now == 2
    win.answers["backup"] = lambda found: found[1]           # the one before: one clip
    win.answers["unsaved"] = "discard"
    win.project_backups()
    assert len(win.project.video_tracks()[0].clips) == 1
    assert win.modified
    assert any("Opened the backup" in t for _k, t in win.said)


def test_no_backups_says_so(win):
    win.project_backups()
    assert win.said and "no backups" in win.said[-1][1]
