"""Ripple Node Changes to Selected Clips (Resolve's COLOR page): the current clip's current node copied onto the
same node of the other chosen clips, so their rendered frames take the change; a clip with fewer nodes is skipped and
counted; one Undo step."""
import pytest

from test_color import mlt_px, settle, win  # noqa: F401  (fixture)

from pr7ve import nodes, ripplenode
from pr7ve.project import EditError


def grey(px, tol=6):
    return max(px) - min(px) <= tol


def test_ripple_node_01(win):
    win.acts["page_color"].trigger()
    bands, red = win.project.track("v1").clips
    win.color.choose(red.id)
    win.edit(lambda p: p.find(red.id)[1].props.update({"saturation": 0.0}), "Grey")
    win.tl.selected = {bands.id, red.id}
    win.seek(120)
    win.acts["ripplenode"].trigger()
    settle(win)
    assert win.project.track("v1").clips[0].get("saturation") == 0.0
    assert "copied to 1 clip" in win.said_list[-1]
    win.seek(10)
    settle(win)
    assert grey(mlt_px(win, 10))                                 # the bands render grey now
    win.undo()
    settle(win)
    assert not grey(mlt_px(win, 10))


def test_a_later_node_and_the_skipped_clips(win):
    p = win.project
    bands, red = p.track("v1").clips
    for c in (bands, red):
        c.props.update(nodes.add_node(c, 0)[0])
    c3 = p.find(bands.id)[1]
    props, _i = nodes.add_node(c3, 1)                            # bands has three nodes, red two
    c3.props.update(props)
    c3.props.update(nodes.node_props(c3, 2, saturation=0.0))
    c3.props.update(nodes.set_window(c3, 2, {"shape": "circle", "x": 0.5, "y": 0.5, "w": 0.2, "h": 0.2}))
    with pytest.raises(EditError, match="fewer nodes"):          # node 03: red hasn't one
        ripplenode.ripple(p, bands.id, 2, [bands.id, red.id])
    c3.props.update(nodes.node_props(c3, 1, gain=(1.5, 1.0, 1.0)))
    assert ripplenode.ripple(p, bands.id, 1, [bands.id, red.id]) == (1, 0)
    r = p.find(red.id)[1]
    assert nodes.node_grade(r, 1)["gain"] == (1.5, 1.0, 1.0)
    assert nodes.node_grade(r, 0)["saturation"] == nodes.node_grade(bands, 0)["saturation"]   # node 01 untouched
    with pytest.raises(EditError, match="other clips"):
        ripplenode.ripple(p, bands.id, 1, [bands.id])
