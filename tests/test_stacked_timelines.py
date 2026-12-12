"""Stacked timelines in the real window (offscreen): Timeline View Options > Stacked Timelines shows a tab per opened
timeline (remembered as a setting), a click on a tab opens that timeline with its own clips, + offers the timelines
without a tab, ✕ closes a tab without touching the project (closing the open one opens its neighbour; the last tab
stays), a renamed timeline renames its tab and a deleted one loses it, and tabs never make an Undo step."""
import pytest

from pr7ve import settings, timelines
from pr7ve.main_window import MainWindow


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"])])
    w.append_media("m1")                              # Timeline 1 holds bands
    qapp.processEvents()
    yield w
    w.player.stop()
    w.close()


def names(win):
    return [win.tl_tabs.tabs[mid].text() for mid in win.open_tabs]


def test_tabs_follow_opened_timelines_and_switch(qapp, win):
    assert not win.tl_tabs.isVisible()
    win.set_stacked(True)
    assert win.tl_tabs.isVisible() and settings.get_bool("stacked_timelines", False)
    assert names(win) == ["TIMELINE 1"] and not win.tl_tabs.close_keys["t1"].isVisible()   # the last tab stays
    win.answers["timeline_name"] = "Cutdown"
    win.new_timeline()                                # opened: it gets a tab and is the chosen one
    t2 = win.project.timeline
    assert names(win) == ["TIMELINE 1", "CUTDOWN"]
    assert win.tl_tabs.tabs[t2].isChecked() and not win.tl_tabs.tabs["t1"].isChecked()
    assert win.project.video_tracks()[0].clips == []
    steps = len(win.history.undo_stack)
    win.tl_tabs.tabs["t1"].click()                    # back to Timeline 1 and its clip
    assert win.project.timeline == "t1" and win.project.video_tracks()[0].clips
    assert win.tl_tabs.tabs["t1"].isChecked()
    assert len(win.history.undo_stack) == steps + 1   # opening is the one step it always was; tabs add none
    win.tl_tabs.close_keys[t2].click()                # ✕ on the other tab: only the tab goes
    assert win.open_tabs == ["t1"] and t2 in win.project.media
    assert len(win.history.undo_stack) == steps + 1


def test_plus_offers_timelines_without_a_tab(qapp, win):
    win.set_stacked(True)
    t2 = win.edit(lambda p: timelines.new(p, "B-roll"), "New") and win.project.timeline
    win.open_timeline("t1")
    win.open_tabs = ["t1"]                            # as if B-roll's tab had been closed
    win._sync_tabs()
    offered = []
    win.answers["timeline_tab"] = lambda offer: offered.extend(offer) or t2
    win.tl_tabs.plus.click()
    assert offered == [(t2, "B-roll")]
    assert win.project.timeline == t2 and names(win) == ["TIMELINE 1", "B-ROLL"]
    win.tl_tabs.plus.click()                          # nothing left to offer: it says so
    assert "already has a tab" in win.said[-1][1]


def test_closing_the_open_tab_opens_its_neighbour_and_rename_delete_follow(qapp, win):
    win.set_stacked(True)
    win.answers["timeline_name"] = "Two"
    win.new_timeline()
    t2 = win.project.timeline
    win.tl_tabs.close_keys[t2].click()                # the open one: its neighbour opens
    assert win.project.timeline == "t1" and win.open_tabs == ["t1"]
    win.open_timeline(t2)
    win.edit(lambda p: timelines.rename(p, t2, "Second"), "Rename")
    assert names(win) == ["TIMELINE 1", "SECOND"]
    win.open_timeline("t1")
    win.edit(lambda p: timelines.delete(p, t2), "Delete")
    assert win.open_tabs == ["t1"] and list(win.tl_tabs.tabs) == ["t1"]


def test_off_hides_the_tabs_and_a_new_project_starts_with_one(qapp, win):
    win.set_stacked(True)
    win.answers["timeline_name"] = "Two"
    win.new_timeline()
    win.set_stacked(False)
    assert not win.tl_tabs.isVisible() and not settings.get_bool("stacked_timelines", True)
    win.new_project()
    assert win.open_tabs == [win.project.timeline]
