"""COLOR nodes and power windows: the masks, the node edits, and real MLT frames against the numpy preview."""
import json

import numpy as np
import pytest
from conftest import close_to

from pr7ve import build, grade, nodes
from pr7ve.project import EditError, Project

DARK = {"gain": (0.3, 0.3, 0.3)}          # a node that makes its part of the frame much darker
RED = {"gain": (1.0, 0.2, 0.2)}           # one that keeps only the red


def test_circle_mask_is_round_soft_and_inverts():
    w = {"shape": "circle", "x": 0.5, "y": 0.5, "w": 0.25, "h": 0.5, "soft": 0.0}
    m = nodes.mask(w, 320, 180)
    assert m[90, 160] == 1 and m[5, 5] == 0
    # w 0.25 of a 16:9 frame wide and h 0.5 high: 80 x 90 px, i.e. about a circle (radius ~ 40-45 px)
    assert m[90, 160 + 38] == 1 and m[90, 160 + 50] == 0 and m[90 + 42, 160] == 1 and m[90 + 50, 160] == 0
    soft = nodes.mask({**w, "soft": 0.1}, 320, 180)
    edge = soft[90, 160 + 41]
    assert 0.1 < edge < 0.9                                     # the edge fades
    inv = nodes.mask({**w, "invert": True}, 320, 180)
    assert inv[90, 160] == 0 and inv[5, 5] == 1


def test_linear_polygon_and_gradient_masks():
    lin = nodes.mask({"shape": "linear", "x": 0.25, "y": 0.5, "w": 0.5, "h": 1.0, "soft": 0}, 320, 180)
    assert lin[90, 40].item() == 1 and lin[90, 280].item() == 0          # the left half
    turned = nodes.mask({"shape": "linear", "x": 0.5, "y": 0.5, "w": 0.1, "h": 0.9, "angle": 90, "soft": 0}, 320, 180)
    assert turned[90, 100].item() == 1 and turned[20, 160].item() == 0    # a tall bar turned on its side
    tri = nodes.mask({"shape": "polygon", "points": [(0, 0), (1, 0), (0, 1)], "soft": 0}, 320, 180)
    assert tri[10, 10].item() == 1 and tri[170, 310].item() == 0
    grad = nodes.mask({"shape": "gradient", "x": 0.5, "y": 0.5, "angle": 90, "soft": 0.2}, 320, 180)
    assert grad[2, 160] < 0.05 and grad[177, 160] > 0.95                  # towards the bottom (angle 90 = down)
    assert 0.3 < grad[90, 160] < 0.7


def test_node_edits_keep_node_01_as_the_clips_own_grade():
    p = Project(320, 180)
    p.add_media("/x/a.mp4", {"frames": 50, "video": True, "audio": False, "width": 320, "height": 180})
    c = p.place("m1", "v1", None, 0, 0, 49)[0]
    p.set_props([c.id], gain=(1.2, 1, 1))
    props, i = nodes.add_node(c, 0)
    p.set_props([c.id], **props)
    assert i == 1 and len(nodes.chain(c)) == 2 and not nodes.simple(c)
    p.set_props([c.id], **nodes.node_props(c, 1, saturation=0.5))
    p.set_props([c.id], **nodes.set_window(c, 1, {"shape": "circle"}))
    ch = nodes.chain(c)
    assert ch[0]["grade"]["gain"] == (1.2, 1.0, 1.0) and ch[1]["grade"]["saturation"] == 0.5
    assert ch[1]["window"]["shape"] == "circle"
    q = Project.from_dict(json.loads(json.dumps(p.to_dict())))           # saved and read back
    c2 = q.find(c.id)[1]
    assert nodes.chain(c2) == ch
    p.set_props([c.id], **nodes.toggle_node(c, 1))
    assert len(nodes.active(c)) == 1
    with pytest.raises(EditError):
        nodes.toggle_node(c, 0)
    p.set_props([c.id], **nodes.delete_node(c, 0))                      # node 02 moves into node 01's place
    assert nodes.chain(c)[0]["grade"]["saturation"] == 0.5 and nodes.chain(c)[0]["window"]["shape"] == "circle"
    assert len(nodes.chain(c)) == 1
    p.set_props([c.id], **nodes.reset_props())
    assert nodes.neutral(c) and nodes.simple(c)


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    p.add_media(media["bands"], build.probe(eng, media["bands"]))
    return p


