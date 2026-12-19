"""Image sequences (0.349.0): numbered pictures in an unbroken run import as one clip (Resolve's media pool), a picture
per project frame from the run's own first number; a lone numbered picture or one past a gap stays apart; the clip
plays the right picture on every frame (a render), survives saving, and the pool reads its thumbnail."""
import pytest
from conftest import FPS, H, W

from pr7ve import build, imgseq
from pr7ve.main_window import MainWindow
from pr7ve.project import Project


def shade(i):
    return 20 + i * 7                                    # picture i's red level: every frame tells itself apart


@pytest.fixture
def plates(qapp, tmp_path):
    from PySide6.QtGui import QColor, QImage
    folder = tmp_path / "plates"
    folder.mkdir()
    for i in range(30):
        img = QImage(W, H, QImage.Format.Format_RGB32)
        img.fill(QColor(shade(i), 40, 40))
        assert img.save(str(folder / f"plate.{1001 + i}.png"))
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(0, 0, 200))
    img.save(str(folder / "plate.1040.png"))           # after a gap: its own picture
    img.save(str(folder / "poster_7.png"))              # numbered, but alone
    return folder


def test_finding_and_naming(plates):
    seq = imgseq.find(plates / "plate.1017.png")
    assert seq == {"pattern": "plate.%04d.png", "start": 1001, "count": 30, "digits": 4}
    assert imgseq.name(seq) == "plate.[1001-1030].png"
    assert imgseq.find(plates / "plate.1040.png") is None and imgseq.find(plates / "poster_7.png") is None
    grouped = imgseq.group([plates / "plate.1003.png", plates / "plate.1020.png", plates / "poster_7.png"])
    assert [(p.endswith("plate.1001.png"), s is not None) for p, s in grouped] == [(True, True), (False, False)]


def test_plays_a_picture_per_frame(eng, plates):
    p = Project(W, H, FPS)
    path, seq = imgseq.group([plates / "plate.1010.png"])[0]
    m = p.add_media(path, imgseq.probe(eng, path, seq))
    assert m.frames == 30 and not m.still and m.video and not m.audio and m.name == "plate.[1001-1030].png"
    p.place(m.id, "v1", None, 0, 5, 24)                  # pictures 1006 .. 1025
    tl = build.Timeline(eng, p)
    for f in (0, 7, 19):
        r, g, b, _ = tl.producer.picture(f, W, H).pixel(W // 2, H // 2)
        assert abs(r - shade(5 + f)) <= 2 and abs(g - 40) <= 2, (f, r)
    p2 = Project.from_dict(p.to_dict())                  # saved and read back: still a sequence
    assert p2.media[m.id].seq == m.seq and p2.media[m.id].frames == 30


def test_window_imports_one_clip(qapp, plates):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.answers["unsaved"] = "discard"
    try:
        added = w.import_media([str(plates / f"plate.{n}.png") for n in (1001, 1002, 1015)] +
                               [str(plates / "poster_7.png")])
        assert [m.name for m in added] == ["plate.[1001-1030].png", "poster_7.png"]
        assert added[1].still and not added[0].still
        assert not w.analyser.thumbs[added[0].id].isNull()          # the pool's thumbnail came from the sequence
    finally:
        w.player.stop()
        w.close()
