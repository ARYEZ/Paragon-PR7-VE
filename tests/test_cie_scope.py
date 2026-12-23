"""Resolve's CIE Chromaticity scope: the Rec. 709 primaries land on the 709 triangle's corners, greys on D65, near
black is left out, and the COLOR page's and the Video Scopes window's CIE keys draw the traces where the maths says."""
import numpy as np
import pytest

from pr7ve import grade
from pr7ve.color_page import Scopes


@pytest.mark.parametrize("rgb, want", [((1, 0, 0), grade.CIE_709[0]), ((0, 1, 0), grade.CIE_709[1]),
                                       ((0, 0, 1), grade.CIE_709[2]), ((0.5, 0.5, 0.5), grade.CIE_D65)])
def test_primaries_and_grey(rgb, want):
    xy = grade.cie_xy(np.array([[rgb]], np.float64))
    assert np.allclose(xy[0], want, atol=0.002)


def test_black_is_left_out():
    assert grade.cie_xy(np.zeros((2, 2, 3))).shape == (0, 2)


def test_the_trace_sits_on_the_red_corner(qapp):
    s = Scopes()
    s.set_mode("cie")
    s.rgb = np.tile(np.array([1.0, 0.0, 0.0]), (8, 8, 1))
    img = s._image(400, 300)
    px, py = Scopes.cie_px(*grade.CIE_709[0], 400, 300)
    a = np.frombuffer(img.constBits(), np.uint8).reshape(300, img.bytesPerLine() // 4, 4)
    lit = np.argwhere(a[..., 3] > 0)
    assert len(lit) == 1 and tuple(lit[0]) == (int(py), int(px))
