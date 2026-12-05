"""Speed (speed.py, Project.retime / change_speed, build.py's timewarp): the retime map's arithmetic, the edits that
keep working on a retimed clip (blade, trim, glue, save), and the timeline built on a real clip whose every frame is a
different grey (ramp.mp4: source frame k is grey 20 + 2k, with a 440 Hz tone), so each picture says which source frame
it is. H.264 may round a grey by one step: frames are checked to within 1."""
import array

import numpy as np
import pytest

from pr7ve import build, sample, speed
from pr7ve.project import Clip, EditError, Project


@pytest.fixture(scope="session")
def ramp(tmp_path_factory):
    path = tmp_path_factory.mktemp("speed") / "ramp.mp4"
    sample.write(path, [("#%02x%02x%02x" % ((20 + 2 * k,) * 3), 1) for k in range(100)], 440)
    return path


@pytest.fixture
def proj(eng, ramp, media):
    p = Project(320, 180)
    p.add_media(ramp, build.probe(eng, ramp))               # m1: 100 frames
    p.add_media(media["red"], build.probe(eng, media["red"]))  # m2: 60 red frames
    return p


def src(producer, n):
    """Which ramp frame timeline frame n shows."""
    return round((producer.picture(n).pixel(160, 90)[1] - 20) / 2)


def near(got, want, tol=1):
    return abs(got - want) <= tol


def hz(producer, frames):
    x = np.concatenate([np.frombuffer(producer.sound(n).s16, "<i2").reshape(-1, 2)[:, 0].astype(float) for n in frames])
    spectrum = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    return float(np.fft.rfftfreq(len(x), 1 / 48000)[spectrum.argmax()])


def peak(sound):
    return max((abs(v) for v in array.array("h", sound.s16)), default=0)


def clip(n=100, src_in=0):
    return Clip("c1", "m1", 0, src_in, src_in + n - 1)


# ------------------------------------------------------------------------------------------------- the map itself
def test_identity_and_whole_clip_speed():
    c = clip()
    assert not speed.retimed(c) and speed.source_at(c, 37) == 37 and speed.total(c, 100) == 100
    grew = speed.set_clip(c, 50, False, 100)               # the same footage at half speed: twice as long
    assert grew == 99 and (c.src_in, c.src_out) == (0, 198)
    assert speed.source_at(c, 198) == 99 and speed.total(c, 100) == 199
    assert speed.set_clip(c, 200, False, 100) == -149       # 200 %: half as long as at 100 %
    assert c.frames == 50 and speed.source_at(c, c.src_out) == 98
    speed.set_clip(c, 100, True, 100)                       # reversed: the last frame first
    assert speed.source_at(c, c.src_in) == pytest.approx(98) and speed.source_at(c, c.src_out) == 0
    speed.set_clip(c, 100, False, 100)
    assert not speed.retimed(c) and (c.src_in, c.src_out) == (0, 98)
    with pytest.raises(ValueError):
        speed.set_clip(c, 5000, False, 100)


def test_segments_points_reverse_and_freeze():
    c = clip()
    assert speed.add_point(c, 30) and speed.add_point(c, 60)
    assert not speed.add_point(c, 30) and not speed.add_point(c, 0)
    assert speed.points(c) == [30, 60] and speed.speed_at(c, 40) == 100     # a point alone changes nothing
    assert speed.set_segment(c, 40, 50) == 30              # 30 frames of footage at 50 %: 60 frames
    assert speed.clip_segments(c) == [(0, 30, 100), (30, 60, 50), (90, 40, 100)]
    assert speed.source_at(c, 89) == pytest.approx(59.5) and speed.source_at(c, 90) == 60
    assert speed.set_segment(c, 100, 200) == -20           # the last 40 frames at 200 %
    assert c.frames == 110 and speed.source_at(c, 109) == 98
    assert speed.reverse_segment(c, 40) == 0               # same length, the footage backwards
    assert speed.speed_at(c, 40) == -50
    assert speed.source_at(c, 30) == pytest.approx(59.5) and speed.source_at(c, 89) == 30
    assert speed.set_segment(c, 40, 100) == -30            # stays reversed at its new speed
    assert speed.speed_at(c, 40) == -100 and speed.source_at(c, 59) == pytest.approx(30.5)
    speed.freeze_segment(c, 0)                             # holds frame 0, then carries on where it did
    assert speed.source_at(c, 29) == 0 and speed.source_at(c, 30) == pytest.approx(59.5)
    assert speed.set_segment(c, 0, 50) == 0                # a freeze given a speed keeps its length
    assert speed.clip_segments(c)[0] == (0, 30, 50)
    assert speed.label(-50) == "-50 %" and speed.label(0) == "FREEZE" and speed.label(150) == "150 %"


def test_remove_and_move_points():
    c = clip()
    speed.add_point(c, 50)
    speed.set_segment(c, 60, 200)                          # 0..49 at 100 %, then 25 frames at 200 %
    assert c.frames == 75
    assert speed.move_point(c, 50, 40) == 40               # the 100 % part ends sooner, the 200 % part starts at 40
    assert c.frames == 75 and speed.source_at(c, 40) == 40 and speed.source_at(c, 74) == pytest.approx(108)
    assert speed.move_point(c, 40, 500) == 74              # never past the clip's last frame
    speed.move_point(c, 74, 50)
    assert speed.remove_point(c, 50) == 25                 # the 200 % part plays at 100 %
    assert not speed.retimed(c) and c.frames == 100


