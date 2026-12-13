"""A timeline's Starting Timecode (Resolve's Timeline Settings): what every shown timecode counts from. Positions stay
counted from 0, so edits are untouched; each timeline keeps its own; a rate change keeps the same HH:MM:SS."""
import pytest
from test_burnin import band, literal, picture, proj  # noqa: F401  (the burn-in project and its frame helpers)
from test_color import win  # noqa: F401  (the window: bands 0..99, red 100..159)

from pr7ve import burnin, edit_index, project_settings, starttc, timelines
from pr7ve.project import EditError, Project
from pr7ve.timeline_view import timecode

HOUR = 3600 * 25


def test_reading_and_showing():
    assert starttc.frames_of("01:00:00:00", 25) == HOUR
    assert starttc.frames_of("00:00:10:05", 25) == 255 and starttc.frames_of("10:05", 25) == 255
    assert starttc.frames_of("01;00;00;00", 30) == 3600 * 30
    for bad in ("", "ab", "00:61:00:00", "00:00:00:25", "24:00:00:00", "1:2:3:4:5"):
        with pytest.raises(EditError):
            starttc.frames_of(bad, 25)
    p = Project(320, 180)
    starttc.set_start(p, "01:00:00:00")
    assert starttc.at(p, 0) == "01:00:00:00" and starttc.at(p, 37) == "01:00:01:12"
    assert Project.from_dict(p.to_dict()).start_tc == HOUR                 # saved with the project
    assert Project.from_dict({k: v for k, v in p.to_dict().items() if k != "start_tc"}).start_tc == 0   # old files


def test_each_timeline_keeps_its_own(proj):  # noqa: F811
    proj.start_tc = HOUR
    first = proj.timeline
    second = timelines.new(proj, "B roll")
    assert proj.timeline == second and proj.start_tc == 0
    proj.start_tc = 2 * HOUR
    timelines.switch(proj, first)
    assert proj.start_tc == HOUR
    copy = timelines.duplicate(proj, second)
    timelines.switch(proj, copy)
    assert proj.start_tc == 2 * HOUR


def test_a_new_rate_keeps_the_same_timecode():
    p = Project(320, 180)                                   # no clips: the rate may change
    p.start_tc = starttc.frames_of("01:00:00:24", p.rate)
    q = project_settings.changed(p, 320, 180, (30, 1))
    assert starttc.at(q, 0) == "01:00:00:24"
    r = project_settings.changed(q, 320, 180, (24, 1))
    assert starttc.at(r, 0) == "01:00:00:23"                # frame 24 doesn't exist at 24 fps: the last one


def test_burned_in_record_timecode_counts_from_it(eng, proj):  # noqa: F811
    proj.burnin = {"on": True, "items": {"record_tc": "top"}, "size": 6, "opacity": 0.5}
    proj.start_tc = HOUR
    got = band(picture(eng, proj, 37))
    assert got == band(picture(eng, literal(proj, "record_tc", "01:00:01:12"), 37))
    assert got != band(picture(eng, literal(proj, "record_tc", "00:00:01:12"), 37))
    assert burnin.specs(proj)


def test_the_window_shows_and_takes_it(win):  # noqa: F811
    p = win.project
    win.answers["start_timecode"] = "01:00:00:00"
    win.starting_timecode()
    p = win.project
    assert p.start_tc == HOUR
    win.seek(37)
    assert win.tc.text() == "01:00:01:12"
    rows = edit_index.rows(p, "edits", timecode)
    assert rows[0].cells[3] == "01:00:00:00" and rows[0].cells[5] == "00:00:00:00"   # record moves, source doesn't
    assert rows[0].cells[7] == timecode(100, p.rate)                                  # a length doesn't
    win.goto_timecode("01:00:02:00")                        # typed in the timeline's own timecode
    assert win.player.position == 50
    win.tl.selected = set()                                 # with clips chosen, + / - would move them
    win.goto_timecode("+10")
    assert win.player.position == 60
    win.marks = [25, 49]
    win._sync()
    assert win.marks_label.text() == "IN 01:00:01:00   OUT 01:00:01:24"
    win.starting_timecode("99:00:00:00")
    assert win.project.start_tc == HOUR and win.said_list
    win.undo()
    assert win.project.start_tc == 0
    win.seek(37)
    assert win.tc.text() == "00:00:01:12"
