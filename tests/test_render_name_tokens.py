"""Resolve's render name variables (0.317.0): %{Timeline Name}, %{Project Name}, %{Date} ... in the DELIVER page's
file name, filled in when a job is added; an unknown variable is refused before queueing; several timelines take
their own names."""
import datetime

import pytest

from pr7ve import build, deliver, timelines
from pr7ve.deliver import Settings
from pr7ve.project import Project

NOW = datetime.datetime(2026, 12, 19, 8, 30)


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180, (25, 1), "Holiday")
    p.add_media(media["red"], build.probe(eng, media["red"]))
    p.place("m1", "v1", None, 0, 0, 14)
    timelines.rename(p, p.timeline, "Rough: cut")
    p.start_tc = 25 * 3600
    return p


def test_variables_filled_in(proj):
    name = "%{Project Name}_%{timeline name}_%{Resolution}_%{Frame Rate}_%{Date}_%{Time}_%{Start TC}"
    assert deliver.expand_name(name, proj, NOW) == "Holiday_Rough_ cut_320x180_25_2026-12-19_0830_01-00-00-00"
    assert deliver.expand_name("plain", proj) == "plain"
    assert deliver.expand_name("%{Reel}", proj) == "%{Reel}" and deliver.unknown_tokens("a%{Reel}b") == ["Reel"]


def test_refused_before_queueing(proj, tmp_path):
    s = Settings(name="cut %{Reel}", folder=str(tmp_path), hardware=False)
    assert "%{Reel}" in deliver.problem(s, proj)
    assert deliver.problem(Settings(name="%{Timeline Name}", folder=str(tmp_path), hardware=False), proj) is None


def test_several_timelines_take_their_names(proj, tmp_path):
    first = proj.timeline
    timelines.new(proj, "Trailer")
    proj.place("m1", "v1", None, 0, 0, 9)
    timelines.switch(proj, first)
    ids = [m.id for m in timelines.all_of(proj)]
    jobs, _ = deliver.timeline_jobs(proj, Settings(name="%{Timeline Name} v1", folder=str(tmp_path)), ids)
    assert [j.title for j in jobs] == ["Rough_ cut v1.mp4", "Trailer v1.mp4"]     # no "_<timeline>" added again
    jobs, _ = deliver.timeline_jobs(proj, Settings(name="%{Project Name}", folder=str(tmp_path)), ids)
    assert [j.title for j in jobs] == ["Holiday_Rough_ cut.mp4", "Holiday_Trailer.mp4"]


def test_the_page_names_the_job(qapp, proj, tmp_path):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    said = []
    w.answers["say"] = lambda kind, text: said.append(text)
    try:
        w._load_project(proj)
        page = w.deliver
        page._set(folder=str(tmp_path), name="%{Timeline Name}_%{Resolution}", hardware=False)
        assert page.add_job()
        title = page.queue.jobs[-1].title                                  # the format is whatever the page last used
        assert title.rsplit(".", 1)[0] == "Rough_ cut_320x180"
        assert page.settings.name == "%{Timeline Name}_%{Resolution}"           # the template stays for next time
        page._set(name="x %{Nope}")
        assert not page.add_job() and any("%{Nope}" in t for t in said)
    finally:
        w.close()
