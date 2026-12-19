"""Resolve's Optical Flow retime (0.298.0): in-between frames drawn from the measured motion. A square moving 20 px a
frame is slowed to 25 %: Nearest shows it where a source frame had it, Optical Flow where it would have been between
them. Checked on numpy pictures, then through the window on a rendered video, read back through the engine."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, keys, mlt, optflow
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError, Project

SW, SH, FRAMES = 320, 180, 12
ORANGE = (240, 120, 20)


def card(x: float, w=320, h=180, size=40) -> np.ndarray:
    a = np.zeros((h, w, 4), np.uint8)
    a[..., :3] = 20
    a[..., 3] = 255
    yy, xx = np.mgrid[0:h, 0:w]
    inside = (abs(xx + 0.5 - x) <= size / 2) & (abs(yy + 0.5 - h / 2) <= size / 2)
    texture = 0.8 + 0.2 * np.sin((xx - x) * 1.3) * np.cos((yy - h / 2) * 1.7)   # real pictures have detail
    a[..., :3] = np.where(inside[..., None], (np.array(ORANGE) * texture[..., None]).astype(np.uint8), a[..., :3])
    return a


def middle(a: np.ndarray) -> float:
    hit = np.where((a[..., 0] > 160) & (a[..., 2] < 90))
    return float(hit[1].mean() + 0.5)


def test_flow_measures_the_move():
    a, b = card(100), card(120)
    f = optflow.flow(optflow.grey(a), optflow.grey(b))
    assert abs(float(np.median(f[80:100, 85:115, 0])) - 20) < 3     # on the square: ~20 px right
    assert abs(float(np.median(f[80:100, 85:115, 1]))) < 2


def test_between_draws_the_square_part_of_the_way():
    a, b = card(100), card(120)
    ga, gb = optflow.grey(a), optflow.grey(b)
    fab, fba = optflow.flow(ga, gb), optflow.flow(gb, ga)
    for t in (0.25, 0.5, 0.75):
        mid = optflow.between(a, b, t, fab, fba)
        assert abs(middle(mid) - (100 + 20 * t)) < 3, t
    assert (optflow.between(a, b, 0.0, fab, fba) == a).all()


def test_render_reads_each_source_once_per_pair():
    frames = {i: card(60 + 20 * i) for i in range(4)}
    reads, out = [], {}
    ok = optflow.render(lambda i: reads.append(i) or frames[i], [0, 0.5, 1, 1.5, 2, 3], out.__setitem__)
    assert ok and sorted(out) == list(range(6))
    assert abs(middle(out[1]) - 70) < 3 and abs(middle(out[3]) - 90) < 3
    assert (out[2] == frames[1]).all() and (out[5] == frames[3]).all()
    assert sorted(set(reads)) == [0, 1, 2, 3] and len(reads) == 4


@pytest.fixture(scope="module")
def moving(tmp_path_factory):
    """moving.mp4: 12 frames, a 40 px orange square from x = 50 to x = 270 (20 px a frame) over dark grey."""
    d = tmp_path_factory.mktemp("flow")
    sq = QImage(40, 40, QImage.Format.Format_RGB32)
    sq.fill(QColor(*ORANGE))
    sq.save(str(d / "square.png"))
    eng = mlt.Engine(SW, SH, (25, 1))
    try:
        p = Project(SW, SH)
        from pr7ve.sample import write
        write(d / "dark.mp4", [("#141414", FRAMES)], None)
        bg = p.add_media(str(d / "dark.mp4"), build.probe(eng, str(d / "dark.mp4")))
        fg = p.add_media(str(d / "square.png"), build.probe(eng, str(d / "square.png")))
        p.place(bg.id, "v1", None, 0, 0, FRAMES - 1)
        v2 = p.add_track("video")
        c = p.place(fg.id, v2.id, None, 0, 0, FRAMES - 1)[0]
        c.props["scaling"] = "crop"
        keys.put(c, "x", 0, -110.0)
        keys.put(c, "x", FRAMES - 1, 110.0)
        tl = build.Timeline(eng, p)
        tl.producer.render(str(d / "moving.mp4"), crf=12, an=1)
        tl.close()
    finally:
        eng.close()
    return d / "moving.mp4"


def square_x(project, frame) -> float:
    eng = mlt.Engine(SW, SH, (25, 1))
    try:
        tl = build.Timeline(eng, project)
        pic = tl.producer.picture(frame, SW, SH)
        a = np.frombuffer(pic.rgba, np.uint8).reshape(pic.height, pic.width, 4)
        tl.close()
        return middle(a)
    finally:
        eng.close()


@pytest.fixture
def win(qapp, moving):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w.resize(1400, 900)
    w.show()
    w.import_media([str(moving)])
    w.append_media("m1")
    qapp.processEvents()
    yield w
    w.player.stop()
    w.close()


def test_window_renders_swaps_and_goes_back(win, moving):
    p = win.project
    clip = p.video_tracks()[0].clips[0]
    win.tl.selected = {clip.id}
    win.acts["opticalflow"].trigger()
    assert "Change the clip's speed first" in win.said[-1][1]
    win.edit(lambda q: q.change_speed(clip.id, 25), "Speed")
    clip = win.project.video_tracks()[0].clips[0]
    src = moving.parent
    expected = 50 + 20 * 1.5                       # retimed frame 6 at 25 % = source frame 1.5
    nearest = square_x(win.project, 6)
    assert abs(nearest - expected) > 6             # Nearest shows a source frame's place
    win.tl.selected = {clip.id}
    win.acts["opticalflow"].trigger()
    c = win.project.video_tracks()[0].clips[0]
    m = win.project.media[c.media]
    assert c.props.get("flow_from") and "retime" not in c.props
    assert m.path.endswith("moving Optical Flow.mp4") and str(src) in m.path
    assert abs(square_x(win.project, 6) - expected) < 5
    assert abs(square_x(win.project, 4) - (50 + 20)) < 4   # a whole source frame stays where it was
    win.tl.selected = {c.id}
    win.acts["restoreretime"].trigger()
    c = win.project.video_tracks()[0].clips[0]
    assert "flow_from" not in c.props and c.props.get("retime") and win.project.media[c.media].path == str(moving)
    assert abs(square_x(win.project, 6) - nearest) < 2
    win.undo()
    assert win.project.video_tracks()[0].clips[0].props.get("flow_from")


def test_restore_keeps_trims_made_since(win):
    p = win.project
    clip = p.video_tracks()[0].clips[0]
    win.edit(lambda q: q.change_speed(clip.id, 50), "Speed")
    clip = win.project.video_tracks()[0].clips[0]
    before = (clip.media, clip.src_in, clip.src_out)
    win.tl.selected = {clip.id}
    win.acts["opticalflow"].trigger()
    c = win.project.video_tracks()[0].clips[0]
    win.edit(lambda q: q.trim(c.id, "in", 3), "Trim")
    c = win.project.video_tracks()[0].clips[0]
    win.tl.selected = {c.id}
    win.acts["restoreretime"].trigger()
    c = win.project.video_tracks()[0].clips[0]
    assert (c.media, c.src_in, c.src_out) == (before[0], before[1] + 3, before[2])


def test_refuses_what_it_cant_do():
    p = Project(SW, SH)
    with pytest.raises(EditError):
        optflow.check(p, "nope")
