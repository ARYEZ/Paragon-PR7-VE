"""Cropping Softness (0.157.0): the crop's edge fades inward over Softness project pixels, read from the built timeline:
at the crop line the track below shows, Softness inside the clip is whole, half way it's a mix; Softness alone
softens the frame's edges; 0 keeps the hard edge."""
from test_composite import near, pics, px, stack  # noqa: F401  (pics is a fixture)

from pr7ve import edits


def test_soft_crop_fades_inward(eng, pics):
    p, c = stack(eng, pics, "normal")
    c.props.update(crop_l=80, crop_soft=40)
    assert near(px(eng, p, 35, 76, 90), (128, 128, 128), 10)     # at / outside the crop line: the grey
    assert near(px(eng, p, 35, 124, 90), (255, 128, 64), 10)     # Softness inside: the whole clip
    mid = px(eng, p, 35, 100, 90)                                 # half way: between the two
    assert 150 < mid[0] < 245 and 60 < mid[2] < 125, mid
    c.props["crop_soft"] = 0
    assert near(px(eng, p, 35, 84, 90), (255, 128, 64))          # hard edge again


def test_softness_alone_softens_the_frame_edges(eng, pics):
    p, c = stack(eng, pics, "normal")
    c.props["crop_soft"] = 40
    assert near(px(eng, p, 35, 1, 90), (128, 128, 128), 12)
    assert near(px(eng, p, 35, 160, 90), (255, 128, 64))
    assert "crop_soft" in edits.GROUPS["crop"][2]
