"""DELIVER with several timelines (Resolve's render queue holding more than one timeline): a job per chosen timeline,
each rendered whole from its own copy of the project and read back from disk; names, empty timelines left out, the
open timeline untouched; the DELIVER page's ADD TIMELINES…"""
import pytest
from conftest import band, close_to

from pr7ve import build, deliver, timelines
from pr7ve.deliver import Settings
from pr7ve.project import Project


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    for key in ("bands", "red"):
        p.add_media(media[key], build.probe(eng, media[key]))
    p.place("m1", "v1", "a1", 0, 20, 49)                 # Timeline 1: bands 20..49 (30 frames)
    first = p.timeline
    timelines.new(p, "Red cut")
    p.place("m2", "v1", None, 0, 0, 14)                  # Red cut: 15 red frames
    timelines.new(p, "Nothing yet")                     # an empty one
    timelines.switch(p, first)
    return p


def test_a_file_per_timeline(eng, proj, tmp_path):
    ids = [m.id for m in timelines.all_of(proj)]
    before = proj.to_dict()
    s = Settings(name="cut", folder=str(tmp_path), hardware=False, range="inout")
    jobs, empty = deliver.timeline_jobs(proj, s, ids)
    assert proj.to_dict() == before                      # the open timeline isn't touched
    assert [j.title for j in jobs] == ["cut_Timeline 1.mp4", "cut_Red cut.mp4"] and empty == ["Nothing yet"]
    assert all(j.settings.range == "all" for j in jobs)  # each timeline whole
    for j in jobs:
        deliver.render(j)
        assert j.state == "done", j.note
    a = eng.media(tmp_path / "cut_Timeline 1.mp4")
    assert a.length == 30 and close_to(a.picture(0).pixel(160, 90), band(20))
    assert close_to(a.picture(29).pixel(160, 90), band(49))
    r = eng.media(tmp_path / "cut_Red cut.mp4")
    assert r.length == 15
    px = r.picture(7).pixel(160, 90)
    assert px[0] > 200 and px[1] < 60
    again, _ = deliver.timeline_jobs(proj, s, ids[:1])   # the file exists now: the next free name
    assert again[0].title == "cut_Timeline 1_2.mp4"


def test_the_page_adds_the_chosen_timelines(qapp, proj, tmp_path):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    said = []
    w.answers["say"] = lambda kind, text: said.append(text)
    try:
        w._load_project(proj)
        page = w.deliver
        page._set(folder=str(tmp_path))
        seen = []

        def choose(listing):
            seen.extend(listing)
            return [mid for mid, name, frames, is_open in listing if name == "Red cut"]
        w.answers["render_timelines"] = choose
        assert page.add_timelines() == 1
        assert [(n, f, o) for _m, n, f, o in seen] == [("Timeline 1", 30, True), ("Red cut", 15, False),
                                                      ("Nothing yet", 1, False)]
        assert page.queue.jobs[-1].title == "Untitled_Red cut.mp4"
        w.answers["render_timelines"] = lambda listing: [m for m, *_ in listing]
        assert page.add_timelines() == 2 and any("Nothing yet" in t for t in said)
        w.answers["render_timelines"] = []
        assert page.add_timelines() == 0
    finally:
        w.close()
