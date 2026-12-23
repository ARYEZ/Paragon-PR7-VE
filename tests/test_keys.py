"""Keyframes: the values between keys (MLT's own easings), the project's key edits, and what MLT plays from them: a
red clip on V2 over the colour bands, slid / zoomed / turned / faded by keys, checked on rendered frames; pan and volume
keys on the sound; cuts, trims, glue, Undo and saving keep the motion."""
import array
import ctypes

import pytest
from conftest import band, close_to

from pr7ve import build, keys
from pr7ve.project import Project

RED = (255, 0, 0)


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    for key in ("bands", "red", "blue"):
        p.add_media(media[key], build.probe(eng, media[key]))
    p.v2 = p.add_track("video").id
    p.place("m1", "v1", "a1", 0, 0, 49)
    p.red, = p.place("m2", p.v2, None, 0, 0, 49)
    return p


def px(eng, p, n, x, y=90):
    return build.Timeline(eng, p).producer.picture(n).pixel(x, y)


def peak(sound, channel):
    a = array.array("h", sound.s16)[channel::sound.channels]
    return max(abs(x) for x in a)


def test_eases_are_mlts(eng):
    """Our easing is MLT's: the same numbers MLT's own keyframe reader gives."""
    lib = build.mlt._lib
    lib.mlt_properties_new.restype = ctypes.c_void_p
    lib.mlt_properties_set.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p]
    lib.mlt_properties_anim_get_double.restype = ctypes.c_double
    lib.mlt_properties_anim_get_double.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
    for ease in keys.KEY_EASES:
        p = lib.mlt_properties_new()
        lib.mlt_properties_set(p, b"v", keys.mlt([(0, 0.0, ease), (100, 1.0, "linear")]).encode())
        for t in (10, 25, 50, 75, 90):
            assert lib.mlt_properties_anim_get_double(p, b"v", t, 101) == pytest.approx(keys.eased(t / 100, ease),
                                                                                       abs=1e-3), (ease, t)


def test_values_between_keys(proj):
    c = proj.red
    assert keys.state(c, "x", 0) == "off" and keys.value_at(c, "x", 10) == 0.0
    proj.toggle_key(c.id, "x", 10)                             # a key holding the value playing there
    proj.set_value([c.id], "x", 100.0, 30)                     # animated: a change makes a key
    assert keys.of(c, "x") == ((10, 0.0, "linear"), (30, 100.0, "linear"))
    assert keys.value_at(c, "x", 0) == 0.0 and keys.value_at(c, "x", 49) == 100.0      # held outside
    assert keys.value_at(c, "x", 20) == pytest.approx(50.0)
    proj.set_key_ease(c.id, "x", 10, "inout")
    assert keys.value_at(c, "x", 15) == pytest.approx(100 * keys.eased(0.25, "inout"))
    assert keys.state(c, "x", 30) == "on" and keys.state(c, "x", 20) == "animated"
    assert keys.neighbour(c, ["x"], 20, -1) == 10 and keys.neighbour(c, ["x"], 20, 1) == 30
    assert keys.neighbour(c, ["x"], 30, 1) is None
    assert proj.move_key(c.id, "x", 30, 40) == 40
    assert keys.of(c, "x")[-1] == (40, 100.0, "linear")
    proj.set_value([c.id], "zoom", 0.5, 20)                    # not animated: the whole clip
    assert c.get("zoom") == 0.5 and not keys.animated(c, "zoom")
    assert proj.toggle_key(c.id, "x", 10) is False             # ◆ on a key takes it away
    assert proj.toggle_key(c.id, "x", 40) is False             # the last one leaves its value
    assert not keys.animated(c, "x") and c.get("x") == 100.0 and "keys" not in c.props


def test_position_keys_slide_the_picture(eng, proj):
    c = proj.red
    proj.set_props([c.id], zoom=0.25)                          # an 80 x 45 red box
    proj.toggle_key(c.id, "x", 0)
    proj.set_value([c.id], "x", -100.0, 0)
    proj.set_value([c.id], "x", 100.0, 40)
    assert close_to(px(eng, proj, 0, 60), RED) and close_to(px(eng, proj, 0, 160), band(0))
    assert close_to(px(eng, proj, 20, 160), RED)               # half way: the middle
    assert close_to(px(eng, proj, 40, 260), RED) and close_to(px(eng, proj, 40, 160), band(40))
    assert close_to(px(eng, proj, 45, 260), RED)               # held after the last key
    # eased in and out: at a quarter of the way it has gone 15 % (49..129 px), not 25 % (70..150)
    assert close_to(px(eng, proj, 10, 55), band(10))
    proj.set_key_ease(c.id, "x", 0, "inout")
    assert close_to(px(eng, proj, 10, 55), RED)
    assert close_to(px(eng, proj, 20, 160), RED)


def test_zoom_and_position_keys_at_different_frames(eng, proj):
    c = proj.red
    proj.set_props([c.id], zoom=0.25)
    proj.toggle_key(c.id, "zoom", 0)
    proj.set_value([c.id], "zoom", 0.75, 40)
    proj.toggle_key(c.id, "x", 10)
    proj.set_value([c.id], "x", -50.0, 10)
    proj.set_value([c.id], "x", 50.0, 30)
    rect = build.Timeline(eng, proj).rect(c)
    assert rect.count(";") == 40                               # written for every frame from the first key to the last
    # frame 20: zoom 0.5 (160 x 90), x 0: the box spans 80..240
    assert close_to(px(eng, proj, 20, 90), RED) and close_to(px(eng, proj, 20, 60), band(20))
    # frame 10: zoom 0.375 (120 wide), x -50: 50..170
    assert close_to(px(eng, proj, 10, 55), RED) and close_to(px(eng, proj, 10, 180), band(10))


