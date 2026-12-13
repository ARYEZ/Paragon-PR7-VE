"""Resolve's Pitch / Yaw (0.150.0): the picture turned in 3D about its middle. Yaw takes the right edge away (shorter,
the track below shows above and below it), pitch the top; read back in built frames over a red track."""
from conftest import close_to

from pr7ve import build, fx
from pr7ve.project import TRANSFORM, Project
from test_fx import W, H, lum, pics, px  # noqa: F401 (fixtures)


def stack(eng, pics, media):
    p = Project(W, H)
    red = p.add_media(media["red"], build.probe(eng, media["red"]))
    white = p.add_media(pics["white"], build.probe(eng, pics["white"]))
    p.place(red.id, "v1", None, 0, 0, 24)
    v2 = p.add_track("video")
    return p, p.place(white.id, v2.id, None, 0, 0, 24)[0]


def red(rgb):
    return rgb[0] > 200 and rgb[1] < 60


def test_corners():
    assert fx.view_corners(0, 0, 320, 180) == [(0.0, 0.0), (1.0, 0.0), (0.0, 1.0), (1.0, 1.0)]
    tl, tr, bl, br = fx.view_corners(0, 40, 320, 180)
    assert (tr[1] - 0) > 0.02 and br[1] < 0.98 and tl[1] < 0 and bl[1] > 1   # right edge shorter, left taller
    assert tr[0] < 1 and br[0] < 1
    tl, tr, bl, br = fx.view_corners(40, 0, 320, 180)
    assert tr[0] - tl[0] < br[0] - bl[0] and tl[1] > 0                       # the top narrower and lower
    assert TRANSFORM["pitch_3d"] == 0 and TRANSFORM["yaw_3d"] == 0


def test_yaw_and_pitch_in_the_frame(eng, pics, media):
    p, c = stack(eng, pics, media)
    assert lum(px(eng, p, 310, 5)) > 240 and lum(px(eng, p, 5, 5)) > 240     # white covers everything
    c.props["yaw_3d"] = 40.0
    assert red(px(eng, p, 314, 4)) and red(px(eng, p, 314, 176))             # round the shorter right edge: red
    assert lum(px(eng, p, 30, 4)) > 240 and lum(px(eng, p, 160, 90)) > 240   # the near side grows: still white
    c.props.update(yaw_3d=0.0, pitch_3d=40.0)
    assert red(px(eng, p, 2, 2)) and red(px(eng, p, 317, 2))                  # the top went away: narrower
    assert lum(px(eng, p, 160, 160)) > 240 and red(px(eng, p, 160, 10))      # turned: shorter top to bottom


def test_inspector_knobs_and_paste_group(qapp):
    from pr7ve import edits, inspector
    keys = [k for _sec, items in inspector.VIDEO for k, *_ in items]
    assert "pitch_3d" in keys and "yaw_3d" in keys and {"pitch_3d", "yaw_3d"} <= inspector.NO_KEYS
    from pr7ve.project import SPEED
    assert SPEED["pitch"] is True and "pitch" not in TRANSFORM               # Pitch Correction keeps its key
    assert edits.GROUPS["pitch_yaw"][2] == ("pitch_3d", "yaw_3d")