# ------------------------------------------------------------------------------------------------- the project
def test_project_retime_ripples_linked_and_undo(eng, proj, tmp_path):
    v, a = proj.place("m1", "v1", "a1", 0)
    nv, na = proj.place("m2", "v1", "a1", 100)
    assert proj.retime(v.id, "segment", 10, 50) == 99      # whole clip (no points) at 50 %
    for c in (v, a):
        assert c.frames == 199 and speed.speed_at(c, 0) == 50
    assert nv.start == na.start == 199                     # Ripple Sequence: the next clips moved with the end
    assert proj.retime(v.id, "add_point", 100) == 0
    assert speed.points(a) == [100]
    grew = proj.retime(v.id, "segment", 150, 100, ripple=False)          # shorter: a gap is left
    assert grew == -49 and v.frames == 150 and nv.start == 199            # (99 frames at 50 % = 49.5 at 100 %)
    assert proj.retime(v.id, "segment", 120, 25, ripple=False) == 49      # longer: only up to the next clip
    assert v.end == 199 and speed.speed_at(v, 120) == 25
    proj.save(tmp_path / "x.pr7ve")
    p2 = Project.load(tmp_path / "x.pr7ve")
    assert p2.find(v.id)[1].props["retime"] == v.props["retime"] and p2.find(v.id)[1].frames == v.frames
    title = proj.add_title("text", "v1", 400)
    with pytest.raises(EditError):
        proj.retime(title.id, "segment", 400, 50)


def test_edits_on_a_retimed_clip(eng, proj):
    v, a = proj.place("m1", "v1", "a1", 0, 0, 49)
    proj.change_speed(v.id, 50)                            # source 0..49 over 99 frames
    assert v.frames == 99 and proj.span(v) == 199
    assert proj.trim(v.id, "out", 500) == 100              # its handles are retimed frames too
    assert speed.source_at(v, v.src_out) == 99
    right = proj.blade(60)
    r = proj.find(right[0])[1]
    assert speed.source_at(r, r.src_in) == speed.source_at(v, 60) == 30
    assert proj.glue(v.id) == 1 and v.frames == 199
    proj.change_speed(v.id, 0, freeze_frame=40)            # Freeze Frame: frame 20 for the clip's length
    assert v.frames == 199 and speed.source_at(v, 0) == speed.source_at(v, 198) == 20


# ------------------------------------------------------------------------------------------------- built and played
def test_speeds_play_the_right_frames(eng, proj):
    v, _a = proj.place("m1", "v1", "a1", 0)
    proj.change_speed(v.id, 50)
    tl = build.Timeline(eng, proj).producer
    assert tl.length == 199
    for n in (0, 1, 51, 120, 197, 198):                    # 198 = source 99: the end, never past it
        assert near(src(tl, n), n // 2), n
    proj.change_speed(v.id, 200)
    tl = build.Timeline(eng, proj).producer
    assert tl.length == 50
    for n in (0, 13, 49):
        assert near(src(tl, n), 2 * n), n
    proj.change_speed(v.id, 100, reverse=True)
    tl = build.Timeline(eng, proj).producer
    for n in (0, 40, 98):
        assert near(src(tl, n), 98 - n), n


def test_segments_reverse_and_freeze_played(eng, proj):
    v, a = proj.place("m1", "v1", "a1", 0)
    proj.retime(v.id, "add_point", 20)
    proj.retime(v.id, "add_point", 40)
    proj.retime(v.id, "add_point", 60)
    proj.retime(v.id, "segment", 25, 50)                   # 20..39 -> 40 frames at 50 %
    proj.retime(v.id, "freeze", 70)                        # source 40..59 -> 40 held for 20 frames
    proj.retime(v.id, "reverse", 90)                       # source 60..99 backwards
    tl = build.Timeline(eng, proj).producer
    assert tl.length == 120
    want = {0: 0, 19: 19, 20: 20, 41: 30, 59: 39, 60: 40, 79: 40, 80: 99, 100: 79, 119: 60}
    for n, k in want.items():
        assert near(src(tl, n), k), (n, src(tl, n), k)
    assert peak(tl.sound(70)) == 0 and peak(tl.sound(10)) > 3000           # the freeze is silent


def test_pitch_correction(eng, proj):
    v, a = proj.place("m1", "v1", "a1", 0)
    proj.change_speed(v.id, 200, pitch=False)
    tl = build.Timeline(eng, proj).producer
    assert hz(tl, range(10, 20)) == pytest.approx(880, abs=15)               # twice as fast, an octave up
    proj.change_speed(v.id, 200, pitch=True)
    tl = build.Timeline(eng, proj).producer
    assert hz(tl, range(10, 20)) == pytest.approx(440, abs=15)               # rubberband keeps the pitch


def test_dissolve_into_a_retimed_clip_uses_retimed_handles(eng, proj):
    proj.place("m2", "v1", None, 0, 0, 29)
    v, = proj.place("m1", "v1", None, 30, 20, 79)
    proj.change_speed(v.id, 50)                            # source 20..79 as retimed 40..159
    assert proj.set_dissolve(v.id, 20) == 20               # handles: retimed frames before 40
    tl = build.Timeline(eng, proj).producer
    assert near(src(tl, 60), 35)                           # 30 frames in at 50 %: source 20 + 15
