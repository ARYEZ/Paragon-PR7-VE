"""Resolve FX Chromatic Adaptation (0.223.0): light shot at the Source colour temperature is shown as if at the
Target's (Bradford, in linear light): a neutral grey under a 6500 K -> 3200 K change turns warm, the warm grey it
gives comes back to neutral with the two swapped, the same temperature on both sides changes nothing, and Strength
mixes the change in. Read from real renders."""
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, effects, fx
from pr7ve.project import Project

W, H = 64, 36


@pytest.fixture(scope="module")
def eng():
    from pr7ve import mlt
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


def card(qapp, tmp_path, rgb):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(*rgb))
    path = str(tmp_path / f"c{'_'.join(map(str, rgb))}.png")
    img.save(path)
    return path


def colour(eng, path, **values):
    p = Project(W, H)
    m = p.add_media(path, build.probe(eng, path))
    c = p.place(getattr(m, "id", m), "v1", None, 0, 0, 24)[0]
    if values:
        fx.change(p, c.id, fx.add(p, c.id, "chromatic"), **values)
    return tuple(build.Timeline(eng, p).producer.picture(3).pixel(W // 2, H // 2)[:3])


def test_neutral_turns_warm_and_back(eng, qapp, tmp_path):
    grey = colour(eng, card(qapp, tmp_path, (180, 180, 180)))
    warm = colour(eng, card(qapp, tmp_path, (180, 180, 180)), source=6500.0, target=3200.0)
    assert warm[0] > grey[0] + 15 and warm[2] < grey[2] - 30           # red up, blue down
    back = colour(eng, card(qapp, tmp_path, warm), source=3200.0, target=6500.0)
    assert max(back) - min(back) <= 8                                   # neutral again


def test_same_temperature_or_no_strength_changes_nothing(eng, qapp, tmp_path):
    path = card(qapp, tmp_path, (200, 120, 90))
    plain = colour(eng, path)
    assert colour(eng, path, source=5000.0, target=5000.0) == plain
    assert colour(eng, path, source=3200.0, target=6500.0, strength=0.0) == plain


def test_strength_mixes_part_way(eng, qapp, tmp_path):
    path = card(qapp, tmp_path, (180, 180, 180))
    full = colour(eng, path, source=6500.0, target=3200.0)
    half = colour(eng, path, source=6500.0, target=3200.0, strength=50.0)
    assert 180 < half[0] < full[0] and full[2] < half[2] < 180


def test_listed_with_the_effects():
    assert "chromatic" in fx.EFFECTS and "fx.chromatic" in effects.TABS["EFFECTS"]
