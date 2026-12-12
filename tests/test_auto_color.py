"""Resolve's Auto Color (Alt+Shift+C): lift and gain per channel from the frame the node gets, so each channel's
darkest pixels reach black and brightest reach white. The maths, then the COLOR page on a real picture read back from
MLT."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter

from pr7ve import grade, nodes
from pr7ve.main_window import MainWindow
from pr7ve.project import GRADE
from test_color import settle, win  # noqa: F401  (the window fixture: flat colour clips)


def cast_picture(w=160, h=90, seed=3):
    """A dull picture with a warm cast: red 0.2..0.85, green 0.15..0.75, blue 0.1..0.65."""
    rng = np.random.default_rng(seed)
    x = rng.random((h, w, 1)).astype(np.float32)
    return x * np.array([0.65, 0.6, 0.55], np.float32) + np.array([0.2, 0.15, 0.1], np.float32)


def test_each_channel_reaches_black_and_white():
    img = cast_picture()
    change = grade.auto_color(GRADE, img)
    assert set(change) == {"lift", "gain"}
    out = grade.run(dict(GRADE, **change), img).reshape(-1, 3)
    lo, hi = np.percentile(out, [grade.AUTO_CLIP, 100 - grade.AUTO_CLIP], axis=0)
    assert np.all(lo < 0.01) and np.all(hi > 0.99), (lo, hi)
    mean = out.mean(axis=0)
    assert mean.max() - mean.min() < 0.02                   # the cast is gone: the channels' averages meet


def test_the_node_s_own_offset_and_contrast_are_worked_through():
    img = cast_picture()
    g = dict(GRADE, offset=(0.05, 0.0, -0.03), contrast=1.2)
    out = grade.run(dict(g, **grade.auto_color(g, img)), img).reshape(-1, 3)
    lo, hi = np.percentile(out, [grade.AUTO_CLIP, 100 - grade.AUTO_CLIP], axis=0)
    assert np.all(lo < 0.01) and np.all(hi > 0.99)


def test_bytes_work_and_a_flat_picture_is_refused():
    img8 = (cast_picture() * 255).astype(np.uint8)
    assert grade.auto_color(GRADE, img8) == grade.auto_color(GRADE, img8.astype(np.float32) / 255.0)
    with pytest.raises(ValueError):
        grade.auto_color(GRADE, np.full((20, 20, 3), 128, np.uint8))


def test_a_flat_clip_says_why(win):  # noqa: F811
    win.seek(130)                                            # red.mp4: one colour
    win.acts["page_color"].trigger()
    win.acts["autocolor"].trigger()
    assert win.said_list and "flat" in win.said_list[-1]
    assert nodes.neutral(win.project.track("v1").clips[1])


@pytest.fixture
def picture(tmp_path):
    """A PNG: a diagonal gradient from dark warm grey to light warm grey (a dull, cast picture)."""
    img = QImage(320, 180, QImage.Format.Format_RGB32)
    p = QPainter(img)
    g = QLinearGradient(0, 0, 320, 180)
    g.setColorAt(0, QColor(60, 50, 35))
    g.setColorAt(1, QColor(215, 200, 180))
    p.fillRect(img.rect(), g)
    p.end()
    path = tmp_path / "dull.png"
    img.save(str(path))
    return path


def test_auto_color_on_the_color_page(qapp, picture):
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
        before = w.timeline.producer.picture(10, 320, 180)
        w.acts["autocolor"].trigger()
        clip = w.project.track("v1").clips[0]
        assert clip.get("lift") != (0.0, 0.0, 0.0) and clip.get("gain") != (1.0, 1.0, 1.0)
        settle(w)
        after = w.timeline.producer.picture(10, 320, 180)
        dark, light = before.pixel(4, 4)[:3], before.pixel(315, 175)[:3]
        assert max(dark) > 50 and min(light) < 200
        dark, light = after.pixel(4, 4)[:3], after.pixel(315, 175)[:3]
        assert max(dark) < 20 and min(light) > 235, (dark, light)   # stretched to black and white, cast gone
        w.undo()
        settle(w)
        assert nodes.neutral(w.project.track("v1").clips[0])
    finally:
        w.player.stop()
        w.answers["unsaved"] = "discard"
        w.close()


# ------------------------------------------------------------------------------------------------ Shot Match
def test_shot_match_moves_black_and_white_onto_the_reference():
    img = cast_picture()
    ref = cast_picture(seed=9) * np.array([0.9, 1.0, 1.2], np.float32) - 0.05
    ref = np.clip(ref, 0, 1)
    out = grade.run(dict(GRADE, **grade.shot_match(GRADE, img, ref)), img).reshape(-1, 3)
    got = np.percentile(out, [grade.AUTO_CLIP, 100 - grade.AUTO_CLIP], axis=0)
    want = np.percentile(ref.reshape(-1, 3), [grade.AUTO_CLIP, 100 - grade.AUTO_CLIP], axis=0)
    assert np.allclose(got, want, atol=0.01), (got, want)
    assert grade.shot_match(GRADE, (img * 255).astype(np.uint8), ref)["lift"] == pytest.approx(
        grade.shot_match(GRADE, img, ref)["lift"], abs=0.01)
    with pytest.raises(ValueError):
        grade.shot_match(GRADE, np.full((9, 9, 3), 0.5, np.float32), ref)


def gradient_png(path, dark, light):
    img = QImage(320, 180, QImage.Format.Format_RGB32)
    p = QPainter(img)
    g = QLinearGradient(0, 0, 320, 180)
    g.setColorAt(0, QColor(*dark))
    g.setColorAt(1, QColor(*light))
    p.fillRect(img.rect(), g)
    p.end()
    img.save(str(path))
    return str(path)


def test_shot_match_on_the_color_page(qapp, tmp_path):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.said_list = []
    w.answers["say"] = lambda kind, text: w.said_list.append(text)
    w.resize(1500, 1000)
    w.show()
    try:
        a = gradient_png(tmp_path / "dull.png", (70, 60, 50), (190, 185, 175))
        b = gradient_png(tmp_path / "ref.png", (30, 25, 40), (230, 215, 200))
        w.import_media([a, b])
        w.append_media("m1")
        w.append_media("m2")
        first, ref = w.project.track("v1").clips
        w.acts["page_color"].trigger()
        w.seek(ref.start + 10)
        w.color.shot_match()
        assert w.said_list and "Choose" in w.said_list[-1]         # nothing chosen yet
        w.tl.selected = {first.id, ref.id}
        w.color.shot_match()
        first = w.project.track("v1").clips[0]
        assert first.get("lift") != (0.0, 0.0, 0.0)
        assert nodes.neutral(w.project.track("v1").clips[1])        # the reference keeps its grade
        settle(w)
        mid = first.start + (first.end - first.start) // 2
        got = w.timeline.producer.picture(mid, 320, 180)
        want = w.timeline.producer.picture(ref.start + 10, 320, 180)
        for x, y in ((6, 6), (313, 173)):                           # the darkest and lightest corners agree
            assert all(abs(g - h) <= 12 for g, h in zip(got.pixel(x, y)[:3], want.pixel(x, y)[:3])), \
                (x, got.pixel(x, y), want.pixel(x, y))
        w.undo()
        assert nodes.neutral(w.project.track("v1").clips[0])
    finally:
        w.player.stop()
        w.answers["unsaved"] = "discard"
        w.close()
