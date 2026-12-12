"""Resolve's fade handles on video clips (0.76.0): `fade_in` / `fade_out` (the same props as a sound clip's fades, so
blade, trims, glue and Undo keep them) fade the picture from / to what's under it, read back from the built timeline."""
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import build, edits
from pr7ve.project import Project

W, H = 160, 90
PEARL, RED = (235, 230, 225), (220, 20, 40)


def solid(tmp_path, name, rgb):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(*rgb))
    path = tmp_path / f"{name}.png"
    assert img.save(str(path))
    return path


@pytest.fixture(scope="module")
def eng():
    from pr7ve import mlt
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


def level(pic):
    return pic.pixel(W // 2, H // 2)[:3]


def test_fades_to_black_on_the_lowest_track(eng, tmp_path):
    p = Project(W, H)
    m = p.add_media(str(solid(tmp_path, "pearl", PEARL)), build.probe(eng, str(solid(tmp_path, "pearl", PEARL))))
    c = p.place(m.id, "v1", None, 0, 0, 39)[0]
    c.props.update(fade_in=10, fade_out=10)
    tl = build.Timeline(eng, p)
    assert max(level(tl.producer.picture(0))) < 15                   # black at the first frame
    half = level(tl.producer.picture(5))
    assert all(abs(a - b / 2) < 35 for a, b in zip(half, PEARL))        # half way
    assert all(abs(a - b) < 12 for a, b in zip(level(tl.producer.picture(20)), PEARL))
    assert max(level(tl.producer.picture(39))) < 15                  # black again at the last


def test_fades_from_the_clip_underneath(eng, tmp_path):
    p = Project(W, H)
    red = p.add_media(str(solid(tmp_path, "red", RED)), build.probe(eng, str(solid(tmp_path, "red", RED))))
    pearl = p.add_media(str(solid(tmp_path, "pearl", PEARL)), build.probe(eng, str(solid(tmp_path, "pearl", PEARL))))
    p.place(red.id, "v1", None, 0, 0, 39)
    v2 = p.add_track("video")
    c = p.place(pearl.id, v2.id, None, 0, 0, 39)[0]
    c.props["fade_in"] = 20
    tl = build.Timeline(eng, p)
    assert all(abs(a - b) < 15 for a, b in zip(level(tl.producer.picture(0)), RED))
    assert all(abs(a - b) < 12 for a, b in zip(level(tl.producer.picture(30)), PEARL))


def test_blade_keeps_each_fade_on_its_own_end(tmp_path):
    from pr7ve.project import Media
    p = Project(W, H)
    p.media["m1"] = Media("m1", "/x/a.mov", "a.mov", 100)
    c = p.place("m1", "v1", None, 0, 0, 59)[0]
    c.props.update(fade_in=10, fade_out=12)
    p.blade(30, ["v1"])
    head, tail = p.track("v1").clips
    assert head.get("fade_in") == 10 and not head.get("fade_out")
    assert tail.get("fade_out") == 12 and not tail.get("fade_in")
    assert "video_fades" in edits.VIDEO_GROUPS and "fades" in edits.AUDIO_GROUPS
