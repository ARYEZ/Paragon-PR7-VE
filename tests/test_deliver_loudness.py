"""DELIVER's Normalize Audio (Resolve's Deliver > Audio): the render's range is measured with MLT's loudness meter,
MAIN's fader moved to the standard's target, and the file written; checked on the files' own sound."""
import wave

import numpy as np
import pytest

from pr7ve import build, deliver
from pr7ve.deliver import Settings
from pr7ve.project import Project
from test_ducking import wav


@pytest.fixture(scope="module")
def tone(tmp_path_factory):
    return wav(tmp_path_factory.mktemp("loud") / "tone.wav", [(4, -30)], 1000)


def project(eng, path):
    p = Project(320, 180)
    m = p.add_media(path, build.probe(eng, path))
    p.place(m.id, "v1", "a1", 0)
    return p


def rms_db(path):
    """The file's RMS in dBFS over its middle second (24-bit PCM)."""
    with wave.open(str(path)) as w:
        raw = w.readframes(w.getnframes())
        width, rate = w.getsampwidth(), w.getframerate()
    b = np.frombuffer(raw, np.uint8).reshape(-1, width)
    x = (b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16))
    x = np.where(x >= 1 << 23, x - (1 << 24), x)[::2] / float(1 << 23)          # the left channel
    mid = x[rate: 2 * rate]
    return 20 * np.log10(np.sqrt(np.mean(mid ** 2)))


def render(eng, p, folder, standard, name):
    s = deliver.apply_preset(Settings(name=name, folder=str(folder), hardware=False), "AUDIO ONLY")
    s.loudness = standard
    job = deliver.make_job(p, s)
    deliver.render(job)
    assert job.state == "done", job.note
    return job, folder / f"{name}.wav"


def test_gain_and_the_true_peak_ceiling():
    gain, note = deliver.loudness_gain({"program": -30.0, "max_true_peak": -20.0}, "youtube")
    assert gain == pytest.approx(16.0) and "-30.0 LUFS" in note
    gain, note = deliver.loudness_gain({"program": -30.0, "max_true_peak": -5.0}, "youtube")
    assert gain == pytest.approx(4.0) and "true peak" in note          # -5 + 4 = the -1 dBTP ceiling
    gain, note = deliver.loudness_gain({"program": None}, "ebu")
    assert gain is None and "no sound" in note


def test_files_land_on_the_standards(eng, tone, tmp_path):
    p = project(eng, tone)
    plain_job, plain = render(eng, p, tmp_path, "", "plain")
    yt_job, yt = render(eng, p, tmp_path, "youtube", "yt")
    ebu_job, ebu = render(eng, p, tmp_path, "ebu", "ebu")
    assert "YouTube" in yt_job.note and "EBU" in ebu_job.note and not plain_job.note
    assert rms_db(yt) - rms_db(ebu) == pytest.approx(9.0, abs=0.3)     # -14 vs -23 LUFS
    assert rms_db(yt) > rms_db(plain) + 5                              # a -30 dBFS tone made louder
    assert p.main_get("fader") == 0.0                                  # the project itself untouched


def test_the_setting_is_kept_and_shown(qapp):
    from pr7ve.main_window import MainWindow
    s = Settings(loudness="ebu")
    assert Settings.from_dict(s.to_dict()).loudness == "ebu"
    assert deliver.preset_values(s)["loudness"] == "ebu"
    w = MainWindow(audio=False)
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    try:
        page = w.deliver
        box = page.combos["loudness"]
        assert box.itemData(0) == "" and box.findData("youtube") > 0
        box.setCurrentIndex(box.findData("youtube"))
        assert page.settings.loudness == "youtube"
        page._set(audio="none")
        assert not box.isEnabled()                                     # no sound: nothing to normalise
    finally:
        w.close()
