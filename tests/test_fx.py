"""Video effects (fx.py) on real pictures, read back from the built timeline: each one is the FFmpeg filter doing what
its name says, placed before the clip's transform, saved with the project and scaled to the render's size."""
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, fx
from pr7ve.project import EditError, Project

W, H = 320, 180


def picture(path, draw):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor("#000000"))
    p = QPainter(img)
    draw(p)
    p.end()
    assert img.save(str(path))
    return path


@pytest.fixture
def pics(tmp_path, qapp):
    out = {}
    out["half"] = picture(tmp_path / "half.png", lambda p: p.fillRect(0, 0, W // 2, H, QColor("#FFFFFF")))

    def stripes(p):
        for x in range(0, W, 2):
            p.fillRect(x, 0, 1, H, QColor("#FFFFFF"))
    out["stripes"] = picture(tmp_path / "stripes.png", stripes)
    out["white"] = picture(tmp_path / "white.png", lambda p: p.fillRect(0, 0, W, H, QColor("#FFFFFF")))
    out["grey"] = picture(tmp_path / "grey.png", lambda p: p.fillRect(0, 0, W, H, QColor("#808080")))
    out["green"] = picture(tmp_path / "green.png", lambda p: p.fillRect(0, 0, W, H, QColor("#00FF00")))
    return out


def one(eng, path, kind=None, **values):
    p = Project(W, H)
    m = p.add_media(path, build.probe(eng, path))
    mid = m.id if hasattr(m, "id") else m
    c = p.place(mid, "v1", None, 0, 0, 24)[0]
    if kind:
        i = fx.add(p, c.id, kind)
        if values:
            fx.change(p, c.id, i, **values)
    return p, c


def px(eng, p, x, y, n=5):
    return build.Timeline(eng, p).producer.picture(n).pixel(x, y)[:3]


def lum(rgb):
    return sum(rgb) / 3


def test_blur_softens_the_edge_only(eng, pics):
    p, _c = one(eng, pics["half"])
    assert lum(px(eng, p, 158, 90)) > 240 and lum(px(eng, p, 162, 90)) < 15
    p, _c = one(eng, pics["half"], "blur", strength=50)
    assert 60 < lum(px(eng, p, 158, 90)) < 240 and 15 < lum(px(eng, p, 162, 90)) < 200   # the edge is soft
    assert lum(px(eng, p, 20, 90)) > 240 and lum(px(eng, p, 300, 90)) < 15                # far from it: unchanged


def test_mosaic_averages_blocks(eng, pics):
    p, _c = one(eng, pics["stripes"])
    a, b = lum(px(eng, p, 100, 90)), lum(px(eng, p, 101, 90))
    assert abs(a - b) > 150                                           # 1-pixel stripes
    p, _c = one(eng, pics["stripes"], "mosaic", size=20)
    a, b = lum(px(eng, p, 100, 90)), lum(px(eng, p, 101, 90))
    assert abs(a - b) < 10 and 90 < a < 170                           # grey blocks


def test_mirror_invert_and_vignette(eng, pics):
    p, _c = one(eng, pics["half"], "mirror")
    assert lum(px(eng, p, 20, 90)) < 15 and lum(px(eng, p, 300, 90)) > 240
    p, _c = one(eng, pics["half"], "invert")
    assert lum(px(eng, p, 20, 90)) < 15 and lum(px(eng, p, 300, 90)) > 240
    p, _c = one(eng, pics["white"], "vignette", amount=100)
    assert lum(px(eng, p, 2, 2)) < lum(px(eng, p, 160, 90)) - 60     # darker corners
    assert lum(px(eng, p, 160, 90)) > 230


def test_grain_moves(eng, pics):
    p, _c = one(eng, pics["grey"], "grain", amount=60)
    pic = build.Timeline(eng, p).producer.picture(5)
    values = {pic.pixel(x, 90)[0] for x in range(100, 140)}
    assert len(values) > 8                                            # a flat grey isn't flat any more


def test_chroma_key_shows_the_track_below(eng, pics, media):
    p = Project(W, H)
    red = p.add_media(media["red"], build.probe(eng, media["red"]))
    green = p.add_media(pics["green"], build.probe(eng, pics["green"]))
    rid, gid = (red.id if hasattr(red, "id") else red), (green.id if hasattr(green, "id") else green)
    p.place(rid, "v1", None, 0, 0, 24)
    v2 = p.add_track("video")
    c = p.place(gid, v2.id, None, 0, 0, 24)[0]
    assert px(eng, p, 160, 90)[1] > 200                               # green over everything
    fx.add(p, c.id, "chroma_key")
    r, g, b = px(eng, p, 160, 90)
    assert r > 200 and g < 60                                         # keyed out: the red underneath


def test_sharpen_and_stabilize_render(eng, pics, media):
    p, c = one(eng, pics["half"], "blur", strength=10)
    soft = [lum(px(eng, p, x, 90)) for x in range(150, 170)]
    fx.add(p, c.id, "sharpen")
    fx.change(p, c.id, 1, amount=3, radius=11)
    sharp = [lum(px(eng, p, x, 90)) for x in range(150, 170)]
    steep = lambda row: max(abs(a - b) for a, b in zip(row, row[1:]))
    assert steep(sharp) > steep(soft) + 10                            # the soft edge is steeper again
    p, c = one(eng, media["bands"], "stabilize")
    assert px(eng, p, 160, 90, n=12) is not None                      # deshake runs over real video


def test_order_off_remove_and_errors(eng, pics):
    p, c = one(eng, pics["half"], "invert")
    fx.add(p, c.id, "mirror")
    assert [e["kind"] for e in fx.of(c)] == ["invert", "mirror"]
    fx.move(p, c.id, 1, 0)
    assert [e["kind"] for e in fx.of(c)] == ["mirror", "invert"]
    fx.change(p, c.id, 1, on=False)                                   # invert off: only the mirror runs
    assert lum(px(eng, p, 300, 90)) > 240
    back = Project.from_dict(p.to_dict())                             # saved with the project
    assert [e["kind"] for e in fx.of(back.find(c.id)[1])] == ["mirror", "invert"]
    fx.remove(p, c.id, 0)
    fx.remove(p, c.id, 0)
    assert "fx" not in c.props
    with pytest.raises(EditError, match="no effect called"):
        fx.add(p, c.id, "lasers")
    fx.add(p, c.id, "blur")
    fx.change(p, c.id, 0, strength=500)
    assert fx.of(c)[0]["strength"] == 100                             # kept within its range


def test_sizes_follow_the_render_size(pics):
    from pr7ve.project import Clip
    c = Clip("c1", "m1", 0, 0, 9, props={"fx": [{"kind": "mosaic", "size": 20}]})
    assert fx.filters(c, 1.0)[0][1]["av.width"] == 20
    assert fx.filters(c, 6.0)[0][1]["av.width"] == 120                # a 1920-wide render of a 320 project


def test_luma_key_shows_the_track_below(eng, pics, media):
    """Luma Keyer (0.146.0): black keyed out shows the red track below; white stays; Luma 100 keys white instead."""
    p = Project(W, H)
    red = p.add_media(media["red"], build.probe(eng, media["red"]))
    half = p.add_media(pics["half"], build.probe(eng, pics["half"]))           # white left, black right
    p.place(red.id, "v1", None, 0, 0, 24)
    v2 = p.add_track("video")
    c = p.place(half.id, v2.id, None, 0, 0, 24)[0]
    assert lum(px(eng, p, 240, 90)) < 15                                      # black covers the red
    i = fx.add(p, c.id, "luma_key")
    r, g, b = px(eng, p, 240, 90)
    assert r > 200 and g < 60                                                 # black keyed out: red underneath
    assert lum(px(eng, p, 80, 90)) > 240                                      # white stays
    fx.change(p, c.id, i, level=100)
    assert lum(px(eng, p, 240, 90)) < 15                                      # now black stays ...
    r, g, b = px(eng, p, 80, 90)
    assert r > 200 and g < 60                                                 # ... and white is keyed out


def test_corner_pin_moves_the_corners_and_shows_the_track_below(eng, pics, media):
    """Corner Pin (0.148.0): the left corners pulled in by 25 %: the picture's white half now ends at 200 (160 x 0.75
    + 80), and left of 80 the red track below shows (not smeared edge pixels)."""
    p = Project(W, H)
    red = p.add_media(media["red"], build.probe(eng, media["red"]))
    half = p.add_media(pics["half"], build.probe(eng, pics["half"]))           # white left, black right
    p.place(red.id, "v1", None, 0, 0, 24)
    v2 = p.add_track("video")
    c = p.place(half.id, v2.id, None, 0, 0, 24)[0]
    i = fx.add(p, c.id, "corner_pin")
    assert fx.filters(c, 1.0) == []                                           # all at 0: nothing to do
    fx.change(p, c.id, i, tl_x=25, bl_x=25)
    r, g, b = px(eng, p, 40, 90)
    assert r > 200 and g < 60                                                 # outside the pin: the track below
    assert lum(px(eng, p, 120, 90)) > 240 and lum(px(eng, p, 190, 90)) > 240  # white stretched to ~200
    assert lum(px(eng, p, 212, 90)) < 15 and lum(px(eng, p, 300, 90)) < 15
    fx.change(p, c.id, i, tr_y=50)                                             # the top right corner down to mid-height
    r, g, b = px(eng, p, 310, 20)
    assert r > 200 and g < 60                                                 # above the lowered edge: red again


def test_despill_takes_the_screen_colour_out(eng, tmp_path, qapp):
    """Chroma Key's Despill (0.149.0): a greenish edge colour (spill) that the key leaves keeps less green; 0 = off."""
    pic = picture(tmp_path / "spill.png", lambda p: p.fillRect(0, 0, W, H, QColor(170, 220, 150)))
    p, c = one(eng, pic, "chroma_key")
    assert abs(px(eng, p, 100, 90)[1] - 220) <= 3                             # not the key colour: untouched
    fx.change(p, c.id, 0, despill=100)
    r, g, b = px(eng, p, 100, 90)
    assert abs(g - 160) <= 4 and abs(r - 170) <= 3 and abs(b - 150) <= 3      # green down to the others' mix
    fx.change(p, c.id, 0, despill=50)
    assert abs(px(eng, p, 100, 90)[1] - 190) <= 4                             # half of the excess
    fx.change(p, c.id, 0, color="#0000FF", despill=100)                       # a blue screen: green is left alone
    assert abs(px(eng, p, 100, 90)[1] - 220) <= 3