def frame_rgb(producer, n):
    pic = producer.picture(n)
    a = np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)
    return a[..., :3].copy()


def test_a_window_limits_the_node_in_the_render(eng, proj):
    c, _ = proj.place("m1", "v1", "a1", 0, 0, 49)
    proj.set_props([c.id], window={"shape": "circle", "x": 0.5, "y": 0.5, "w": 0.3, "h": 0.5, "soft": 0.0}, **DARK)
    tl = build.Timeline(eng, proj)
    assert not tl.problems
    plain = build.Timeline(eng, proj, ungraded={c.id}).producer
    src, out = frame_rgb(plain, 25), frame_rgb(tl.producer, 25)
    centre, corner = tuple(int(x) for x in src[90, 160]), tuple(int(x) for x in src[10, 10])
    assert close_to([int(x) for x in out[90, 160]], [round(v * 0.3) for v in centre], 12)      # graded inside the window
    assert close_to([int(x) for x in out[10, 10]], corner, 6)                                 # untouched outside
    want = nodes.preview(src, c)                                            # the COLOR page's preview agrees
    assert np.abs(want.astype(int) - out.astype(int))[20:160, 20:300].mean() < 4


def test_serial_nodes_run_in_order_and_an_inverted_window(eng, proj):
    c, _ = proj.place("m1", "v1", "a1", 0, 0, 49)
    proj.set_props([c.id], **RED)                                           # node 01: the whole frame red-only
    props, _ = nodes.add_node(c, 0)
    proj.set_props([c.id], **props)
    proj.set_props([c.id], **nodes.node_props(c, 1, **DARK))
    proj.set_props([c.id], **nodes.set_window(c, 1, {"shape": "linear", "x": 0.25, "y": 0.5, "w": 0.5, "h": 1.0,
                                                    "soft": 0.0, "invert": True}))   # the right half darker
    tl = build.Timeline(eng, proj)
    plain = build.Timeline(eng, proj, ungraded={c.id}).producer
    src, out = frame_rgb(plain, 25), frame_rgb(tl.producer, 25)
    r = int(src[90, 60][0])
    assert out[90, 60][1] < 70 and abs(int(out[90, 60][0]) - r) < 12              # left: node 01 only
    assert abs(int(out[90, 260][0]) - round(int(src[90, 260][0]) * 0.3)) < 12      # right: both nodes
    want = nodes.preview(src, c)
    assert np.abs(want.astype(int) - out.astype(int))[10:170, 10:150].mean() < 4
    assert np.abs(want.astype(int) - out.astype(int))[10:170, 170:310].mean() < 4
    proj.set_props([c.id], **nodes.toggle_node(c, 1))                       # node 02 off: node 01 alone again
    off = frame_rgb(build.Timeline(eng, proj).producer, 25)
    assert abs(int(off[90, 260][0]) - int(src[90, 260][0])) < 12


def test_single_node_projects_build_as_before(eng, proj):
    c, _ = proj.place("m1", "v1", "a1", 0, 0, 49)
    proj.set_props([c.id], gain=(1.2, 0.8, 1.0))
    tl = build.Timeline(eng, proj)
    filters = tl.grade_filters(c)
    assert len(filters) == 1                                                # one lut3d, as 0.31.0 made it
    want = grade.run({"gain": (1.2, 0.8, 1.0)}, np.array(build.Timeline(eng, proj, ungraded={c.id})
                                                          .producer.picture(25).pixel(160, 90)[:3]) / 255) * 255
    assert close_to(tl.producer.picture(25).pixel(160, 90), [round(v) for v in want], 6)


