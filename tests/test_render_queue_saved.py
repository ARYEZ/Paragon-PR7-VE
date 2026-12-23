"""The render queue kept with the project (0.409.0, as Resolve keeps each project's render jobs): saving a project
writes its jobs still to render to the data folder, opening it brings them back as waiting jobs (another project's
leave the queue), and a restored job renders the project as it was queued, checked on a real render."""
from conftest import close_to

from test_window import win  # noqa: F401  (the window fixture)

from pr7ve import build, deliver, renderqueue
from pr7ve.project import Project


def queued(win, tmp_path, name):
    (tmp_path / "renders").mkdir(exist_ok=True)
    s = deliver.Settings(name=name, folder=str(tmp_path / "renders"), hardware=False, audio="none")
    win.deliver.queue.add(deliver.make_job(win.project, s))
    return s


def test_jobs_come_back_with_their_project(win, eng, media, tmp_path):  # noqa: F811
    win.answers["unsaved"] = "discard"
    p = Project(320, 180)
    p.add_media(media["red"], build.probe(eng, media["red"]))
    p.place("m1", "v1", None, 0, 0, 24)
    first = tmp_path / "first.pr7ve"
    p.save(first)
    win.open_project(str(first))
    queued(win, tmp_path, "one")
    queued(win, tmp_path, "two")
    win.deliver.queue.jobs[1].state = "done"                     # a rendered job isn't kept
    assert win.save()
    assert renderqueue.file_for(first).exists()
    second = tmp_path / "second.pr7ve"
    Project(320, 180).save(second)
    win.open_project(str(second))
    assert win.deliver.queue.jobs == []                          # first.pr7ve's job left with it
    win.open_project(str(first))
    jobs = win.deliver.queue.jobs
    assert [j.settings.name for j in jobs] == ["one"] and jobs[0].state == "waiting"
    n = win.project.length
    assert jobs[0].first == 0 and jobs[0].last == n - 1
    win.deliver.queue.sync = True
    deliver.render(jobs[0])
    assert jobs[0].state == "done", jobs[0].note
    back = eng.media(tmp_path / "renders" / "one.mp4")
    assert back.length == n and close_to(back.picture(12).pixel(160, 90), (255, 24, 0), 30)


def test_nothing_to_keep_removes_the_file_and_bad_files_are_ignored(tmp_path):
    path = tmp_path / "x.pr7ve"
    s = deliver.Settings(name="a", folder=str(tmp_path))
    job = deliver.Job(s, Project(320, 180).to_dict(), 0, 9)
    assert renderqueue.save(path, [job]).exists()
    assert [j.settings.name for j in renderqueue.load(path)] == ["a"]
    job.state = "done"
    assert renderqueue.save(path, [job]) is None and not renderqueue.file_for(path).exists()
    renderqueue.file_for(path).parent.mkdir(parents=True, exist_ok=True)
    renderqueue.file_for(path).write_text("{not json")
    assert renderqueue.load(path) == []
    assert renderqueue.restore([{"settings": {}}, "x"]) == []
