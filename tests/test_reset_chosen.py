"""Resetting grades on several clips at once (0.329.0), as Resolve resets every clip chosen in its clip strip: Reset
Grade and Reset Grades and Keep Nodes act on all the chosen video clips, one Undo step; one clip (or none chosen)
is the clip under the playhead as before."""
from test_color import settle, win  # noqa: F401  (the COLOR page's window fixture)

from pr7ve import nodes


def clips(win):
    v = sorted(win.project.track("v1").clips, key=lambda c: c.start)
    return [win.project.find(c.id)[1] for c in v]


def grade_both(win):
    win.acts["page_color"].trigger()
    for frame in (50, 130):
        win.seek(frame)
        win.color.set_value("saturation", 0.2)
        settle(win)
    win.seek(130)
    win.color.add_node()
    settle(win)


def test_reset_grade_on_every_chosen_clip(win):
    grade_both(win)
    a, b = clips(win)
    win.tl.selected = {a.id, b.id}
    win.acts["resetgrade"].trigger()
    a, b = clips(win)
    assert nodes.neutral(a) and nodes.neutral(b) and len(nodes.chain(b)) == 1
    win.undo()                                               # one step
    a, b = clips(win)
    assert a.props.get("saturation") == 0.2 and b.props.get("saturation") == 0.2


def test_keep_nodes_on_every_chosen_clip(win):
    grade_both(win)
    a, b = clips(win)
    win.tl.selected = {a.id, b.id}
    win.acts["resetkeepnodes"].trigger()
    a, b = clips(win)
    assert a.props.get("saturation", 1.0) == 1.0 and b.props.get("saturation", 1.0) == 1.0
    assert len(nodes.chain(b)) == 2                          # its second node stays


def test_one_clip_is_the_one_under_the_playhead(win):
    grade_both(win)
    a, b = clips(win)
    win.tl.selected = {a.id}                                 # one chosen: the playhead's clip (b) as before
    win.seek(130)
    win.acts["resetgrade"].trigger()
    a, b = clips(win)
    assert nodes.neutral(b) and a.props.get("saturation") == 0.2
