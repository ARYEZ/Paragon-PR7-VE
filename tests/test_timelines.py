"""Several timelines on real media, checked in the built timeline frame by frame: a new project's Timeline 1, New
Timeline and switching (each keeps its clips, markers and playhead; compound clips open in the one left close),
Duplicate (new ids, the original untouched), a timeline edited into another (plays nested; never inside itself, even
through another; cut when it gets shorter), rename / delete rules, saving, projects from before 0.14, Undo and
DELIVER rendering the open timeline."""
import json

import pytest
from conftest import band, close_to

from pr7ve import build, compound, deliver, timelines
from pr7ve.project import EditError, History, Project

RED, BLUE = (255, 0, 0), (0, 0, 255)


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    for key in ("bands", "red", "blue"):
        p.add_media(media[key], build.probe(eng, media[key]))
    p.place("m1", "v1", "a1", 0, 20, 49)                # bands 20-49 at 0-29
    p.markers[5] = {"name": "Start"}
    return p


def frame(eng, p, n):
    return build.Timeline(eng, p).producer.picture(n).pixel(160, 90)


def test_new_project_has_timeline_1(proj):
    tl = timelines.all_of(proj)
    assert [m.name for m in tl] == ["Timeline 1"] and proj.timeline == tl[0].id
    assert tl[0] in proj.pool_items() and tl[0] not in proj.files()
    assert compound.path(proj) == ["Timeline 1"]


def test_new_timeline_and_switching(eng, proj):
    first = proj.timeline
    mid = timelines.new(proj, "Trailer", at=17)
    assert proj.timeline == mid and proj.media[mid].name == "Trailer"
    assert proj.length == 0 and [t.name for t in proj.tracks] == ["V1", "A1"] and proj.markers == {}
    assert proj.media[first].frames == 30                                  # the one left keeps its length
    proj.place("m2", "v1", None, 0, 0, 9)
    assert close_to(frame(eng, proj, 5), RED)
    assert timelines.switch(proj, first, at=3) == 17                       # back where its playhead was
    assert proj.markers == {5: {"name": "Start"}} and close_to(frame(eng, proj, 10), band(30))
    assert timelines.switch(proj, mid) == 3
    assert close_to(frame(eng, proj, 5), RED)
    assert timelines.new(proj) and proj.media[proj.timeline].name == "Timeline 2"   # the next free name


def test_switching_closes_open_compound_clips(eng, proj):
    v, _a = compound.make(proj, [proj.track("v1").clips[0].id])
    compound.open_inside(proj, v.media, at=12)
    other = timelines.new(proj, at=4)                                      # the outer playhead is kept, not 4
    assert not proj.stack
    assert timelines.switch(proj, "t1") == 12 and compound.is_compound(proj, proj.track("v1").clips[0].media)
    compound.open_inside(proj, v.media)
    assert timelines.switch(proj, "t1", at=9) == 0 and not proj.stack      # the open one: only the compound closes
    assert other in proj.compounds


def test_duplicate(eng, proj):
    copy_id = timelines.duplicate(proj, proj.timeline)
    assert proj.media[copy_id].name == "Timeline 1 copy" and proj.media[copy_id].frames == 30
    assert timelines.duplicate(proj, proj.timeline) and \
        [m.name for m in timelines.all_of(proj)] == ["Timeline 1", "Timeline 1 copy", "Timeline 1 copy 2"]
    original = [(c.id, c.link) for t in proj.tracks for c in t.clips]
    timelines.switch(proj, copy_id)
    copied = [(c.id, c.link) for t in proj.tracks for c in t.clips]
    assert len(copied) == 2 and not ({i for i, _l in copied} & {i for i, _l in original})
    assert copied[0][1] == copied[1][1] != original[0][1]                  # linked again, by a new link
    assert close_to(frame(eng, proj, 10), band(30)) and proj.markers == {5: {"name": "Start"}}
    proj.track("v1").clips.clear()
    timelines.switch(proj, "t1")
    assert len(proj.track("v1").clips) == 1                                 # the original is untouched


