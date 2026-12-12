"""Resolve's Position Lock (0.62.0) in the real window: with it on, moving, trimming, bladeing and deleting a clip are
refused (nothing changes, no Undo step, a warning), while adding a clip in empty space and changing a clip's
properties still work; off again, the same edit goes through."""
import pytest

from pr7ve.main_window import MainWindow


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.import_media([str(media["bands"]), str(media["red"])])
    w.append_media("m1")
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def clip(win):
    return win.project.video_tracks()[0].clips[0]


def test_moves_trims_blades_and_deletes_are_refused(win):
    win.acts["poslock"].trigger()
    assert win.position_lock and win.acts["poslock"].isChecked()
    c = clip(win)
    was = (c.start, c.src_in, c.src_out)
    steps = len(win.history.undo_stack)
    cid = c.id
    for fn, label in ((lambda p: p.move([cid], 10), "Move"),
                      (lambda p: p.trim(cid, "out", -5), "Trim"),
                      (lambda p: p.blade(was[0] + 20, ["v1"]), "Blade"),
                      (lambda p: p.delete([cid]), "Delete")):
        assert win.edit(fn, label) is False, label
        assert win.said[-1][0] == "warning" and "Position Lock" in win.said[-1][1]
        now = clip(win)
        assert (now.start, now.src_in, now.src_out) == was
        assert len(win.project.video_tracks()[0].clips) == 1
    assert len(win.history.undo_stack) == steps


def test_adding_and_properties_still_work(win):
    win.set_position_lock(True)
    c = clip(win)
    assert win.edit(lambda p: p.set_props([c.id], zoom=1.5), "Zoom")
    assert clip(win).get("zoom") == 1.5
    assert win.edit(lambda p: p.place("m2", "v1", None, c.end + 10), "Place")
    assert len(win.project.video_tracks()[0].clips) == 2


def test_off_again_lets_it_through(win):
    win.set_position_lock(True)
    win.set_position_lock(False)
    c = clip(win)
    cid, start = c.id, c.start
    assert win.edit(lambda p: p.move([cid], 10), "Move")
    assert clip(win).start == start + 10
