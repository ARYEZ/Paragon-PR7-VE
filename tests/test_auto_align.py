"""Auto Align Clips (based on waveform) on real media: a camera with a clap at its frame 30 and a separate recorder with
the same clap at its frame 10. Aligning slides the recorder's clip (and anything linked to it) so its clap plays at the
camera's, also when its In point was trimmed; the camera (the clip with a picture) stays put."""
import numpy as np
import pytest

from pr7ve import build, edits, sample
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError, Project

from conftest import FPS, H, W


@pytest.fixture(scope="module")
def shoot(tmp_path_factory):
    d = tmp_path_factory.mktemp("shoot")
    cam, rec = d / "camera.mp4", d / "recorder.mp4"
    sample.write(cam, [("#ff0000", 80)], 880, beeps=[(30, 4)])
    sample.write(rec, [("#0000ff", 80)], 880, beeps=[(10, 4)])
    return cam, rec


def setup(eng, shoot, rec_start=50, rec_in=0):
    p = Project(W, H, FPS)
    cam = p.add_media(str(shoot[0]), build.probe(eng, str(shoot[0]))).id
    rec = p.add_media(str(shoot[1]), build.probe(eng, str(shoot[1]))).id
    a2 = p.add_track("audio")
    video = p.place(cam, "v1", "a1", 0)[0]
    sound = p.place(rec, None, a2.id, rec_start, src_in=rec_in, src_out=rec_in + 49)[0]
    envs = {m: build.envelope(eng, p.media[m].path) for m in (cam, rec)}
    return p, video, sound, envs


def loudest_frame(eng, p, first, last):
    tl = build.Timeline(eng, p)
    peaks = []
    for k in range(first, last + 1):
        s = tl.producer.sound(k)
        peaks.append(np.abs(np.frombuffer(s.s16, np.int16)).max())
    tl.close()
    return first + int(np.argmax(peaks))


@pytest.mark.parametrize("rec_in, rec_start", [(0, 50), (5, 3)])
def test_the_recorder_slides_to_the_camera_clap(eng, shoot, rec_in, rec_start):
    p, video, sound, envs = setup(eng, shoot, rec_start, rec_in)
    moved = edits.auto_align(p, [video.id, sound.id], envs)
    clip = p.find(sound.id)[1]
    # the recorder's frame 10 (its clap) now plays at timeline frame 30, where the camera claps
    assert clip.start - clip.src_in + 10 == 30
    assert moved == {sound.id: clip.start - rec_start}
    assert p.find(video.id)[1].start == 0                       # the camera is the reference
    p.tracks[[t.id for t in p.tracks].index("a1")].hidden = True   # listen to the recorder alone
    assert abs(loudest_frame(eng, p, 15, 45) - 30) <= 1


def test_linked_clips_move_together_and_refusals(eng, shoot):
    p, video, sound, envs = setup(eng, shoot)
    title = p.add_title("text", p.add_track("video").id, 60, 10)      # not chosen: unaffected
    assert edits.align_groups(p, [sound.id, video.id])[0][0] == video.id
    with pytest.raises(EditError, match="at least two"):
        edits.auto_align(p, [video.id], envs)
    with pytest.raises(EditError, match="no sound"):
        edits.auto_align(p, [video.id, sound.id], {p.find(video.id)[1].media: envs[p.find(video.id)[1].media]})
    # the camera's own sound comes along when only its picture was chosen (they're linked)
    edits.auto_align(p, [video.id, sound.id], envs)
    assert p.find(sound.id)[1].start == 20
    assert [t.clips[0].start for t in p.tracks if t.id in ("v1", "a1")] == [0, 0]
    assert p.find(title.id)[1].start == 60


def test_window_auto_align_is_one_undo_step(qapp, shoot):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    try:
        w.import_media([str(c) for c in shoot])          # m1 camera, m2 recorder
        qapp.processEvents()
        w.edit(lambda p: p.add_track("audio"), "Add track")
        a2 = [t for t in w.project.tracks if t.kind == "audio"][-1].id
        w.edit(lambda p: p.place("m1", "v1", "a1", 0), "Place")
        w.edit(lambda p: p.place("m2", None, a2, 40), "Place")
        rec = w.project.tracks[[t.id for t in w.project.tracks].index(a2)].clips[0]
        w.tl.selected = {rec.id, w.project.tracks[0].clips[0].id}
        w.auto_align()
        assert w.project.find(rec.id)[1].start == 20
        assert w.said[-1] == ("info", "Aligned 1 clip to the reference's sound.")
        w.undo()
        assert w.project.find(rec.id)[1].start == 40
        w.tl.selected = {rec.id}
        w.auto_align()
        assert "Choose the clips to align" in w.said[-1][1]
    finally:
        w.player.stop()
        w.close()
