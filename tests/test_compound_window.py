"""Compound clips in the real window (offscreen): Timeline > New Compound Clip (named, one Undo step, in the media pool,
chosen), cancelling it, a double-click opening it (the breadcrumb, the playhead on the same picture), editing inside,
the breadcrumb's link back out (its length followed), Decompose in Place, and what's said with nothing chosen."""
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from pr7ve import compound
from pr7ve.main_window import MainWindow
from pr7ve.timeline_view import NAME_H


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"]), str(media["red"])])
    bands, red = (m.id for m in w.project.files())

    def build(p):
        a = p.place(bands, "v1", "a1", 0, 20, 49)                  # 0-29
        r = p.place(red, "v1", "a1", 30, 10, 39)                   # 30-59
        p.ids = {"a": a[0].id, "r": r[0].id}
    w.edit(build, "Place")
    w.ids = w.project.ids
    w.tl.ppf = 12.0
    w.tl.first = 0
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def pool_names(win):
    return [m.name for m in win.pool.model.items]


def test_new_compound_clip_and_undo(win):
    win.acts["newcompound"].trigger()                                  # nothing chosen: said
    assert "Choose the clips" in win.said[-1][1]
    win.tl.selected = {win.ids["a"], win.ids["r"]}
    win.answers["compound_name"] = None                                # cancelled: nothing changes
    steps = len(win.history.undo_stack)
    win.acts["newcompound"].trigger()
    assert len(win.history.undo_stack) == steps and len(win.project.track("v1").clips) == 2
    win.answers["compound_name"] = lambda default: (default == "Compound Clip 1") and "Opening"
    win.acts["newcompound"].trigger()
    v1 = win.project.track("v1").clips
    assert len(v1) == 1 and win.project.media[v1[0].media].name == "Opening"
    assert win.tl.selected == {v1[0].id, win.project.track("a1").clips[0].id}
    assert len(win.history.undo_stack) == steps + 1
    assert "Opening" in pool_names(win)
    win.acts["undo"].trigger()
    assert len(win.project.track("v1").clips) == 2 and "Opening" not in pool_names(win)


def test_open_by_double_click_edit_inside_and_back(win, qapp):
    win.tl.selected = {win.ids["r"]}
    win.answers["compound_name"] = "Red bit"
    win.acts["newcompound"].trigger()                                  # red alone: 30-59 on the timeline
    c = win.project.track("v1").clips[1]
    win.seek(40)
    i = [t.id for t in win.tl.lanes()].index("v1")
    r = win.tl.clip_rect(i, c)
    QTest.mouseDClick(win.tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                      QPoint(int(r.center().x()), int(r.top() + NAME_H + 10)))
    assert compound.open_media(win.project) == [c.media]
    assert win.player.position == 10                                   # the same picture: 40 - 30
    assert win.tl_name.text().endswith("RED BIT") and 'href="0"' in win.tl_name.text()
    assert win.project.length == 30 and [t.name for t in win.tl.lanes()] == ["V1", "A1"]
    inner = win.project.track("v1").clips[0]
    win.edit(lambda p: p.trim(inner.id, "out", 10), "Trim")             # 40 frames inside now
    win.tl_name.linkActivated.emit("0")                                # the breadcrumb's TIMELINE 1
    assert not win.project.stack and win.tl_name.text() == "TIMELINE 1"
    assert win.player.position == 40
    assert win.project.media[c.media].frames == 40 and win.project.find(c.id)[1].frames == 30
    win.acts["undo"].trigger()                                         # back inside, before closing
    assert win.project.stack


def test_open_and_back_from_the_menu_then_decompose(win):
    win.acts["opencompound"].trigger()
    assert "compound clip" in win.said[-1][1]
    win.tl.selected = {win.ids["a"], win.ids["r"]}
    win.answers["compound_name"] = ""                                  # empty: the suggested name
    win.acts["newcompound"].trigger()
    c = win.project.track("v1").clips[0]
    assert win.project.media[c.media].name == "Compound Clip 1"
    win.seek(5)
    win.acts["opencompound"].trigger()
    assert win.project.stack and win.player.position == 5
    win.acts["closecompound"].trigger()
    assert not win.project.stack
    win.tl.selected = {c.id}
    win.acts["decompose"].trigger()
    media = [win.project.media[x.media].name for x in win.project.track("v1").clips]
    assert media == ["bands.mp4", "red.mp4"]
    assert win.tl.selected == {x.id for t in win.project.tracks for x in t.clips}
