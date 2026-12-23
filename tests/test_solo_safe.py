"""Fairlight's Solo Safe (the track menu on an audio track): a track set Solo Safe keeps playing while other tracks are
soloed, a bounce still holds only the tracks chosen, and the switch is an Undo step saved with the project."""
from pr7ve import bounce
from pr7ve.project import Project
from test_window import win  # noqa: F401  (the window fixture)


def test_solo_safe_keeps_a_track_playing():
    p = Project(320, 180)
    a1, a2 = p.audio_tracks()[0], p.add_track("audio")
    a3 = p.add_track("audio")
    assert all(p.audible(t) for t in (a1, a2, a3))
    p.set_track_props(a1.id, solo=True)
    assert [p.audible(t) for t in (a1, a2, a3)] == [True, False, False]
    p.set_track_props(a3.id, solo_safe=True)
    assert [p.audible(t) for t in (a1, a2, a3)] == [True, False, True]
    a3.hidden = True                                              # muting still silences it
    assert not p.audible(a3)
    a3.hidden = False
    q = Project.from_dict(p.to_dict())
    assert q.track(a3.id).get("solo_safe") is True and q.audible(q.track(a3.id))


def test_a_bounce_leaves_solo_safe_tracks_out(tmp_path):
    p = Project(320, 180)
    a1, a2 = p.audio_tracks()[0], p.add_track("audio")
    m = p.add_media("/x/a.wav", {"frames": 50, "video": False, "audio": True})
    p.place(m.id, None, a1.id, 0, 0, 49)
    p.place(m.id, None, a2.id, 0, 0, 49)
    p.set_track_props(a2.id, solo_safe=True)
    j = bounce.job(p, [a1.id], tmp_path)
    q = Project.from_dict(j.project)
    assert q.audible(q.track(a1.id)) and not q.audible(q.track(a2.id))


def test_the_track_menu_switches_solo_safe(win):  # noqa: F811
    a = win.project.audio_tracks()[0]
    win.answers["track_menu"] = "solo_safe"
    win.track_menu(a.id, None)
    assert win.project.track(a.id).get("solo_safe") is True
    win.undo()
    assert not win.project.track(a.id).get("solo_safe")
