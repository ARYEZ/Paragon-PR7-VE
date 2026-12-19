"""Fusion's Fast Noise generator (0.338.0): soft clouds between two colours, the same pattern at any render size,
another one for another seed; read back from rendered frames."""
import numpy as np
import pytest

from pr7ve import build, effects, titles
from pr7ve.project import TITLE, TITLE_NAMES, Project

W, H = 320, 180


@pytest.fixture
def proj(qapp):
    p = Project(W, H)
    p.top = p.tracks[0].id
    return p


def pixels(f):
    return np.array([[f.pixel(x, y)[:3] for x in range(0, W, 8)] for y in range(0, H, 8)], np.float32)


def test_noise_runs_between_its_two_colours(eng, proj):
    c = proj.add_title("fast_noise", proj.top, 0, 25)
    c.props.update(card="#000000", card_end="#FF0000")
    px = pixels(build.Timeline(eng, proj).producer.picture(5))
    red = px[..., 0]
    assert red.min() < 40 and red.max() > 215              # both ends reached
    assert np.abs(px[..., 1]).max() < 20 and np.abs(px[..., 2]).max() < 20   # only between black and red
    # soft clouds: neighbouring samples 8 px apart are close, while the frame as a whole varies a lot
    step = np.abs(np.diff(red, axis=1)).mean()
    assert step < 25 and red.std() > 30


def test_detail_and_seed_change_the_pattern(qapp):
    v = {**TITLE, "text": "", "pattern": "noise", "card": "#000000", "card_end": "#FFFFFF"}

    def grey(**kw):
        img = titles.fast_noise({**v, **kw}, 160, 90)
        return np.array([[img.pixelColor(x, y).red() for x in range(160)] for y in range(90)], np.float32)

    a, same, other = grey(noise_seed=1), grey(noise_seed=1), grey(noise_seed=2)
    assert np.array_equal(a, same)
    assert np.abs(a - other).mean() > 20
    fine = grey(noise_seed=1, noise_detail=10)
    assert np.abs(np.diff(fine, axis=1)).mean() > 2 * np.abs(np.diff(a, axis=1)).mean()


def test_the_same_clouds_at_another_size(qapp):
    v = {**TITLE, "text": "", "pattern": "noise", "card": "#000000", "card_end": "#FFFFFF", "noise_detail": 80.0}
    small = titles.fast_noise(v, 160, 90, 0.5)
    big = titles.fast_noise(v, 320, 180, 1.0)
    # the big picture's larger blobs line up with the small one's (finer layers differ a little)
    a = np.array([[small.pixelColor(x, y).red() for x in range(0, 160, 4)] for y in range(0, 90, 4)], np.float32)
    b = np.array([[big.pixelColor(2 * x, 2 * y).red() for x in range(0, 160, 4)] for y in range(0, 90, 4)],
                 np.float32)
    assert np.corrcoef(a.ravel(), b.ravel())[0, 1] > 0.8


def test_listed_with_the_generators():
    assert "fast_noise" in effects.TABS["GENERATORS"] and TITLE_NAMES["fast_noise"] == "Fast noise"


def test_panel_shows_the_noise_controls(qapp):
    from pr7ve.title_panel import TitlePanel
    panel = TitlePanel()
    v = {**TITLE, "text": "", "pattern": "noise", "card": "#1A1214", "card_end": "#CD6619"}
    panel.set_clip(v, 100, W, H)
    assert not panel.knobs["noise_detail"].isHidden() and panel.knobs["angle"].isHidden()
    assert panel.card_label.text() == "DARK" and panel.end_label.text() == "LIGHT"
    panel.set_clip({**v, "pattern": "gradient"}, 100, W, H)
    assert panel.knobs["noise_detail"].isHidden() and not panel.knobs["angle"].isHidden()
