"""Resolve's Trim Edit mode on real media, checked in the built timeline frame by frame: ripple trim (tail and head,
every unlocked track moving, the limits: the source, what stays on another track, a locked track), roll (sound's cut
with it), slip, slide (touching clips and gaps) and the edit point under a click."""
import pytest
from conftest import band, close_to

from pr7ve import build, trims
from pr7ve.project import EditError, Project

RED, BLUE = (255, 0, 0), (0, 0, 255)


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    for key in ("bands", "red", "blue"):
        p.add_media(media[key], build.probe(eng, media[key]))
    a = p.place("m1", "v1", "a1", 0, 20, 49)            # bands 20-49 at 0-29, sound linked
    r = p.place("m2", "v1", "a1", 30, 10, 39)           # red 10-39 at 30-59, sound linked
    b = p.place("m3", "v1", None, 60, 0, 29)            # blue at 60-89, no sound
    p.ids = {"a": a[0].id, "a_snd": a[1].id, "r": r[0].id, "r_snd": r[1].id, "b": b[0].id}
    return p                                            # m1 bands (100 f), m2 red (60 f), m3 blue (60 f)


def frame(eng, p, n):
    return build.Timeline(eng, p).producer.picture(n).pixel(160, 90)


def clip(p, key):
    return p.find(p.ids[key])[1]


def where(p, key):
    c = clip(p, key)
    return c.start, c.src_in, c.frames


def test_ripple_trim_tail_moves_everything_after(eng, proj):
    other = proj.place("m1", proj.add_track("video").id, None, 70, 0, 9)[0]   # on another track, after the edit: moves too
    assert trims.ripple_trim(proj, proj.ids["a"], "out", 10) == 10
    assert where(proj, "a") == (0, 20, 40) and where(proj, "a_snd") == (0, 20, 40)
    assert where(proj, "r") == (40, 10, 30) and where(proj, "r_snd") == (40, 10, 30)
    assert where(proj, "b") == (70, 0, 30) and proj.find(other.id)[1].start == 80
    assert close_to(frame(eng, proj, 35), band(55))                        # the new frames: 20 + 35
    assert close_to(frame(eng, proj, 45), RED)
    assert trims.ripple_trim(proj, proj.ids["a"], "out", 1000) == 40       # the source ends at frame 99
    assert clip(proj, "a").src_out == 99 and where(proj, "r")[0] == 80


def test_ripple_trim_head_keeps_the_start(eng, proj):
    assert trims.ripple_trim(proj, proj.ids["a"], "in", 5) == 5
    assert where(proj, "a") == (0, 25, 25) and where(proj, "r")[0] == 25 and where(proj, "b")[0] == 55
    assert close_to(frame(eng, proj, 0), band(25))
    assert close_to(frame(eng, proj, 26), RED)
    assert trims.ripple_trim(proj, proj.ids["a"], "in", -100) == -25       # back to the source's first frame
    assert where(proj, "a") == (0, 0, 50) and where(proj, "r")[0] == 50
    assert trims.ripple_trim(proj, proj.ids["a"], "in", 1000) == 49        # one frame left


def test_ripple_trim_stops_at_what_stays_and_skips_locked(proj):
    v2 = proj.add_track("video")
    proj.place("m1", v2.id, None, 20, 0, 19)            # 20-39 on V2, across the edit at 30: stays put
    late = proj.place("m1", v2.id, None, 45, 0, 9)[0]    # 45-54: moves, and can't run into the one at 20-39
    assert trims.ripple_trim(proj, proj.ids["a"], "out", -20) == -5
    assert where(proj, "a") == (0, 20, 25) and proj.find(late.id)[1].start == 40 and where(proj, "r")[0] == 25
    v2.locked = True
    assert trims.ripple_trim(proj, proj.ids["a"], "out", 10) == 10
    assert proj.find(late.id)[1].start == 40 and where(proj, "r")[0] == 35   # the locked track loses sync, as Resolve


def test_roll_moves_the_cut_and_its_sound(eng, proj):
    assert trims.roll(proj, proj.ids["a"], proj.ids["r"], 5) == 5
    assert where(proj, "a") == (0, 20, 35) and where(proj, "a_snd") == (0, 20, 35)
    assert where(proj, "r") == (35, 15, 25) and where(proj, "r_snd") == (35, 15, 25)
    assert where(proj, "b") == (60, 0, 30)                                 # nothing else moves
    assert close_to(frame(eng, proj, 33), band(53)) and close_to(frame(eng, proj, 36), RED)
    assert trims.roll(proj, proj.ids["a"], proj.ids["r"], -100) == -15     # red's source starts at its frame 0
    assert where(proj, "r") == (20, 0, 40)
    with pytest.raises(EditError):
        trims.roll(proj, proj.ids["a"], proj.ids["b"], 1)                  # they don't meet


def test_slip_changes_only_the_source(eng, proj):
    assert trims.slip(proj, proj.ids["a"], 7) == 7
    assert where(proj, "a") == (0, 27, 30) and where(proj, "a_snd") == (0, 27, 30)
    assert close_to(frame(eng, proj, 0), band(27)) and close_to(frame(eng, proj, 29), band(56))
    assert trims.slip(proj, proj.ids["a"], -100) == -27 and where(proj, "a") == (0, 0, 30)
    assert trims.slip(proj, proj.ids["a"], 1000) == 70 and clip(proj, "a").src_out == 99
    proj.media["m3"].still = True
    with pytest.raises(EditError, match="still"):
        trims.slip(proj, proj.ids["b"], 3)


def test_slide_between_touching_clips_and_into_gaps(eng, proj):
    assert trims.slide(proj, proj.ids["r"], 5) == 5
    assert where(proj, "a") == (0, 20, 35)                                 # the clip before grew
    assert where(proj, "r") == (35, 10, 30) and where(proj, "r_snd") == (35, 10, 30)
    assert where(proj, "b") == (65, 5, 25)                                 # the one after gave its head
    assert proj.length == 90                                               # the timeline keeps its length
    assert close_to(frame(eng, proj, 36), RED) and close_to(frame(eng, proj, 34), band(54))
    assert trims.slide(proj, proj.ids["r"], -100) == -5                    # blue's head runs out of source
    assert where(proj, "a") == (0, 20, 30) and where(proj, "r")[0] == 30 and where(proj, "b") == (60, 0, 30)
    # blue has nothing after it: sliding it later grows red's tail (the clip keeps its content), an open end beyond
    assert trims.slide(proj, proj.ids["b"], 10) == 10
    assert where(proj, "b") == (70, 0, 30) and clip(proj, "r").frames == 40
    # with a gap before it, a slide earlier closes the gap first and goes no further
    proj.track("v1").clips.remove(clip(proj, "r"))
    gap = clip(proj, "a").end                                              # bands ends at 30, blue starts at 70
    assert trims.slide(proj, proj.ids["b"], -100) == -(70 - gap)
    assert where(proj, "b")[0] == gap


def test_edit_at(proj):
    left, right = trims.edit_at(proj, "v1", 30)
    assert (left.id, right.id) == (proj.ids["a"], proj.ids["r"])
    assert trims.edit_at(proj, "v1", 90) == (clip(proj, "b"), None)
    assert trims.edit_at(proj, "v1", 15) == (None, None)
