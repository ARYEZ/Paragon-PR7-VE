"""Resolve's Write On for titles (0.147.0): the letters appear one after another over `write_on` frames, on
the whole text's layout (so a letter never moves once it's there). Checked in the built timeline's frames."""
import numpy as np

from pr7ve import build, titles
from pr7ve.project import TITLE, Project

W, H = 320, 180


def lit(pic) -> np.ndarray:
    """Columns with white letters in them (the title is white on the black base)."""
    a = np.array([[pic.pixel(x, y)[0] for x in range(W)] for y in range(60, 120, 3)])
    return (a > 200).any(axis=0)


def test_steps():
    v = {**TITLE, "text": "AB\nCD", "write_on": 4}
    assert titles.letters(v) == 4
    assert titles.write_on_steps(v, 10) == [(1, 1), (2, 1), (3, 1), (4, 7)]
    assert titles.write_on_steps({**v, "write_on": 8}, 10) == [(0, 1), (1, 2), (2, 2), (3, 2), (4, 3)]
    assert titles.write_on_steps({**v, "write_on": 0}, 10) == [(4, 10)]
    assert titles.write_on_steps({**v, "write_on": 40}, 10)[-1] == (4, 1)       # cut short: the last frame shows all


def test_letters_arrive_left_to_right_and_stay(eng, qapp):
    p = Project(W, H)
    c = p.add_title("text", "v1", 0, 25)
    c.props.update(text="WWWW", size=60.0, shadow=0.0, write_on=8)
    tl = build.Timeline(eng, p)
    assert not lit(tl.producer.picture(0)).any()     # 4 letters over 8 frames: the first arrives on frame 1
    seen = [lit(tl.producer.picture(n)) for n in (1, 3, 7, 20)]
    counts = [int(s.sum()) for s in seen]
    assert 0 < counts[0] < counts[1] < counts[2] == counts[3]
    for a, b in zip(seen, seen[1:]):
        assert not (a & ~b).any()                    # nothing drawn earlier moves or goes away
    first = np.flatnonzero(seen[1])
    assert first[0] == np.flatnonzero(seen[3])[0]    # the first letter sits where it does in the whole title
    c.props["write_on"] = 0
    assert int(lit(build.Timeline(eng, p).producer.picture(0)).sum()) == counts[3]


def test_the_panel_knob(qapp):
    from pr7ve.title_panel import TitlePanel
    panel = TitlePanel()
    assert "write_on" in panel.knobs
    panel.set_clip({**TITLE, "write_on": 12}, 100, 1920, 1080)
    assert panel.knobs["write_on"].value == 12
