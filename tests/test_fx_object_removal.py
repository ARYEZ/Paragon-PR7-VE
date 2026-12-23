"""Object Removal (0.414.0), as ResolveFX Revival's: a still camera's scene with a white square crossing it; inside
the box the square is gone (the scene behind it shows), outside the box nothing changes. Real renders."""
import shutil
import subprocess

import numpy as np
import pytest

from pr7ve import build, fx, mlt, objremove
from pr7ve.project import Project

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg to write the test file")
W, H = 160, 90


@pytest.fixture(scope="module")
def crossing(tmp_path_factory):
    """50 frames at 25 fps: a steady orange-to-pink scene with a 20 px white square crossing left to right."""
    d = tmp_path_factory.mktemp("removal")
    path = d / "crossing.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=black:s={W}x{H}:r=25:d=2",
                    "-vf", "geq=r='200+X/4':g='60+Y':b='40+X/3',"
                           "format=yuv444p,geq=lum='if(between(X,3*N,3*N+19)*between(Y,35,54),235,lum(X,Y))':cb='if(between(X,3*N,3*N+19)*between(Y,35,54),128,cb(X,Y))':cr='if(between(X,3*N,3*N+19)*between(Y,35,54),128,cr(X,Y))'",
                    "-c:v", "libx264", "-crf", "0", "-pix_fmt", "yuv444p", str(path)], check=True)
    return path


@pytest.fixture(scope="module")
def small():
    e = mlt.Engine(W, H, (25, 1))          # the file's own size, so pixels line up
    yield e
    e.close()


def frame(eng, p, at):
    pic = build.Timeline(eng, p).producer.picture(at)
    return np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(int)


def project(eng, path, effect=None):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    p.place(m.id, "v1", None, 0, 0, 49)
    clip = next(c for t in p.video_tracks() for c in t.clips)
    if effect:
        fx.add(p, clip.id, "object_removal")
        fx.change(p, clip.id, 0, **effect)
    return p


def test_the_square_is_painted_out_inside_the_box(small, crossing):
    eng = small
    plain = project(eng, crossing)
    # the box over the middle third, where the square is at frame 25 (x 75..95, y 35..55)
    box = {"x": 6.0, "y": 0.0, "width": 50.0, "height": 50.0, "softness": 0.0}
    cleaned = project(eng, crossing, box)
    before, after = frame(eng, plain, 25), frame(eng, cleaned, 25)
    square = (slice(38, 52), slice(78, 92))
    assert before[square].mean() > 235                       # the square is there as shot
    scene = frame(eng, plain, 0)[square]                     # at frame 0 the square is far to the left
    assert np.abs(after[square] - scene).mean() < 6          # gone: the scene behind it shows
    outside = (slice(0, 20), slice(0, 40))
    diff = np.abs(after[outside] - before[outside])     # MLT composites in 4:2:2: a level or two of rounding
    assert diff.max() <= 6 and diff.mean() < 2
    early = frame(eng, cleaned, 2)                           # the square outside the box at frame 2 stays
    assert early[38:52, 8:20].mean() > 235


def test_the_box_and_its_feather(eng):
    a = objremove.box_alpha({"x": 0.0, "y": 0.0, "width": 50.0, "height": 50.0, "softness": 0.0}, 160, 90)
    assert a[45, 80] == 1 and a[45, 10] == 0 and a[5, 80] == 0
    assert a.sum() == pytest.approx(45 * 45, rel=0.05)        # 50 % of the height square
    soft = objremove.box_alpha({"x": 0.0, "y": 0.0, "width": 50.0, "height": 50.0, "softness": 100.0}, 160, 90)
    assert 0 < soft[45, 80 - 22] < 1                          # the edge is feathered
    assert objremove.sample_frames(list(range(100)), 5) == [0, 25, 50, 74, 99]
