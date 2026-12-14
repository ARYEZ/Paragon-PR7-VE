"""Grade keyframes (0.255.0), Resolve's COLOR page static / dynamic keyframes: a static key changes the grade at once,
a dynamic one dissolves into the next key's grade; the key in force at the playhead is the one the page edits.
Frames read back from the built timeline."""
import pytest
from test_fx_flicker_emboss import eng, one_clip, picture, rgb  # noqa: F401

from pr7ve import build, gradekeys
from pr7ve.project import EditError

DARK = (0.5, 0.5, 0.5)


def mean(p, frame, eng):
    tl = build.Timeline(eng, p)
    v = rgb(tl.producer, frame).mean()
    tl.close()
    return v


def keyed(p, c, dynamic):
    c.props.update(gradekeys.add(c, 0, dynamic=dynamic))
    c.props.update(gradekeys.add(c, 20))
    c.props["gain"] = DARK                       # the key in focus (at 20) is the live grade


def test_static_key_changes_the_grade_at_once(eng, tmp_path):
    p, c = one_clip(eng, picture(tmp_path, grey=True))
    plain = mean(p, 5, eng)
    c.props["gain"] = DARK
    dark = mean(p, 5, eng)
    c.props["gain"] = (1.0, 1.0, 1.0)
    keyed(p, c, dynamic=False)
    assert gradekeys.active(c) and gradekeys.focus(c) == 1
    assert abs(mean(p, 5, eng) - plain) < 2 and abs(mean(p, 19, eng) - plain) < 2
    assert abs(mean(p, 20, eng) - dark) < 2 and abs(mean(p, 40, eng) - dark) < 2


def test_dynamic_key_dissolves_into_the_next(eng, tmp_path):
    p, c = one_clip(eng, picture(tmp_path, grey=True))
    plain = mean(p, 5, eng)
    c.props["gain"] = DARK
    dark = mean(p, 5, eng)
    c.props["gain"] = (1.0, 1.0, 1.0)
    keyed(p, c, dynamic=True)
    assert abs(mean(p, 0, eng) - plain) < 2 and abs(mean(p, 25, eng) - dark) < 2
    mid = mean(p, 10, eng)
    assert abs(mid - (plain + dark) / 2) < 4                    # half way through the dissolve
    assert plain - 2 > mean(p, 5, eng) > mid > mean(p, 15, eng) > dark + 2


def test_focus_follows_the_playhead_without_changing_the_picture(eng, tmp_path):
    p, c = one_clip(eng, picture(tmp_path, grey=True))
    keyed(p, c, dynamic=False)
    before = [mean(p, f, eng) for f in (5, 30)]
    props = gradekeys.follow(c, 5)
    assert props is not None and props["grade_key"] == 0 and tuple(props["gain"]) == (1.0, 1.0, 1.0)
    c.props.update(props)
    assert tuple(c.props["grade_keys"][1]["grade"]["gain"]) == DARK      # the dark grade stored on its key
    assert gradekeys.follow(c, 7) is None
    assert [mean(p, f, eng) for f in (5, 30)] == pytest.approx(before, abs=0.5)
    c.props["gain"] = (1.2, 1.2, 1.2)                          # an edit now lands on key 1 only
    assert mean(p, 30, eng) == pytest.approx(before[1], abs=0.5)


def test_keys_follow_trims_and_removal(eng, tmp_path):
    p, c = one_clip(eng, picture(tmp_path, grey=True))
    keyed(p, c, dynamic=False)
    assert gradekeys.frames(c) == [0, 20]
    c.src_in += 5                                              # trimmed at the head: the keys stay on their frames
    assert gradekeys.frames(c) == [-5, 15] and gradekeys.in_force(c, 0) == 0
    c.src_in -= 5
    assert gradekeys.describe(c, 25) == "KEY 2/2 · STATIC"
    props = gradekeys.remove(c, 20)                            # one key left: no keyframes, that key's grade stays
    assert props["grade_keys"] is None and tuple(props["gain"]) == (1.0, 1.0, 1.0)
    c.props.update(props)
    assert not gradekeys.active(c)
    with pytest.raises(EditError):
        gradekeys.clear(c)
    with pytest.raises(EditError):
        gradekeys.add(c, 999)


def test_lane_alphas():
    class C:
        src_in, frames = 100, 50
        props = {"grade_keys": [{"at": 100, "dynamic": True, "grade": {}}, {"at": 120, "dynamic": False, "grade": {}},
                                {"at": 130, "dynamic": False, "grade": {}}], "grade_key": 0}

        def get(self, k):
            return self.props.get(k)
    import pr7ve.gradekeys as gk
    orig = gk.nodes.grade_props
    gk.nodes.grade_props = lambda c: {}
    try:
        out = gk.lanes(C(), 4)
    finally:
        gk.nodes.grade_props = orig
    assert [a for _g, a in out] == [None, "0=0;4=0;24=1", "0=0;33=0;34=1"]
    assert out[0][0] is None and out[1][0] == {}
