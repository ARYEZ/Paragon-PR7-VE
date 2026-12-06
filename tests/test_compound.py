"""Compound clips on real media, checked in the built timeline frame by frame and in real renders: New Compound Clip
(picture and sound unchanged, gaps kept, what's refused), edits on the compound clip (trim, blade), Decompose in Place
(cut to what the timeline shows, new ids), opening one and closing it (its length follows the inside; clips of it that
run past the end are cut), saving and Undo with it open, compound clips inside compound clips, a compound clip inside
itself, speed refused, and DELIVER rendering the whole timeline while one is open."""
import pytest
from conftest import band, close_to

from pr7ve import build, compound, deliver, subtitles
from pr7ve.project import EditError, History, Project

RED, BLUE = (255, 0, 0), (0, 0, 255)


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    for key in ("bands", "red", "blue"):
        p.add_media(media[key], build.probe(eng, media[key]))
    a = p.place("m1", "v1", "a1", 0, 20, 49)            # bands 20-49 at 0-29, sound linked
    r = p.place("m2", "v1", "a1", 30, 10, 39)           # red 10-39 at 30-59, sound linked
    b = p.place("m3", "v1", None, 70, 0, 19)            # blue at 70-89 (after a gap), no sound
    p.ids = {"a": a[0].id, "r": r[0].id, "b": b[0].id}
    return p


def frame(eng, p, n):
    return build.Timeline(eng, p).producer.picture(n).pixel(160, 90)


def peak(eng, p, n):
    s = build.Timeline(eng, p).producer.sound(n)
    import array
    return max(abs(x) for x in array.array("h", s.s16))


def test_new_compound_clip_plays_the_same(eng, proj):
    before = [frame(eng, proj, n) for n in (0, 15, 29, 30, 59, 65, 80)]
    loud = peak(eng, proj, 45)
    made = compound.make(proj, [proj.ids["a"], proj.ids["r"], proj.ids["b"]])
    v, a = made
    m = proj.media[v.media]
    assert (m.kind, m.name, m.frames, m.video, m.audio) == ("compound", "Compound Clip 1", 90, True, True)
    assert v.link == a.link and v.link is not None
    assert [(c.start, c.src_in, c.src_out) for c in proj.track("v1").clips] == [(0, 0, 89)]
    assert proj.track("a1").clips == [a]
    inner = compound.tracks_of(proj, m.id)
    assert [t.name for t in inner] == ["V1", "A1"] and len(inner[0].clips) == 3     # bands, red, blue: the gap kept
    after = [frame(eng, proj, n) for n in (0, 15, 29, 30, 59, 65, 80)]
    for x, y in zip(before, after):
        assert close_to(x, y), (before, after)
    assert close_to(after[5], (0, 0, 0)) and close_to(after[6], BLUE)
    assert abs(peak(eng, proj, 45) - loud) < loud * 0.1                              # the sound comes through
    assert m in proj.pool_items() and m not in proj.files()
    second = compound.make(proj, [v.id])                                            # a compound clip of one: named on
    assert proj.media[second[0].media].name == "Compound Clip 2"


def test_what_new_compound_clip_refuses(proj):
    with pytest.raises(EditError, match="sits between"):
        compound.make(proj, [proj.ids["a"]] + [proj.place("m3", "v1", None, 100, 0, 9)[0].id])   # red, blue between
    t = subtitles.add_track(proj)
    cap = subtitles.add(proj, t.id, 0, 10, "Hi")
    with pytest.raises(EditError, match="captions"):
        compound.make(proj, [proj.ids["a"], cap.id])
    proj.track("v1").locked = True
    with pytest.raises(EditError, match="locked"):
        compound.make(proj, [proj.ids["a"]])
    with pytest.raises(EditError, match="choose"):
        compound.make(proj, [])


def test_a_transition_from_outside_doesnt_go_in(proj):
    proj.find(proj.ids["r"])[1].dissolve = 10                                       # bands -> red, a dissolve
    v, _a = compound.make(proj, [proj.ids["r"]])
    inner = compound.tracks_of(proj, v.media)
    assert inner[0].clips[0].dissolve == 0


def test_edits_on_a_compound_clip(eng, proj):
    v, _a = compound.make(proj, [proj.ids["a"], proj.ids["r"]])                     # 0-59
    proj.trim(v.id, "in", 5)                                                         # starts 5 frames into it
    assert close_to(frame(eng, proj, 5), band(25))
    proj.blade(30, {"v1", "a1"})
    left, right = proj.track("v1").clips[:2]
    assert (left.src_in, left.src_out, right.src_in) == (5, 29, 30)
    assert close_to(frame(eng, proj, 31), RED)
    proj.set_props([right.id], zoom=2.0)                                            # its own transform, as any clip
    assert proj.find(right.id)[1].get("zoom") == 2.0
    with pytest.raises(EditError, match="speed"):
        proj.change_speed(v.id, 50)


def test_decompose_in_place(eng, proj):
    v, _a = compound.make(proj, [proj.ids["a"], proj.ids["r"]])
    proj.move([v.id], 100)                                                           # now at 100-159
    proj.trim(v.id, "in", 10)                                                        # shows its frames 10-59
    proj.trim(v.id, "out", -10)                                                      # ... 10-49
    out = compound.decompose(proj, v.id)
    clips = sorted((c for c in proj.track("v1").clips if c.start >= 100), key=lambda c: c.start)
    assert [(c.start, c.end, c.src_in, c.media) for c in clips] == [(110, 130, 30, "m1"), (130, 150, 10, "m2")]
    assert {c.id for c in clips} <= set(out) and not ({proj.ids["a"], proj.ids["r"]} & set(out))   # new ids
    snd = sorted((c for c in proj.track("a1").clips if c.start >= 100), key=lambda c: c.start)
    assert [(c.start, c.end) for c in snd] == [(110, 130), (130, 150)]
    assert snd[0].link == clips[0].link and snd[0].link != clips[1].link            # each pair still linked
    assert not any(compound.is_compound(proj, c.media) for t in proj.tracks for c in t.clips)
    assert close_to(frame(eng, proj, 112), band(32)) and close_to(frame(eng, proj, 140), RED)
    with pytest.raises(EditError):
        compound.decompose(proj, clips[0].id)


