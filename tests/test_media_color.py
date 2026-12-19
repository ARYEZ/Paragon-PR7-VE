"""Media pool Clip Color (Resolve's): a colour on pool items, saved with the project, shown on the pool's picture
and on timeline clips of that media that have no colour of their own (painted, read back from the timeline's
pixels), found by a smart bin rule; one Undo step."""
import pytest

from test_track_menu import win  # noqa: F401  (fixture)

from pr7ve import edits, markers, smartbins
from pr7ve.edits import EditError
from pr7ve.project import Project


def test_colours_on_pool_items(qapp, win):
    p = win.project
    assert edits.set_media_color(p, ["m1"], "orange") == 1
    assert edits.set_media_color(p, ["m1"], "orange") == 0
    with pytest.raises(EditError):
        edits.set_media_color(p, ["m1"], "green")
    assert Project.from_dict(p.to_dict()).media["m1"].color == "orange"
    rule = {"field": "color", "op": "is", "value": "orange"}
    assert smartbins.rule_matches(p, p.media["m1"], rule, set())
    assert not smartbins.rule_matches(p, p.media["m2"], rule, set())
    assert smartbins.rule_matches(p, p.media["m2"], dict(rule, value="none"), set())
    edits.set_media_color(p, ["m1"], None)
    assert p.media["m1"].color == ""


def test_timeline_clips_take_the_colour(qapp, win):
    p = win.project
    v1 = p.video_tracks()[0]
    p.place("m1", v1.id, None, 0, 0, 59)
    p.place("m2", v1.id, None, 60, 0, 59)
    win._rebuild()
    win.media_color(["m1"], "pink")
    c1, c2 = win.project.track(v1.id).clips
    assert edits.media_color(win.project, c1) == "pink" and edits.media_color(win.project, c2) == ""
    c2.props["clip_color"] = "amber"
    win.edit(lambda q: edits.set_media_color(q, ["m2"], "pink"), "Clip Color")
    c1, c2 = win.project.track(v1.id).clips
    assert edits.media_color(win.project, c2) == "amber"           # its own colour wins
    win.tl.repaint()
    img = win.tl.grab().toImage()
    lanes = win.tl.lanes()
    i = next(n for n, t in enumerate(lanes) if t.id == v1.id)

    def bar(c):
        r = win.tl.clip_rect(i, c)
        px = img.pixelColor(int(r.left() + 6), int(r.top() + 4))
        return px.red(), px.green(), px.blue()

    pink = bar(c1)
    assert pink[0] > 150 and pink[0] - pink[1] > 60               # the clip's name bar painted in the media's pink
    win.edit(lambda q: edits.set_media_color(q, ["m1"], None), "Clip Color")
    win.tl.repaint()
    img = win.tl.grab().toImage()
    c1 = win.project.track(v1.id).clips[0]
    assert bar(c1)[0] < 80                                         # back to the plain dark bar
    win.acts["undo"].trigger()
    assert win.project.media["m1"].color == "pink"


def test_pool_menu_sets_it(qapp, win):
    win.pool.view.selectAll()
    win.answers["pool_menu"] = ("color", "red")
    win.proxy.pool_menu(None)
    assert {m.color for m in win.project.media.values() if m.kind == "file"} == {"red"}
