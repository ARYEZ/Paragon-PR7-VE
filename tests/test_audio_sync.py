"""Auto Sync Audio on real media: a camera with a clap at its frame 30 (and one at 65), a sound recorder that started
10 frames earlier (its claps at 40 and 75, the second one longer). The synced clip lines the claps up, plays the
recorder's sound under the camera's picture for the camera's length, and survives a save."""
import array

import pytest

from pr7ve import audiosync, build, compound, mlt, sample
from pr7ve.project import EditError, Project

from conftest import FPS, H, W


def recording(path, frames, beeps):
    eng = mlt.Engine(W, H, FPS)
    try:
        snd = eng.playlist()
        at = 0
        for first, n in beeps:
            snd.gap(first - at)
            snd.append(eng.tone(440, n))
            at = first + n
        snd.gap(frames - at)
        tl = eng.tractor([snd])
        tl["out"] = frames - 1
        assert tl.render(str(path), vn=1, f="wav", acodec="pcm_s16le")
    finally:
        eng.close()


@pytest.fixture(scope="module")
def take(tmp_path_factory):
    d = tmp_path_factory.mktemp("take")
    cam, rec = d / "A001.mp4", d / "take1.wav"
    sample.write(cam, [("#ff0000", 80)], 880, beeps=[(30, 4), (65, 4)])
    recording(rec, 100, [(40, 4), (75, 9)])
    return cam, rec


def project(eng, take):
    p = Project(W, H, FPS)
    ids = [p.add_media(str(f), build.probe(eng, str(f))).id for f in take]
    envs = {i: build.envelope(eng, p.media[i].path) for i in ids}
    return p, ids, envs


def loud(producer, frame):
    data = array.array("h", producer.sound(frame, frequency=8000, channels=1).s16)
    return max((abs(x) for x in data), default=0) / 32768


def test_the_recording_lands_under_the_picture(eng, take):
    p, ids, envs = project(eng, take)
    assert audiosync.offset(envs[ids[0]], envs[ids[1]]) == -10
    m = audiosync.make(p, list(reversed(ids)), envs)            # order doesn't matter
    assert m.kind == compound.KIND and m.name == "A001.mp4 (Synced)" and m.frames == 80
    inside = {t["id"]: t for t in p.compounds[m.id]["tracks"]}
    a = inside["a1"]["clips"][0]
    assert (a["start"], a["src_in"], a["src_out"]) == (0, 10, 89)  # the recorder's frames 10..89 under camera 0..79
    assert set(inside) == {"v1", "a1"}                          # the camera's own sound replaced


def test_it_plays_the_recorders_sound(eng, take):
    p, ids, envs = project(eng, take)
    m = audiosync.make(p, ids, envs)
    p.place(m.id, p.video_tracks()[0].id, p.audio_tracks()[0].id, 0)
    prod = build.Timeline(eng, p).producer
    levels = [loud(prod, f) for f in range(80)]   # read in order (a seek back can hand over the last frame's sound)
    assert all(x > 0.3 for x in levels[65:75])     # the recorder's long clap: the camera's own ends at 69
    assert all(x > 0.3 for x in levels[30:34]) and levels[50] < 0.05 and levels[20] < 0.05


def test_keeping_the_camera_sound_and_saving(eng, take, tmp_path):
    p, ids, envs = project(eng, take)
    m = audiosync.make(p, ids, envs, keep_camera=True, name="Take 1")
    a2 = next(t for t in p.compounds[m.id]["tracks"] if t["id"] == "a2")
    assert a2["hidden"] and a2["clips"][0]["media"] == ids[0]
    f = tmp_path / "s.pr7ve"
    p.save(str(f))
    back = Project.load(str(f))
    assert back.media[m.id].name == "Take 1" and back.compounds[m.id]["synced"][2] == -10


def test_refusals(eng, take):
    p, ids, envs = project(eng, take)
    with pytest.raises(EditError):
        audiosync.make(p, [ids[0]], envs)
    with pytest.raises(EditError):
        audiosync.make(p, [ids[0], ids[0]], envs)
    with pytest.raises(EditError):
        audiosync.make(p, ids, {})
    silent = p.add_media(str(take[0]), dict(build.probe(eng, str(take[0])), audio=False))
    with pytest.raises(EditError):
        audiosync.pair(p, [silent.id, ids[1]])


def test_the_pool_menu_syncs(qapp, take):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w.analyser.sync = True
    said = []
    w.answers["say"] = lambda kind, text: said.append(text)
    try:
        w.import_media([str(f) for f in take])
        ids = list(w.project.media)
        ids = [i for i in ids if w.project.media[i].kind == "file"]
        w.pool.reveal(ids)                                  # both chosen in the pool, then its right-click menu
        offered = []
        w.answers["pool_menu"] = lambda info: offered.append(info["audiosync"]) or "audiosync_append"
        w.proxy.pool_menu(None)
        assert offered == [True]
        synced = [m for m in w.project.media.values() if m.kind == "compound"]
        assert len(synced) == 1 and "10 frames before the camera" in said[-1]
        assert any(t["id"] == "a2" for t in w.project.compounds[synced[0].id]["tracks"])
        w.undo()
        assert not [m for m in w.project.media.values() if m.kind == "compound"]
        w.auto_sync_audio([ids[0]])
        assert "choose one camera clip" in said[-1]
    finally:
        w.player.stop()
        w.answers["unsaved"] = "discard"
        w.close()
