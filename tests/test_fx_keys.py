"""Effect keyframes (0.250.0, Resolve's keyframes on Resolve FX settings): a setting keyed over a clip plays each
frame at the value the keys give there. Real renders compared with the same effect set to that value."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, edits, fx, keys, mlt
from pr7ve.project import Project

W, H = 320, 180


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


def bars(tmp_path):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(0, 0, 0))
    for x in range(0, W, 40):
        for y in range(H):
            for dx in range(20):
                img.setPixelColor(x + dx, y, QColor(255, 255, 255))
    path = tmp_path / "bars.png"
    assert img.save(str(path))
    return path


def project(eng, tmp_path, **settings):
    p = Project(W, H)
    path = bars(tmp_path)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, 0, 30)[0]
    c.props["fx"] = [{**fx.new("blur"), **settings}]
    return p, c


def frame(eng, p, at):
    pic = build.Timeline(eng, p).producer.picture(at, W, H)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float)


def test_key_names():
    assert keys.effect_name(2, "strength") == "fx2.strength"
    assert keys.effect_key("fx2.strength") == (2, "strength")
    assert keys.effect_key("zoom") is None and keys.effect_key("fx.strength") is None


def test_value_at_and_last_key_removed(eng, tmp_path):
    p, c = project(eng, tmp_path, strength=40.0)
    name = keys.effect_name(0, "strength")
    assert keys.value_at(c, name, 5) == 40.0                    # not animated: the effect's own value
    keys.put(c, name, 0, 0.0)
    keys.put(c, name, 20, 100.0)
    assert keys.value_at(c, name, 10) == pytest.approx(50.0)
    assert keys.all_params(c, "video")[-1] == name
    keys.remove(c, name, 0)
    keys.remove(c, name, 20)
    assert not keys.animated(c, name)
    assert fx.of(c)[0]["strength"] == 100.0                     # the last key's value stays as the setting


def test_what_can_animate():
    assert fx.animatable("blur", "strength")
    assert not fx.animatable("hsl_key", "invert")               # a switch
    assert not fx.animatable("waviness", "amount")              # numbers inside an FFmpeg expression
    assert not fx.animatable("shape_mask", "invert")            # a switch on a mask build.py animates itself


def test_keyed_blur_plays_each_frames_value(eng, tmp_path):
    p, c = project(eng, tmp_path)
    name = keys.effect_name(0, "strength")
    keys.put(c, name, 0, 0.0)
    keys.put(c, name, 29, 60.0)
    service, props = fx.filters(c)[0]
    assert ";" in str(next(v for v in props.values() if ";" in str(v)))   # an MLT keyframe string
    for at in (0, 15, 29):
        want, _ = project(eng, tmp_path, strength=keys.value_at(c, name, at))
        got, ref = frame(eng, p, at), frame(eng, want, at)
        assert np.abs(got - ref).mean() < 2.0, at
    assert np.abs(frame(eng, p, 0) - frame(eng, p, 29)).mean() > 10   # it really changed


def test_eased_key_matches(eng, tmp_path):
    p, c = project(eng, tmp_path)
    name = keys.effect_name(0, "strength")
    keys.put(c, name, 0, 0.0, "inout")
    keys.put(c, name, 29, 60.0)
    mid = keys.value_at(c, name, 8)
    assert mid < 60.0 * 8 / 29                                  # eased: slower at first
    want, _ = project(eng, tmp_path, strength=mid)
    assert np.abs(frame(eng, p, 8) - frame(eng, want, 8)).mean() < 2.0


def test_keys_follow_their_effect(eng, tmp_path):
    p, c = project(eng, tmp_path)
    fx.add(p, c.id, "vignette")
    keys.put(c, "fx1.amount", 3, 20.0)
    fx.move(p, c.id, 1, 0)
    assert "fx0.amount" in c.props["keys"] and "fx1.amount" not in c.props["keys"]
    fx.remove(p, c.id, 0)
    assert "keys" not in c.props or not keys.effect_keys(c)


def test_paste_attributes_carries_effect_keys(eng, tmp_path):
    p, c = project(eng, tmp_path)
    keys.put(c, "fx0.strength", 0, 0.0)
    keys.put(c, "fx0.strength", 10, 50.0)
    d = p.place(c.media, "v1", None, 40, 0, 30)[0]
    edits.paste_attributes(p, edits.copy_clips(p, [c.id]), [d.id], {"fx"})
    assert keys.of(d, "fx0.strength") == keys.of(c, "fx0.strength")
    edits.remove_attributes(p, [d.id], {"fx"})
    assert not keys.effect_keys(d)


SETTINGS = [(k, s) for k in fx.EFFECTS for s in fx.params(k) if fx.animatable(k, s)]


@pytest.mark.parametrize("kind,setting", SETTINGS)
def test_every_keyable_setting_plays_its_value(eng, tmp_path, kind, setting):
    """Each setting the inspector lets you key, keyed from 20 % to 80 % of its range: frame 15 looks like the effect
    set to the value the keys give there."""
    img = QImage(W, H, QImage.Format.Format_RGB32)
    for x in range(W):
        for y in range(H):
            img.setPixelColor(x, y, QColor((x * 255) // W, 40 + (y * 200) // H, 255 if (x // 20) % 2 else 30))
    path = tmp_path / "ramp.png"
    img.save(str(path))
    lo, hi = fx.params(kind)[setting][1:3]
    a, b = lo + (hi - lo) * 0.2, lo + (hi - lo) * 0.8
    name = keys.effect_name(0, setting)

    def proj(value=None):
        p = Project(W, H)
        m = p.add_media(str(path), build.probe(eng, str(path)))
        c = p.place(m.id, "v1", None, 0, 0, 30)[0]
        c.props["fx"] = [fx.new(kind) if value is None else {**fx.new(kind), setting: value}]
        if value is None:
            keys.put(c, name, 0, a)
            keys.put(c, name, 29, b)
        return p

    got, want = frame(eng, proj(), 15), frame(eng, proj(a + (b - a) * 15 / 29), 15)
    # A keyed Shape Mask plays a map per frame (a numbered sequence), a set one a single map. MLT 7.42 (Windows') reads
    # the two with slightly different levels: 0.8 apart on average with the same value in both, most at a soft edge.
    limit = 2.0 if (kind, setting) == ("shape_mask", "softness") and mlt.version() >= 0x072A00 else 1.5
    assert np.abs(got - want).mean() < limit
