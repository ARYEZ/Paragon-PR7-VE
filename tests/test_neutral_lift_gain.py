"""Resolve's neutral pickers on Lift and Gain (0.407.0): a shadow / highlight with a cast clicked on the COLOR page
comes out grey, Lift leaving white and Gain leaving black where they were. The maths, then the page on a real
picture read back from MLT."""
import numpy as np
import pytest

from pr7ve import grade, nodes
from pr7ve.main_window import MainWindow
from pr7ve.project import GRADE
from test_auto_color import picture  # noqa: F401  (a dull warm-cast gradient PNG)
from test_color import settle


@pytest.mark.parametrize("wheel, rgb, kept", [("lift", [0.22, 0.15, 0.10], [1, 1, 1]),
                                               ("gain", [0.85, 0.75, 0.62], [0, 0, 0])])
def test_the_pick_comes_out_grey_and_the_other_end_stays(wheel, rgb, kept):
    px = np.array([rgb], np.float32)
    change = grade.neutral_wheel(GRADE, px, wheel)
    assert list(change) == [wheel]
    out = grade.run(dict(GRADE, **change), px)[0]
    assert np.ptp(out) < 0.005, out
    assert abs(float((out * grade.LUMA).sum()) - float((px[0] * grade.LUMA).sum())) < 0.01     # brightness kept
    end = grade.run(dict(GRADE, **change), np.array([kept], np.float32))[0]
    assert np.allclose(end, kept, atol=1e-4)


def test_refusals_and_gamma_passes_through():
    with pytest.raises(ValueError):
        grade.neutral_wheel(GRADE, np.array([[1.0, 1.0, 1.0]], np.float32), "lift")
    with pytest.raises(ValueError):
        grade.neutral_wheel(GRADE, np.array([[0.0, 0.0, 0.0]], np.float32), "gain")
    with pytest.raises(ValueError):
        grade.neutral_wheel(GRADE, np.array([[0.4, 0.4, 0.4]], np.float32), "offset")
    warm = np.array([[0.55, 0.45, 0.35]], np.float32)
    assert grade.neutral_wheel(GRADE, warm, "gamma") == grade.neutral_gamma(GRADE, warm)


def test_pick_neutral_gain_on_the_color_page(qapp, picture):  # noqa: F811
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
        w.acts["pickneutralgain"].trigger()
        assert w.viewer.picking and w.color.neutral_wheel == "gain"
        w.color.pick_at(0.8, 0.5)
        assert not w.viewer.picking and not w.said_list, w.said_list
        clip = w.project.track("v1").clips[0]
        gain = nodes.node_grade(clip, 0)["gain"]
        assert gain[0] < gain[2]                          # the warm cast taken out of the highlights
        settle(w)
        after = w.timeline.producer.picture(10, 320, 180).pixel(int(0.8 * 320), 90)[:3]
        assert max(after) - min(after) < 10, after
        w.undo()
        assert nodes.node_grade(w.project.track("v1").clips[0], 0)["gain"] == GRADE["gain"]
    finally:
        w.close()
