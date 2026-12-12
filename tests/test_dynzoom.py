"""Resolve's Dynamic Zoom on a real picture of four coloured quarters, read back from MLT: off it changes nothing; from
the whole frame to the top-left quarter the last frame is that quarter alone and the middle frame lies between, eased
the way keys.eased says; SWAP reverses it; it works under the Transform's zoom, and with keyframes it's written per
frame; Paste Attributes carries it."""
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from pr7ve import build, dynzoom, edits, keys, mlt
from pr7ve.project import EditError, Project

W, H = 320, 180
COLOURS = {"tl": (255, 64, 32), "tr": (128, 128, 128), "bl": (32, 32, 32), "br": (255, 200, 160)}


@pytest.fixture
def quarters(tmp_path, qapp):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    p = QPainter(img)
    for (k, x, y) in (("tl", 0, 0), ("tr", 1, 0), ("bl", 0, 1), ("br", 1, 1)):
        p.fillRect(x * W // 2, y * H // 2, W // 2, H // 2, QColor(*COLOURS[k]))
    p.end()
    path = tmp_path / "quarters.png"
    assert img.save(str(path))
    return path


@pytest.fixture
def eng():
    e = mlt.Engine(W, H, (25, 1))
    yield e
    e.close()


def near(a, b, tol=12):
    """Which quarter (or black) a pixel shows: the nearest of the known colours must be `b`. Windows' MLT shifts a
    scaled picture's colours ((255, 64, 32) arrives as (238, 46, 36)), so exact values would test the engine's colour
    conversion, not where the picture is."""
    known = [*COLOURS.values(), (0, 0, 0)]
    best = min(known, key=lambda k: sum((x - y) ** 2 for x, y in zip(a, k)))
    return best == tuple(b) and all(abs(x - y) <= max(tol, 40) for x, y in zip(a, b))


def setup(eng, path, frames=51):
    p = Project(W, H)
    m = p.add_media(str(path), build.probe(eng, str(path))).id
    c = p.place(m, "v1", None, 0, 0, frames - 1)[0]
    return p, c


def at(eng, p, n, fx, fy):
    return build.Timeline(eng, p).producer.picture(n).pixel(int(W * fx), int(H * fy))[:3]


def test_from_the_whole_frame_to_a_quarter(eng, quarters):
    p, c = setup(eng, quarters)
    assert dynzoom.of(c) is None
    assert near(at(eng, p, 50, 0.75, 0.75), COLOURS["br"])                # off: the whole picture
    c.props.update(dynzoom.change(c, on=True, start=(0.5, 0.5, 1.0), end=(0.25, 0.25, 0.5)))
    assert near(at(eng, p, 0, 0.75, 0.75), COLOURS["br"])                 # first frame: the start box (all of it)
    for fx, fy in ((0.1, 0.1), (0.9, 0.1), (0.1, 0.9), (0.9, 0.9)):
        assert near(at(eng, p, 50, fx, fy), COLOURS["tl"])                # last frame: the top-left quarter fills it
    # halfway (linear): the picture's rect is halfway between (width 1 -> 2: 1.5), so the quarters' corner is at 0.75
    mid = dynzoom.framed(dynzoom.box_at(dynzoom.of(c), 0.5), 1, 1)
    corner = mid[0] + mid[2] / 2
    assert abs(corner - 0.75) < 1e-9
    assert near(at(eng, p, 25, corner - 0.04, 0.3), COLOURS["tl"]) and near(at(eng, p, 25, corner + 0.04, 0.3),
                                                                             COLOURS["tr"])
    c.props.update(dynzoom.change(c, ease="inout"))                       # eased: slower at the start
    e = keys.eased(0.2, "inout")
    r = dynzoom.framed(dynzoom.box_at(dynzoom.of(c), 0.2), 1, 1)
    assert abs(r[2] - (1 + e)) < 1e-9                                     # width 1 -> 2 along the ease
    edge = r[0] + r[2] / 2
    assert near(at(eng, p, 10, edge - 0.03, 0.2), COLOURS["tl"]) and near(at(eng, p, 10, edge + 0.03, 0.2),
                                                                          COLOURS["tr"])
    c.props.update(dynzoom.swap(c))                                       # SWAP: the quarter first
    assert near(at(eng, p, 0, 0.9, 0.9), COLOURS["tl"]) and near(at(eng, p, 50, 0.75, 0.75), COLOURS["br"])
    with pytest.raises(EditError):
        dynzoom.change(c, ease="bounce")


def test_under_the_transform_and_with_keyframes(eng, quarters):
    p, c = setup(eng, quarters)
    c.props.update(dynzoom.change(c, on=True, start=(0.25, 0.25, 0.5), end=(0.25, 0.25, 0.5)))
    c.props["zoom"] = 0.5                                                 # the quarter, then shrunk to half
    assert near(at(eng, p, 30, 0.5, 0.5), COLOURS["tl"])
    assert near(at(eng, p, 30, 0.1, 0.1), (0, 0, 0))                      # black around it
    c.props["zoom"] = 1.0
    c.props["keys"] = {"x": ((0, 0.0, "linear"), (50, float(W) / 2, "linear"))}   # moved right over the clip
    rect = build.Timeline(eng, p).rect(c)
    assert rect.count(";") == 50                                          # one rect per frame
    assert near(at(eng, p, 50, 0.25, 0.5), (0, 0, 0)) and near(at(eng, p, 50, 0.75, 0.5), COLOURS["tl"])


def test_paste_attributes_carries_it(eng, quarters):
    p, c = setup(eng, quarters)
    other = p.place(c.media, "v1", None, 60, 0, 20)[0]
    c.props.update(dynzoom.change(c, on=True, end=(0.3, 0.6, 0.4), ease="out"))
    copied = edits.copy_clips(p, [c.id])
    edits.paste_attributes(p, copied, [other.id], ["dynzoom"])
    assert dynzoom.of(other) == dynzoom.of(c)
