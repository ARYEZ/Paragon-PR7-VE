"""Resolve's shared nodes: one node in several clips; changing it in one changes it in all. Checked on MLT's frames,
through a saved project, and in a real window with Undo."""
import numpy as np
import pytest
from conftest import close_to

from test_color import settle, win  # noqa: F401
from test_nodes import frame_rgb, proj  # noqa: F401

from pr7ve import build, grade, nodes, shared
from pr7ve.project import EditError, Project

GREY = {"saturation": 0.0}
HALF = {"gain": (0.5, 0.5, 0.5)}


def shared_pair(p):
    a, _ = p.place("m1", "v1", "a1", 0, 0, 49)
    b, _ = p.place("m1", "v1", "a1", 50, 50, 99)
    props, at = nodes.add_node(a, 0)
    p.set_props([a.id], **props)
    p.set_props([a.id], **nodes.node_props(a, at, **GREY))
    p.set_props([a.id], **shared.make(p, a, at))
    sid = a.props["nodes"][0]["shared"]
    props, at_b = shared.add(p, b, sid, 0, nodes.MAX_NODES)
    p.set_props([b.id], **props)
    return a, b, sid


def graded(eng, p, clip, frame, g):
    src = frame_rgb(build.Timeline(eng, p, ungraded={clip.id}).producer, frame)
    v = src[90, 160].astype(np.float32) / 255
    return [round(float(x)) for x in np.clip(grade.run(g, v), 0, 1) * 255]


def test_a_change_in_one_clip_plays_in_the_other(eng, proj):  # noqa: F811
    a, b, sid = shared_pair(proj)
    assert shared.users(proj, sid) == 2 and b.props["nodes"][0]["label"] == "Shared Node 1"
    tl = build.Timeline(eng, proj)
    assert close_to([int(x) for x in frame_rgb(tl.producer, 75)[90, 160]], graded(eng, proj, b, 75, GREY), 8)
    proj.set_props([a.id], **nodes.node_props(a, 1, **HALF))      # a's copy changes...
    assert nodes.node_grade(b, 1) == nodes.node_grade(a, 1)        # ...and b's follows
    both = {**GREY, **HALF}
    tl = build.Timeline(eng, proj)
    for clip, f in ((a, 25), (b, 75)):
        assert close_to([int(x) for x in frame_rgb(tl.producer, f)[90, 160]], graded(eng, proj, clip, f, both), 8)
    proj.set_props([b.id], **nodes.toggle_node(b, 1))              # on / off stays each clip's own
    assert a.props["nodes"][0]["on"] is True and b.props["nodes"][0]["on"] is False


def test_saved_projects_keep_the_link_and_unlock_breaks_it(eng, proj, tmp_path):  # noqa: F811
    a, b, sid = shared_pair(proj)
    p = Project.from_dict(proj.to_dict())
    a2, b2 = p.track("v1").clips
    p.set_props([b2.id], **nodes.node_props(b2, 1, **HALF))
    assert nodes.node_grade(a2, 1)["gain"] == (0.5, 0.5, 0.5) or list(nodes.node_grade(a2, 1)["gain"]) == [0.5] * 3
    p.set_props([b2.id], **shared.unshare(b2, 1))
    p.set_props([b2.id], **nodes.node_props(b2, 1, saturation=1.0))
    assert nodes.node_grade(a2, 1)["saturation"] == 0.0             # no longer follows
    assert shared.users(p, sid) == 1


def test_refusals(eng, proj):  # noqa: F811
    a, b, sid = shared_pair(proj)
    with pytest.raises(EditError):
        shared.make(proj, a, 0)                                   # node 01 is the clip's own grade
    with pytest.raises(EditError):
        shared.make(proj, a, 1)                                   # shared already
    with pytest.raises(EditError):
        shared.add(proj, b, sid, 0, nodes.MAX_NODES)              # twice in one clip
    with pytest.raises(EditError):
        shared.add(proj, b, "sn99", 0, nodes.MAX_NODES)
    with pytest.raises(EditError):
        shared.unshare(a, 0)


def test_in_the_window_with_undo(win):  # noqa: F811
    win.answers["shared_node"] = lambda items: items[0][0]
    win.seek(130)
    win.acts["page_color"].trigger()
    win.color.add_node()
    win.color.set_value("saturation", 0.0)
    settle(win)
    win.acts["sharenode"].trigger()
    one = win.color.current()
    assert one.props["nodes"][0].get("shared") and win.color.node_strip.items[1][4] is True
    other = next(c for c in win.project.track("v1").clips if c.id != one.id)
    win.seek(other.start + 5)
    settle(win)
    assert win.color.current().id == other.id
    win.acts["addshared"].trigger()
    assert win.color.node == 1 and other.props["nodes"][0]["shared"] == one.props["nodes"][0]["shared"]
    win.color.set_value("gain", (0.5, 0.5, 0.5))                   # changed on the second clip
    settle(win)
    one = win.project.find(one.id)[1]
    assert list(nodes.node_grade(one, 1)["gain"]) == [0.5, 0.5, 0.5]
    pic = win.timeline.producer.picture(130, 320, 180).pixel(160, 90)[:3]
    plain = build.Timeline(win.engine, win.project, ungraded={one.id}).producer
    v = np.array(plain.picture(130, 320, 180).pixel(160, 90)[:3], np.float32) / 255
    want = np.clip(grade.run({**GREY, **HALF}, v), 0, 1) * 255
    assert close_to(list(pic), [round(float(x)) for x in want], 14)
    win.undo()
    one = win.project.find(one.id)[1]
    assert nodes.node_grade(one, 1).get("gain") in (None, (1.0, 1.0, 1.0)) or \
        list(nodes.node_grade(one, 1)["gain"]) == [1.0, 1.0, 1.0]
