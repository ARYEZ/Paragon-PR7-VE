"""Resolve's Boring Detector (0.350.0): clips longer than one limit are boring, shorter than another are jump cuts;
switched-off clips, hidden tracks and adjustment clips aside; the timeline marks them (painted pixels) and the setting
is remembered."""
import pytest
from PySide6.QtGui import QColor, QImage

from pr7ve import boring, build, settings
from pr7ve.main_window import MainWindow
from pr7ve.project import Project


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    m = p.add_media(media["bands"], build.probe(eng, media["bands"]))
    n = min(m.frames, 100)
    long_clip = p.place("m1", "v1", None, 0, 0, n - 1)[0]          # n frames
    short = p.place("m1", "v1", None, n, 0, 4)[0]                  # 0.2 s
    fine = p.place("m1", "v1", None, n + 5, 0, n // 2 - 1)[0]      # half as long as the long one
    p.limits = ((n - 2) / 25, 0.3)
    p.ids = {"long": long_clip.id, "short": short.id, "fine": fine.id}
    return p


def test_finds_boring_clips_and_jump_cuts(proj):
    found = boring.find(proj, *proj.limits)
    assert found == {proj.ids["long"]: "boring", proj.ids["short"]: "jump"}
    assert boring.find(proj, 1000, 0.1) == {}
    proj.find(proj.ids["long"])[1].props["disabled"] = True
    assert proj.ids["long"] not in boring.find(proj, *proj.limits)
    proj.video_tracks()[0].hidden = True
    assert boring.find(proj, *proj.limits) == {}


def test_limits_checked():
    assert boring.check("8", 2) == (8.0, 2.0)
    with pytest.raises(ValueError):
        boring.check(2, 2)
    with pytest.raises(ValueError):
        boring.check(0, 0.05)


def test_window_marks_the_timeline(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    try:
        w.resize(1400, 900)
        w.show()
        w.import_media([str(media["bands"])])
        w.append_media("m1")
        c = w.project.video_tracks()[0].clips[0]
        long_s = max(0.5, c.frames / w.project.rate - 0.5)          # just under the clip: it counts as boring
        w.answers["boring"] = {"on": True, "long": long_s, "short": 0.2}
        w.acts["boringdetector"].trigger()
        assert w.tl.boring == {c.id: "boring"}
        assert settings.get("boring_on", "0") == "1"
        qapp.processEvents()
        img = QImage(w.tl.size(), QImage.Format.Format_ARGB32)
        w.tl.render(img)
        w.answers["boring"] = {"on": False, "long": long_s, "short": 0.2}
        w.boring_detector()
        assert w.tl.boring == {} and w.cut_page.overview.boring == {}
        plain = QImage(w.tl.size(), QImage.Format.Format_ARGB32)
        w.tl.render(plain)
        assert img != plain                                         # the hatching was drawn
        w.boring_detector({"on": True, "long": 1, "short": 3})
        assert w.said[-1][0] == "warning"
    finally:
        settings.set("boring_on", "0")
        w.player.stop()
        w.close()
