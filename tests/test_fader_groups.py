"""Fairlight's fader groups (0.345.0): A1 and A2 in Group 1 move their faders by the same dB, mute and solo
together; A3 (no group) and an automated member stay put. The group plays: the tracks' meters fall together."""
import pytest
from test_window import win  # noqa: F401  (the window fixture)

from pr7ve import gangs
from pr7ve.project import EditError, Project


def audio(p):
    return [t for t in p.tracks if t.kind == "audio"]


def three(p):
    while len(audio(p)) < 3:
        p.add_track("audio")
    return [t.id for t in audio(p)]


def test_rules():
    p = Project(320, 180)
    a1, a2, a3 = three(p)
    gangs.set_group(p, a1, "1")
    gangs.set_group(p, a2, "1")
    assert gangs.members(p, a1) == [a2] and gangs.members(p, a3) == []
    p.set_track_props(a2, fader=-58.0)
    assert gangs.follow_fader(p, a1, 0.0, -6.0) == [a2]
    assert p.track(a2).get("fader") == -60.0 and p.track(a3).get("fader") == 0.0     # kept on the scale
    p.set_track_props(a2, auto_fader=[[0, -3.0], [50, -9.0]])
    assert gangs.follow_fader(p, a1, -6.0, -2.0) == []                               # automated: left alone
    with pytest.raises(EditError):
        gangs.set_group(p, "v1", "1")
    with pytest.raises(EditError):
        gangs.set_group(p, a1, "9")


def test_page_moves_and_switches_the_group(win):  # noqa: F811
    page = win.audio
    ids = []
    win.edit(lambda p: ids.extend(three(p)), "tracks")
    a1, a2, a3 = ids
    win.track_action(a1, "gang_1")
    win.track_action(a2, "gang_1")
    assert gangs.of(win.project.track(a2)) == "1"
    win.project.set_track_props(a2, fader=-3.0)
    assert page.fader_begin(a1, playing=False)
    page.set_value(a1, "fader", -10.0)
    page.fader_end(a1)
    p = win.project
    assert p.track(a1).get("fader") == -10.0 and p.track(a2).get("fader") == -13.0
    assert p.track(a3).get("fader") == 0.0
    page.toggle(a1, "mute")
    assert win.project.track(a2).hidden and not win.project.track(a3).hidden
    page.toggle(a2, "solo")
    assert win.project.track(a1).get("solo") and not win.project.track(a3).get("solo")
    win.undo()
    win.undo()
    win.undo()                                          # the fader move: one Undo step for both faders
    assert win.project.track(a2).get("fader") == -3.0 and win.project.track(a1).get("fader") == 0.0
    win.track_action(a2, "gang_")
    assert gangs.of(win.project.track(a2)) == ""
