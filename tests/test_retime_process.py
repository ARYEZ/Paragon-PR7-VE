"""Retime Process: Frame Blend mixes the two source frames a slow-motion frame lands between (retime.py, build.py's
`blended`), checked on real frames of a steep grey ramp against the source frames themselves (the encoder moves
each grey a little, so expectations are mixes of what the source really shows)."""

import pytest

from pr7ve import build, retime, sample, speed
from pr7ve.project import Project


@pytest.fixture(scope="module")
def ramp(tmp_path_factory):
    path = tmp_path_factory.mktemp("retime") / "ramp.mp4"
    sample.write(path, [("#%02x%02x%02x" % ((20 + 8 * k,) * 3), 1) for k in range(25)], 440)
    return path


def project(eng, ramp, pct, process):
    p = Project(320, 180)
    m = p.add_media(ramp, build.probe(eng, ramp))
    v, _a = p.place(m.id, "v1", "a1", 0)
    p.change_speed(v.id, pct, False, ripple=True)
    v = p.find(v.id)[1]
    v.props["retime_process"] = process
    return p, v


def grey(tl, n):
    return tl.producer.picture(n).pixel(160, 90)[1]


def source_greys(eng, ramp):
    src = eng.media(str(ramp))
    try:
        return [src.picture(k).pixel(160, 90)[1] for k in range(25)]
    finally:
        src.close()


def mixed(g, s):
    i = min(len(g) - 1, int(s + 1e-6))
    a = s - i
    return g[i] if i >= len(g) - 1 else g[i] * (1 - a) + g[i + 1] * a


def test_plan_and_keys():
    class C:
        props = {"retime": ((0, 25.0, 0.0),)}

        def get(self, k, d=None):
            return self.props.get(k, d)
    c = C()
    p = retime.plan(c, 0, 8, 99)
    assert [x[0] for x in p] == [0, 0, 0, 0, 1, 1, 1, 1, 2]
    assert [x[2] for x in p] == [0, 0.25, 0.5, 0.75, 0, 0.25, 0.5, 0.75, 0]
    assert retime.runs([0, 0, 1, 2, 2, 3]) == [(0, 0), (0, 2), (2, 3)]
    assert retime.alpha_keys([0, 0.25, 0.5, 0.75, 0]) == "0=0;3=0.75;4=0"
    assert retime.plan(c, 396, 396, 99)[0] == (99, 99, 0.0)       # the last frame has nothing above it
    assert not retime.blends(c, "video")                            # Nearest unless asked
    c.props["retime_process"] = "blend"
    assert retime.blends(c, "video") and not retime.blends(c, "audio") and not retime.blends(c, "video", True)


def test_frame_blend_dissolves_slow_motion(eng, ramp):
    g = source_greys(eng, ramp)
    p, v = project(eng, ramp, 25.0, "blend")
    tl = build.Timeline(eng, p)
    got = [grey(tl, n) for n in range(40, 49)]                      # source frames 10.0 .. 12.0 in quarters
    want = [mixed(g, 10 + k / 4) for k in range(9)]
    assert all(abs(a - b) <= 2 for a, b in zip(got, want)), (got, want)
    assert len(set(got)) >= 7                                       # a new grey every frame, no stutter


def test_nearest_repeats_frames(eng, ramp):
    p, v = project(eng, ramp, 25.0, "")
    tl = build.Timeline(eng, p)
    got = [grey(tl, n) for n in range(40, 48)]
    assert len(set(got)) <= 3                                       # each source frame shown four times


def test_frame_blend_backwards_and_speed_up(eng, ramp):
    g = source_greys(eng, ramp)
    p, v = project(eng, ramp, 50.0, "blend")
    p.retime(v.id, "reverse", 0, ripple=True)
    v = p.find(v.id)[1]
    tl = build.Timeline(eng, p)
    for n in (10, 11, 12):
        s = speed.source_at(v, n)
        assert abs(grey(tl, n) - mixed(g, s)) <= 2, (n, s)
    assert grey(tl, 10) > grey(tl, 11) > grey(tl, 12)               # backwards: darker each frame
    p, v = project(eng, ramp, 200.0, "blend")                       # whole frames: nothing to blend
    tl = build.Timeline(eng, p)
    assert abs(grey(tl, 5) - g[10]) <= 2


def test_window_retime_process(qapp, media):
    """The inspector's RETIME PROCESS: on the picture of the link only, one Undo step, frames really blended, and a
    sound clip alone is refused with a reason; Paste Attributes carries it."""
    from pr7ve import edits
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    try:
        w.import_media([str(media["bands"])])
        w.append_media("m1")                                        # bands: a new colour every 10 frames
        v = w.project.video_tracks()[0].clips[0]
        a = w.project.find(w.project.linked([v.id])[-1])[1]
        w.tl.selected = {v.id}
        w._selection_changed()
        w.edit(lambda p: p.change_speed(v.id, 10.0, False), "Change clip speed")
        panel = w.inspector.speed
        assert panel.process_box.currentData() == ""
        nearest = w.timeline.producer.picture(95, 320, 180).pixel(160, 90)   # source 9.5: band 0 still
        i = panel.process_box.findData("blend")
        panel.process_box.activated.emit(i)
        assert w.project.find(v.id)[1].get("retime_process") == "blend"
        assert not w.project.find(a.id)[1].get("retime_process")
        assert panel.process_box.currentData() == "blend"
        blended = w.timeline.producer.picture(95, 320, 180).pixel(160, 90)   # half band 0, half band 1
        assert blended != nearest
        w.undo()
        assert not w.project.find(v.id)[1].get("retime_process")
        w.tl.selected = {a.id}
        w._selection_changed()
        w.set_retime_process("blend")                               # the sound's picture gets it
        assert w.project.find(v.id)[1].get("retime_process") == "blend"
        assert not w.project.find(a.id)[1].get("retime_process")
        assert edits.GROUPS["retime_process"][2] == ("retime_process",)
    finally:
        w.player.stop()
        w.answers["unsaved"] = "discard"
        w.close()
