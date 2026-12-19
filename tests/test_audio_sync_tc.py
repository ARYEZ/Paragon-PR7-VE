"""Resolve's Auto Sync Audio > Based on Timecode on real files: a silent camera clip starting at 01:00:10:00 and a
recorder's WAV (BWF timecode) starting at 01:00:10:12 (25 fps) join into a synced clip with the recording 12 frames
in, playing its tone there; files without timecode are refused with the reason."""
import array

import pytest

from pr7ve import audiosync, build, mlt
from pr7ve.compound import KIND
from pr7ve.project import EditError, Project

from conftest import FPS, H, W


@pytest.fixture(scope="module")
def take(tmp_path_factory):
    d = tmp_path_factory.mktemp("tc")
    eng = mlt.Engine(W, H, FPS)
    try:
        cam, rec, plain = d / "A001.mov", d / "take1.wav", d / "notc.wav"
        assert eng.colour("#ff0000", 60).render(str(cam), an=1, **{"meta.attr.timecode.markup": "01:00:10:00"})
        assert eng.tone(440, 30).render(str(rec), vn=1, f="wav", acodec="pcm_s16le",
                                        **{"meta.attr.timecode.markup": "01:00:10:12"})
        assert eng.tone(440, 30).render(str(plain), vn=1, f="wav", acodec="pcm_s16le")
    finally:
        eng.close()
    return cam, rec, plain


def project(eng, *paths):
    p = Project(W, H, FPS)
    return p, [p.add_media(str(f), build.probe(eng, str(f))).id for f in paths]


def test_the_recording_lands_by_timecode(eng, take):
    p, ids = project(eng, take[0], take[1])
    assert p.media[ids[1]].tc == (3600 + 10) * 25 + 12
    m = audiosync.make(p, ids, timecode=True, keep_camera=True)
    assert m.kind == KIND and m.frames == 60
    inside = p.compounds[m.id]
    assert inside["synced"][2] == 12
    a1 = next(t for t in inside["tracks"] if t["id"] == "a1")["clips"][0]
    assert (a1["start"], a1["src_in"], a1["src_out"]) == (12, 0, p.media[ids[1]].frames - 1)
    assert not any(t["id"] == "a2" for t in inside["tracks"])        # the camera has no sound to keep
    p.place(m.id, p.video_tracks()[0].id, p.audio_tracks()[0].id, 0)
    tl = build.Timeline(eng, p)
    levels = [loud(tl.producer, f) for f in range(60)]    # in order: a seek back hands over the last frame's sound
    assert all(x < 0.05 for x in levels[:11])             # silent before the recording starts at 12
    assert all(x > 0.3 for x in levels[14:38])            # the recorder's tone from there
    assert all(x < 0.05 for x in levels[44:])             # and silent after its 30 frames


def loud(producer, frame):
    data = array.array("h", producer.sound(frame, frequency=8000, channels=1).s16)
    return max((abs(x) for x in data), default=0) / 32768


def test_refusals(eng, take):
    p, ids = project(eng, take[0], take[2])
    with pytest.raises(EditError, match="no timecode"):
        audiosync.make(p, ids, timecode=True)
    p, ids = project(eng, take[0], take[1])
    with pytest.raises(EditError, match="no sound to sync by"):        # by sound the silent camera can't sync
        audiosync.pair(p, ids)
    p.media[ids[1]].tc = p.media[ids[0]].tc + 100                    # the recording starts after the camera ends
    with pytest.raises(EditError, match="timecodes don't meet"):
        audiosync.make(p, ids, timecode=True)


def test_the_pool_menu_syncs_by_timecode(qapp, take):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w.analyser.sync = True
    said = []
    w.answers["say"] = lambda kind, text: said.append(text)
    try:
        w.import_media([str(take[0]), str(take[1])])
        ids = [i for i, m in w.project.media.items() if m.kind == "file"]
        w.pool.reveal(ids)
        w.answers["pool_menu"] = lambda info: "audiosync_tc"
        w.proxy.pool_menu(None)
        synced = [m for m in w.project.media.values() if m.kind == "compound"]
        assert len(synced) == 1 and "12 frames after the camera" in said[-1]
    finally:
        w.player.stop()
        w.answers["unsaved"] = "discard"
        w.close()