def test_a_timeline_inside_another(eng, proj):
    trailer = timelines.new(proj, "Trailer")
    proj.place("m2", "v1", None, 0, 0, 19)                                 # red for 20 frames
    proj.place("m3", "v1", None, 20, 0, 19)                                # then blue
    timelines.switch(proj, "t1")
    assert proj.media[trailer].frames == 40
    made = proj.place(trailer, "v1", None, 30)                              # after bands
    assert close_to(frame(eng, proj, 35), RED) and close_to(frame(eng, proj, 55), BLUE)
    with pytest.raises(EditError, match="inside itself"):
        proj.place("t1", "v1", None, 100)
    timelines.switch(proj, trailer)
    with pytest.raises(EditError, match="inside itself"):                  # Timeline 1 holds the trailer
        proj.place("t1", "v1", None, 100)
    proj.track("v1").clips.pop()                                            # blue gone: 20 frames
    timelines.switch(proj, "t1")
    assert proj.find(made[0].id)[1].src_out == 19                           # cut to its new end
    out = compound.decompose(proj, made[0].id)                              # Decompose in Place works on it too
    assert [proj.find(i)[1].media for i in out] == ["m2"]


def test_rename_and_delete(proj):
    second = timelines.new(proj, "Cut 2")
    with pytest.raises(EditError, match="already"):
        timelines.rename(proj, second, "Timeline 1")
    with pytest.raises(EditError, match="name"):
        timelines.rename(proj, second, "  ")
    timelines.rename(proj, second, "Director's cut")
    assert proj.media[second].name == "Director's cut"
    proj.place("t1", "v1", None, 0)
    with pytest.raises(EditError, match="used in Director's cut"):
        timelines.delete(proj, "t1")
    proj.track("v1").clips.clear()
    assert timelines.delete(proj, "t1") is None and "t1" not in proj.media and "t1" not in proj.compounds
    with pytest.raises(EditError, match="one timeline"):
        timelines.delete(proj, second)
    third = timelines.new(proj, "Third", at=8)
    assert timelines.delete(proj, third) == 8 and proj.timeline == second  # the open one: the one before opens


def test_saving_old_projects_and_undo(tmp_path, proj):
    trailer = timelines.new(proj, "Trailer")
    proj.place("m2", "v1", None, 0, 0, 9)
    proj.save(tmp_path / "a.pr7ve")
    back = Project.load(tmp_path / "a.pr7ve")
    assert back.timeline == trailer and back.length == 10
    assert timelines.switch(back, "t1") == 0 and back.length == 30
    old = json.loads((tmp_path / "a.pr7ve").read_text())                    # as 0.13 wrote it
    old["media"] = [m for m in old["media"] if m["kind"] != "timeline"]
    for k in ("timeline",):
        old.pop(k)
    old["compounds"] = {}
    legacy = Project.from_dict(old)
    assert [m.name for m in timelines.all_of(legacy)] == ["Timeline 1"] and legacy.length == 10
    h = History(proj)
    h.before()
    timelines.switch(h.project, "t1")
    h.before()
    timelines.new(h.project)
    h.undo()
    assert h.project.timeline == "t1"
    h.undo()
    assert h.project.timeline == trailer and h.project.length == 10


def test_deliver_renders_the_open_timeline(eng, proj, tmp_path):
    timelines.new(proj, "Short")
    proj.place("m3", "v1", None, 0, 0, 11)                                  # blue, 12 frames
    s = deliver.Settings(name="short", folder=str(tmp_path), hardware=False)
    job = deliver.make_job(proj, s)
    assert job.last == 11
    deliver.render(job)
    assert job.state == "done", job.note
    back = eng.media(tmp_path / "short.mp4")
    assert back.length == 12 and close_to(back.picture(6).pixel(160, 90), BLUE)
