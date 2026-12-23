"""Resolve's neutral picker on Gamma (Color > Pick Neutral (Gamma)): click something that should be grey and the
node's gamma takes the cast out of the mid-tones, leaving black and white where they were. The maths, then the COLOR
page on a real picture read back from MLT."""
import numpy as np
import pytest

from pr7ve import grade, nodes
from pr7ve.main_window import MainWindow
from pr7ve.project import GRADE
from test_auto_color import picture  # noqa: F401  (a dull warm-cast gradient PNG)
from test_color import settle


def test_the_picked_colour_comes_out_grey_and_black_and_white_stay():
    warm = np.array([[0.55, 0.45, 0.35]], np.float32)
    change = grade.neutral_gamma(GRADE, warm)
    out = grade.run(dict(GRADE, **change), warm)[0]
    assert out.max() - out.min() < 0.005, out
    luma = float((warm[0] * grade.LUMA).sum())
    assert abs(float((out * grade.LUMA).sum()) - luma) < 0.01        # brightness kept
    ends = grade.run(dict(GRADE, **change), np.array([[0, 0, 0], [1, 1, 1]], np.float32))
    assert np.allclose(ends, [[0, 0, 0], [1, 1, 1]], atol=1e-4)


def test_the_node_s_own_wheels_are_worked_through_and_bytes_work():
    g = dict(GRADE, offset=(0.02, 0.0, -0.02), gain=(1.1, 1.0, 0.95))
    px = np.array([[140, 120, 108], [142, 121, 107]], np.uint8)
    out = grade.run(dict(g, **grade.neutral_gamma(g, px)), px.astype(np.float32).mean(axis=0, keepdims=True) / 255)
    assert np.ptp(out) < 0.01


def test_black_white_and_far_colours_are_refused():
    for rgb in ([[0.0, 0.0, 0.0]], [[1.0, 1.0, 1.0]], [[0.9, 0.05, 0.05]]):
        with pytest.raises(ValueError):
            grade.neutral_gamma(GRADE, np.array(rgb, np.float32))


def test_pick_neutral_on_the_color_page(qapp, picture):  # noqa: F811
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.said_list = []
    w.answers["say"] = lambda kind, text: w.said_list.append(text)
    w.resize(1500, 1000)
    w.show()
    try:
        w.import_media([str(picture)])
        w.append_media("m1")
        w.seek(10)
        w.acts["page_color"].trigger()
        before = w.timeline.producer.picture(10, 320, 180).pixel(160, 90)[:3]
        assert before[0] - before[2] > 25                                  # warm
        w.acts["pickneutral"].trigger()
        assert w.viewer.picking and w.color.neutral_picking
        w.color.pick_at(0.5, 0.5)
        assert not w.viewer.picking and not w.color.neutral_picking
        clip = w.project.track("v1").clips[0]
        gamma = nodes.node_grade(clip, 0)["gamma"]
        assert gamma[0] < 1.0 < gamma[2]
        settle(w)
        after = w.timeline.producer.picture(10, 320, 180)
        mid = after.pixel(160, 90)[:3]
        assert max(mid) - min(mid) <= 6, (before, mid)                    # grey now
        assert max(after.pixel(1, 1)[:3]) - max(w.timeline.producer.picture(10, 320, 180).pixel(1, 1)[:3]) == 0
        w.undo()
        assert tuple(w.project.track("v1").clips[0].get("gamma")) == (1.0, 1.0, 1.0)
    finally:
        w.player.stop()
        w.answers["unsaved"] = "discard"
        w.close()
