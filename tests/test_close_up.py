"""Resolve's Close Up edit (0.145.0): Place on Top with the picture zoomed in by CLOSE_UP_ZOOM about its centre. The
built frame is read back: a point near the corner shows what sits 1 / 1.5 as far from the centre in the wide shot."""
import pytest
from conftest import close_to

from pr7ve import build, edits
from pr7ve.project import EditError, Project


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    for key in ("bands", "red"):
        p.add_media(media[key], build.probe(eng, media[key]))
    return p


def pixel(eng, p, n, x, y):
    return build.Timeline(eng, p).producer.picture(n).pixel(x, y)


def test_close_up_is_place_on_top_zoomed(eng, proj, tmp_path):
    from PySide6.QtGui import QColor, QImage
    img = QImage(320, 180, QImage.Format.Format_RGB32)          # four quadrants: where a point lands is plain to see
    for x in range(320):
        for y in range(180):
            img.setPixelColor(x, y, QColor(255 if x < 160 else 0, 255 if y < 90 else 0, 0 if x < 160 else 255))
    path = tmp_path / "quads.png"
    assert img.save(str(path))
    m = proj.add_media(str(path), build.probe(eng, str(path)))
    proj.place("m2", "v1", "a1", 0, 0, 29)                       # the wide shot underneath: red
    made = edits.close_up(proj, m.id, 0, (0, 9))
    t, c = proj.find(made[0])
    assert t.name == "V2" and c.props["zoom"] == edits.CLOSE_UP_ZOOM and c.start == 0 and c.frames == 10
    # (60, 40) sits in the top-left quadrant zoomed; (100, 60) would be top-left either way; (140, 80) at 1.5x comes
    # from (146.7, 83.3): still top-left, but (150, 85) unzoomed is too: use the edge the zoom moves instead
    assert close_to(pixel(eng, proj, 0, 40, 30), (255, 255, 0))
    # 1.5x moves the quadrants' meeting point nowhere (the centre), but shows less: the corner at (2, 2) is
    # (55.3, 31.3) of the picture, still yellow; the red shot under it is covered everywhere
    assert close_to(pixel(eng, proj, 0, 2, 2), (255, 255, 0))
    assert close_to(pixel(eng, proj, 20, 2, 2), (255, 0, 0))     # after the close up: the wide shot again


def test_zoom_shows_less_of_the_picture(eng, proj, tmp_path):
    from PySide6.QtGui import QColor, QImage
    img = QImage(320, 180, QImage.Format.Format_RGB32)
    img.fill(QColor(255, 0, 0))
    for x in range(320):                                          # a 40 px white frame round the edge
        for y in range(180):
            if x < 40 or x >= 280 or y < 40 or y >= 140:
                img.setPixelColor(x, y, QColor(255, 255, 255))
    path = tmp_path / "frame.png"
    assert img.save(str(path))
    m = proj.add_media(str(path), build.probe(eng, str(path)))
    edits.place_on_top(proj, m.id, 0, (0, 9))
    assert close_to(pixel(eng, proj, 0, 30, 90), (255, 255, 255))           # plain: x 30 is in the white edge
    edits.close_up(proj, m.id, 20, (20, 29))
    # zoomed 1.5x: screen x 30 shows picture x 160 - 130 / 1.5 = 73: inside the red
    assert close_to(pixel(eng, proj, 20, 30, 90), (255, 0, 0))


def test_close_up_needs_a_picture(proj):
    proj.media["m2"].video = False                              # stands in for a sound-only file
    with pytest.raises(EditError):
        edits.close_up(proj, "m2", 0, (0, 9))


def test_the_menu_command(qapp, proj):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w._autosave.stop()
    w.answers["unsaved"] = "discard"
    try:
        w._load_project(proj)
        assert "closeup" in w.acts
        w.pool.reveal(["m1"])
        w.marks = [0, 9]
        w.edit_key("closeup")
        clips = [c for t in w.project.video_tracks() for c in t.clips]
        assert len(clips) == 1 and clips[0].props["zoom"] == edits.CLOSE_UP_ZOOM
        w.undo()
        assert not [c for t in w.project.video_tracks() for c in t.clips]
    finally:
        w.close()
