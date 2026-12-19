"""Radial gradient generator (0.334.0), as Fusion's Background radial gradient: the first colour in the middle of
the frame, the end colour at its corners. Read back from rendered frames; the TITLE tab names the rows."""
import math

import pytest

from pr7ve import build, effects
from pr7ve.project import TITLE, Project

W, H = 320, 180
MIDDLE, EDGE = (0xDE, 0x06, 0x39), (0x1A, 0x12, 0x14)


@pytest.fixture
def proj(qapp):
    p = Project(W, H)
    p.top = p.tracks[0].id
    return p


def near(a, b, tol=14):
    return all(abs(x - y) < tol for x, y in zip(a, b))


def test_middle_to_corners(eng, proj):
    proj.add_title("radial", proj.top, 0, 25)
    f = build.Timeline(eng, proj).producer.picture(5)
    assert near(f.pixel(W // 2, H // 2)[:3], MIDDLE)
    for x, y in ((1, 1), (W - 2, 1), (1, H - 2), (W - 2, H - 2)):
        assert near(f.pixel(x, y)[:3], EDGE), (x, y, f.pixel(x, y)[:3])
    # round: points at the same distance from the middle have the same colour, whichever way
    r = 60
    ring = [f.pixel(int(W / 2 + r * math.cos(a)), int(H / 2 + r * math.sin(a)))[:3] for a in (0, 1.2, 2.5, 4.0)]
    assert all(near(c, ring[0], 8) for c in ring), ring
    # and darker going out
    reds = [f.pixel(W // 2 + d, H // 2)[0] for d in (0, 40, 80, 120, 155)]
    assert all(b <= a + 2 for a, b in zip(reds, reds[1:])) and reds[0] - reds[-1] > 80


def test_in_the_library_and_the_panel(qapp):
    from pr7ve import title_panel
    assert "radial" in effects.TABS["GENERATORS"]
    panel = title_panel.TitlePanel()
    panel.set_clip({**TITLE, **Project(W, H).title_preset("radial")}, 125, W, H)
    assert not panel.gradient_row.isHidden() and not panel.card_row.isHidden()
    assert panel.knobs["angle"].isHidden() and panel.corners_row.isHidden()
    assert panel.card_label.text() == "MIDDLE" and panel.end_label.text() == "END COLOR"
