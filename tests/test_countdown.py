"""Countdown generator (0.396.0, Resolve's Countdown): a film leader counting down the clip's seconds, its sweep
moving round from 12 o'clock each second. Read back from real renders."""
import numpy as np
import pytest

from pr7ve import build, effects, titles
from pr7ve.project import Project


def test_runs_count_the_seconds():
    runs = titles.countdown_steps(75, 25.0)          # 3 s
    looks = [look for look, _ in runs]
    assert looks[0] == (3, 0) and looks[-1][0] == 1
    assert sum(n for _, n in runs) == 75
    numbers = [look[0] for look, n in runs for _ in range(n)]
    assert numbers[:25] == [3] * 25 and numbers[25:50] == [2] * 25 and numbers[50:] == [1] * 25
    steps = [look[1] for look, n in runs for _ in range(n)][:25]
    assert steps == sorted(steps) and steps[-1] >= titles.COUNT_STEPS - 1 - 1
    assert "countdown" in effects.TABS["GENERATORS"]


def frame(eng, p, k):
    t = build.Timeline(eng, p)
    pic = t.producer.picture(k)
    t.close()
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4).astype(float)


def test_the_sweep_moves_and_the_number_changes(qapp, eng):
    p = Project(320, 180)
    p.add_title("countdown", p.tracks[0].id, 0, 75)
    early, late = frame(eng, p, 2), frame(eng, p, 22)
    nxt = frame(eng, p, 27)
    # the top-right quarter fills with orange over the second (the sweep runs clockwise from 12)
    def orange(a):
        q = a[10:80, 170:300]
        return float(((q[..., 0] > q[..., 2] + 40) & (q[..., 0] > 100)).mean())
    assert orange(early) < 0.2 < orange(late)
    mid = (slice(60, 120), slice(130, 190))
    assert np.abs(late[mid] - nxt[mid]).mean() > 5     # 3 -> 2 in the middle
    assert early[5, 5, :3].max() < 60 and late[5, 5, 0] > 100  # dark ground, then swept over
