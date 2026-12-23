"""Resolve's Splitter / Combiner nodes (0.434.0): three nodes beside each other, node n seeing channel n (red, green,
blue) as a grey picture; the combiner takes each one's own channel back. Checked on MLT's frames, the preview, the
exported LUT and in the window."""
import numpy as np
import pytest
from conftest import close_to

from test_color import settle, win  # noqa: F401
from test_nodes import frame_rgb, proj  # noqa: F401

from pr7ve import build, grade, lutexport, nodes
from pr7ve.project import EditError

DARK = {"gain": (0.5, 0.5, 0.5)}
LIFT = {"lift": (0.3, 0.3, 0.3)}


def splitter(p, c):
    props, at = nodes.add_splitter(c, 0)
    assert at == 1
    p.set_props([c.id], **props)
    p.set_props([c.id], **nodes.node_props(c, 2, **DARK))          # the blue node only
    return c


def test_rule_on_a_table():
    rgb = np.array([[0.2, 0.6, 0.8]], np.float32)
    out = grade.group_run([None, LIFT, DARK], rgb, grade.SPLIT)
    want_g = grade.run(LIFT, np.array([[0.6, 0.6, 0.6]], np.float32))[0, 1]
    assert np.allclose(out[0], [0.2, want_g, 0.4], atol=1e-5)


def test_blue_alone_in_the_render(eng, proj):  # noqa: F811
    c, _ = proj.place("m1", "v1", "a1", 0, 0, 49)
    splitter(proj, c)
    assert nodes.groups(c) == [[0, 1, 2]] and nodes.mixer(c, 0) == grade.SPLIT
    assert [n["label"] for n in nodes.chain(c)][1:] == ["G", "B"]
    st = nodes.stages(c)
    assert len(st) == 1 and st[0]["mix"][:2] == [None, None]
    tl = build.Timeline(eng, proj)
    assert not tl.problems
    src = frame_rgb(build.Timeline(eng, proj, ungraded={c.id}).producer, 25)
    out = frame_rgb(tl.producer, 25)
    v = src[90, 160].astype(int)
    assert close_to([int(x) for x in out[90, 160]], [v[0], v[1], round(v[2] * 0.5)], 6)
    prev = nodes.preview(src, c)
    assert np.abs(prev.astype(int) - out.astype(int))[20:160, 20:300].mean() < 4
    tbl = lutexport.table(c, 17)
    assert np.abs(tbl - grade.mix_table([None, None, DARK], 17, layer=grade.SPLIT)).max() < 1e-5


def test_refusals(eng, proj):  # noqa: F811
    c, _ = proj.place("m1", "v1", "a1", 0, 0, 49)
    props, _at = nodes.add_parallel(c, 0)
    proj.set_props([c.id], **props)
    with pytest.raises(EditError):
        nodes.add_splitter(c, 0)                                   # already in a group
    with pytest.raises(EditError):
        nodes.set_mixer(c, 1, grade.SPLIT)                         # two nodes, not three


def test_splitter_in_the_window(win):  # noqa: F811
    win.seek(130)
    win.acts["page_color"].trigger()
    win.acts["addsplitter"].trigger()
    clip = win.project.track("v1").clips[1]
    assert nodes.groups(clip) == [[0, 1, 2]] and win.color.node == 1
    assert [it[3] for it in win.color.node_strip.items] == [False, "SPLIT", "SPLIT"]
    win.color.node = 2
    win.color.set_value("gain", (0.5, 0.5, 0.5))
    settle(win)
    pic = win.timeline.producer.picture(130, 320, 180).pixel(160, 90)[:3]
    plain = build.Timeline(win.engine, win.project, ungraded={clip.id}).producer
    v = plain.picture(130, 320, 180).pixel(160, 90)[:3]
    assert close_to(list(pic), [v[0], v[1], round(v[2] * 0.5)], 8)
    while win.history.steps()[-1][0] != "Add splitter / combiner":
        win.undo()
    win.undo()
    assert len(nodes.chain(win.project.track("v1").clips[1])) == 1
