"""Resolve's Create New Timeline Using Selected Clips (0.289.0): the media pool's chosen clips end to end in a new
timeline that opens (pool order, subclips by their own range, picture and sound linked), one Undo step, the right-click
menu, and refusals."""
import pytest

from pr7ve import subclips, timelines
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"]), str(media["red"]), str(media["blue"])])   # m1 100 f, m2 60 f, m3 60 f
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def choose(win, ids):
    sm = win.pool.view.selectionModel()
    sm.clearSelection()
    for n, m in enumerate(win.pool.model.items):
        if m.id in ids:
            sm.select(win.pool.model.index(n), sm.SelectionFlag.Select)


def placed(p):
    return sorted((t.name, c.media, c.start, c.end, c.src_in, c.src_out, c.link) for t in p.tracks for c in t.clips)


def test_clips_end_to_end_in_pool_order(win):
    p = win.project
    first = p.timeline
    steps = len(win.history.undo_stack)
    win.answers["timeline_name"] = lambda default: (default == "Timeline 2") and "Selects"
    win.timeline_from_clips(["m3", "m1"])                         # pool order wins: m1 then m3
    p = win.project
    assert p.timeline != first and p.media[p.timeline].name == "Selects"
    v = [(c.media, c.start, c.end) for c in p.tracks[0].clips]
    a = [(c.media, c.start, c.end) for t in p.audio_tracks() for c in t.clips]
    assert v == [("m1", 0, 100), ("m3", 100, 160)]
    assert a == [("m1", 0, 100)]                                    # blue has no sound
    link = {c.link for t in p.tracks for c in t.clips if c.media == "m1"}
    assert len(link) == 1 and None not in link
    assert len(win.history.undo_stack) == steps + 1
    assert win.tl_name.text().upper().count("SELECTS")
    win.undo()
    assert win.project.timeline == first and len(timelines.all_of(win.project)) == 1


def test_subclip_range_and_engine(win):
    p = win.project
    sid = subclips.make(p, "m2", 10, 29, "Red bit").id
    tid = timelines.from_clips(p, [subclips.resolve(p, "m1"), subclips.resolve(p, sid)], "Cut")
    assert p.timeline == tid
    v = [(c.media, c.start, c.end, c.src_in, c.src_out) for c in p.tracks[0].clips]
    assert v == [("m1", 0, 100, 0, 99), ("m2", 100, 120, 10, 29)]
    with pytest.raises(EditError, match="clips, not timelines"):
        timelines.from_clips(p, [(tid, (None, None))])


def test_pool_menu_and_cancel(win):
    choose(win, {"m1", "m2"})
    got = {}
    win.answers["pool_menu"] = lambda info: got.update(info) or "newtimeline"
    win.answers["timeline_name"] = None                             # cancelled: nothing made
    win.proxy.pool_menu(None)
    assert got["newtimeline"] and len(timelines.all_of(win.project)) == 1
    win.answers["timeline_name"] = lambda default: default
    win.proxy.pool_menu(None)
    p = win.project
    assert p.media[p.timeline].name == "Timeline 2"
    assert [c.media for c in p.tracks[0].clips] == ["m1", "m2"]
    assert p.length == 160