def test_rotation_and_opacity_keys(eng, proj):
    c = proj.red
    proj.set_props([c.id], zoom=0.5)                           # 160 x 90, centred: rows 45..135
    proj.toggle_key(c.id, "rotation", 0)
    proj.set_value([c.id], "rotation", 90.0, 40)               # a quarter turn: 90 wide, 160 tall
    assert close_to(px(eng, proj, 0, 160, 20), band(0))
    assert close_to(px(eng, proj, 40, 160, 20), RED) and close_to(px(eng, proj, 40, 100, 90), band(40))
    proj.set_props([c.id], zoom=1.0, rotation=0.0, keys={})
    proj.toggle_key(c.id, "opacity", 0)
    proj.set_value([c.id], "opacity", 0.0, 40)                 # a fade out
    assert close_to(px(eng, proj, 0, 160), RED)
    mid = [(r + v) / 2 for r, v in zip(RED, band(20))]
    assert close_to(px(eng, proj, 20, 160), mid, tol=35)
    assert close_to(px(eng, proj, 40, 160), band(40))


def test_pan_and_volume_keys(eng, proj):
    a = proj.track("a1").clips[0]
    proj.toggle_key(a.id, "pan", 0)
    proj.set_value([a.id], "pan", -1.0, 0)
    proj.set_value([a.id], "pan", 1.0, 49)
    tl = build.Timeline(eng, proj).producer
    early, late = tl.sound(2), tl.sound(47)
    assert peak(early, 0) > 5 * peak(early, 1)                 # left at the start
    assert peak(late, 1) > 5 * peak(late, 0)                   # right at the end
    proj.set_props([a.id], pan=0.0, keys={})
    proj.toggle_key(a.id, "volume", 0)                         # volume keys are the AUDIO page's points
    proj.set_value([a.id], "volume", -40.0, 49)
    assert a.props["points"] == ((0, 0.0), (49, -40.0))
    tl = build.Timeline(eng, proj).producer
    assert peak(tl.sound(45), 0) < peak(tl.sound(2), 0) / 5
    with pytest.raises(Exception):
        proj.set_key_ease(a.id, "volume", 0, "inout")


def test_cuts_trims_glue_keep_the_motion(eng, proj):
    c = proj.red
    proj.set_props([c.id], zoom=0.25)
    proj.toggle_key(c.id, "x", 0)
    proj.set_value([c.id], "x", -100.0, 0)
    proj.set_value([c.id], "x", 100.0, 40)
    proj.set_key_ease(c.id, "x", 0, "inout")
    before = {f: keys.value_at(c, "x", f) for f in range(50)}
    right_id, = [i for i in proj.blade(20, [proj.v2])]
    left, right = proj.find(c.id)[1], proj.find(right_id)[1]
    for f in range(20):
        assert keys.value_at(left, "x", f) == pytest.approx(before[f], abs=0.01)
    for f in range(20, 50):
        assert keys.value_at(right, "x", f - 20) == pytest.approx(before[f], abs=0.01)
    assert keys.of(right, "x")[0][0] == 0 and keys.of(left, "x")[-1][0] == 19
    assert close_to(px(eng, proj, 30, 160 + int(before[30]) // 1), RED)
    assert proj.glue(c.id) == 1                                # glued back: one clip, its keys joined
    glued = proj.find(c.id)[1]
    assert glued.frames == 50
    for f in range(50):
        assert keys.value_at(glued, "x", f) == pytest.approx(before[f], abs=0.01)


def test_trim_head_keeps_keys_in_the_picture(proj):
    c = proj.red
    proj.toggle_key(c.id, "x", 10)
    proj.set_value([c.id], "x", 80.0, 30)
    want = keys.value_at(c, "x", 25)
    proj.trim(c.id, "in", 15)                                  # the first 15 frames gone
    c = proj.find(c.id)[1]
    assert c.frames == 35
    assert keys.of(c, "x")[0][0] == 0                          # the key at 10 left: one at the new edge
    assert keys.value_at(c, "x", 25 - 15) == pytest.approx(want)


def test_save_load_and_undo_keep_keys(proj, tmp_path):
    c = proj.red
    proj.toggle_key(c.id, "zoom", 5)
    proj.set_value([c.id], "zoom", 2.0, 25)
    proj.set_key_ease(c.id, "zoom", 5, "out")
    path = tmp_path / "k.pr7ve"
    proj.save(path)
    back = Project.load(path)
    bc = back.find(c.id)[1]
    assert keys.of(bc, "zoom") == ((5, 1.0, "out"), (25, 2.0, "linear"))
    assert Project.from_dict(proj.to_dict()).to_dict() == proj.to_dict()


def test_render_reads_back_the_move(eng, proj, tmp_path):
    """A render (the DELIVER page's route) plays the keys as the viewer does."""
    c = proj.red
    proj.set_props([c.id], zoom=0.25)
    proj.toggle_key(c.id, "x", 0)
    proj.set_value([c.id], "x", -100.0, 0)
    proj.set_value([c.id], "x", 100.0, 40)
    out = tmp_path / "move.mp4"
    build.Timeline(eng, proj).producer.render(out, crf=12)
    back = eng.media(out)
    assert close_to(back.picture(0).pixel(60, 90), RED) and close_to(back.picture(40).pixel(260, 90), RED)
    assert close_to(back.picture(40).pixel(60, 90), band(40))
