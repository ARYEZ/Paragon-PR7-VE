"""Output Blanking (Resolve's Timeline > Output Blanking): black bars outside a picture shape, over every track, on
real frames from MLT; per timeline, saved, part of Undo, rendered by DELIVER."""
import pytest

from pr7ve import blanking, build, deliver, timelines
from pr7ve.project import Project


def red(px):
    return px[0] > 200 and px[1] < 60 and px[2] < 60


def black(px):
    return max(px[:3]) < 20


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    p.add_media(media["red"], build.probe(eng, media["red"]))
    p.place("m1", "v1", None, 0, 0, 29)
    return p


def test_bars_are_whole_pixels():
    assert blanking.bars(None, 320, 180) == (0, 0, 0, 0)
    assert blanking.bars(1.77, 320, 180) == (0, 0, 0, 0)            # the frame's own shape: nothing
    fl, fr, ft, fb = blanking.bars(2.35, 320, 180)                   # 136 rows kept, 22 above and below
    assert (fl, fr) == (0, 0) and ft == fb and round(ft * 180) == 22
    fl, fr, ft, fb = blanking.bars(1.33, 320, 180)                   # narrower: pillar bars, 240 columns kept
    assert (ft, fb) == (0, 0) and round(fl * 320) == 40
    assert blanking.normal("2.39") == 2.39 and blanking.normal("x") is None and blanking.normal(0) is None
    assert blanking.window(None, 320, 180) is None and blanking.window(2.35, 320, 180)["invert"]


def test_letterbox_over_the_picture(eng, proj):
    proj.blanking = 2.35
    tl = build.Timeline(eng, proj)
    img = tl.producer.picture(10, 320, 180)
    for y in (0, 10, 20, 159, 170, 179):
        assert black(img.pixel(160, y)), (y, img.pixel(160, y))
    for y in (24, 90, 155):
        assert red(img.pixel(160, y)), (y, img.pixel(160, y))
    tl.close()
    proj.blanking = None
    tl = build.Timeline(eng, proj)
    assert red(tl.producer.picture(10, 320, 180).pixel(160, 5))
    tl.close()


def test_pillar_bars(eng, proj):
    proj.blanking = 1.33
    tl = build.Timeline(eng, proj)
    img = tl.producer.picture(10, 320, 180)
    assert black(img.pixel(10, 90)) and black(img.pixel(310, 90))
    assert red(img.pixel(45, 90)) and red(img.pixel(275, 90))
    tl.close()


def test_each_timeline_keeps_its_own(proj):
    proj.blanking = 2.39
    first = proj.timeline
    second = timelines.new(proj, "Square")
    assert proj.blanking is None                                    # a new timeline starts without
    proj.blanking = 1.33
    timelines.switch(proj, first)
    assert proj.blanking == 2.39
    copy = timelines.duplicate(proj, second)
    timelines.switch(proj, copy)
    assert proj.blanking == 1.33
    again = Project.from_dict(proj.to_dict())
    assert again.blanking == 1.33
    timelines.switch(again, first)
    assert again.blanking == 2.39


def test_deliver_renders_the_bars(eng, proj, tmp_path):
    proj.blanking = 2.35
    s = deliver.Settings(name="bars", folder=str(tmp_path), hardware=False)
    job = deliver.make_job(proj, s)
    deliver.render(job)
    assert job.state == "done", job.note
    out = eng.media(tmp_path / "bars.mp4").picture(10)
    assert black(out.pixel(160, 8)) and red(out.pixel(160, 90))


def test_the_menu_sets_it_with_undo(qapp, proj):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    try:
        w._load_project(proj)
        assert w.acts["blanking_off"].isChecked()
        w.acts["blanking_2.35"].trigger()
        assert w.project.blanking == 2.35 and w.acts["blanking_2.35"].isChecked()
        assert not w.acts["blanking_off"].isChecked()
        img = w.timeline.producer.picture(10, 320, 180)          # the viewer's build shows the bars
        assert black(img.pixel(160, 5)) and red(img.pixel(160, 90))
        w.undo()
        assert w.project.blanking is None and w.acts["blanking_off"].isChecked()
        w.redo()
        assert w.project.blanking == 2.35
    finally:
        w.close()
