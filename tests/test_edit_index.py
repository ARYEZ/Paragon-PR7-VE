"""Resolve's Edit Index: the rows (every edit in record order, markers), the search, and the INDEX panel driven with
the mouse: a click moves the playhead and chooses the edit."""
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from pr7ve import edit_index, markers, subtitles
from pr7ve.project import Project
from pr7ve.timeline_view import timecode
from test_color import win  # noqa: F401  (the window fixture: bands 0..99, red 100..159, each with its sound)


def test_edits_are_listed_in_record_order_with_their_times(win):  # noqa: F811
    p = win.project
    rows = edit_index.rows(p, "edits", timecode)
    names = [r.cells[1] for r in rows]
    tracks = [r.cells[2] for r in rows]
    assert [r.cells[0] for r in rows] == list(range(1, len(rows) + 1))
    assert rows[0].frame == 0 and rows[-1].frame == 100
    assert tracks[:2] == ["V1", "A1"]                         # at one frame: picture first, then its sound
    assert names[0] == p.media["m1"].name
    first = rows[0]
    assert first.cells[3] == "00:00:00:00" and first.cells[4] == timecode(100, p.rate)
    assert first.cells[7] == timecode(100, p.rate)            # its length


def test_titles_captions_switched_off_and_search():
    p = Project(320, 180)
    p.add_title("text", "v1", 0, 50)
    st = subtitles.add_track(p)
    subtitles.add(p, st.id, 10, 25, "Hello  there")
    rows = edit_index.rows(p, "edits", timecode)
    assert rows[0].cells[1] == "Text"
    assert [r.cells[1:3] for r in rows if r.frame == 10] == [("Hello there", st.name)]
    c = p.track("v1").clips[0]
    p.set_props([c.id], disabled=True, clip_color="orange")
    (r,) = [r for r in edit_index.rows(p, "edits", timecode) if r.clip == c.id]
    assert r.off and r.color == "orange"
    assert edit_index.rows(p, "edits", timecode, "nothing like it") == []
    assert len(edit_index.rows(p, "edits", timecode, "text v1")) == 1


def test_markers_mode():
    p = Project(320, 180)
    markers.add(p, 50, name="Intro", color="amber", note="the opening")
    markers.add(p, 10, name="Cold open")
    rows = edit_index.rows(p, "markers", timecode)
    assert [r.cells[1] for r in rows] == ["Cold open", "Intro"] and rows[1].frame == 50
    assert rows[1].cells[2] == "AMBER" and rows[1].cells[5] == "the opening"
    assert [r.cells[1] for r in edit_index.rows(p, "markers", timecode, "opening")] == ["Intro"]


def test_the_index_panel(win):  # noqa: F811
    win.left_tabs["INDEX"].click()
    panel = win.index
    assert win.left.currentWidget() is panel
    assert panel.model.rowCount() == len(edit_index.rows(win.project, "edits", timecode))
    assert panel.count.text().endswith("EDITS")
    red = next(n for n, r in enumerate(panel.model.rows) if r.frame == 100 and r.cells[2] == "V1")
    rect = panel.view.visualRect(panel.model.index(red, 1))
    QTest.mouseClick(panel.view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, rect.center())
    assert win.player.position == 100
    clip = win.project.track("v1").clips[1]
    assert clip.id in win.tl.selected
    win.seek(10)
    win.acts["marker"].trigger()
    panel.show_mode("markers")
    assert panel.model.rowCount() == 1 and panel.model.rows[0].frame == 10
    panel.show_mode("edits")
    before = panel.model.rowCount()
    win.tl.selected = {clip.id}
    win.acts["delete"].trigger()
    assert panel.model.rowCount() < before                   # follows the project after an edit


def test_clip_markers_are_listed_once_with_their_clip(win):  # noqa: F811
    from pr7ve import clipmarkers
    v = win.project.video_tracks()[0].clips[0]
    ids = win.project.linked([v.id])                                 # the picture and its sound: one row
    win.edit(lambda p: clipmarkers.add(p, ids, 30, name="Slate", color="orange"), "Clip marker")
    win.edit(lambda p: markers.add(p, 20, name="Intro"), "Marker")
    rows = edit_index.rows(win.project, "markers", timecode)
    assert [r.frame for r in rows] == [20, 30]
    assert rows[1].cells[1].startswith("Slate · ") and rows[1].clip == v.id and rows[1].cells[2] == "ORANGE"
    assert rows[0].clip is None
    win.edit(lambda p: p.move(ids, 7), "Move")                       # it travels with the clip
    assert [r.frame for r in edit_index.rows(win.project, "markers", timecode)] == [20, 37]
    win.tl.selected = set()
    win.index_chosen(edit_index.rows(win.project, "markers", timecode)[1])
    assert v.id in win.tl.selected and win.player.position == 37


def test_clip_color_and_flags_columns():
    """Resolve's Edit Index has CLIP COLOR and FLAGS columns, and the search finds clips by them."""
    from pr7ve import flags
    p = Project(320, 180)
    a = p.add_title("text", "v1", 0, 50)
    b = p.add_title("text", "v1", 60, 50)
    ida = a if isinstance(a, str) else a.id
    p.set_props([ida], clip_color="pink")
    flags.toggle(p, [ida], "orange")
    flags.toggle(p, [ida], "red")
    cols = edit_index.EDIT_COLUMNS
    rows = edit_index.rows(p, "edits", timecode)
    (ra,) = [r for r in rows if r.clip == ida]
    assert ra.cells[cols.index("CLIP COLOR")] == "PINK"
    assert set(ra.cells[cols.index("FLAGS")].split()) == {"ORANGE", "RED"}
    (rb,) = [r for r in rows if r.clip != ida]
    assert rb.cells[cols.index("CLIP COLOR")] == "" and rb.cells[cols.index("FLAGS")] == ""
    assert [r.clip for r in edit_index.rows(p, "edits", timecode, "orange")] == [ida]
