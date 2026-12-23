"""Delta Keyer (0.423.0), as Fusion's: a green screen (and its darker, uneven parts) keyed out by how far green stands
above the other two, a skin tone kept, the screen's green spill on the subject taken off, Clean Black closing holes,
Invert keeping only the screen. Real renders over a pearl track, checked against the rule in Python."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, effects, fx, mlt
from pr7ve.project import Project

W, H = 320, 180
SCREEN, DARK_SCREEN, SKIN, SPILL, PEARL = (40, 200, 60), (30, 140, 45), (210, 150, 120), (170, 175, 120), \
    (246, 238, 234)
SPOTS = {"screen": 40, "dark": 120, "skin": 200, "spill": 280}


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


def render(eng, tmp_path, **params):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    for (name, x), colour in zip(SPOTS.items(), (SCREEN, DARK_SCREEN, SKIN, SPILL)):
        q = QPainter(img)
        q.fillRect(x - 40, 0, 80, H, QColor(*colour))
        q.end()
    top = tmp_path / "card.png"
    assert img.save(str(top))
    under = QImage(W, H, QImage.Format.Format_RGB32)
    under.fill(QColor(*PEARL))
    assert under.save(str(tmp_path / "under.png"))
    p = Project(W, H)
    v2 = p.add_track("video").id
    m = p.add_media(str(tmp_path / "under.png"), build.probe(eng, str(tmp_path / "under.png")))
    p.place(m.id, "v1", None, 0, 0, 24)
    m = p.add_media(str(top), build.probe(eng, str(top)))
    c = p.place(m.id, v2, None, 0, 0, 24)[0]
    c.props["fx"] = [{**fx.new("delta_key"), "color": "#28C83C", **params}]
    pic = build.Timeline(eng, p).producer.picture(5, W, H)
    img = np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float)
    return {k: img[90, x] for k, x in SPOTS.items()}


def expected(e, rgb):
    a = fx.delta_alpha(e, rgb)
    col = np.array(fx.delta_colour(e, rgb))
    return col * a + np.array(PEARL) * (1 - a)


def test_screen_out_subject_kept_spill_gone(eng, tmp_path):
    e = {**fx.new("delta_key"), "color": "#28C83C", "gain": 120.0, "clean_white": 50.0}
    out = render(eng, tmp_path, gain=120.0, clean_white=50.0)     # Clean White makes the spilled subject solid
    assert np.abs(out["screen"] - np.array(PEARL)).max() <= 12
    assert np.abs(out["skin"] - np.array(SKIN)).max() <= 12
    assert out["spill"][1] < SPILL[1] - 20                  # the green cast taken down
    assert out["spill"][0] > 150                            # the subject itself stays
    for k, rgb in zip(SPOTS, (SCREEN, DARK_SCREEN, SKIN, SPILL)):
        assert np.abs(out[k] - expected(e, rgb)).max() <= 12, (k, out[k], expected(e, rgb))


def test_clean_black_and_invert(eng, tmp_path):
    e = {**fx.new("delta_key"), "color": "#28C83C", "gain": 100.0}
    assert 0.05 < fx.delta_alpha(e, DARK_SCREEN) < 0.95        # the darker screen is left half there
    e["clean_black"] = 100.0
    assert fx.delta_alpha(e, DARK_SCREEN) == 0.0
    out = render(eng, tmp_path, gain=120.0, invert=1.0, despill=0.0)
    assert np.abs(out["skin"] - np.array(PEARL)).max() <= 12
    assert np.abs(out["screen"] - np.array(SCREEN)).max() <= 12


def test_tile_draws(qapp):
    assert "fx.delta_key" in effects.FX_KINDS
