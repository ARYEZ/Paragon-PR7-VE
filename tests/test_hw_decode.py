"""Hardware decoding (0.241.0, Resolve's "Decode H.264/H.265 using NVIDIA"): Playback > Hardware Decoding.

This machine (and GitHub's runners) has no NVIDIA card, so the tests check what must hold on every PC: the probe
answers no without one, a producer asked for the card still gives the right frames (MLT falls back to the
processor), renders and speed changes too, and the window uses what the probe found. The card itself is only
exercised on the owner's PC."""
import os
import subprocess
import sys
from types import SimpleNamespace

import pytest

from pr7ve import build, deliver, hwdecode, mlt, settings
from pr7ve.project import Project
from tests.conftest import band, close_to
from tests.test_color import win  # noqa: F401  (the window fixture)
from tests.test_deliver import settings as render_settings


@pytest.fixture(autouse=True)
def fresh():
    hwdecode.forget()
    yield
    hwdecode.forget()


def answer(code=0, text=""):
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        return SimpleNamespace(returncode=code, stdout=b"", stderr=text.encode())
    run.calls = calls
    return run


def test_resource_and_modes():
    assert hwdecode.resource("C:\\a b\\x.mp4", "cuda") == "C:\\a b\\x.mp4\\?hwaccel=cuda"
    assert hwdecode.resource("/x.mp4", None) == "/x.mp4"
    assert hwdecode.candidates("auto", windows=True) == ("cuda", "d3d11va")
    assert hwdecode.candidates("auto", windows=False) == ("cuda",)
    assert hwdecode.candidates("nvidia", windows=True) == ("cuda",)
    assert hwdecode.candidates("off") == ()
    assert hwdecode.normal("bogus") == "auto"


def test_the_probe_needs_the_success_line():
    ok = answer(0, "[producer avformat] x\n    " + hwdecode.SUCCESS + " 117\n")
    assert hwdecode.works("cuda", ok)
    assert hwdecode.works("cuda", answer(1))           # remembered: not asked again
    assert len(ok.calls) == 1 and ok.calls[0][-1] == "cuda"
    hwdecode.forget()
    assert not hwdecode.works("cuda", answer(0, "av_hwdevice_ctx_create() failed -1"))   # decoded, but in software
    hwdecode.forget()
    assert not hwdecode.works("cuda", answer(1, hwdecode.SUCCESS))     # the pictures didn't match
    assert not hwdecode.works("vaapi", ok)                            # not offered


def test_method_takes_the_first_that_works():
    def run(cmd, **kw):
        good = cmd[-1] == "d3d11va"
        return SimpleNamespace(returncode=0, stdout=b"", stderr=(hwdecode.SUCCESS if good else "").encode())
    assert hwdecode.method("auto", run, windows=True) == "d3d11va"
    assert hwdecode.method("nvidia", run, windows=True) is None
    assert hwdecode.method("off", run, windows=True) is None
    assert "processor" in hwdecode.describe("nvidia", None) and "NVIDIA" in hwdecode.describe("auto", "cuda")


def test_the_real_probe_says_no_without_a_card(monkeypatch):
    if os.path.exists("/proc/driver/nvidia/version"):
        pytest.skip("this machine has an NVIDIA driver")
    monkeypatch.delenv("PR7VE_NO_HW_PROBE", raising=False)
    r = subprocess.run([sys.executable, "-m", "pr7ve.hwdecode", "cuda"], capture_output=True, timeout=120)
    assert r.returncode == 0, r.stderr[-2000:]            # the frames came out right (in software)
    assert hwdecode.SUCCESS.encode() not in r.stderr
    assert not hwdecode.works("cuda")


def bands_project(eng, media, speed=None):
    p = Project(eng.width, eng.height)
    m = p.add_media(str(media["bands"]), build.probe(eng, str(media["bands"])))
    c = p.place(m.id, "v1", "a1", 0, 0, 60)[0]
    if speed:
        p.change_speed(c.id, speed, False, 0, ripple=True)
    return p


@pytest.mark.parametrize("speed", [None, 50])
def test_frames_are_right_when_the_card_is_asked_for(eng, media, speed):
    p = bands_project(eng, media, speed)
    plain = build.Timeline(eng, p)
    want = [plain.producer.picture(f, 160, 90).pixel(80, 45) for f in (3, 25, 47)]
    plain.close()
    eng.hwaccel = "cuda"
    try:
        tl = build.Timeline(eng, p)
        keys = [k for k in tl.sources if "hw" in k]
        assert keys and all(k[1] == "video" for k in keys)          # pictures only: sound reads as before
        res = [tl.sources[k]["resource"] for k in keys]
        assert all("hwaccel=cuda" in r for r in res), res
        got = [tl.producer.picture(f, 160, 90).pixel(80, 45) for f in (3, 25, 47)]
        tl.close()
    finally:
        eng.hwaccel = None
    for w, g in zip(want, got):
        assert close_to(g, w[:3], 6), (w, g)
    if speed is None:
        assert close_to(got[1], band(25), 30)


def test_a_render_reads_with_the_queued_decoder(media, tmp_path):
    e = mlt.Engine(320, 180, (25, 1))
    p = bands_project(e, media)
    e.close()
    q = deliver.Queue()
    q.hwaccel = "cuda"
    job = deliver.make_job(p, render_settings(tmp_path, format="mp4", video="h264", audio="aac"), None)
    q.add(job)
    assert job.hwaccel == "cuda"
    deliver.render(job)
    assert job.state == "done", job.note
    e = mlt.Engine(320, 180, (25, 1))
    back = e.media(str(tmp_path / "out.mp4"))
    assert abs(back.length - 60) <= 1          # an MP4 often reads one frame longer (the AAC tail)
    assert close_to(back.picture(25, 320, 180).pixel(160, 90), band(25), 30)
    back.close()
    e.close()


def test_the_window_uses_what_the_probe_found(win, monkeypatch):
    found = {"auto": "cuda", "nvidia": "cuda", "off": None}
    monkeypatch.setattr(hwdecode, "method", lambda mode, run=None, windows=None: found[mode])
    win.sync = True
    before = win.player.producer
    win.acts["hwdecode_nvidia"].trigger()
    assert settings.get("hw_decode") == "nvidia" and win.acts["hwdecode_nvidia"].isChecked()
    assert win.hw_method == "cuda" and win.engine.hwaccel == "cuda" and win.deliver.queue.hwaccel == "cuda"
    assert win.player.producer is not before                         # rebuilt with the card's producers
    assert any("hw" in k for k in win.sources) or not win.project.tracks[0].clips
    win.set_hw_decode("off")
    assert win.hw_method is None and win.engine.hwaccel is None and win.deliver.queue.hwaccel == ""
    assert not any("hw" in k for k in win.sources)
