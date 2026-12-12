"""Multicam clips on real media: two "cameras" that started at different times, each with a clap (a beep) at the same
moment. Sync by sound lines the claps up; by In point both start together. On the timeline the clip shows one angle
(picture and sound each their own), switching cuts at the playhead, Flatten puts the shown angle's own clips back, and
the whole thing survives a save; the pool, smart bins and Open in Timeline treat it as a nested clip."""
import pytest

from pr7ve import build, compound, multicam, sample, smartbins
from pr7ve.project import EditError, Project

from conftest import FPS, H, W


@pytest.fixture(scope="module")
def cams(tmp_path_factory):
    d = tmp_path_factory.mktemp("cams")
    a, b = d / "cam_a.mp4", d / "cam_b.mp4"
    sample.write(a, [("#ff0000", 80)], 880, beeps=[(30, 4)])     # red camera, clap at its frame 30
    sample.write(b, [("#0000ff", 80)], 880, beeps=[(10, 4)])     # blue camera started 20 frames later: clap at 10
    return a, b


def project(eng, cams):
    p = Project(W, H, FPS)
    ids = [p.add_media(str(c), build.probe(eng, str(c))).id for c in cams]
    return p, ids


def colour(eng, p, n):
    r, g, b = build.Timeline(eng, p).producer.picture(n).pixel(W // 2, H // 2)[:3]
    return "red" if r > 200 and b < 60 else "blue" if b > 200 and r < 60 else "black" if max(r, g, b) < 30 else (r, g, b)


def test_sync_by_sound_lines_the_claps_up(eng, cams):
    envs = [build.envelope(eng, str(c)) for c in cams]
    assert multicam.offsets_by_sound(envs) == [0, 20]
    p, ids = project(eng, cams)
    m = multicam.make(p, ids, "sound", envelopes=envs)
    assert m.kind == "multicam" and m.name == "Multicam Clip 1" and m.frames == 100
    assert multicam.angles(p, m.id) == ["cam_a.mp4", "cam_b.mp4"]
    starts = [t.clips[0].start for t in compound.tracks_of(p, m.id) if t.kind == "video"]
    assert starts == [0, 20]
    assert m in p.pool_items() and smartbins.kind_of(m) == "multicam"


def test_sync_by_in_point_and_refusals(eng, cams):
    p, ids = project(eng, cams)
    m = multicam.make(p, ids, "in", name="Interview")
    assert m.name == "Interview" and m.frames == 80
    with pytest.raises(EditError):
        multicam.make(p, ids[:1])
    with pytest.raises(EditError):
        multicam.make(p, ids, "sound")                  # nothing read to sync by
    with pytest.raises(EditError):
        multicam.make(p, [ids[0], m.id])                # a multicam clip isn't a camera file


def test_angles_play_and_switch_at_the_playhead(eng, cams):
    p, ids = project(eng, cams)
    m = multicam.make(p, ids, "sound", envelopes=[build.envelope(eng, str(c)) for c in cams])
    v, a = p.place(m.id, "v1", "a1", 0)
    assert colour(eng, p, 40) == "red"                 # angle 1
    v.props["angle"] = 1
    assert colour(eng, p, 40) == "blue"
    assert colour(eng, p, 10) == "black"               # camera 2 hadn't started yet
    assert colour(eng, p, 90) == "blue"                # the angle runs past camera 1's end: the clip's own length
    v.props["angle"] = 0
    changed = multicam.switch(p, v.id, 1, 50)          # cut to angle 2 at frame 50, picture and sound
    assert len(changed) == 2
    vt = p.video_tracks()[0]
    assert [(c.start, multicam.angle_of(c)) for c in vt.clips] == [(0, 0), (50, 1)]
    assert [(c.start, multicam.angle_of(c)) for c in p.audio_tracks()[0].clips] == [(0, 0), (50, 1)]
    assert colour(eng, p, 45) == "red" and colour(eng, p, 55) == "blue"
    multicam.switch(p, vt.clips[0].id, 1, 0, which="video")   # at a clip's start: no cut, picture only
    assert [multicam.angle_of(c) for c in vt.clips] == [1, 1]
    assert [multicam.angle_of(c) for c in p.audio_tracks()[0].clips] == [0, 1]
    with pytest.raises(EditError):
        multicam.switch(p, vt.clips[0].id, 5, 10)
    q = Project.from_dict(p.to_dict())
    assert colour(eng, q, 45) == "blue"


def test_flatten_puts_the_shown_angle_back(eng, cams):
    p, ids = project(eng, cams)
    m = multicam.make(p, ids, "sound", envelopes=[build.envelope(eng, str(c)) for c in cams])
    v, _a = p.place(m.id, "v1", "a1", 0)
    multicam.switch(p, v.id, 1, 50)
    multicam.flatten(p, [c.id for t in p.tracks for c in t.clips])
    vt, at = p.video_tracks()[0], p.audio_tracks()[0]
    assert [(c.media, c.start, c.src_in, c.end) for c in vt.clips] == [(ids[0], 0, 0, 50), (ids[1], 50, 30, 100)]
    assert [(c.media, c.start) for c in at.clips] == [(ids[0], 0), (ids[1], 50)]
    assert colour(eng, p, 45) == "red" and colour(eng, p, 55) == "blue"
    assert m.id in p.media                              # still in the pool


def test_open_inside_keeps_the_angle_names(eng, cams):
    p, ids = project(eng, cams)
    m = multicam.make(p, ids, "in")
    compound.open_inside(p, m.id)
    assert len(p.video_tracks()) == 2
    compound.close(p)
    assert multicam.angles(p, m.id) == ["cam_a.mp4", "cam_b.mp4"]
    with pytest.raises(EditError):
        p.change_speed(p.place(m.id, "v1", "a1", 0)[0].id, 50)
