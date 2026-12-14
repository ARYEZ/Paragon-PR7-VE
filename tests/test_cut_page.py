"""The CUT page (0.244.0, Resolve's Cut page): the shared media pool and viewer move in, the upper timeline shows the
whole timeline, the lower one keeps the playhead in the middle, and the quick edit keys change the project."""
from pr7ve import edits
from pr7ve.cut_page import DETAIL_PPF
from tests.test_color import win  # noqa: F401  (the window fixture)


def test_nearest_edit_never_lands_mid_clip():
    class C:                                                    # noqa: E306
        def __init__(self, s, e):
            self.start, self.end = s, e
    class T:                                                    # noqa: E306
        def __init__(self, kind, clips, locked=False):
            self.kind, self.clips, self.locked = kind, clips, locked
    q = type("P", (), {})()
    q.tracks = [T("video", [C(0, 100), C(100, 160)]), T("audio", [C(30, 70)]), T("video", [C(200, 300)], locked=True)]
    assert edits.nearest_edit(q, 90) == 100
    assert edits.nearest_edit(q, 40) == 30
    assert edits.nearest_edit(q, 50) == 30                      # a tie: the earlier one
    assert edits.nearest_edit(q, 240) == 160                    # a locked track's clips don't count


def test_the_cut_page_shares_the_pool_viewer_and_timeline(win):
    win.show_page("CUT")
    assert win.page == "CUT" and win.pages.currentWidget().isAncestorOf(win.viewer_panel)
    assert win.cut_page.isAncestorOf(win.pool_frame)
    ov, de = win.cut_page.overview, win.cut_page.detail
    assert ov.project is win.project and de.project is win.project
    assert ov.x_of(win.project.length) <= ov.width()             # the whole timeline fits the upper one
    assert de.ppf == DETAIL_PPF
    win.seek(120)
    assert ov.playhead == 120 and de.playhead == 120
    assert de.first == max(0, 120 - de.visible_frames() // 2)     # the lower one centres the playhead
    win.show_page("EDIT")
    assert win.pages.currentWidget().isAncestorOf(win.pool_frame)
    assert win.acts["page_cut"].shortcut().toString() == "Shift+3"


def test_smart_insert_lands_on_the_nearest_edit(win):
    win.show_page("CUT")
    length = win.project.length                                  # 0..99 bands, 100..159 red
    win.load_source("m2")
    win.source["marks"] = [0, 19]
    win._tl_pos = 92                                             # nearer the cut at 100 than the start
    win.cut_edit("smart")
    v1 = sorted(win.project.video_tracks()[0].clips, key=lambda c: c.start)
    assert win.project.length == length + 20
    assert [(c.start, c.end) for c in v1] == [(0, 100), (100, 120), (120, 180)]
    win.undo()
    assert win.project.length == length


def test_the_selection_is_the_edit_timelines(win):
    win.show_page("CUT")
    cid = win.project.video_tracks()[0].clips[0].id
    win.cut_page.detail.selected = {cid}
    assert cid in win.tl.selected
    assert win.cut_page.overview.selected == win.tl.selected
