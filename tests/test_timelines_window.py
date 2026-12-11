"""Timelines in the real window (offscreen): File > New Timeline (named, opened, one Undo step), the media pool's
double-click opening a timeline (each keeps its playhead) while other media still go at the end, the name above the
timeline and on the AUDIO page, Rename / Duplicate / Delete on the timeline chosen in the pool, and cancelling."""
import pytest

from pr7ve import timelines
from pr7ve.main_window import MainWindow


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"])])
    w.append_media("m1")
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def row(win, media_id):
    return next(i for i, m in enumerate(win.pool.model.items) if m.id == media_id)


def choose(win, media_id):
    sm = win.pool.view.selectionModel()
    sm.clearSelection()
    sm.select(win.pool.model.index(row(win, media_id)), sm.SelectionFlag.Select)


def test_new_timeline_and_back_from_the_pool(win):
    assert win.acts["newtimeline"].shortcut().toString() == "Ctrl+N"
    win.seek(40)
    win.answers["timeline_name"] = None                                 # cancelled
    win.acts["newtimeline"].trigger()
    assert len(timelines.all_of(win.project)) == 1
    win.answers["timeline_name"] = lambda default: (default == "Timeline 2") and "Teaser"
    steps = len(win.history.undo_stack)
    win.acts["newtimeline"].trigger()
    teaser = win.project.timeline
    assert win.project.media[teaser].name == "Teaser" and win.project.length == 0
    assert win.tl_name.text() == "TEASER" and win.audio.tl_heading.text() == "Teaser"
    assert len(win.history.undo_stack) == steps + 1
    assert [m.name for m in win.pool.model.items] == ["bands.mp4", "Timeline 1", "Teaser"]
    win.pool.append.emit("m1")                                          # a clip's double-click: the source viewer
    assert win.viewing == "source" and win.source["media"] == "m1" and not win.project.track("v1").clips
    win.acts["append"].trigger()                                        # Shift+F12: at the end
    assert len(win.project.track("v1").clips) == 1
    win.seek(7)
    win.pool.append.emit("t1")                                          # a timeline's double-click: it opens
    assert win.project.timeline == "t1" and win.player.position == 40 and win.tl_name.text() == "TIMELINE 1"
    assert win.project.length == 100
    win.pool.append.emit(teaser)
    assert win.player.position == 7
    win.acts["undo"].trigger()
    assert win.project.timeline == "t1"


def test_rename_duplicate_and_delete(win):
    choose(win, "t1")
    win.answers["timeline_name"] = "Wedding"
    win.acts["renametimeline"].trigger()
    assert win.project.media["t1"].name == "Wedding" and win.tl_name.text() == "WEDDING"
    choose(win, "t1")
    win.acts["duplicatetimeline"].trigger()
    copy = [m for m in timelines.all_of(win.project) if m.name == "Wedding copy"]
    assert copy and win.project.timeline == "t1"                         # the copy waits in the pool
    choose(win, copy[0].id)
    win.acts["deletetimeline"].trigger()
    assert copy[0].id not in win.project.media
    win.seek(30)
    win.answers["timeline_name"] = "Second"
    win.acts["newtimeline"].trigger()
    win.edit(lambda p: p.place("t1", "v1", None, 0), "Place")             # Wedding inside Second
    choose(win, "t1")
    win.acts["deletetimeline"].trigger()
    assert "t1" in win.project.media and "used in Second" in win.said[-1][1]
    win.edit(lambda p: p.track("v1").clips.clear(), "Clear")
    second = win.project.timeline
    choose(win, second)
    win.acts["deletetimeline"].trigger()                                 # the open one: Wedding opens again
    assert win.project.timeline == "t1" and win.player.position == 30 and second not in win.project.media
    win.acts["deletetimeline"].trigger()
    assert "one timeline" in win.said[-1][1]
