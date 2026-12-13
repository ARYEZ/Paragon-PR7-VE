"""Resolve's Anchor Point (0.154.0): Zoom and Rotation turn the picture about it; read back over a red track."""
from conftest import close_to  # noqa: F401

from pr7ve import build, edits
from pr7ve.inspector import NO_KEYS
from pr7ve.project import TRANSFORM
from test_fx import W, H, lum, pics, px  # noqa: F401 (fixtures)
from test_pitch_yaw import red, stack


def test_shift():
    assert build.anchor_shift(0, 0, 0.5, 30) == (0, 0)
    dx, dy = build.anchor_shift(-160, -90, 0.5, 0)
    assert (dx, dy) == (-80, -45)                                    # half the way towards the corner
    dx, dy = build.anchor_shift(-160, 0, 1.0, 90)
    assert abs(dx + 160) < 1e-9 and abs(dy + 160) < 1e-9     # the middle goes up: anticlockwise
    assert TRANSFORM["anchor_x"] == 0 and {"anchor_x", "anchor_y"} <= NO_KEYS
    assert edits.GROUPS["anchor"][2] == ("anchor_x", "anchor_y")


def test_zoom_and_turn_about_the_anchor(eng, pics, media):
    p, c = stack(eng, pics, media)                    # white over red, both filling the frame
    c.props["zoom"] = 0.5
    assert red(px(eng, p, 40, 20)) and lum(px(eng, p, 160, 90)) > 240         # about the middle
    c.props.update(anchor_x=-W / 2, anchor_y=H / 2)                            # the top left corner (Y up)
    assert lum(px(eng, p, 40, 20)) > 240 and lum(px(eng, p, 150, 80)) > 240
    assert red(px(eng, p, 240, 140)) and red(px(eng, p, 170, 20))
    c.props.update(zoom=1.0, anchor_x=-W / 2, anchor_y=0.0, rotation=90.0)     # turned about its left middle
    assert lum(px(eng, p, 40, 40)) > 240                                        # anticlockwise: the body goes up
    assert red(px(eng, p, 40, 150)) and red(px(eng, p, 200, 40))


def test_keyed_rotation_moves_round_the_anchor(eng, pics, media):
    p, c = stack(eng, pics, media)
    c.props.update(anchor_x=-W / 2, anchor_y=0.0, keys={"rotation": ((0, 0.0, "linear"), (20, 90.0, "linear"))})
    tl = build.Timeline(eng, p)
    first, last = tl.producer.picture(0), tl.producer.picture(20)
    assert lum(first.pixel(300, 90)[:3]) > 240                                  # not turned yet
    assert red(last.pixel(300, 90)[:3]) and lum(last.pixel(40, 40)[:3]) > 240
    tl.close()
