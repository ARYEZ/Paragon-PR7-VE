"""Temporal Noise Reduction (0.421.0), as Resolve's COLOR Motion Effects: noise that changes every frame is averaged
away with the neighbours moved onto the frame, a moving edge stays sharp (no ghost), Blend gives the original back;
the window renders it beside the media and swaps it in, Restore Original Footage goes back."""
import subprocess

import numpy as np
import pytest

from pr7ve import build, tempnr
from pr7ve.main_window import MainWindow
from pr7ve.project import Project

W, H = 96, 64


def frame(i, noise=20, seed=None):
    """A mid-grey card with a white bar moving 3 px a frame, plus fresh noise each frame."""
    rng = np.random.default_rng(i if seed is None else seed)
    a = np.full((H, W, 4), 128, np.float32)
    x = 20 + 3 * i
    a[:, x:x + 10, :3] = 230
    a[..., :3] += rng.normal(0, noise, (H, W, 1))       # the same on all three: grain without colour
    a[..., 3] = 255
    return np.clip(a, 0, 255).astype(np.uint8)


def test_noise_goes_and_the_moving_bar_stays():
    frames = [frame(i) for i in range(7)]
    out = tempnr.clean(frames[3], frames[1:3] + frames[4:6], thresh=40)
    flat = (slice(5, 59), slice(60, 90))                  # grey, away from the bar
    assert out[flat][..., 0].std() < frames[3][flat][..., 0].std() * 0.7
    bar = out[10:54, 31:39, 0].mean()                     # the bar at frame 3 sits at x 29..38
    assert bar > 205, bar                                 # no grey dragged in from where it was
    assert abs(out[10:54, 45:55, 0].mean() - 128) < 10    # no white ghost ahead of it


def test_blend_and_ends():
    frames = [frame(i) for i in range(5)]
    assert np.array_equal(tempnr.clean(frames[2], frames[:2] + frames[3:], blend=100), frames[2])
    got = {}
    n = tempnr.render(lambda i: frames[i], 0, 4, 4, lambda k, f: got.__setitem__(k, f), {"frames": 2})
    assert n == 5 and sorted(got) == [0, 1, 2, 3, 4]


@pytest.fixture
def noisy(tmp_path):
    path = tmp_path / "grain.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "color=c=0x808080:s=160x90:r=25:d=1,noise=alls=30:allf=t", "-c:v", "libx264", "-crf", "8",
                    "-pix_fmt", "yuv420p", str(path)], check=True)
    return str(path)


def test_the_window_renders_and_restores(qapp, eng, noisy):
    w = MainWindow(audio=False)
    w._autosave.stop()
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["temporal_nr"] = lambda payload: {"frames": 2, "threshold": 60.0, "blend": 0.0}
    try:
        p = Project(160, 90)
        p.add_media(noisy, build.probe(eng, noisy))
        p.place("m1", "v1", None, 0, 5, 19)
        w._load_project(p)
        cid = w.project.tracks[0].clips[0].id
        w.tl.selected = {cid}
        w.temporal_nr()
        c = w.project.find(cid)[1]
        assert "dirt_from" in c.props and w.project.media[c.media].name.startswith("grain Noise Reduced")
        assert c.frames == 15
        e = __import__("pr7ve.mlt", fromlist=["Engine"]).Engine(160, 90, (25, 1))
        try:
            def std(path, k):
                pic = e.media(path).picture(k, 160, 90)
                return np.frombuffer(pic.rgba, np.uint8).reshape(90, 160, 4)[10:80, 10:150, 0].std()
            new = w.project.media[c.media].path
            assert std(new, c.src_in + 5) < std(noisy, 10) * 0.75
        finally:
            e.close()
        w.restore_footage()
        c = w.project.find(cid)[1]
        assert c.media == "m1" and (c.src_in, c.src_out) == (5, 19)
    finally:
        w.answers["unsaved"] = "discard"
        w.close()
