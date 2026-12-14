"""Letter animation (0.253.0, Fusion's Text+ Follower): each letter of a title arrives on its own, one after another,
and lands exactly where it sits in the whole title. Checked in the built timeline's frames."""
import numpy as np
import pytest

from pr7ve import build, titles
from pr7ve.project import TITLE, Project

W, H = 320, 180


def lit(pic, threshold=200) -> np.ndarray:
    a = np.array([[pic.pixel(x, y)[0] for x in range(W)] for y in range(40, 140, 2)])
    return (a > threshold).any(axis=0)


def brightness(pic) -> float:
    a = np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3]
    return float(a.mean())


def test_timing():
    v = {**TITLE, "text": "AB\nCD", "follow": "fade", "follow_frames": 4, "follow_delay": 2}
    assert titles.follow_span(v) == 4 + 2 * 3
    assert titles.follow_progress(v, 0, 3) == 1.0 and titles.follow_progress(v, 1, 0) == 0.0
    assert 0 < titles.follow_progress(v, 1, 3) < 1
    steps = titles.follow_steps(v, 30)
    assert steps[:2] == [(0, 1), (1, 1)] and steps[-1] == (None, 30 - 10 + 1)
    assert titles.follow_steps({**v, "follow": ""}, 30) == [(None, 30)]
    assert titles.follow_steps(v, 5)[-1] == (None, 1)          # cut short: the last frame shows it all


@pytest.mark.parametrize("kind", ["fade", "rise", "drop", "grow"])
def test_letters_arrive_left_to_right(eng, qapp, kind):
    p = Project(W, H)
    c = p.add_title("text", "v1", 0, 40)
    c.props.update(text="WWWW", size=60.0, shadow=0.0, follow=kind, follow_frames=6, follow_delay=4)
    tl = build.Timeline(eng, p)
    assert brightness(tl.producer.picture(0)) < 0.25 * brightness(tl.producer.picture(30))   # the first letter starting
    early = lit(tl.producer.picture(9), 120)
    full = lit(tl.producer.picture(30))
    cols = np.flatnonzero(full)
    left, right = cols[0], cols[-1]
    assert early[left:left + 30].any() and not early[right - 30:right + 1].any()   # the first letters, not the last
    seen = [brightness(tl.producer.picture(n)) for n in (3, 9, 15, 21, 30)]
    assert all(a <= b + 0.05 for a, b in zip(seen, seen[1:]))
    c.props["follow"] = ""
    plain = build.Timeline(eng, p).producer.picture(30)
    assert np.abs(np.frombuffer(plain.rgba, np.uint8).astype(float)
                  - np.frombuffer(tl.producer.picture(30).rgba, np.uint8).astype(float)).max() <= 2   # lands exactly


def test_the_panel(qapp):
    from pr7ve.title_panel import TitlePanel
    panel = TitlePanel()
    panel.set_clip({**TITLE, "follow": "rise", "follow_delay": 3}, 100, 1920, 1080)
    assert panel.follow_box.currentData() == "rise" and panel.knobs["follow_delay"].value == 3
    assert not panel.knobs["follow_frames"].isHidden()
    panel.set_clip(dict(TITLE), 100, 1920, 1080)
    assert panel.knobs["follow_frames"].isHidden()
