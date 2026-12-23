"""Fit Music to Length (0.449.0, Resolve 20's Music Editor): a music clip shortened by taking out a stretch that starts
on a beat and ends on one, away from the intro and the ending, with an audio cross fade on the joint; one Undo step."""
import numpy as np
import pytest
from test_beats import clicks, write
from test_window import win  # noqa: F401  (the window fixture)

from pr7ve import build, musicedit
from pr7ve.project import EditError


def test_best_cut_rules():
    beats = list(range(0, 500, 12))
    first, remove = musicedit.best_cut(beats, 500, 308)
    assert remove == 192 and first in beats and first + remove in beats        # 16 beats: both ends on the beat
    assert first >= 50 and first + remove <= 450                               # the intro and the ending kept
    first, remove = musicedit.best_cut(beats, 500, 305)                        # off the grid: the nearest end
    assert first in beats and min(abs(first + remove - b) for b in beats) <= 3
    for args in (([0, 12], 500, 500), ([0, 12], 500, 0), ([5], 500, 300), (beats, 100, 10)):
        with pytest.raises(EditError):
            musicedit.best_cut(*args)


def test_window_fits_the_music(win, tmp_path):  # noqa: F811
    win.sync = True
    path = write(tmp_path / "music.wav", clicks(120, 12))
    m = win.project.add_media(path, build.probe(win.engine, path))
    win.append_media(m.id)
    rate = win.project.rate
    a = win.project.track("a1").clips[0]
    length = a.frames
    win.tl.selected = {a.id}
    win.fit_music(8.0)
    pieces = sorted(win.project.track("a1").clips, key=lambda c: c.start)
    assert len(pieces) == 2 and pieces[0].end == pieces[1].start
    assert pieces[1].end - pieces[0].start == round(8.0 * rate)               # the new length exactly
    cut, remove = win.music_cut
    assert pieces[1].src_in - pieces[0].src_out - 1 == remove
    beat_times = np.arange(0.25, 12, 0.5)
    for f in (cut, cut + remove):                                             # both ends on a click
        assert min(abs(f / rate - t) for t in beat_times) <= 1.5 / rate
    assert pieces[1].dissolve > 0                                             # the cross fade on the joint
    win.undo()
    assert len(win.project.track("a1").clips) == 1 and win.project.track("a1").clips[0].frames == length
