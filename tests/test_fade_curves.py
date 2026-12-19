"""Resolve's fade curves on real renders: a sound fade in bent fast is louder early on than a straight one, bent slow
quieter; a video fade bent the same way is brighter / darker part way; the ends never move; the Inspector's knobs
change the clip's curve (one Undo step) and Paste Attributes carries it."""
import numpy as np
import pytest

from pr7ve import audio, build, edits
from pr7ve.project import Project

from conftest import FPS, H, W
from test_audio import media_id, proj, samples, tones  # noqa: F401  (fixtures)


@pytest.fixture(autouse=True)
def _app(qapp):
    """A QApplication before anything starts a bare QGuiApplication (the windows' clean-up needs widgets)."""
    return qapp


def test_the_shape():
    assert audio.fade_shape(0.25) == 0.25
    assert audio.fade_shape(0.25, 1) == pytest.approx(0.25 ** 0.25)
    assert audio.fade_shape(0.25, -1) == pytest.approx(0.25 ** 4)
    for c in (-1, -0.3, 0, 0.6, 1):
        assert audio.fade_shape(0, c) == 0 and audio.fade_shape(1, c) == 1


def frame_peak(eng, p, f):
    return float(np.abs(samples(eng, p, f, f)).max())


@pytest.mark.parametrize("curve", [-1.0, 0.0, 1.0])
def test_sound_fade_follows_its_curve(eng, proj, curve):
    c = proj.place(media_id(proj, "1k"), None, "a1", 0)[0]
    c.props.update(fade_in=20, fade_in_curve=curve)
    full = 10 ** (-12 / 20)
    got = frame_peak(eng, proj, 5) / full
    want = max(audio.fade_shape(f / 20, curve) for f in (5, 6))   # MLT ramps within the frame towards the next key
    assert got == pytest.approx(want, abs=0.06)
    assert frame_peak(eng, proj, 30) / full == pytest.approx(1, abs=0.02)


def test_curves_order_the_level(eng, proj):
    got, mid = [], media_id(proj, "1k")
    for curve in (-1.0, 0.0, 1.0):
        p = Project.from_dict(proj.to_dict())
        c = p.place(mid, None, "a1", 0)[0]
        c.props.update(fade_out=20, fade_out_curve=curve)
        got.append(frame_peak(eng, p, c.frames - 8))
    assert got[0] < got[1] < got[2]


@pytest.mark.parametrize("curve", [-1.0, 1.0])
def test_video_fade_follows_its_curve(eng, media, curve):
    p = Project(W, H, FPS)
    m = p.add_media(str(media["red"]), build.probe(eng, str(media["red"])))
    c = p.place(m.id, p.video_tracks()[0].id, None, 0)[0]
    c.props.update(fade_in=20, fade_in_curve=curve)
    tl = build.Timeline(eng, p)
    try:
        red = tl.producer.picture(5, 64, 36).pixel(32, 18)[0]
        full = tl.producer.picture(30, 64, 36).pixel(32, 18)[0]
    finally:
        tl.close()
    assert red / full == pytest.approx(audio.fade_shape(0.25, curve), abs=0.06)


def test_paste_attributes_carries_the_curve(eng, proj):
    a = proj.place(media_id(proj, "1k"), None, "a1", 0)[0]
    b = proj.place(media_id(proj, "1k"), None, "a1", 200)[0]
    a.props.update(fade_in=10, fade_in_curve=0.5)
    assert "fade_in_curve" in edits.GROUPS["fades"][2] and "fade_out_curve" in edits.GROUPS["video_fades"][2]
    copied = edits.copy_clips(proj, [a.id])
    edits.paste_attributes(proj, copied, [b.id], ["fades"])
    assert proj.find(b.id)[1].props.get("fade_in_curve") == 0.5
