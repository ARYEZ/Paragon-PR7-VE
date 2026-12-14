"""DELIVER's audio stems (Resolve's "Export each track", 0.136.0): beside the main render, a WAV per audio track with
clips, each holding only that track's sound (checked by frequency in the files), named "<name>_<track>"."""
import wave

import numpy as np
import pytest
from test_ducking import wav

from pr7ve import build, deliver
from pr7ve.deliver import Settings
from pr7ve.project import Project


@pytest.fixture(scope="module")
def tones(tmp_path_factory):
    d = tmp_path_factory.mktemp("stems")
    return wav(d / "low.wav", [(3, -12)], 440), wav(d / "high.wav", [(3, -12)], 2000)


def strength(path, freq):
    """How much of `freq` the file's left channel holds (24-bit PCM), relative to full scale."""
    with wave.open(str(path)) as w:
        raw, width, rate = w.readframes(w.getnframes()), w.getsampwidth(), w.getframerate()
    b = np.frombuffer(raw, np.uint8).reshape(-1, width)
    x = (b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16))
    x = np.where(x >= 1 << 23, x - (1 << 24), x)[::2] / float(1 << 23)
    mid = x[rate // 2: rate // 2 + rate]
    t = np.arange(len(mid)) / rate
    return 2 * abs(np.mean(mid * np.exp(-2j * np.pi * freq * t)))


def two_tracks(eng, tones):
    p = Project(320, 180)
    a2 = p.add_track("audio").id
    lo = p.add_media(str(tones[0]), build.probe(eng, str(tones[0])))
    hi = p.add_media(str(tones[1]), build.probe(eng, str(tones[1])))
    p.place(lo.id, None, "a1", 0)
    p.place(hi.id, None, a2, 0)
    return p, a2


def test_a_stem_per_track(eng, tones, tmp_path):
    p, a2 = two_tracks(eng, tones)
    p.track(a2).name = "Music/FX"                 # a name a file can't hold
    s = deliver.apply_preset(Settings(name="mix", folder=str(tmp_path), hardware=False), "AUDIO ONLY")
    s.stems = True
    jobs = [deliver.make_job(p, s)] + deliver.stem_jobs(p, s)
    assert [j.settings.name for j in jobs] == ["mix", "mix_A1", "mix_Music_FX"]
    for j in jobs:
        deliver.render(j)
        assert j.state == "done", j.note
    mix, low, high = (tmp_path / f"{n}.wav" for n in ("mix", "mix_A1", "mix_Music_FX"))
    assert strength(mix, 440) > 0.05 and strength(mix, 2000) > 0.05
    assert strength(low, 440) > 0.05 and strength(low, 2000) < 0.003
    assert strength(high, 2000) > 0.05 and strength(high, 440) < 0.003
    assert not p.track(a2).get("solo")            # the project itself is untouched


def test_muted_and_empty_tracks_have_no_stem(eng, tones, tmp_path):
    p, a2 = two_tracks(eng, tones)
    p.track(a2).hidden = True
    p.add_track("audio")
    s = Settings(name="x", folder=str(tmp_path), stems=True)
    assert [j.settings.name for j in deliver.stem_jobs(p, s)] == ["x_A1"]
    assert all(j.settings.format == "wav" and j.settings.video is None for j in deliver.stem_jobs(p, s))
    assert "stems" in deliver.preset_values(s)


def test_the_page_queues_them(eng, tones, tmp_path, qapp):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w._autosave.stop()
    w.answers["unsaved"] = "discard"
    try:
        p, _a2 = two_tracks(eng, tones)
        w._load_project(p)
        page = w.deliver
        page.queue.start = lambda *a, **k: None          # queue only: nothing renders here
        page._set(name="mix", folder=str(tmp_path), format="mp4", video="h264", audio="aac", individual=False,
                  range="all")                         # whatever an earlier test left in the saved settings
        page.stems.setChecked(True)
        assert page.settings.stems
        assert page.add_job()
        names = [j.settings.name for j in page.queue.jobs]
        assert names[-3:] == ["mix", "mix_A1", "mix_A2"]
        page._set(audio="none")
        assert not page.stems.isEnabled()
    finally:
        w.deliver._set(stems=False)                     # the saved settings: later tests' windows mustn't add stems
        w.close()