@pytest.fixture
def ramps(eng, tmp_path):
    """A still: every hue left to right in the top half (full colour), a grey ramp in the bottom half."""
    import colorsys
    a = np.zeros((180, 320, 3), np.uint8)
    for x in range(320):
        a[:90, x] = [round(v * 230) for v in colorsys.hsv_to_rgb(x / 320, 0.8, 1.0)]
        a[90:, x] = round(x / 319 * 255)
    from PySide6.QtGui import QImage
    path = tmp_path / "ramps.png"
    QImage(a.tobytes(), 320, 180, 960, QImage.Format.Format_RGB888).save(str(path))
    p = Project(320, 180)
    p.add_media(str(path), build.probe(eng, str(path)))
    return p


def test_a_qualifier_picks_one_colour_and_the_preview_agrees(eng, ramps):
    proj = ramps
    c = proj.place("m1", "v1", None, 0, 0, 49)[0]
    plain = build.Timeline(eng, proj, ungraded={c.id}).producer
    src = frame_rgb(plain, 25)
    key = tuple(int(x) for x in src[40, 20])                                # an orange red on the left
    far = 200                                                               # blue
    proj.set_props([c.id], qualifier={"key": key, "hue": 0.04, "sat": 0.1, "lum": 0.1, "soft": 0.05}, **DARK)
    assert not nodes.simple(c)
    m = nodes.qualifier_matte(src, nodes.chain(c)[0]["qualifier"])
    assert m[40, 20] == 255 and m[40, far] == 0 and m[140, 20] == 0         # the hue picked, not blue, not grey
    assert 0 < (m[40] > 0).sum() < 100                                      # a narrow stretch of hues
    tl = build.Timeline(eng, proj)
    assert not tl.problems
    out = frame_rgb(tl.producer, 25)
    assert close_to([int(x) for x in out[40, 20]], [round(v * 0.3) for v in key], 12)
    assert close_to([int(x) for x in out[40, far]], [int(x) for x in src[40, far]], 6)
    want = nodes.preview(src, c)
    assert np.abs(want.astype(int) - out.astype(int)).mean() < 2
    assert (np.abs(want.astype(int) - out.astype(int)).max(axis=2) > 20).mean() < 0.01
    proj.set_props([c.id], qualifier={**nodes.chain(c)[0]["qualifier"], "invert": True})
    out = frame_rgb(build.Timeline(eng, proj).producer, 25)                  # everything but that colour
    assert close_to([int(x) for x in out[40, 20]], list(key), 6)
    assert np.abs(nodes.preview(src, c).astype(int) - out.astype(int)).mean() < 2


def test_a_qualifier_inside_a_window_keeps_the_smaller_matte(eng, ramps):
    proj = ramps
    c = proj.place("m1", "v1", None, 0, 0, 49)[0]
    src = frame_rgb(build.Timeline(eng, proj, ungraded={c.id}).producer, 25)
    q = {"key": (128, 128, 128), "hue": 0.5, "sat": 0.1, "lum": 1.0, "soft": 0.0}    # the greys qualify
    proj.set_props([c.id], qualifier=q, window={"shape": "linear", "x": 0.25, "y": 0.5, "w": 0.5, "h": 1.0,
                                                "soft": 0.0}, **DARK)
    out = frame_rgb(build.Timeline(eng, proj).producer, 25)
    assert abs(int(out[140, 120][0]) - round(int(src[140, 120][0]) * 0.3)) < 12    # grey inside the window
    assert close_to([int(x) for x in out[40, 60]], [int(x) for x in src[40, 60]], 6)     # colour: not qualified
    assert close_to([int(x) for x in out[140, 260]], [int(x) for x in src[140, 260]], 6)  # grey outside the window
    assert np.abs(nodes.preview(src, c).astype(int) - out.astype(int)).mean() < 2
    proj.set_props([c.id], qualifier={**q, "invert": True})                 # inverted: the colours, not the greys
    out = frame_rgb(build.Timeline(eng, proj).producer, 25)
    assert abs(int(out[40, 60][0]) - round(int(src[40, 60][0]) * 0.3)) < 12
    assert close_to([int(x) for x in out[140, 120]], [int(x) for x in src[140, 120]], 6)
    assert close_to([int(x) for x in out[40, 260]], [int(x) for x in src[40, 260]], 6)   # still only in the window
    assert np.abs(nodes.preview(src, c).astype(int) - out.astype(int)).mean() < 2
