"""Resolve's Grab All Stills (0.328.0): one still per video clip of the timeline, from each clip's first or middle
frame, graded as it plays, each with its clip's grade; all in one Undo step."""
from test_color import settle, win  # noqa: F401  (the COLOR page's window fixture)

from pr7ve import gallery


def grey(c, tol=30):
    return max(c) - min(c) <= tol


def test_one_still_per_clip_from_the_middle(win):
    win.seek(130)
    win.acts["page_color"].trigger()
    win.color.set_value("saturation", 0.0)                   # the red clip (100..159) graded grey
    settle(win)
    win.acts["graballmiddle"].trigger()
    stills = win.project.stills
    assert [s["frame"] for s in stills] == [50, 130]          # each clip's middle frame
    assert [s["clip"] for s in stills] == [win.project.media["m1"].name, win.project.media["m2"].name]
    assert stills[0]["grade"].get("saturation", 1.0) != 0.0 and stills[1]["grade"]["saturation"] == 0.0
    pic = win.color.still_image(stills[1]["id"])
    assert pic is not None and grey(pic.pixelColor(pic.width() // 2, pic.height() // 2).getRgb()[:3])
    assert len({s["label"] for s in stills}) == 2
    assert win.color.strips.currentWidget() is win.color.gallery
    win.undo()                                                # one Undo step for all of them
    assert win.project.stills == []


def test_from_the_first_frame_and_the_playhead_stays(win):
    win.seek(70)
    win.acts["page_color"].trigger()
    win.acts["graballfirst"].trigger()
    assert [s["frame"] for s in win.project.stills] == [0, 100]
    assert win.player.position == 70


def test_frames():
    class C:
        start, end = 100, 160
    assert gallery.grab_frame(C, "first") == 100 and gallery.grab_frame(C, "middle") == 130
    C.end = 101
    assert gallery.grab_frame(C, "middle") == 100
