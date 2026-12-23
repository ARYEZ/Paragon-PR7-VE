"""Key Input (0.463.0, Resolve's key connection): a later node grades through an earlier node's window / qualifier
(or what it leaves out), follows it, and keeps it when that node is deleted; the render and the preview agree."""
import json

import numpy as np
import pytest
from conftest import close_to
from test_color import win  # noqa: F401
from test_outside_node import CIRCLE, DARK, frame_rgb, proj  # noqa: F401

from pr7ve import build, nodes
from pr7ve.project import EditError, Project


def setup(p):
    c, _ = p.place("m1", "v1", "a1", 0, 0, 49)
    p.set_props([c.id], window=CIRCLE)                       # node 01: a window, no grade
    p.set_props([c.id], **nodes.add_node(c, 0)[0])            # node 02: plain
    p.set_props([c.id], **nodes.add_node(c, 1)[0])            # node 03: will take node 01's key
    p.set_props([c.id], **nodes.node_props(c, 2, **DARK))
    return c


@pytest.mark.parametrize("invert", [False, True])
def test_render_follows_the_taken_key(eng, proj, invert):  # noqa: F811
    c = setup(proj)
    assert nodes.key_sources(c, 2) == [0]
    proj.set_props([c.id], **nodes.set_key_input(c, 2, 0, invert))
    assert nodes.chain(c)[2]["window"]["invert"] is invert
    tl = build.Timeline(eng, proj)
    assert not tl.problems
    src = frame_rgb(build.Timeline(eng, proj, ungraded={c.id}).producer, 25)
    out = frame_rgb(tl.producer, 25)
    inside, outside = (90, 160), (10, 10)
    dark, kept = (outside, inside) if invert else (inside, outside)
    assert close_to(out[kept].tolist(), src[kept].tolist(), 6)
    assert close_to(out[dark].tolist(), [round(v * 0.3) for v in src[dark]], 12)
    want = nodes.preview(src.astype(np.uint8), c)
    assert np.abs(want.astype(int) - out)[20:160, 20:300].mean() < 4


def test_follows_moves_saves_and_survives_delete(proj):  # noqa: F811
    c = setup(proj)
    proj.set_props([c.id], **nodes.set_key_input(c, 2, 0))
    proj.set_props([c.id], **nodes.set_window(c, 0, {**CIRCLE, "x": 0.25}))
    assert nodes.chain(c)[2]["window"]["x"] == pytest.approx(0.25)
    proj.set_props([c.id], **nodes.add_node(c, 0)[0])          # a node put in before: the source index moves
    assert nodes.chain(c)[3]["key_from"] == 0 and nodes.chain(c)[3]["window"]["x"] == pytest.approx(0.25)
    q = Project.from_dict(json.loads(json.dumps(proj.to_dict())))
    assert nodes.chain(q.find(c.id)[1]) == nodes.chain(c)
    proj.set_props([c.id], **nodes.delete_node(c, 0))          # the source goes: the key stays as the node's own
    ch = nodes.chain(c)
    assert "key_from" not in ch[2] and ch[2]["window"]["x"] == pytest.approx(0.25)
    proj.set_props([c.id], **nodes.set_key_input(c, 2, None))
    assert nodes.chain(c)[2]["window"]["x"] == pytest.approx(0.25)


def test_refused(proj):  # noqa: F811
    c = setup(proj)
    with pytest.raises(EditError):
        nodes.set_key_input(c, 0, 0)                           # node 01: nothing earlier
    with pytest.raises(EditError):
        nodes.set_key_input(c, 2, 1)                           # node 02 has no key
    proj.set_props([c.id], **nodes.set_qualifier(c, 0, {"key": (200, 40, 40)}))
    with pytest.raises(EditError):
        nodes.set_key_input(c, 2, 0, True)                     # window + qualifier can't be inverted


def test_color_page(win):  # noqa: F811
    p = win.project
    cid = p.video_tracks()[0].clips[0].id

    def prep(q):
        c = q.find(cid)[1]
        q.set_props([cid], window=CIRCLE)
        q.set_props([cid], **nodes.add_node(c, 0)[0])
    win.edit(prep, "prep")
    win.show_page("color")
    win.seek(10)
    win.color.fill()
    assert win.color.current().id == cid
    win.color.node = 1
    win.answers["key_input"] = lambda payload: (0, True)
    assert win.color.key_input()
    n = nodes.chain(win.color.current())[1]
    assert n["key_from"] == 0 and n["window"]["invert"]
    win.answers["key_input"] = lambda payload: "off"
    assert win.color.key_input()
    assert "key_from" not in nodes.chain(win.color.current())[1]
