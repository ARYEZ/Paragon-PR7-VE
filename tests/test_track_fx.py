"""Track FX (Fairlight's: audio effects on a whole audio track, before its fader), measured on what MLT plays: an echo
on the track rings after a burst on every clip of that track, a track's effect switched off plays it untouched, the
other tracks aren't touched, and the track menu's dialog edits them as one Undo step."""
import numpy as np
import pytest

from pr7ve import fx
from pr7ve.project import EditError

from test_audio_fx import FRAME, db_of, files, played, project  # noqa: F401  (the module's media fixture)


def test_an_echo_on_the_track_rings_after_the_burst(eng, files):
    p, clip = project(eng, files["burst"])
    t = p.audio_tracks()[0]
    assert db_of(played(eng, p, 0, 40)[12 * FRAME:]) < -80
    fx.set_all(p, t.id, [{"kind": "echo", "delay": 300, "feedback": 60, "mix": 80}])
    assert clip.props.get("fx") is None and t.props["fx"][0]["kind"] == "echo"   # on the track, not the clip
    assert db_of(played(eng, p, 0, 40)[12 * FRAME:18 * FRAME]) > -30
    fx.change(p, t.id, 0, on=False)
    assert db_of(played(eng, p, 0, 40)[12 * FRAME:]) < -80
    fx.set_all(p, t.id, [])
    assert "fx" not in t.props


def test_settings_are_checked(eng, files):
    p, clip = project(eng, files["burst"])
    t = p.audio_tracks()[0]
    fx.set_all(p, t.id, [{"kind": "echo", "delay": 99999, "bogus": 1}])
    assert t.props["fx"][0]["delay"] == fx.params("echo")["delay"][2] and "bogus" not in t.props["fx"][0]
    with pytest.raises(EditError):
        fx.set_all(p, t.id, [{"kind": "blur"}])               # a video effect
    with pytest.raises(EditError):
        fx.add(p, p.video_tracks()[0].id, "echo")             # a video track
    p2 = type(p).from_dict(p.to_dict())
    assert p2.track(t.id).props["fx"][0]["kind"] == "echo"    # saved with the project


def test_the_track_menu_edits_them(qapp, media):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w.analyser.sync = True
    try:
        w.import_media([str(media["bands"])])
        w.append_media("m1")
        tid = w.project.audio_tracks()[0].id
        w.answers["track_fx"] = lambda payload: payload[1] + [fx.new("reverb")]
        w.track_action(tid, "track_fx")
        assert [e["kind"] for e in w.project.track(tid).props["fx"]] == ["reverb"]
        w.undo()
        assert "fx" not in w.project.track(tid).props
        from pr7ve.fx_panel import TrackFxDialog
        d = TrackFxDialog(w, "A1", [fx.new("echo")])         # the real dialog builds and edits its copy
        assert d.effects[0]["kind"] == "echo"
        d.reject()
    finally:
        w.player.stop()
        w.answers["unsaved"] = "discard"
        w.close()
