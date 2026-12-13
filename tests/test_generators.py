"""Resolve's generators beyond Solid Color: Grey Scale, 10 Step and Gradient, read back from rendered frames."""

import pytest

from pr7ve import build, effects, titles
from pr7ve.project import History, Project

W, H = 320, 180


@pytest.fixture
def proj(qapp):
    p = Project(W, H)
    p.top = p.tracks[0].id
    return p


def frame(eng, p, n=5):
    return build.Timeline(eng, p).producer.picture(n)


def grey(f, x, y=H // 2):
    r, g, b = f.pixel(x, y)[:3]
    return (r + g + b) / 3


def test_grey_scale_rises_left_to_right(eng, proj):
    proj.add_title("grey_scale", proj.top, 0, 25)
    f = frame(eng, proj)
    xs = [4, W // 4, W // 2, 3 * W // 4, W - 5]
    levels = [grey(f, x) for x in xs]
    assert levels[0] < 12 and levels[-1] > 243                # black at the left edge, white at the right
    assert all(a < b for a, b in zip(levels, levels[1:]))     # smooth, always rising
    assert abs(levels[2] - 128) < 14                          # half way = mid grey
    r, g, b = f.pixel(W // 2, 20)[:3]
    assert max(r, g, b) - min(r, g, b) < 8                    # grey, no tint
    assert abs(grey(f, W // 2, 10) - grey(f, W // 2, H - 10)) < 4     # the same down a column


def test_ten_step_is_ten_flat_bars(eng, proj):
    proj.add_title("ten_step", proj.top, 0, 25)
    f = frame(eng, proj)
    bar = W / 10
    levels = [grey(f, int(bar * i + bar / 2)) for i in range(10)]
    for i, level in enumerate(levels):
        assert abs(level - 255 * i / 9) < 10, (i, level)
    for i in range(10):                                       # flat inside a bar
        a, b = grey(f, int(bar * i + 3)), grey(f, int(bar * (i + 1) - 4))
        assert abs(a - b) < 4, i


def test_gradient_between_its_two_colours(eng, proj):
    c = proj.add_title("gradient", proj.top, 0, 25)
    c.props.update(card="#1A1214", card_end="#DE0639", angle=0.0)
    f = frame(eng, proj)
    left, right = f.pixel(2, H // 2)[:3], f.pixel(W - 3, H // 2)[:3]
    assert all(abs(a - b) < 14 for a, b in zip(left, (0x1A, 0x12, 0x14)))
    assert all(abs(a - b) < 14 for a, b in zip(right, (0xDE, 0x06, 0x39)))
    c.props["angle"] = 90.0                                   # bottom to top
    titles_frame = frame(eng, proj)
    bottom, top = titles_frame.pixel(W // 2, H - 2)[:3], titles_frame.pixel(W // 2, 1)[:3]
    assert bottom[0] < 50 and top[0] > 190
    assert abs(grey(titles_frame, 10, H // 2) - grey(titles_frame, W - 10, H // 2)) < 4    # nothing changes across


def test_generators_are_in_the_library_with_undo(proj):
    assert {"grey_scale", "ten_step", "gradient"} <= set(effects.TABS["GENERATORS"])
    h = History(proj)
    h.before("add")
    c = proj.add_title("ten_step", proj.top, 10)
    assert c.get("pattern") == "steps" and c.start == 10 and c.end - c.start == 5 * round(proj.rate)
    p = h.undo()
    assert not p.track(proj.top).clips


def test_pictures_differ_by_pattern(qapp):
    from pr7ve.project import TITLE
    a = titles.image_file({**TITLE, "text": "", "pattern": "grey_scale"}, W, H, W, H)
    b = titles.image_file({**TITLE, "text": "", "pattern": "steps"}, W, H, W, H)
    assert a != b
