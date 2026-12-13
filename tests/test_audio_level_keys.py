"""Resolve's audio level keys (Ctrl+Alt+= / Ctrl+Alt+-, with Shift 3 dB): the chosen clips' sound, measured played."""
import pytest

from test_audio import media_id, peak_db, proj, tones  # noqa: F401  (fixtures)
from test_clip_state_window import key, win  # noqa: F401

from pr7ve import edits
from pr7ve.project import EditError


def test_level_changes_what_plays(eng, proj):
    c = proj.place(media_id(proj, "1k"), None, "a1", 0)
    cid = c[0].id if isinstance(c, list) else c.id
    assert edits.change_level(proj, [cid], 3) == 1
    assert peak_db(eng, proj, 10) == pytest.approx(-9, abs=0.1)
    edits.change_level(proj, [cid], -1)
    edits.change_level(proj, [cid], -1)
    assert peak_db(eng, proj, 10) == pytest.approx(-11, abs=0.1)
    edits.change_level(proj, [cid], 100)
    assert proj.find(cid)[1].get("volume") == edits.LEVEL_MAX           # clamped to the inspector's range
    proj.find(cid)[1].props.update(points=((0, -6.0), (50, 0.0)))
    edits.change_level(proj, [cid], -2)
    assert proj.find(cid)[1].props["points"] == ((0, -8.0), (50, -2.0))  # every point moves
    proj.track("a1").locked = True
    with pytest.raises(EditError):
        edits.change_level(proj, [cid], 1)


def test_keys_in_the_window_follow_the_link(win):
    win.append_media("m1")                                    # bands: picture + linked 440 Hz sound
    v, a = win.project.track("v1").clips[0], win.project.track("a1").clips[0]
    win.tl.linked = False
    win.tl.selected = {v.id}                                  # only the picture chosen: its sound still changes
    key(win, "Ctrl+Alt+=")
    assert win.project.find(a.id)[1].get("volume") == 1.0
    key(win, "Ctrl+Alt+Shift+-")
    assert win.project.find(a.id)[1].get("volume") == -2.0
    win.acts["undo"].trigger()
    assert win.project.find(a.id)[1].get("volume") == 1.0
    win.tl.selected = set()
    key(win, "Ctrl+Alt+-")
    assert win.said and "Choose" in win.said[-1][1]
    win.append_media("m3")                                    # blue.mp4 has no sound
    blue = win.project.track("v1").clips[-1]
    win.tl.selected = {blue.id}
    key(win, "Ctrl+Alt+-")
    assert "sound" in win.said[-1][1]
