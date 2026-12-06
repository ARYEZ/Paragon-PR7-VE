"""Markers: fields and old projects, add / update / move / delete / clear, jumping, the marker over a frame, Undo
through History, saving, YouTube chapters (and what would stop YouTube showing them), the Edit Index CSV, and every
marker colour in the family's hues."""
import colorsys

import pytest

from pr7ve import markers
from pr7ve.project import Clip, EditError, History, Media, Project
from pr7ve.timeline_view import timecode


@pytest.fixture
def proj():
    p = Project(320, 180, (25, 1))
    p.media["m1"] = Media("m1", "x.mp4", "x.mp4", 25 * 120)
    p.track("v1").clips.append(Clip("c1", "m1", 0, 0, 25 * 120 - 1))         # two minutes
    return p


def test_fields_and_old_projects(proj, tmp_path):
    assert markers.normal("Vows") == {"name": "Vows", "note": "", "color": "pink", "frames": 1}
    assert markers.normal({"color": "blue", "frames": 0})["color"] == "pink"         # not a family colour
    proj.markers[50] = "From 0.8"                                                      # an old project's marker
    assert markers.of(proj, 50)["name"] == "From 0.8"
    markers.add(proj, 100, name="Rings", color="orange", frames=50, note="close up")
    f = tmp_path / "p.pr7ve"
    proj.save(f)
    back = Project.load(f)
    assert markers.of(back, 100) == {"name": "Rings", "note": "close up", "color": "orange", "frames": 50}
    assert markers.of(back, 50)["name"] == "From 0.8"


def test_edits_and_jumps(proj):
    markers.add(proj, 10)
    markers.add(proj, 200, name="Kiss", frames=25)
    markers.update(proj, 10, name="Walk", color="red")
    assert markers.of(proj, 10)["name"] == "Walk" and markers.of(proj, 10)["color"] == "red"
    assert markers.near(proj, 10, 1) == 200 and markers.near(proj, 200, 1) is None
    assert markers.near(proj, 150, -1) == 10 and markers.near(proj, 10, -1) is None
    assert markers.at_or_over(proj, 210) == 200 and markers.at_or_over(proj, 225) is None
    assert markers.at_or_over(proj, 10) == 10 and markers.at_or_over(proj, 11) is None
    with pytest.raises(EditError, match="already"):
        markers.move(proj, 10, 200)
    assert markers.move(proj, 10, -5) == 0 and markers.of(proj, 0)["name"] == "Walk"
    markers.delete(proj, 0)
    with pytest.raises(EditError):
        markers.delete(proj, 0)
    with pytest.raises(EditError):
        markers.update(proj, 0, name="x")
    assert markers.clear(proj) == 1 and not proj.markers


def test_undo_keeps_marker_changes(proj):
    h = History(proj)
    h.before()
    markers.add(h.project, 30, name="A")
    h.before()
    markers.update(h.project, 30, color="amber")
    h.undo()
    assert markers.of(h.project, 30)["color"] == "pink"
    h.undo()
    assert not h.project.markers
    h.redo()
    assert markers.of(h.project, 30)["name"] == "A"


def test_youtube_chapters(proj):
    markers.add(proj, 25 * 30, name="Ceremony")
    markers.add(proj, 25 * 75, name="")
    markers.add(proj, 25 * 3600, name="Past the end")
    assert markers.chapters(proj) == "0:00 Intro\n0:30 Ceremony\n1:15 Chapter 2\n"
    assert markers.chapter_problems(proj) == []
    markers.add(proj, 25 * 80, name="Toast")                                   # 5 s after the one before
    assert "Chapter 2" in markers.chapter_problems(proj)[0]
    markers.add(proj, 0, name="Opening")
    assert markers.chapters(proj).startswith("0:00 Opening\n0:30 Ceremony")
    assert markers.timestamp(3723) == "1:02:03" and markers.timestamp(59.9) == "0:59"
    p = Project(320, 180)
    assert "at least 3" in markers.chapter_problems(p)[0]


def test_index_csv(proj):
    markers.add(proj, 25, name="Walk, slow", color="peach", frames=50, note="line 1\nline 2")
    text = markers.index_csv(proj, timecode)
    lines = text.split("\r\n")
    assert lines[0] == "#,Name,Color,Start,Duration,Notes"
    assert lines[1].startswith('1,"Walk, slow",Peach,00:00:01:00,00:00:02:00,"line 1')


def test_colours_are_the_familys():
    for name, hx in markers.COLORS.items():
        r, g, b = (int(hx[i:i + 2], 16) / 255 for i in (1, 3, 5))
        h, l, s = colorsys.rgb_to_hls(r, g, b)
        chroma = max(r, g, b) - min(r, g, b)
        if chroma < 0.12:
            continue                                   # pearl / onyx: greys
        deg = h * 360
        assert deg >= 318 or deg <= 42, (name, deg)


def test_deliver_writes_chapters_beside_the_render(eng, media, tmp_path):
    from pr7ve import build, deliver
    p = Project(320, 180)
    p.add_media(media["bands"], build.probe(eng, media["bands"]))
    p.place("m1", "v1", "a1", 0)                                                # 100 frames, 4 s
    markers.add(p, 10, name="Before the range")
    markers.add(p, 45, name="Middle")
    s = deliver.Settings(name="film", folder=str(tmp_path), hardware=False, range="inout", chapters=True)
    job = deliver.make_job(p, s, (20, 79))
    deliver.render(job)
    assert job.state == "done", job.note
    text = (tmp_path / "film - chapters.txt").read_bytes().decode("utf-8")
    assert text == "0:00 Intro\r\n0:01 Middle\r\n"                             # 45 - 20 = 25 frames = 1 s
    assert "at least 3" in job.note                                             # said, not hidden
    assert markers.chapter_list(p, 20, 80) == [(0, "Intro"), (25, "Middle")]
    s2 = deliver.Settings(name="plain", folder=str(tmp_path), hardware=False)
    deliver.render(job := deliver.make_job(p, s2))
    assert job.state == "done" and not (tmp_path / "plain - chapters.txt").exists()
