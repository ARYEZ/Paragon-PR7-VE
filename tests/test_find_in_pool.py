"""Resolve's Find in Media Pool (Alt+F, 0.61.0) in the real window: the chosen clip's media is chosen in the pool, in its
own bin when another bin is on show; with nothing chosen the clip under the playhead; a title says it has no item."""
import pytest

from pr7ve.main_window import MainWindow


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"]), str(media["red"]), str(media["blue"])])
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def chosen(win):
    return [win.pool.model.items[i.row()].id for i in win.pool.view.selectedIndexes()]


def test_finds_the_chosen_clip_in_its_bin(win, qapp):
    win.project.bins.append("SHOTS")
    win.project.media["m2"].bin = "SHOTS"
    win.append_media("m1")
    win.append_media("m2")
    win.pool.follow(win.project)
    win.pool.show_bin("MASTER")
    red = next(c for c in win.project.video_tracks()[0].clips if c.media == "m2")
    win.tl.selected = {red.id}
    win.acts["findinpool"].trigger()
    assert win.pool.bin == "SHOTS" and chosen(win) == ["m2"]
    assert not win.said
    assert win.acts["findinpool"].shortcut().toString() == "Alt+F"


def test_master_stays_when_it_already_shows_them(win, qapp):
    win.append_media("m1")
    win.tl.selected = {win.project.video_tracks()[0].clips[0].id}
    win.find_in_pool()
    assert win.pool.bin == "MASTER" and chosen(win) == ["m1"]


def test_clip_under_the_playhead_when_nothing_is_chosen(win, qapp):
    win.append_media("m1")
    win.append_media("m3")
    blue = next(c for c in win.project.video_tracks()[0].clips if c.media == "m3")
    win.tl.selected = set()
    win.player.seek(blue.start + 5)
    qapp.processEvents()
    win.find_in_pool()
    assert chosen(win) == ["m3"]


def test_a_title_has_no_pool_item(win, qapp):
    win.tl.selected = set()
    win.find_in_pool()
    assert win.said and "Choose a clip" in win.said[-1][1]
    win.edit(lambda p: p.add_title("text", "v1", 0), "Title")
    t = win.project.video_tracks()[0].clips
    assert len(t) == 1
    win.tl.selected = {t[0].id}
    win.find_in_pool()
    assert "no item in the media pool" in win.said[-1][1]


def test_reveal_keeps_every_item_chosen(qapp, media):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w.analyser.sync = True
    try:
        w.import_media([str(media["bands"]), str(media["red"])])
        assert w.pool.reveal(["m1", "m2"])
        assert sorted(m.id for m in w.pool.selected()) == ["m1", "m2"]
    finally:
        w.answers["unsaved"] = "discard"
        w.close()