def test_decompose_onto_higher_tracks(proj):
    v2 = proj.add_track("video")
    proj.place("m3", v2.id, None, 0, 0, 9)                                          # blue over bands on V2
    v, _a = compound.make(proj, [proj.ids["a"]] + [c.id for c in v2.clips])
    assert [t.name for t in compound.tracks_of(proj, v.media)] == ["V1", "V2", "A1"]
    proj.move([v.id], 0, 1)                                                          # the compound clip up onto V2
    compound.decompose(proj, v.id)
    names = [t.name for t in proj.video_tracks()]
    assert names == ["V1", "V2", "V3"]                                               # V3 made for the inner V2
    assert proj.track(v2.id).clips[0].media == "m1" and proj.video_tracks()[2].clips[0].media == "m3"


def test_open_close_follows_the_inside(eng, proj):
    v, _a = compound.make(proj, [proj.ids["a"], proj.ids["r"]])                     # 60 frames
    mid = v.media
    compound.open_inside(proj, mid, at=42)
    assert compound.path(proj) == ["Timeline 1", "Compound Clip 1"]
    assert proj.length == 60 and [t.name for t in proj.tracks] == ["V1", "A1"]
    assert close_to(frame(eng, proj, 45), RED)                                       # the viewer plays the inside
    red = proj.track("v1").clips[1]
    proj.move([red.id], 10)                                                          # 70 frames now
    saved = Project.from_dict(proj.to_dict())                                        # saved while open
    assert saved.stack[0]["media"] == mid and saved.length == 70
    assert compound.close(proj) == 42
    assert proj.media[mid].frames == 70 and proj.find(v.id)[1].frames == 60          # the clip keeps its 60 frames
    assert close_to(frame(eng, proj, 35), (0, 0, 0))                                 # the gap made inside
    assert close_to(frame(eng, proj, 45), RED)
    proj.trim(v.id, "out", 10)                                                       # the new frames can be shown
    assert proj.find(v.id)[1].frames == 70
    compound.open_inside(proj, mid)
    proj.track("v1").clips.pop()                                                     # red gone: 30 frames left
    proj.track("a1").clips.pop()
    compound.close(proj)
    assert proj.media[mid].frames == 30 and proj.find(v.id)[1].src_out == 29         # cut to its new end
    assert compound.close(proj) is None


def test_undo_with_a_compound_open(proj):
    h = History(proj)
    h.before()
    v, _a = compound.make(h.project, [proj.ids["a"]])
    h.before()
    compound.open_inside(h.project, v.media)
    h.before()
    h.project.track("v1").clips[0].start = 5
    assert h.undo() is not None and h.project.stack and h.project.track("v1").clips[0].start == 0
    h.undo()
    assert not h.project.stack and compound.is_compound(h.project, v.media)
    h.undo()
    assert v.media not in h.project.media and h.project.find(proj.ids["a"])


def test_compound_inside_compound_and_loops(eng, proj):
    inner_v, _a = compound.make(proj, [proj.ids["r"]])                               # red 30-59
    outer_v, _a = compound.make(proj, [proj.ids["a"], inner_v.id])                    # bands + the red compound
    assert compound.contains(proj, outer_v.media, inner_v.media)
    assert close_to(frame(eng, proj, 10), band(30)) and close_to(frame(eng, proj, 45), RED)
    compound.open_inside(proj, outer_v.media)
    compound.open_inside(proj, proj.track("v1").clips[1].media)
    assert compound.path(proj) == ["Timeline 1", "Compound Clip 2", "Compound Clip 1"]
    for mid in (inner_v.media, outer_v.media):
        with pytest.raises(EditError, match="inside itself"):
            proj.place(mid, "v1", None, 100)
    compound.close(proj)
    compound.close(proj)
    # a file from an older or a damaged project that holds itself: black, and said
    proj.compounds[inner_v.media]["tracks"][0]["clips"][0]["media"] = inner_v.media
    tl = build.Timeline(eng, proj)
    assert close_to(tl.producer.picture(45).pixel(160, 90), (0, 0, 0))
    assert any("holds itself" in x for x in tl.problems)
    tl.close()


def test_deliver_renders_the_whole_timeline_while_one_is_open(eng, proj, tmp_path):
    v, _a = compound.make(proj, [proj.ids["r"]])
    compound.open_inside(proj, v.media)
    s = deliver.Settings(name="film", folder=str(tmp_path), hardware=False)
    assert deliver.problem(s, proj) is None
    job = deliver.make_job(proj, s)
    assert job.last == 89                                                            # the timeline, not red's 30
    deliver.render(job)
    assert job.state == "done", job.note
    back = eng.media(tmp_path / "film.mp4")
    assert back.length == 90
    assert close_to(back.picture(10).pixel(160, 90), band(30)) and close_to(back.picture(45).pixel(160, 90), RED)
    assert close_to(back.picture(80).pixel(160, 90), BLUE)
    assert proj.stack                                                                # the editor stays inside
