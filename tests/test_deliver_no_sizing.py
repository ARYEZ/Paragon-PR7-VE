"""Resolve's Disable sizing and blanking output on DELIVER (0.324.0): the render leaves out the timeline's Output
Blanking (and Output Sizing); the viewer's build keeps them. Read back from disk."""
from pr7ve import build, deliver
from pr7ve.project import Project


def red(px):
    return px[0] > 200 and px[1] < 60 and px[2] < 60


def black(px):
    return max(px[:3]) < 20


def test_the_bars_stay_out_of_the_render(eng, media, tmp_path):
    p = Project(320, 180)
    p.add_media(media["red"], build.probe(eng, media["red"]))
    p.place("m1", "v1", None, 0, 0, 29)
    p.blanking = 2.35
    for off in (False, True):
        s = deliver.Settings(name=f"bars{int(off)}", folder=str(tmp_path), hardware=False, no_sizing=off)
        deliver.render(job := deliver.make_job(p, s))
        assert job.state == "done", job.note
    kept = eng.media(tmp_path / "bars0.mp4").picture(10)
    left = eng.media(tmp_path / "bars1.mp4").picture(10)
    assert black(kept.pixel(160, 8)) and red(kept.pixel(160, 90))
    assert red(left.pixel(160, 8)) and red(left.pixel(160, 90))
    tl = build.Timeline(eng, p)                                      # the viewer's build keeps them
    try:
        assert black(tl.producer.picture(10, 320, 180).pixel(160, 8))
    finally:
        tl.close()
    assert "no_sizing" in deliver.PRESET_FIELDS
