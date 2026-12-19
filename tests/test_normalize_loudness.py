"""Normalize Audio Levels by loudness (0.336.0): Resolve's ITU-R BS.1770-4 / EBU R128 / ATSC A/85 modes measure each
clip's integrated loudness (MLT's loudness_meter) and set its volume so the timeline then plays at the target, read
back with the same meter on the built timeline."""
import pytest

from pr7ve import audio, build, mlt, sample
from pr7ve.main_window import MainWindow
from pr7ve.project import Project

from conftest import FPS, H, W


@pytest.fixture(scope="module")
def tone(tmp_path_factory):
    path = tmp_path_factory.mktemp("tone") / "tone.mp4"
    sample.write(path, [("#ff0000", 100)], 440)
    return path


def measured(path, first, last):
    small = mlt.Engine(64, 36, FPS)
    try:
        return audio.loudness_db(small, str(path), first, last)
    finally:
        small.close()


def test_standards():
    assert set(audio.NORMALIZE_STANDARDS) == {"peak", "bs1770", "ebu", "atsc"}
    assert audio.NORMALIZE_STANDARDS["ebu"][1] == -23.0 and audio.NORMALIZE_STANDARDS["atsc"][1] == -24.0


def test_a_quieter_copy_measures_quieter(eng, tone):
    lufs, at = measured(tone, 5, 94)
    assert at == 0 and -40 < lufs < 0
    p = Project(W, H, FPS)
    mid = p.add_media(str(tone), build.probe(eng, str(tone))).id
    _v, sound = p.place(mid, "v1", "a1", 0, src_in=5, src_out=94)
    p.set_props([sound.id], volume=-6.0)
    got = audio.measure(p.to_dict())["program"]
    assert abs(got - (lufs - 6.0)) < 0.5


def test_the_timeline_plays_at_the_target(eng, tone):
    p = Project(W, H, FPS)
    mid = p.add_media(str(tone), build.probe(eng, str(tone))).id
    _v, sound = p.place(mid, "v1", "a1", 0, src_in=5, src_out=94)
    lufs, at = measured(tone, 5, 94)
    gains = audio.normalize_gains({sound.id: lufs}, -23.0)
    p.set_props([sound.id], **audio.normalized(p.find(sound.id)[1], gains[sound.id], at))
    assert abs(audio.measure(p.to_dict())["program"] - -23.0) < 0.5


def test_window_normalize_to_ebu_r128(qapp, tone):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    try:
        w.import_media([str(tone)])
        w.append_media("m1")
        w.tl.selected = {w.project.track("a1").clips[0].id}
        w.answers["normalize_audio"] = {"target": -23.0, "mode": "independent", "standard": "ebu"}
        w.acts["normalizeaudio"].trigger()
        assert w.said[-1] == ("info", "Normalized 1 clip to -23 LUFS.")
        assert abs(audio.measure(w.project.to_dict())["program"] - -23.0) < 0.5
        w.answers["normalize_audio"] = {"target": -24.0, "mode": "independent", "standard": "atsc"}
        w.acts["normalizeaudio"].trigger()
        assert w.said[-1] == ("info", "Normalized 1 clip to -24 LKFS.")
        assert abs(audio.measure(w.project.to_dict())["program"] - -24.0) < 0.5
    finally:
        w.player.stop()
        w.close()
