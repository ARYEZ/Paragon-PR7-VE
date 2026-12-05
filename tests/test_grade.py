"""The COLOR page's grade: the math (grade.run) checked value by value, .cube files read and written, and real renders
read back: the colours MLT / FFmpeg write must be the ones grade.run gives, so viewer, scopes and render agree."""
import json
import os

import numpy as np
import pytest
from conftest import band, close_to

from pr7ve import build, grade
from pr7ve.project import Project


def px(g, rgb):
    return tuple(round(float(x) * 255) for x in grade.run(g, np.array([rgb], np.float32) / 255.0)[0])


def test_neutral_is_the_identity_and_survives_a_json_round_trip():
    assert grade.neutral({})
    t = grade.table({})
    axis = np.linspace(0, 1, grade.SIZE)
    assert np.allclose(t[..., 0], axis[None, None, :], atol=1e-6) and np.allclose(t[..., 2], axis[:, None, None], atol=1e-6)
    g = json.loads(json.dumps({"gain": (1, 1, 1), "curve_y": [[0.5, 0.5]], "contrast": 1}))
    assert grade.neutral(g) and grade.lut_file(g) is None             # lists from a saved project, a straight curve
    assert not grade.neutral({"tint": 3})


def test_primaries():
    assert px({"gain": (0.5, 1, 1)}, (200, 100, 50)) == (100, 100, 50)
    assert px({"lift": (0, 0, 0.5)}, (0, 0, 0)) == (0, 0, 128)               # lift moves the blacks...
    assert px({"lift": (0, 0, 0.5)}, (0, 0, 255)) == (0, 0, 255)             # ...not the whites
    assert px({"offset": (0.2, 0.2, 0.2)}, (0, 0, 255)) == (51, 51, 255)     # offset moves everything (clamped)
    assert px({"gamma": (2, 2, 2)}, (64, 128, 255)) == (128, 181, 255)       # sqrt: mids up, ends kept
    assert px({"contrast": 2, "pivot": 0.4}, (51, 102, 153)) == (0, 102, 204)          # about the pivot
    assert px({"saturation": 0}, (255, 0, 0)) == (54, 54, 54)               # Rec. 709 luma of pure red
    r, g, b = px({"temperature": 4000}, (128, 128, 128))
    assert r > 150 and b < 100 and g == 128                                    # warmer: red up, blue down
    r, g, b = px({"tint": 100}, (128, 128, 128))
    assert g < 100 and r == b == 128                                           # towards magenta


def test_curves_pass_through_their_points_and_never_overshoot():
    pts = [(0.25, 0.15), (0.5, 0.6), (0.75, 0.8)]
    t = grade.curve_table(pts, 1001)
    for x, y in pts:
        assert abs(t[round(x * 1000)] - y) < 1e-3
    assert np.all(np.diff(t) >= -1e-6) and t[0] == 0 and abs(t[-1] - 1) < 1e-6      # monotone, ends kept
    assert px({"curve_y": [(0.5, 0.25)]}, (128, 128, 128))[0] == 64
    assert px({"curve_r": [(0.5, 0.25)]}, (128, 128, 128)) == (64, 128, 128)


def write_cube(path, size, fn, domain=None):
    lines = [f"LUT_3D_SIZE {size}"] + ([f"DOMAIN_MIN {domain[0]} {domain[0]} {domain[0]}",
                                         f"DOMAIN_MAX {domain[1]} {domain[1]} {domain[1]}"] if domain else [])
    a = np.linspace(0, 1, size)
    for b in a:
        for g in a:
            for r in a:
                lines.append("%f %f %f" % fn(r, g, b))
    path.write_text("# a test LUT\n" + "\n".join(lines) + "\n")
    return str(path)


def test_user_lut_runs_last(tmp_path):
    swap = write_cube(tmp_path / "swap.cube", 9, lambda r, g, b: (b, g, r))
    assert px({"lut": swap}, (255, 0, 0)) == (0, 0, 255)
    assert px({"lut": swap, "gain": (0.5, 1, 1)}, (255, 0, 0)) == (0, 0, 128)       # graded, then the look
    one = tmp_path / "half.cube"
    one.write_text("LUT_1D_SIZE 2\n0 0 0\n0.5 1 1\n")
    assert px({"lut": str(one)}, (255, 255, 255)) == (128, 255, 255)
    bad = tmp_path / "bad.cube"
    bad.write_text("LUT_3D_SIZE 4\n0 0 0\n")
    with pytest.raises(grade.CubeError):
        grade.lut_file({"lut": str(bad)})


