"""Resolve's Layer Mixer (0.433.0): members of a group get the same input; their results are laid over each other in
order by the mixer's mode (Normal: the last one wins). Checked on MLT's frames, the preview, the exported LUT and in the
window with Undo."""
import numpy as np
import pytest
from conftest import close_to

from test_color import settle, win  # noqa: F401
from test_nodes import frame_rgb, proj  # noqa: F401

from pr7ve import build, grade, lutexport, nodes
from pr7ve.project import EditError

GREY = {"saturation": 0.0}
HALF = {"gain": (0.5, 0.5, 0.5)}


def two_layers(p, c, mode="normal"):
    p.set_props([c.id], **GREY)
    props, at = nodes.add_layer(c, 0)
    assert at == 1
    p.set_props([c.id], **props)
    p.set_props([c.id], **nodes.node_props(c, 1, **HALF))
    if mode != "normal":
        p.set_props([c.id], **nodes.set_mixer(c, 1, mode))
    return c


def test_blend_rules():
    a, b = np.array([0.2, 0.6, 0.9]), np.array([0.5, 0.5, 0.5])
    assert np.allclose(grade.layer_blend(a, b, "normal"), b)
    assert np.allclose(grade.layer_blend(a, b, "screen"), 1 - (1 - a) * (1 - b))
    assert np.allclose(grade.layer_blend(a, b, "multiply"), a * b)
    assert np.allclose(grade.layer_blend(a, b, "add"), np.minimum(a + b, 1))
    assert np.allclose(grade.layer_blend(a, b, "subtract"), np.maximum(a - b, 0))
    assert np.allclose(grade.layer_blend(a, b, "difference"), abs(a - b))
    assert np.allclose(grade.layer_blend(a, b, "overlay"), [0.2, 1 - 2 * 0.4 * 0.5, 1 - 2 * 0.1 * 0.5])


@pytest.mark.parametrize("mode", ["normal", "screen"])
def test_layers_in_the_render(eng, proj, mode):  # noqa: F811
    c, _ = proj.place("m1", "v1", "a1", 0, 0, 49)
    two_layers(proj, c, mode)
    assert nodes.mixer(c, 0) == mode and nodes.mixer(c, 1) == mode
    st = nodes.stages(c)
    assert len(st) == 1 and st[0]["layer"] == mode
    tl = build.Timeline(eng, proj)
    assert not tl.problems
    src = frame_rgb(build.Timeline(eng, proj, ungraded={c.id}).producer, 25)
    out = frame_rgb(tl.producer, 25)
    v = src[90, 160].astype(np.float32) / 255
    want = grade.layer_blend(grade.run(GREY, v), grade.run(HALF, v), mode) * 255
    assert close_to([int(x) for x in out[90, 160]], [round(float(x)) for x in want], 8)
    prev = nodes.preview(src, c)
    assert np.abs(prev.astype(int) - out.astype(int))[20:160, 20:300].mean() < 4
    tbl = lutexport.table(c, 17)
    assert np.abs(tbl - grade.mix_table([GREY, HALF], 17, layer=mode)).max() < 1e-5


def test_neutral_layer_on_top_shows_the_input(eng, proj):  # noqa: F811
    c, _ = proj.place("m1", "v1", "a1", 0, 0, 49)
    proj.set_props([c.id], **GREY)
    props, _at = nodes.add_layer(c, 0)                 # node 02 neutral, Normal: the plain input wins
    proj.set_props([c.id], **props)
    src = frame_rgb(build.Timeline(eng, proj, ungraded={c.id}).producer, 25)
    out = frame_rgb(build.Timeline(eng, proj).producer, 25)
    assert np.abs(src.astype(int) - out.astype(int))[20:160, 20:300].mean() < 3
    proj.set_props([c.id], **nodes.set_mixer(c, 1, ""))   # back to a Parallel Mixer: grey again
    assert nodes.mixer(c, 1) == "" and nodes.stages(c)[0]["grade"]["saturation"] == 0.0
    with pytest.raises(EditError):
        nodes.set_mixer(c, 0, "nonsense")
    props, _at = nodes.add_node(c, 1)
    proj.set_props([c.id], **props)
    with pytest.raises(EditError):
        nodes.set_mixer(c, 2, "screen")                # a serial node has no mixer


def test_layer_node_in_the_window(win):  # noqa: F811
    win.seek(130)
    win.acts["page_color"].trigger()
    win.color.set_value("saturation", 0.0)
    settle(win)
    win.acts["addlayer"].trigger()
    clip = win.project.track("v1").clips[1]
    assert nodes.mixer(clip, 1) == "normal" and win.color.node == 1
    assert win.color.node_strip.items[1][3] == "LAYER"
    win.color.set_value("gain", (0.5, 0.5, 0.5))
    settle(win)
    win.answers["layer_mode"] = "screen"
    assert win.color.set_mixer()
    clip = win.project.track("v1").clips[1]
    assert nodes.mixer(clip, 0) == "screen"
    settle(win)
    pic = win.timeline.producer.picture(130, 320, 180).pixel(160, 90)[:3]
    plain = build.Timeline(win.engine, win.project, ungraded={clip.id}).producer
    v = np.array(plain.picture(130, 320, 180).pixel(160, 90)[:3], np.float32) / 255
    want = grade.layer_blend(grade.run(GREY, v), grade.run(HALF, v), "screen") * 255
    assert close_to(list(pic), [round(float(x)) for x in want], 14)
    assert win.history.steps()[-1][0] == "Layer mixer mode"
    win.undo()
    assert nodes.mixer(win.project.track("v1").clips[1], 1) == "normal"
