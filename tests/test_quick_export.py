"""Quick Export (Resolve's File > Quick Export…): a recipe and a file name, then the open timeline renders straight
away through the DELIVER queue (In to Out when both are set). Every render is read back from disk."""
import pytest
from conftest import band, close_to

from pr7ve import build, deliver, timelines
from pr7ve.project import Project


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    p.add_media(media["bands"], build.probe(eng, media["bands"]))
    p.place("m1", "v1", "a1", 0, 20, 49)                 # 30 frames of bands 20..49
    return p


def test_settings_follow_the_recipe(tmp_path):
    s = deliver.quick_settings("PRORES", tmp_path / "cut.mp4")
    assert s.path == tmp_path / "cut.mov" and s.video == "prores" and s.range == "all"
    s = deliver.quick_settings("H.264", tmp_path / "cut", (3, 9))
    assert s.path == tmp_path / "cut.mp4" and s.range == "inout"
    y = deliver.quick_settings("YOUTUBE", tmp_path / "cut.mp4", (3, None))
    assert (y.width, y.height) == (1920, 1080) and y.range == "all"   # one mark alone: the whole timeline
    assert set(deliver.QUICK) == {"H.264", "H.265", "PRORES", "YOUTUBE"}


@pytest.fixture
def win(qapp, proj):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    w.said_list = []
    w.answers["say"] = lambda kind, text: w.said_list.append((kind, text))
    w._load_project(proj)
    w.deliver.queue.sync = True
    yield w
    w.close()


def _done(qapp):
    for _ in range(20):
        qapp.processEvents()


def test_quick_export_renders_the_timeline(qapp, eng, win, tmp_path, monkeypatch):
    monkeypatch.setattr(deliver, "QUICK", {**deliver.QUICK, "H.264": {**deliver.QUICK["H.264"], "hardware": False}})
    asked = []
    win.answers["quick_export"] = lambda payload: asked.append(payload) or \
        {"preset": "H.264", "path": str(tmp_path / "quick.mp4")}
    win.quick_export()
    _done(qapp)
    assert asked[0]["presets"] == ["H.264", "H.265", "PRORES", "YOUTUBE"]
    assert asked[0]["path"].endswith(timelines.current(win.project).name)   # named after the timeline
    out = eng.media(tmp_path / "quick.mp4")
    assert out.length == 30
    assert close_to(out.picture(0).pixel(160, 90), band(20)) and close_to(out.picture(29).pixel(160, 90), band(49))
    assert ("info", f"Quick Export finished: {tmp_path / 'quick.mp4'}") in win.said_list
    job = win.deliver.queue.jobs[-1]
    assert job.quick and job.state == "done"


def test_quick_export_uses_in_and_out(qapp, eng, win, tmp_path, monkeypatch):
    monkeypatch.setattr(deliver, "QUICK", {**deliver.QUICK, "H.264": {**deliver.QUICK["H.264"], "hardware": False}})
    win.marks[0], win.marks[1] = 5, 14
    win.answers["quick_export"] = lambda payload: {"preset": "H.264", "path": str(tmp_path / "part.mp4")}
    win.quick_export()
    _done(qapp)
    out = eng.media(tmp_path / "part.mp4")
    assert out.length == 10 and close_to(out.picture(0).pixel(160, 90), band(25))


def test_quick_export_asks_before_replacing_and_leaves_stopped_jobs(qapp, win, tmp_path):
    (tmp_path / "old.mp4").write_bytes(b"x")
    stopped = deliver.make_job(win.project, deliver.Settings(name="later", folder=str(tmp_path), hardware=False))
    stopped.state = "stopped"
    win.deliver.queue.add(stopped)
    win.answers["quick_export"] = lambda payload: {"preset": "H.264", "path": str(tmp_path / "old.mp4")}
    win.answers["replace_render"] = "keep"
    win.quick_export()
    _done(qapp)
    assert (tmp_path / "old.mp4").read_bytes() == b"x"          # kept: nothing queued
    assert [j.state for j in win.deliver.queue.jobs] == ["stopped"]
    win.answers["quick_export"] = lambda payload: None           # Cancel
    win.quick_export()
    assert len(win.deliver.queue.jobs) == 1


def test_quick_export_refuses_an_empty_timeline(qapp, win, tmp_path):
    timelines.new(win.project, "Empty")
    win._rebuild()
    win.answers["quick_export"] = lambda payload: {"preset": "H.264", "path": str(tmp_path / "e.mp4")}
    win.quick_export()
    assert win.said_list and win.said_list[-1][0] == "warning" and not win.deliver.queue.jobs
