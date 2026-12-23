"""Text+'s glow on titles (0.388.0): a halo in the glow colour round the letters, reaching about the radius, fading
outwards and gone at 0; Strength scales it; the letters keep their own colour on top; the TITLE panel's switch turns it
on with a radius. Pictures drawn by titles.render."""
import numpy as np

from pr7ve import titles
from pr7ve.project import TITLE
from test_title_shadow import arr
from test_window import win  # noqa: F401  (fixture)

W, H = 640, 360


def values(**kw):
    return {**TITLE, "text": "I", "size": 200.0, "shadow": 0.0, "color": "#FFFFFF", **kw}


def halo(img, plain):
    """Pixels the glow adds: visible here, see-through without it."""
    return (img[..., 3] > 20) & (plain[..., 3] < 5)


def test_a_halo_in_the_glow_colour(qapp):
    plain = arr(titles.render(values(), W, H, W, H))
    glow = arr(titles.render(values(glow=16.0, glow_color="#FF7A1A"), W, H, W, H))
    ring = halo(glow, plain)
    assert ring.sum() > 1000                                     # round the whole letter (an I: ~1900 px)
    px = glow[ring]
    assert abs(np.median(px[:, 0]) - 0xFF) < 30 and abs(np.median(px[:, 1]) - 0x7A) < 40   # the glow's orange
    inside = plain[..., 3] > 250
    assert np.abs(glow[inside][:, :3] - 255).max() < 3          # the letters stay white
    ys, xs = np.nonzero(inside)
    left, mid = xs.min(), int(ys.mean())
    near, far = glow[mid, left - 4, 3], glow[mid, left - 24, 3]
    assert near > far and glow[mid, left - 60, 3] < 5            # fading out, gone well past the radius


def test_strength_and_off(qapp):
    plain = arr(titles.render(values(), W, H, W, H))
    off = arr(titles.render(values(glow=0.0, glow_color="#FF7A1A"), W, H, W, H))
    assert np.array_equal(off, plain)
    full = arr(titles.render(values(glow=16.0), W, H, W, H))
    weak = arr(titles.render(values(glow=16.0, glow_strength=25.0), W, H, W, H))
    ring = halo(full, plain)
    assert weak[ring][:, 3].mean() < full[ring][:, 3].mean() * 0.5


def test_the_panel_switch(win):  # noqa: F811
    from pr7ve import project as pj
    p = win.project
    clip = p.add_title("text", p.video_tracks()[0].id, 0)
    win._rebuild()
    win.tl.selected = {clip.id}
    win._selection_changed()
    panel = win.inspector.title
    panel.glow_switch.toggled.emit(True)
    assert p.find(clip.id)[1].get("glow") == 12.0
    panel.glow_switch.toggled.emit(False)
    assert win.project.find(clip.id)[1].get("glow") == 0.0
    assert pj.TITLE["glow"] == 0.0
