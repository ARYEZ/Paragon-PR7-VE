"""Resolve's Join Clip (Alt+\\): a through edit at the playhead is put back (picture and linked sound), a real cut
between two recordings is refused, and Undo brings the cut back."""

import pytest

from pr7ve import edits
from pr7ve.project import EditError
from test_color import win  # noqa: F401  (m1 = bands 0..99, m2 = red 100..159)


def starts(win, kind):
    return [[c.start for c in t.clips] for t in win.project.tracks if t.kind == kind]


def test_join_a_through_edit(win):  # noqa: F811
    win.player.seek(40)
    win.acts["split"].trigger()
    assert starts(win, "video")[0] == [0, 40, 100]
    assert win.acts["joinclip"].shortcut().toString() == "Alt+\\"
    win.acts["joinclip"].trigger()
    assert starts(win, "video")[0] == [0, 100]
    assert starts(win, "audio")[0] == [0, 100]
    first = win.project.track("v1").clips[0]
    assert (first.src_in, first.src_out) == (0, 99)
    win.undo()
    assert starts(win, "video")[0] == [0, 40, 100]


def test_a_real_cut_is_refused(win):  # noqa: F811
    with pytest.raises(EditError):
        edits.join_at(win.project, 100)
    win.said_list.clear()
    win.player.seek(100)
    win.acts["joinclip"].trigger()
    assert win.said_list and starts(win, "video")[0] == [0, 100]


def test_only_the_chosen_tracks(win):  # noqa: F811
    win.player.seek(30)
    win.acts["split"].trigger()
    p = win.project
    assert edits.join_at(p, 30, {"v1"}) == 1
    assert [c.start for c in p.track("v1").clips] == [0, 100]
    assert [c.start for c in p.track("a1").clips] == [0, 30, 100]
