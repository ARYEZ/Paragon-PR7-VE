"""Lift / Extract (0.451.0, Resolve): with nothing chosen and the timeline's In and Out set, Delete (Backspace) empties
In..Out on the tracks that ripple (a gap), Ripple Delete (Delete) takes that time out, picture and sound alike; the
marks are cleared; one Undo step each; with a clip chosen, the clip goes as before."""
from test_clip_duration import layout, two_clips, win  # noqa: F401


def setup(win):  # noqa: F811
    win.edit(lambda p: two_clips(p), "Setup")              # bands 0..29, red 30..59 on V1 and A1
    win.tl.selected = set()
    win.tl.gap = None
    win.show_viewer("timeline")
    win.marks = [20, 39]                                    # In 20, Out 39: frames 20..39 inclusive


def test_lift_leaves_a_gap(qapp, win):  # noqa: F811
    setup(win)
    win.acts["delete"].trigger()                            # Backspace
    for kind in ("video", "audio"):
        assert layout(win.project, kind)[0] == [("m1", 0, 0, 20), ("m2", 40, 10, 20)]
    assert win.marks == [None, None] and win.project.length == 60
    win.undo()
    assert layout(win.project)[0] == [("m1", 0, 0, 30), ("m2", 30, 0, 30)]


def test_extract_closes_up(qapp, win):  # noqa: F811
    setup(win)
    win.acts["ripple"].trigger()                            # Delete
    for kind in ("video", "audio"):
        assert layout(win.project, kind)[0] == [("m1", 0, 0, 20), ("m2", 20, 10, 20)]
    assert win.project.length == 40 and win._tl_frame() == 20
    win.undo()
    assert win.project.length == 60


def test_a_chosen_clip_wins(qapp, win):  # noqa: F811
    setup(win)
    win.tl.selected = {win.project.video_tracks()[0].clips[1].id}
    win.acts["delete"].trigger()
    assert layout(win.project)[0] == [("m1", 0, 0, 30)] and win.marks == [20, 39]
