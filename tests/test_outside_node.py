"""Resolve's Add Outside Node (Alt+O, 0.202.0): a node grading everything outside the node before it's window or
qualifier; it follows that key live, the render and the COLOR page's preview agree, and it's refused where it can't
work."""
import json

import numpy as np
import pytest
from conftest import close_to
from test_color import settle, win  # noqa: F401

from pr7ve import build, nodes
from pr7ve.project import EditError, Project

DARK = {"gain": (0.3, 0.3, 0.3)}
CIRCLE = {"shape": "circle", "x": 0.5, "y": 0.5, "w": 0.3, "h": 0.5, "soft": 0.0}


@pytest.fixture
def proj(eng, media):  # noqa: F811
    p = Project(320, 180)
    p.add_media(media["bands"], build.probe(eng, media["bands"]))
    return p


def frame_rgb(producer, n):
    pic = producer.picture(n)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(int)


def test_outside_node_grades_everything_but_the_window(eng, proj):
    c, _ = proj.place("m1", "v1", "a1", 0, 0, 49)
    proj.set_props([c.id], window=CIRCLE)                     # node 01: a window, no grade
    props, i = nodes.add_outside(c, 0)
    proj.set_props([c.id], **props)
    proj.set_props([c.id], **nodes.node_props(c, i, **DARK))
    assert i == 1 and nodes.chain(c)[1]["outside"] and nodes.chain(c)[1]["window"]["invert"]
    tl = build.Timeline(eng, proj)
    assert not tl.problems
    src = frame_rgb(build.Timeline(eng, proj, ungraded={c.id}).producer, 25)
    out = frame_rgb(tl.producer, 25)
    assert close_to(out[90, 160].tolist(), src[90, 160].tolist(), 6)                       # inside: untouched
    assert close_to(out[10, 10].tolist(), [round(v * 0.3) for v in src[10, 10]], 12)       # outside: darker
    want = nodes.preview(src.astype(np.uint8), c)
    assert np.abs(want.astype(int) - out)[20:160, 20:300].mean() < 4


def test_it_follows_the_key_and_saves(eng, proj):
    c, _ = proj.place("m1", "v1", "a1", 0, 0, 49)
    proj.set_props([c.id], window=CIRCLE)
    proj.set_props([c.id], **nodes.add_outside(c, 0)[0])
    proj.set_props([c.id], **nodes.set_window(c, 0, {**CIRCLE, "x": 0.2}))            # node 01's window moves
    assert nodes.chain(c)[1]["window"]["x"] == pytest.approx(0.2)
    with pytest.raises(EditError):
        nodes.set_window(c, 1, CIRCLE)                         # its own key can't be set
    with pytest.raises(EditError):
        nodes.set_qualifier(c, 1, {"key": (200, 40, 40)})
    q = Project.from_dict(json.loads(json.dumps(proj.to_dict())))
    assert nodes.chain(q.find(c.id)[1]) == nodes.chain(c)
    proj.set_props([c.id], **nodes.delete_node(c, 0))         # node 01 gone: the outside keeps the key it showed
    ch = nodes.chain(c)
    assert len(ch) == 1 and ch[0]["window"]["invert"] and ch[0]["window"]["x"] == pytest.approx(0.2)


def test_a_qualifier_is_turned_over_too(eng, proj):
    c, _ = proj.place("m1", "v1", "a1", 0, 0, 49)
    proj.set_props([c.id], qualifier={"key": (200, 40, 40), "hue": 0.05, "sat": 0.5, "lum": 0.5})
    proj.set_props([c.id], **nodes.add_outside(c, 0)[0])
    ch = nodes.chain(c)
    assert ch[1]["window"] is None and ch[1]["qualifier"]["invert"] and ch[1]["qualifier"]["key"] == (200, 40, 40)


def test_refused_where_it_cant_work(proj):
    c, _ = proj.place("m1", "v1", "a1", 0, 0, 49)
    with pytest.raises(EditError, match="no window or qualifier"):
        nodes.add_outside(c, 0)
    proj.set_props([c.id], window=CIRCLE, qualifier={"key": (200, 40, 40)})
    with pytest.raises(EditError, match="window and a qualifier"):
        nodes.add_outside(c, 0)
    with pytest.raises(EditError):
        nodes.add_outside(c, 5)


def test_alt_o_on_color_adds_it_and_on_edit_clears_out(win):  # noqa: F811
    win.seek(130)
    win.mark(1)                                               # an Out on EDIT
    assert win._side_marks()[1] is not None
    win.acts["clearout"].trigger()                            # Alt+O on EDIT: Clear Out, as before
    assert win._side_marks()[1] is None
    win.acts["page_color"].trigger()
    clip = win.project.track("v1").clips[1]
    win.color.set_value("gain", (1.0, 1.0, 1.0))
    win.project.set_props([clip.id], window=CIRCLE)
    win.color.fill()
    win.acts["clearout"].trigger()                            # Alt+O on COLOR: an outside node
    clip = win.project.track("v1").clips[1]
    ch = nodes.chain(clip)
    assert len(ch) == 2 and ch[1]["outside"] and win.color.node == 1
    assert win.color.node_strip.items[1][5] is True           # drawn as OUTSIDE
    assert win.history.steps()[-1][0] == "Add outside node"
    win.undo()
    assert len(nodes.chain(win.project.track("v1").clips[1])) == 1
