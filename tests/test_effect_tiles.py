"""Every tile in the Effects library draws (0.210.0): Vortex, Dent, Waviness and Ripples had reused the tile's
rectangle `r` for a distance since 0.187.0, so their tiles raised and the library couldn't show them."""
from PySide6.QtGui import QColor

from pr7ve import effects


def test_every_tile_draws_in_family_colours(qapp):
    kinds = [k for tab in effects.TABS.values() for k in tab]
    assert "fx.kaleidoscope" in kinds and "fx.vortex" in kinds
    for kind in kinds:
        img = effects.preview(kind)
        assert not img.isNull(), kind
    img = effects.preview("fx.kaleidoscope")
    off = 0
    for y in range(0, img.height(), 2):
        for x in range(0, img.width(), 2):
            h, s, light, _a = QColor(img.pixel(x, y)).getHslF()
            if s * min(light, 1 - light) * 2 > 0.12 and 0.12 < h < 0.85:
                off += 1
    assert off == 0


def test_a_failing_tile_is_plain_not_a_crash(qapp, monkeypatch):
    def broken(p, r, kind):
        raise TypeError("drawing went wrong")
    monkeypatch.setattr(effects, "fx_picture", broken)
    img = effects.preview("fx.blur")
    assert not img.isNull() and img.pixel(5, 5) == img.pixel(40, 30)      # one plain colour
