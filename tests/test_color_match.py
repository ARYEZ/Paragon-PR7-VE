"""Resolve's Color Match (0.305.0): a ColorChecker chart in the shot, two clicks, and the node brings the chart to
its published colours. The maths on a chart drawn with a known fault, then the COLOR page on a real picture read back
from MLT."""
import numpy as np
import pytest
from PySide6.QtGui import QImage

from pr7ve import colormatch, grade
from pr7ve.main_window import MainWindow
from pr7ve.project import GRADE
from test_color import settle

W, H = 640, 360
FIRST, LAST = (0.2, 0.25), (0.8, 0.75)                   # the first / last patch middles, frame fractions

FAULT = np.array([[0.85, 0.12, 0.0], [0.05, 0.8, 0.05], [0.0, 0.1, 0.7]], np.float32)   # a green-orange cast, dull
LIFT = np.array([0.06, 0.04, 0.08], np.float32)


def chart(fault=True) -> np.ndarray:
    """A grey frame with the 24 patches drawn (through the fault when asked), H x W x 3 bytes."""
    img = np.full((H, W, 3), 0.3, np.float32)
    ref = colormatch.REFERENCE @ FAULT.T + LIFT if fault else colormatch.REFERENCE
    step_x, step_y = (LAST[0] - FIRST[0]) * W / 5, (LAST[1] - FIRST[1]) * H / 3
    for i, (fx, fy) in enumerate(colormatch.centres(FIRST, LAST)):
        x, y = int(fx * W), int(fy * H)
        img[int(y - step_y * 0.4):int(y + step_y * 0.4), int(x - step_x * 0.4):int(x + step_x * 0.4)] = ref[i]
    return (np.clip(img, 0, 1) * 255).round().astype(np.uint8)


def test_the_maths_corrects_the_chart():
    img = chart()
    assert colormatch.error(GRADE, img, FIRST, LAST) > 0.05
    change = colormatch.match(GRADE, img, FIRST, LAST)
    assert colormatch.error(dict(GRADE, **change), img, FIRST, LAST) < 0.01
    assert colormatch.error(GRADE, chart(False), FIRST, LAST) < 0.005          # a right chart needs nothing
    turned = img[::-1, ::-1].copy()                                            # the chart upside down
    first, last = (1 - FIRST[0], 1 - FIRST[1]), (1 - LAST[0], 1 - LAST[1])    # its first patch is now bottom right
    flipped = colormatch.match(GRADE, turned, first, last)
    assert colormatch.error(dict(GRADE, **flipped), turned, first, last) < 0.01


def test_the_node_s_own_offset_is_worked_through():
    g = dict(GRADE, offset=(0.03, -0.02, 0.0), contrast=1.1)
    img = chart()
    assert colormatch.error(dict(g, **colormatch.match(g, img, FIRST, LAST)), img, FIRST, LAST) < 0.01


def test_no_chart_says_why():
    flat = np.full((H, W, 3), 128, np.uint8)
    with pytest.raises(ValueError, match="grey patches"):
        colormatch.match(GRADE, flat, FIRST, LAST)
    rng = np.random.default_rng(1)
    noise = rng.integers(0, 255, (H, W, 3), np.uint8)
    with pytest.raises(ValueError):
        colormatch.match(GRADE, noise, FIRST, LAST)
    with pytest.raises(ValueError, match="too close"):
        colormatch.match(GRADE, chart(), FIRST, (0.201, 0.251))


@pytest.fixture
def picture(tmp_path):
    a = chart()
    img = QImage(a.data, W, H, W * 3, QImage.Format.Format_RGB888).copy()
    path = tmp_path / "chart.png"
    img.save(str(path))
    return path


def patches(img) -> np.ndarray:
    """The patch middles of an MLT picture (pixel(x, y) -> (r, g, b, ...))."""
    out = []
    for fx, fy in colormatch.centres(FIRST, LAST):
        out.append(img.pixel(int(fx * W), int(fy * H))[:3])
    return np.array(out, np.float32) / 255.0


def test_color_match_on_the_color_page(qapp, picture):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append(text)
    w.resize(1500, 1000)
    w.show()
    try:
        w.import_media([str(picture)])
        w.append_media("m1")
        w.seek(10)
        w.acts["page_color"].trigger()
        before = patches(w.timeline.producer.picture(10, W, H))
        w.acts["colormatch"].trigger()
        assert w.viewer.picking and w.color.matching == []
        w.viewer.picked.emit(*FIRST)
        assert w.color.matching == [FIRST]
        w.viewer.picked.emit(*LAST)
        assert w.color.matching is None and not w.viewer.picking and not w.said
        clip = w.project.track("v1").clips[0]
        assert clip.get("mix_rr") != 1.0
        settle(w)
        after = patches(w.timeline.producer.picture(10, W, H))
        err = lambda v: float(np.linalg.norm(v - colormatch.REFERENCE, axis=1).mean())
        assert err(before) > 0.05 and err(after) < 0.025, (err(before), err(after))
        w.undo()
        assert w.project.track("v1").clips[0].get("mix_rr") == 1.0
        w.acts["colormatch"].trigger()                    # the qualifier's picker takes over and cancels it
        w.color.qual_keys["pick"].setChecked(True)
        assert w.color.matching is None
    finally:
        w.close()
