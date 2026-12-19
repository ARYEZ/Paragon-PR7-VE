"""Resolve's Automatic Dirt Removal (0.300.0): one-frame specks on a moving picture are replaced from the frames either
side; what moves, and what lasts, is left alone. Checked on numpy frames, then through the window on a rendered video
read back through the engine."""
import numpy as np
import pytest

from pr7ve import build, dirt, mlt, overlays
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError, Project

SW, SH, FRAMES = 320, 180, 16
SPECKS = {5: (60, 40), 9: (250, 130)}          # frame -> a speck's top left (8 x 8 white)
STAIN = (150, 20)                              # a mark on every frame: not dirt


def picture(i: int) -> np.ndarray:
    yy, xx = np.mgrid[0:SH, 0:SW]
    a = np.zeros((SH, SW, 4), np.uint8)
    a[..., 3] = 255
    a[..., 0] = (40 + 30 * np.sin(xx / 9.0 + yy / 13.0)).astype(np.uint8)   # some texture
    a[..., 1] = (35 + 25 * np.cos(yy / 7.0 - xx / 17.0)).astype(np.uint8)
    a[..., 2] = 30
    x = 40 + 6 * i                                                    # a square walking right, 6 px a frame
    a[70:110, x:x + 40, :3] = (230, 110, 30)
    a[STAIN[1]:STAIN[1] + 8, STAIN[0]:STAIN[0] + 8, :3] = 250
    if i in SPECKS:
        sx, sy = SPECKS[i]
        a[sy:sy + 8, sx:sx + 8, :3] = 255
    return a


def white(a: np.ndarray, x: int, y: int) -> bool:
    return bool(a[y + 2:y + 6, x + 2:x + 6, :3].min() > 200)


def test_a_speck_goes_and_the_rest_stays():
    out, n = dirt.clean(picture(4), picture(5), picture(6), 50)
    assert n > 0 and not white(out, *SPECKS[5])
    assert white(out, *STAIN)                                          # on every frame: kept
    sq = out[78:102, 40 + 30 + 4:40 + 30 + 36, :3].astype(int)         # the walking square, inside
    assert abs(sq.mean(axis=(0, 1)) - (230, 110, 30)).max() < 12
    same, k = dirt.clean(picture(3), picture(4), picture(5), 50)
    assert k == 0 and (same == picture(4)).all()                       # a clean frame comes back untouched


def test_strength_sets_how_different_dirt_must_be():
    assert dirt.threshold(0) > dirt.threshold(50) > dirt.threshold(100)
    a, b, c = picture(4), picture(5).copy(), picture(6)
    sx, sy = SPECKS[5]
    b[sy:sy + 8, sx:sx + 8, :3] = a[sy:sy + 8, sx:sx + 8, :3] + 50          # a faint speck
    _o, weak = dirt.clean(a, b, c, 0)
    _o, strong = dirt.clean(a, b, c, 100)
    assert weak == 0 and strong > 0


def test_render_leaves_the_files_ends_alone():
    frames = {i: picture(i) for i in range(FRAMES)}
    out = {}
    replaced = dirt.render(frames.__getitem__, 0, FRAMES - 1, FRAMES - 1, out.__setitem__)
    assert replaced and sorted(out) == list(range(FRAMES))
    assert (out[0] == frames[0]).all() and (out[FRAMES - 1] == frames[FRAMES - 1]).all()
    assert not white(out[5], *SPECKS[5]) and not white(out[9], *SPECKS[9])


@pytest.fixture(scope="module")
def dusty(tmp_path_factory):
    d = tmp_path_factory.mktemp("dirt")
    (d / "seq").mkdir()
    for i in range(FRAMES):
        overlays.write_png(str(d / "seq" / f"f_{i:05d}.png"), picture(i))
    eng = mlt.Engine(SW, SH, (25, 1))
    try:
        seq = eng.media(f"avformat:{d}/seq/f_%05d.png")
        seq.set_range(0, FRAMES - 1)
        seq.render(str(d / "dusty.mp4"), crf=8, an=1)
    finally:
        eng.close()
    return d / "dusty.mp4"


def frame_of(project, f):
    eng = mlt.Engine(SW, SH, (25, 1))
    try:
        tl = build.Timeline(eng, project)
        pic = tl.producer.picture(f, SW, SH)
        a = np.frombuffer(pic.rgba, np.uint8).reshape(SH, SW, 4).copy()
        tl.close()
        return a
    finally:
        eng.close()


@pytest.fixture
def win(qapp, dusty):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w.resize(1400, 900)
    w.show()
    w.import_media([str(dusty)])
    w.edit(lambda q: q.place("m1", "v1", None, 0, 2, 13), "Place")     # source frames 2..13 (specks at 3 and 7)
    qapp.processEvents()
    yield w
    w.player.stop()
    w.close()


def test_window_cleans_swaps_and_goes_back(win, dusty):
    clip = win.project.video_tracks()[0].clips[0]
    assert white(frame_of(win.project, 3), *SPECKS[5])
    win.tl.selected = {clip.id}
    asked = []
    win.answers["dirt_removal"] = lambda s: asked.append(s) or 60.0
    win.acts["dirtremoval"].trigger()
    assert asked
    c = win.project.video_tracks()[0].clips[0]
    assert c.props.get("dirt_from") and win.project.media[c.media].path.endswith("dusty Dirt Removed.mp4")
    a, b = frame_of(win.project, 3), frame_of(win.project, 7)
    assert not white(a, *SPECKS[5]) and not white(b, *SPECKS[9]) and white(a, *STAIN)
    win.tl.selected = {c.id}
    win.acts["restorefootage"].trigger()
    c = win.project.video_tracks()[0].clips[0]
    assert "dirt_from" not in c.props and (c.src_in, c.src_out) == (2, 13)
    assert white(frame_of(win.project, 3), *SPECKS[5])
    win.undo()
    assert win.project.video_tracks()[0].clips[0].props.get("dirt_from")


def test_refuses_retimed_clips(win):
    clip = win.project.video_tracks()[0].clips[0]
    win.edit(lambda q: q.change_speed(clip.id, 50), "Speed")
    win.tl.selected = {win.project.video_tracks()[0].clips[0].id}
    win.answers["dirt_removal"] = lambda s: pytest.fail("not asked")
    win.acts["dirtremoval"].trigger()
    assert "own speed" in win.said[-1][1]
    with pytest.raises(EditError):
        dirt.check(Project(SW, SH), "nope")
