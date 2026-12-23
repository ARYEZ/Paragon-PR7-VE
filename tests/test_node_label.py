"""Resolve's Node Label (0.441.0): a name shown under a node in the node strip, node 01's kept as the clip's
`node_label`, the others in their node; copied with the grade; one Undo step; too long is refused."""
import pytest
from test_color import settle, win  # noqa: F401  (the window fixture)

from pr7ve import nodes
from pr7ve.project import Clip, EditError


def test_engine():
    c = Clip("c1", "m1", 0, 0, 10)
    c.props.update(nodes.set_label(c, 0, "  skin   tone "))
    assert nodes.chain(c)[0]["label"] == "skin tone"
    c.props.update(nodes.add_node(c, 0)[0])
    c.props.update(nodes.set_label(c, 1, "SKY"))
    assert [n["label"] for n in nodes.chain(c)] == ["skin tone", "SKY"]
    assert nodes.grade_props(c)["node_label"] == "skin tone"
    with pytest.raises(EditError):
        nodes.set_label(c, 1, "x" * (nodes.LABEL_LONGEST + 1))
    with pytest.raises(EditError):
        nodes.set_label(c, 5, "no")


def test_window(win):  # noqa: F811
    win.seek(5)
    win.acts["page_color"].trigger()
    page = win.color
    win.answers["node_label"] = "Skin"
    assert page.label_node(0)
    clip = win.project.track("v1").clips[0]
    assert nodes.chain(clip)[0]["label"] == "Skin" and win.history.steps()[-1][0] == "Node label"
    assert page.node_strip.items[0][-1] == "Skin"
    assert not page.label_node(0, "Skin")                         # unchanged: no step
    win.undo()
    settle(win)
    assert nodes.chain(win.project.track("v1").clips[0])[0]["label"] == ""
