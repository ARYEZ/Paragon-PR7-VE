"""Resolve's Append Node Graph (0.180.0, the Gallery's right-click): a still's nodes go after the clip's own, which
stay. Checked on the node list, on MLT's frame (both grades play: the clip's own darkening and the still's grey),
the node limit, Undo, and the right-click menu."""
import pytest

from test_color import settle, win  # noqa: F401  (the COLOR page's window fixture)

from pr7ve import gallery, nodes
from pr7ve.project import EditError


def px(win, frame):
    return win.timeline.producer.picture(frame, 320, 180).pixel(160, 90)[:3]


def grey(c, tol=30):
    return max(c) - min(c) <= tol


def test_graph_nodes_and_limit():
    class C:
        def __init__(self, props):
            self.props = props

        def get(self, k, d=None):
            return self.props.get(k, d)

    graph = {"saturation": 0.0, "window": None, "qualifier": None,
             "nodes": [{"grade": {"contrast": 1.5}, "on": False, "label": "LOOK", "parallel": True}]}
    out = nodes.graph_nodes(graph)
    assert out[0]["grade"] == {"saturation": 0.0} and out[1]["label"] == "LOOK"
    clip = C({"nodes": [{"grade": {"gain": (0.5, 0.5, 0.5)}, "on": True}]})
    got = nodes.append_graph(clip, {"saturation": 0.0, "nodes": [{"grade": {}, "parallel": True}]})["nodes"]
    assert [n["grade"] for n in got] == [{"gain": (0.5, 0.5, 0.5)}, {"saturation": 0.0}, {}]
    assert "parallel" not in got[1] and got[2]["parallel"]          # only the first appended node turns serial
    full = C({"nodes": [nodes.new_node() for _ in range(nodes.MAX_NODES - 1)]})
    with pytest.raises(EditError):
        nodes.append_graph(full, {"saturation": 0.0})


def test_append_keeps_the_clips_own_grade(win):
    win.seek(130)                                             # the red clip
    win.acts["page_color"].trigger()
    win.color.set_value("saturation", 0.0)
    settle(win)
    win.player.show_current()
    win.acts["grabstill"].trigger()
    sid = win.project.stills[0]["id"]

    win.seek(50)                                              # the bands: darkened by their own node 01
    win.player.show_current()
    win.color.set_value("gain", (0.5, 0.5, 0.5))
    settle(win)
    dark = px(win, 50)
    assert not grey(dark)

    win.answers["still_menu"] = "append"
    win.color.still_menu(sid)
    settle(win)
    clip = win.project.track("v1").clips[0]
    assert tuple(clip.get("gain")) == (0.5, 0.5, 0.5)         # node 01 untouched
    assert len(clip.get("nodes")) == 1 and clip.get("nodes")[0]["grade"]["saturation"] == 0.0
    both = px(win, 50)
    assert grey(both) and max(both) <= max(dark) + 10        # grey, and still as dark

    win.undo()
    settle(win)
    assert not win.project.track("v1").clips[0].get("nodes") and px(win, 50) == dark

    win.answers["still_menu"] = "apply"                       # Apply Grade replaces instead
    win.color.still_menu(sid)
    settle(win)
    clip = win.project.track("v1").clips[0]
    assert tuple(clip.get("gain")) == (1.0, 1.0, 1.0) and clip.get("saturation") == 0.0
    assert max(px(win, 50)) > max(both) + 20                 # lighter: the clip's own darkening went


def test_append_refuses_audio_only(win):
    p = win.project
    with pytest.raises(EditError):
        gallery.append_grade(p, {"saturation": 0.0}, [c.id for c in p.track("a1").clips])