def test_lut_files_are_made_once_and_change_with_the_grade(tmp_path):
    a = grade.lut_file({"gain": (0.9, 1, 1)})
    assert a.startswith(os.environ["PR7VE_LUTS"]) and grade.lut_file({"gain": [0.9, 1.0, 1.0]}) == a
    assert grade.lut_file({"gain": (0.8, 1, 1)}) != a
    kind, table, _ = grade.read_cube(a)                       # what we write reads back as the same table
    assert kind == "3d" and np.allclose(table, grade.table({"gain": (0.9, 1, 1)}), atol=1e-5)
    swap = write_cube(tmp_path / "s.cube", 5, lambda r, g, b: (b, g, r))
    first = grade.lut_file({"lut": swap})
    write_cube(tmp_path / "s.cube", 5, lambda r, g, b: (g, r, b))
    os.utime(swap, ns=(1, 1))
    assert grade.lut_file({"lut": swap}) != first             # a changed .cube is read again


def test_preview_apply_matches_run():
    rng = np.random.default_rng(1)
    pic = rng.integers(0, 256, (20, 30, 3), dtype=np.uint8)
    g = {"gain": (1.1, 0.9, 1.0), "lift": (0.02, 0, -0.02), "saturation": 1.3, "curve_y": [(0.4, 0.5)]}
    exact = np.clip(grade.run(g, pic / 255.0) * 255 + 0.5, 0, 255)
    assert np.abs(grade.apply(pic, grade.table(g)).astype(int) - exact).max() <= 3     # the 33-point grid is close


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    p.add_media(media["bands"], build.probe(eng, media["bands"]))
    return p


def test_render_matches_the_grade(eng, proj, tmp_path):
    """The grade applied by FFmpeg's lut3d inside MLT gives grade.run's colours, in the viewer and in a file."""
    c, _ = proj.place("m1", "v1", "a1", 0, 0, 49)
    g = {"gain": (1.2, 0.8, 1.0), "lift": (0.05, 0, 0), "gamma": (1, 1.3, 1), "temperature": -1500, "contrast": 1.2,
         "curve_b": [(0.25, 0.5)]}
    proj.set_props([c.id], **g)
    tl = build.Timeline(eng, proj)
    assert not tl.problems
    before = build.Timeline(eng, proj, ungraded={c.id}).producer     # the COLOR page's "before"
    for n in (5, 25, 45):
        src = before.picture(n).pixel(160, 90)[:3]       # the decoded colour (H.264 moves it a little from band(n))
        assert close_to(src, band(n))
        want = px(g, src)
        assert close_to(tl.producer.picture(n).pixel(160, 90), want, 6), (n, src, want)
    out = tmp_path / "graded.mp4"
    tl.producer.render(out, crf=10)
    back = eng.media(out)
    assert close_to(back.picture(25).pixel(160, 90), px(g, before.picture(25).pixel(160, 90)[:3]), 10)


def test_a_missing_lut_plays_ungraded_and_says_so(eng, proj):
    c, _ = proj.place("m1", "v1", "a1", 0, 0, 49)
    proj.set_props([c.id], lut="/nowhere/look.cube")
    tl = build.Timeline(eng, proj)
    assert tl.problems and "look.cube" in tl.problems[0]
    plain = build.Timeline(eng, proj, ungraded={c.id}).producer.picture(5).pixel(160, 90)
    assert tl.producer.picture(5).pixel(160, 90) == plain


def test_wheels_round_trip_and_point_at_their_hues():
    for key in grade.WHEELS:
        for master, x, y in ((grade.WHEELS[key][0], 0, 0), (0.1, 0.3, -0.4), (1.2, -0.7, 0.1)):
            rgb = grade.from_wheel(key, master, x, y)
            m, x2, y2 = grade.to_wheel(key, rgb)
            assert abs(m - master) < 1e-3 and abs(x - x2) < 2e-3 and abs(y - y2) < 2e-3, (key, rgb)
    r, g, b = grade.from_wheel("gain", 1.0, *grade.hue_point("R"))
    assert r > 1.15 and g < 0.95 and abs(g - b) < 1e-3                         # towards R: red up, the others down
    r, g, b = grade.from_wheel("lift", 0.0, *grade.hue_point("YL"))
    assert r > 0 and g > 0 and b < 0 and abs(r - g) < 1e-3
    assert grade.from_wheel("gamma", 1.0, 0, 0) == (1.0, 1.0, 1.0)


def test_scopes():
    pic = np.zeros((10, 20, 4), np.uint8)
    pic[:, :10, :3] = 255                                       # left half white, right half black
    rgb = grade.pixels(pic)
    w = grade.waveform(rgb)
    assert w.shape == (256, 20) and w[255, 0] == 10 and w[0, 19] == 10
    h = grade.histogram(rgb)
    assert h[0, 255] == 100 and h[2, 0] == 100
    red = np.array([[[1.0, 0, 0]]], np.float32)
    x, y = grade.vector_xy(red)[0]
    hx, hy = grade.hue_point("R")
    assert abs(x - hx) < 1e-6 and abs(y - hy) < 1e-6                         # the scope's red is the wheels' R
    assert np.allclose(grade.vector_xy(np.full((1, 1, 3), 0.5, np.float32)), 0)
