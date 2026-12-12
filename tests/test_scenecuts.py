"""Detect Scene Cuts on a real file: three shots (red 20 frames, blue 15, orange 25) edited into one clip. The cuts are
found where each shot starts, the clip and its linked sound are bladed there (also when the clip was trimmed), and
nearly identical frames or a lone flash don't count twice."""
import numpy as np
import pytest

from pr7ve import build, mlt, sample, scenecuts
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError, Project

from conftest import FPS, H, W


@pytest.fixture(scope="module")
def reel(tmp_path_factory):
    path = tmp_path_factory.mktemp("reel") / "reel.mp4"
    sample.write(path, [("#ff0000", 20), ("#0000ff", 15), ("#ff8000", 25)], 440)
    return path


def flat(rgb):
    a = np.zeros((36, 64, 3), np.uint8)
    a[...] = rgb
    return a


def test_scores_and_finding():
    assert scenecuts.score(flat((200, 0, 0)), flat((200, 0, 0))) == 0
    assert scenecuts.score(flat((200, 0, 0)), flat((0, 0, 200))) > 0.5
    assert scenecuts.score(flat((200, 0, 0)), flat((196, 0, 0))) < 0.05      # a slight change isn't a cut
    # one cut per change, even when a fast move scores high on the frames around it
    assert scenecuts.find([0, 0.1, 0.35, 0.9, 0.4, 0, 0, 0, 0, 0.8]) == [3, 9]
    assert scenecuts.find([0, 0.2, 0.25]) == []


def test_the_shots_are_found_in_the_file(reel):
    eng = mlt.Engine(*scenecuts.SIZE, FPS)
    try:
        assert scenecuts.detect(eng, str(reel), 0, 59) == [20, 35]
        assert scenecuts.detect(eng, str(reel), 25, 59) == [35]                # a trimmed clip: only what it shows
    finally:
        eng.close()


def test_blade_at_cuts_picture_and_sound_where_shots_start(eng, reel):
    p = Project(W, H, FPS)
    mid = p.add_media(str(reel), build.probe(eng, str(reel))).id
    video, sound = p.place(mid, "v1", "a1", 10, src_in=5, src_out=54)          # starts at timeline 10, source 5
    assert scenecuts.blade_at(p, video.id, [20, 35, 70]) == 2                  # 70 is past the clip
    for tid in ("v1", "a1"):
        clips = p.track(tid).clips
        assert [(c.start, c.src_in, c.src_out) for c in clips] == [(10, 5, 19), (25, 20, 34), (40, 35, 54)]
    # the pieces of picture and sound stay linked pairwise
    links = [(c.link) for c in p.track("v1").clips]
    assert len(set(links)) == 3 and links == [c.link for c in p.track("a1").clips]
    with pytest.raises(EditError, match="video clips"):
        scenecuts.check(p, p.track("a1").clips[0].id)


def test_window_detects_and_blades_in_one_undo_step(qapp, reel):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    try:
        w.import_media([str(reel)])
        w.append_media("m1")
        w.tl.selected = {w.project.track("v1").clips[0].id}
        w.acts["scenecuts"].trigger()
        assert [c.start for c in w.project.track("v1").clips] == [0, 20, 35]
        assert [c.start for c in w.project.track("a1").clips] == [0, 20, 35]
        assert w.said[-1] == ("info", "Found 2 scene cuts.")
        w.undo()
        assert len(w.project.track("v1").clips) == 1
        w.tl.selected = set()
        w.detect_scene_cuts()
        assert "Choose the video clips" in w.said[-1][1]
    finally:
        w.player.stop()
        w.close()


def test_window_reads_on_a_thread(qapp, reel):
    from conftest import wait
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    try:
        w.import_media([str(reel)])
        w.append_media("m1")
        w.tl.selected = {w.project.track("v1").clips[0].id}
        w.detect_scene_cuts()
        assert w._scene_run is not None and w._scene_run[0] is not None        # a real thread
        wait(lambda: w._scene_run is None, 20)
        assert [c.start for c in w.project.track("v1").clips] == [0, 20, 35]
    finally:
        w.player.stop()
        w.close()
