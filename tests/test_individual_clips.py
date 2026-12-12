"""DELIVER's Individual clips (Resolve): a file per timeline clip, each read back from disk: the clip alone (a clip
over it on another track isn't in it), whole, with its linked sound, handles taken from the source where it has
them, unique names, an In / out range picking clips, captions / switched-off clips left out; the DELIVER page queues
them all."""
import array

import pytest
from conftest import band, close_to

from pr7ve import build, deliver
from pr7ve.deliver import Settings
from pr7ve.project import Project


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    for key in ("bands", "red"):
        p.add_media(media[key], build.probe(eng, media[key]))
    v2 = p.add_track("video")
    p.place("m1", "v1", "a1", 0, 10, 39)             # bands 10..39 with its tone
    p.place("m1", "v1", "a1", 50, 60, 69)            # bands 60..69
    p.place("m2", v2.id, None, 20, 0, 9)              # red over the first clip's middle, on V2
    return p


def settings(tmp_path, **kw):
    return Settings(**{"name": "out", "folder": str(tmp_path), "hardware": False, "individual": True, **kw})


def peak(snd):
    return max((abs(x) for x in array.array("h", snd.s16)), default=0)


def test_a_file_per_clip_with_handles(eng, proj, tmp_path):
    jobs = deliver.clip_jobs(proj, settings(tmp_path, handles=5))
    assert [j.title for j in jobs] == ["out_bands.mp4", "out_bands_2.mp4", "out_red.mp4"]
    for j in jobs:
        deliver.render(j)
        assert j.state == "done", j.note
    a = eng.media(tmp_path / "out_bands.mp4")
    assert a.length == 40                                     # 30 frames + 5 before + 5 after
    for k, src in ((0, 5), (5, 10), (20, 25), (39, 44)):
        assert close_to(a.picture(k).pixel(160, 90), band(src)), k   # never the red clip over it
    assert peak(a.sound(10)) > 3000                           # its linked sound
    b = eng.media(tmp_path / "out_bands_2.mp4")
    assert b.length == 20 and close_to(b.picture(0).pixel(160, 90), band(55))
    r = eng.media(tmp_path / "out_red.mp4")
    assert r.length == 15                                     # no frames before its 0: only the tail handle
    px = r.picture(3).pixel(160, 90)
    assert px[0] > 200 and px[1] < 60


def test_range_names_and_left_out(proj, tmp_path):
    (tmp_path / "out_bands.mp4").write_bytes(b"")             # taken: the next free name
    v1 = proj.video_tracks()[0]
    v1.clips[1].props["disabled"] = True
    jobs = deliver.clip_jobs(proj, settings(tmp_path, range="inout", chapters=True, subtitles="file"), (0, 15))
    assert [j.title for j in jobs] == ["out_bands_2.mp4"]     # red starts at 20: outside; the second is switched off
    assert not jobs[0].settings.chapters and jobs[0].settings.subtitles == "off"
    assert not jobs[0].settings.individual


def test_page_queues_every_clip(qapp, proj, tmp_path):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    try:
        w._load_project(proj)
        page = w.deliver
        page._set(folder=str(tmp_path))
        page.individual.setChecked(True)
        page.handles.setValue(2)
        assert page.settings.individual and page.settings.handles == 2 and not page.chapters.isEnabled()
        assert page.add_job()
        assert [j.title for j in page.queue.jobs][-3:] == ["Untitled_bands.mp4", "Untitled_bands_2.mp4",
                                                            "Untitled_red.mp4"]
        page.single.setChecked(True)
        assert not page.settings.individual
    finally:
        w.close()
