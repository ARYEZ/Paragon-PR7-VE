"""Resolve's Enable Flat Pass on DELIVER (0.323.0): the render leaves out every colour grade (the clip's, and the
timeline grade), so a graded red clip comes out red again; off, the grade is in the file. Read back from disk."""
from conftest import close_to

from pr7ve import build, deliver
from pr7ve.project import Project
from tests.test_deliver import settings


def graded(eng, media):
    p = Project(320, 180)
    p.add_media(media["red"], build.probe(eng, media["red"]))
    clip = p.place("m1", "v1", "a1", 0, 0, 19)[0]
    p.set_props([clip.id], saturation=0.0)            # the grade: no colour at all
    p.timeline_grade["gain"] = (0.5, 0.5, 0.5)       # and the timeline grade darkens it
    return p


def centre(eng, path):
    return eng.media(path).picture(5).pixel(160, 90)


def test_flat_pass_leaves_out_the_grades(eng, media, tmp_path):
    p = graded(eng, media)
    for on in (False, True):
        s = settings(tmp_path, name=f"flat{int(on)}", flat_pass=on)
        deliver.render(job := deliver.make_job(p, s, None))
        assert job.state == "done", job.note
    graded_px = centre(eng, tmp_path / "flat0.mp4")
    flat_px = centre(eng, tmp_path / "flat1.mp4")
    r, g, b = graded_px[:3]
    assert abs(r - g) < 12 and r < 120                # grey and dark: both grades
    assert close_to(flat_px, (255, 0, 0))             # the footage as it is


def test_it_is_a_preset_field():
    assert "flat_pass" in deliver.PRESET_FIELDS
    s = deliver.Settings()
    assert s.flat_pass is False
    v = deliver.preset_values(deliver.Settings(flat_pass=True))
    assert v["flat_pass"] is True
