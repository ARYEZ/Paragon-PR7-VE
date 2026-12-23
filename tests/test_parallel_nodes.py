"""Resolve's parallel nodes (Alt+P): members share their input and their changes add up (the Parallel Mixer). Checked
on MLT's own frames, against the numpy preview, the exported LUT, and in a real window with Undo."""
import numpy as np
import pytest
from conftest import close_to

from test_color import settle, win  # noqa: F401
from test_nodes import frame_rgb, proj  # noqa: F401

from pr7ve import build, grade, lutexport, nodes
from pr7ve.project import EditError

GREY = {"saturation": 0.0}
HALF = {"gain": (0.5, 0.5, 0.5)}


def two_parallel(p, c):
    p.set_props([c.id], **GREY)                                    # node 01
    props, at = nodes.add_parallel(c, 0)
    assert at == 1
    p.set_props([c.id], **props)
    p.set_props([c.id], **nodes.node_props(c, 1, **HALF))
    return c


def test_parallel_nodes_add_their_changes_in_the_render(eng, proj):  # noqa: F811
    c, _ = proj.place("m1", "v1", "a1", 0, 0, 49)
    two_parallel(proj, c)
    assert nodes.groups(c) == [[0, 1]] and nodes.in_parallel(c, 0) and nodes.in_parallel(c, 1)
    st = nodes.stages(c)
    assert len(st) == 1 and len(st[0]["mix"]) == 2
    tl = build.Timeline(eng, proj)
    assert not tl.problems
    src = frame_rgb(build.Timeline(eng, proj, ungraded={c.id}).producer, 25)
    out = frame_rgb(tl.producer, 25)
    v = src[90, 160].astype(np.float32) / 255
    want = np.clip(v + (grade.run(GREY, v) - v) + (grade.run(HALF, v) - v), 0, 1) * 255
    assert close_to([int(x) for x in out[90, 160]], [round(float(x)) for x in want], 8)
    serial = np.clip(grade.run(HALF, grade.run(GREY, v)), 0, 1) * 255
    assert max(abs(float(a) - float(b)) for a, b in zip(want, serial)) > 30     # not what serial nodes give
    prev = nodes.preview(src, c)                                   # the COLOR page's preview agrees
    assert np.abs(prev.astype(int) - out.astype(int))[20:160, 20:300].mean() < 4
    # a node after the group takes the mix: node 03 serial
    props, _at = nodes.add_node(c, 1)
    proj.set_props([c.id], **props)
    assert nodes.groups(c) == [[0, 1], [2]]
    assert nodes.preview(src, c, upto=1).tolist() == src.tolist()  # node 02's input = the group's input


def test_lut_export_matches_the_mix(eng, proj, tmp_path):  # noqa: F811
    c, _ = proj.place("m1", "v1", "a1", 0, 0, 49)
    two_parallel(proj, c)
    tbl = lutexport.table(c, 17)
    assert np.abs(tbl - grade.mix_table([GREY, HALF], 17)).max() < 1e-5


def test_refusals_and_make_serial(eng, proj):  # noqa: F811
    c, _ = proj.place("m1", "v1", "a1", 0, 0, 49)
    two_parallel(proj, c)
    with pytest.raises(EditError):
        nodes.set_window(c, 1, {"shape": "circle"})
    with pytest.raises(EditError):
        nodes.set_qualifier(c, 0, {"key": (255, 0, 0)})
    proj.set_props([c.id], **nodes.make_serial(c, 1))
    assert nodes.groups(c) == [[0], [1]] and not nodes.in_parallel(c, 1)
    proj.set_props([c.id], **nodes.set_window(c, 1, {"shape": "circle"}))
    with pytest.raises(EditError):
        nodes.add_parallel(c, 1)                                   # a windowed node can't be mixed
    with pytest.raises(EditError):
        nodes.make_serial(c, 0)


def test_alt_p_in_the_window_and_undo(win):  # noqa: F811
    win.seek(130)
    win.acts["page_color"].trigger()
    win.color.set_value("saturation", 0.0)
    settle(win)
    win.acts["addparallel"].trigger()
    clip = win.project.track("v1").clips[1]
    assert nodes.groups(clip) == [[0, 1]] and win.color.node == 1
    assert win.color.node_strip.items[1][3] == "PARALLEL"         # drawn as parallel
    win.color.set_value("gain", (0.5, 0.5, 0.5))
    settle(win)
    pic = win.timeline.producer.picture(130, 320, 180).pixel(160, 90)[:3]
    plain = build.Timeline(win.engine, win.project, ungraded={clip.id}).producer
    v = np.array(plain.picture(130, 320, 180).pixel(160, 90)[:3], np.float32) / 255
    want = np.clip(v + (grade.run(GREY, v) - v) + (grade.run(HALF, v) - v), 0, 1) * 255
    assert close_to(list(pic), [round(float(x)) for x in want], 14)
    assert win.history.steps()[-1][0] == "Add parallel node"
    win.undo()
    assert len(nodes.chain(win.project.track("v1").clips[1])) == 1
