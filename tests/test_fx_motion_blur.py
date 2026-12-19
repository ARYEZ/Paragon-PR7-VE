"""Motion Blur (0.357.0), Resolve's Motion Effects: each frame mixed evenly with its neighbours, as a longer shutter
would show it. A white box moving 8 px a frame, written here, is read back: every blurred frame must be the average of
the plain frames around it, the same whichever way the playhead got there, with the file's ends held."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, fx, mlt
from pr7ve.project import Project

W, H = 320, 180
SPEED = 8                         # the box moves this many pixels a frame, from x = 0
BOX = 24
FRAMES = 30


@pytest.fixture(scope="module")
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


@pytest.fixture(scope="module")
def moving(qapp, tmp_path_factory):
    folder = tmp_path_factory.mktemp("blur")
    img = QImage(BOX, BOX, QImage.Format.Format_RGB32)
    img.fill(QColor(255, 255, 255))
    png = folder / "box.png"
    assert img.save(str(png))
    e = mlt.Engine(W, H, (25, 1))
    try:
        pl = e.playlist()
        pl.append(e.media(str(png)), 0, 0)
        pl.repeat(0, FRAMES)
        tl = e.tractor([e.colour("#000000", FRAMES), pl])
        last = FRAMES - 1
        tl.plant(e.transition("affine", rect=f"0=0 {H // 2 - BOX // 2} {BOX} {BOX};{last}={last * SPEED} "
                                                 f"{H // 2 - BOX // 2} {BOX} {BOX}", repeat_off=1), 0, 1)
        tl["out"] = last
        path = folder / "moving.mp4"
        tl.render(str(path), crf=6, an=1)
    finally:
        e.close()
    return path


def timeline(eng, path, src_in=0, **params):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path)))
    c = p.place(m.id, "v1", None, 0, src_in, FRAMES - 1)[0]
    if params:
        c.props["fx"] = [{**fx.new("motion_blur"), **params}]
    return build.Timeline(eng, p)


def row(tl, n):
    pic = tl.producer.picture(n, W, H)
    a = np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)[..., :3].astype(float).mean(axis=2)
    return a[H // 2]


def test_offsets_follow_the_shutter():
    clip = type("C", (), {"props": {"fx": [{**fx.new("motion_blur"), "shutter": 1.0}]}})()
    assert fx.blur_offsets(clip) == [0, 1]
    clip.props["fx"][0]["shutter"] = 2.0
    assert fx.blur_offsets(clip) == [-1, 0, 1]
    clip.props["fx"][0]["shutter"] = 50.0                          # clamped
    assert len(fx.blur_offsets(clip)) == fx.BLUR_SHUTTER + 1
    clip.props["fx"][0]["on"] = False
    assert fx.blur_offsets(clip) == []


def test_each_frame_is_the_average_of_its_neighbours(eng, moving):
    plain = timeline(eng, moving)
    rows = {n: row(plain, n) for n in range(0, 14)}
    blurred = timeline(eng, moving, shutter=2.0)
    for n in (12, 5, 9):                                           # out of order: no memory of earlier frames
        want = (rows[n - 1] + rows[n] + rows[n + 1]) / 3
        got = row(blurred, n)
        assert np.abs(got - want).max() <= 12
        assert np.abs(got - rows[n]).max() >= 60                  # and it really differs from the plain frame
    # a smear: the box's middle stays white, its ends are part-grey over the two frames' travel
    got = row(blurred, 9)
    assert got[9 * SPEED + BOX // 2] >= 230
    soft = np.count_nonzero((got > 40) & (got < 215))
    assert soft >= 2 * SPEED - 4


def test_the_files_ends_are_held(eng, moving):
    plain = timeline(eng, moving)
    blurred = timeline(eng, moving, shutter=2.0)
    want = (2 * row(plain, 0) + row(plain, 1)) / 3                # frame -1 doesn't exist: frame 0 again
    assert np.abs(row(blurred, 0) - want).max() <= 12
    last = FRAMES - 1
    want = (row(plain, last - 1) + 2 * row(plain, last)) / 3      # past the last frame: the last again
    assert np.abs(row(blurred, last) - want).max() <= 12


def test_a_trimmed_clip_blurs_from_its_own_source_frames(eng, moving):
    plain = timeline(eng, moving)
    rows = {n: row(plain, n) for n in (9, 10, 11)}
    blurred = timeline(eng, moving, src_in=10, shutter=2.0)       # the clip starts at source frame 10
    want = (rows[9] + rows[10] + rows[11]) / 3                    # its handle before frame 10 is used
    assert np.abs(row(blurred, 0) - want).max() <= 12
