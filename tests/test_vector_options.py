"""Vectorscope options (0.453.0, Resolve's 2x Zoom and Show Skin Tone Indicator): zoomed, a faint colour lands twice
as far from the middle (and a strong one falls off the disc); the skin line points where skin colours fall; both are
remembered."""
import numpy as np
from PySide6.QtGui import QColor, QImage

from pr7ve import grade, settings
from pr7ve.color_page import Scopes


def spot(scopes, w=201, h=201):
    """The lit pixel furthest from the middle of the vector plot (or None)."""
    img = scopes._image(w, h)
    a = np.frombuffer(img.constBits(), np.uint8).reshape(h, img.bytesPerLine() // 4, 4)[:, :w, 3]
    ys, xs = np.nonzero(a)
    if not len(xs):
        return None
    d = np.hypot(xs - 100, ys - 100)
    return float(d.max())


def card(rgb):
    img = QImage(40, 30, QImage.Format.Format_RGB32)
    img.fill(QColor(*rgb))
    return img


def test_zoom_doubles_the_reach(qapp):
    s = Scopes()
    s.set_mode("vector")
    s.set_vector_zoom(False)
    s.set_image(card((150, 128, 128)))                      # a faint red
    plain = spot(s)
    s.set_vector_zoom(True)
    zoomed = spot(s)
    assert plain > 3 and abs(zoomed - 2 * plain) <= 2
    s.set_image(card((255, 0, 0)))                          # full red: off the zoomed disc
    assert spot(s) is None
    assert settings.get("vector_zoom") == "2" and Scopes().vector_zoom
    s.set_vector_zoom(False)
    assert not Scopes().vector_zoom


def test_skin_line_points_at_skin(qapp):
    sx, sy = grade.skin_direction()
    for skin in ((224, 172, 140), (141, 85, 36), (255, 219, 172)):          # light, dark, pale skin tones
        x, y = grade.vector_xy(np.array([[skin]], float) / 255)[0]
        angle = np.degrees(np.arccos((x * sx + y * sy) / np.hypot(x, y)))
        assert angle < 12, (skin, angle)
    s = Scopes()
    s.set_skin_line(True)
    assert Scopes().skin_line and [x[0] for x in s.vector_menu()] == ["2X ZOOM", "SKIN TONE LINE"]
    s.set_skin_line(False)
