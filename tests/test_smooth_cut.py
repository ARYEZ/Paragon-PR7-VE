"""Resolve's Smooth Cut (0.299.0): a jump cut (frames 10..19 of one shot taken out) where a moving square would jump
30 px. Over the transition every frame must show one square (not two ghosted ones, as a cross dissolve does) moving
on steadily to where the incoming shot has it. Read back from real renders through the engine."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, effects, keys, mlt, smoothcut, transitions
from pr7ve.project import Project

SW, SH, FRAMES = 320, 180, 30
ORANGE = (240, 120, 20)
SPEED = 3.0                         # px a frame


@pytest.fixture(scope="module")
def shot(tmp_path_factory):
    """walk.mp4: 30 frames, a 40 px orange square from x = 40 (middle) moving 3 px a frame over dark grey."""
    d = tmp_path_factory.mktemp("smooth")
    sq = QImage(40, 40, QImage.Format.Format_RGB32)
    sq.fill(QColor(*ORANGE))
    sq.save(str(d / "square.png"))
    eng = mlt.Engine(SW, SH, (25, 1))
    try:
        p = Project(SW, SH)
        from pr7ve.sample import write
        write(d / "dark.mp4", [("#141414", FRAMES)], None)
        bg = p.add_media(str(d / "dark.mp4"), build.probe(eng, str(d / "dark.mp4")))
        fg = p.add_media(str(d / "square.png"), build.probe(eng, str(d / "square.png")))
        p.place(bg.id, "v1", None, 0, 0, FRAMES - 1)
        v2 = p.add_track("video")
        c = p.place(fg.id, v2.id, None, 0, 0, FRAMES - 1)[0]
        c.props["scaling"] = "crop"
        keys.put(c, "x", 0, 40.0 - SW / 2)
        keys.put(c, "x", FRAMES - 1, 40.0 - SW / 2 + SPEED * (FRAMES - 1))
        tl = build.Timeline(eng, p)
        tl.producer.render(str(d / "walk.mp4"), crf=12, an=1)
        tl.close()
    finally:
        eng.close()
    return d / "walk.mp4"


def jump_cut(shot, kind):
    """A = frames 0..9, B = frames 20..29 right after it (at timeline frame 10), a 6-frame centred transition."""
    eng = mlt.Engine(SW, SH, (25, 1))
    p = Project(SW, SH)
    m = p.add_media(str(shot), build.probe(eng, str(shot)))
    eng.close()
    p.place(m.id, "v1", None, 0, 0, 9)
    b = p.place(m.id, "v1", None, 10, 20, 29)[0]
    if kind:
        assert p.set_transition(b.id, 6, kind=kind, align="center") == 6
    return p


def squares(project, frames):
    """Per timeline frame: the runs of orange across the middle row (start, end) in pixels."""
    eng = mlt.Engine(SW, SH, (25, 1))
    out = {}
    try:
        tl = build.Timeline(eng, project)
        for f in frames:
            pic = tl.producer.picture(f, SW, SH)
            a = np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[SH // 2, :, :3].astype(int)
            hit = (abs(a[:, 0] - ORANGE[0]) < 50) & (abs(a[:, 1] - ORANGE[1]) < 50) & (a[:, 2] < 90)
            runs, start = [], None
            for x, v in enumerate(list(hit) + [False]):
                if v and start is None:
                    start = x
                elif not v and start is not None:
                    if x - start >= 4:
                        runs.append((start, x))
                    start = None
            out[f] = runs
        problems = list(tl.problems)
        tl.close()
    finally:
        eng.close()
    return out, problems


def test_a_jump_cut_jumps(shot):
    runs, _ = squares(jump_cut(shot, None), [9, 10])
    (a,), (b,) = runs[9], runs[10]
    assert (b[0] + b[1]) / 2 - (a[0] + a[1]) / 2 > 25            # 10 source frames at 3 px: ~33 px in one step


def test_a_dissolve_shows_two_squares(shot):
    eng = mlt.Engine(SW, SH, (25, 1))
    try:
        tl = build.Timeline(eng, jump_cut(shot, "dissolve"))
        pic = tl.producer.picture(10, SW, SH)
        a = np.frombuffer(pic.rgba, np.uint8).reshape(SH, SW, 4)[SH // 2, :, :3].astype(int)
        tl.close()
    finally:
        eng.close()
    tinted = np.where((a[:, 0] > 60) & (a[:, 0] > a[:, 2] * 2))[0]      # any orange, faint ghosts included
    assert tinted.max() - tinted.min() > 60                             # two half-strength squares 30 px apart


def test_smooth_cut_moves_one_square_steadily(shot, tmp_path, monkeypatch):
    monkeypatch.setenv("PR7VE_LUMAS", str(tmp_path))
    runs, problems = squares(jump_cut(shot, "smooth"), range(6, 14))
    assert not problems
    middles = []
    for f in range(7, 13):                       # the transition: timeline frames 7..12
        assert len(runs[f]) == 1, (f, runs[f])
        s, e = runs[f][0]
        assert 30 <= e - s <= 50, (f, runs[f])   # one square of its own size
        middles.append((s + e) / 2)
    steps = np.diff(middles)
    assert (steps > 0).all() and steps.max() < 14, middles      # steadily on, no 33 px jump
    before, after = runs[6][0], runs[13][0]
    assert middles[0] > (before[0] + before[1]) / 2 and middles[-1] < (after[0] + after[1]) / 2
    assert list(tmp_path.glob("smooth-*/f_00005.png"))                 # drawn once, cached by content


def test_cached_frames_are_reused(shot, tmp_path, monkeypatch):
    monkeypatch.setenv("PR7VE_LUMAS", str(tmp_path))
    p = jump_cut(shot, "smooth")
    squares(p, [8])
    calls = []
    monkeypatch.setattr(smoothcut, "draw", lambda *a, **k: calls.append(1))
    runs, _ = squares(p, [8])
    assert not calls and len(runs[8]) == 1


def test_from_a_gap_it_plays_as_a_dissolve(shot, tmp_path, monkeypatch):
    monkeypatch.setenv("PR7VE_LUMAS", str(tmp_path))
    eng = mlt.Engine(SW, SH, (25, 1))
    p = Project(SW, SH)
    m = p.add_media(str(shot), build.probe(eng, str(shot)))
    eng.close()
    p.place(m.id, "v1", None, 5, 20, 29)
    runs, problems = squares(p, [6])
    assert len(runs[6]) == 1 and not list(tmp_path.glob("smooth-*"))


def test_smooth_cut_is_offered():
    assert transitions.KINDS["smooth"] == "Smooth Cut" and "smooth" in effects.TRANSITION_KINDS
    assert transitions.kind_of(type("C", (), {"props": {"tr_kind": "smooth"}})(), False) == "smooth"
