"""Offline reference clip (0.416.0), as Resolve's: a movie linked to the timeline shows in the left viewer at the
timeline's frame, beside the timeline; Undo unlinks it; loading a source clip gives the viewer back. Real window."""
import pytest

from pr7ve import offline
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError
from pr7ve.sample import band


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"]), str(media["red"]), str(media["blue"])])   # m1, m2, m3
    qapp.processEvents()
    yield w
    w.player.stop()
    w.set_dual_viewer(False)
    w.answers["unsaved"] = "discard"
    w.close()


def centre(viewer):
    img = viewer.image
    c = img.pixelColor(img.width() // 2, img.height() // 2)
    return c.red(), c.green(), c.blue()


def close_to(a, b, tol=40):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def test_the_reference_follows_the_timelines_frame(win, qapp):
    win.append_media("m2")                                        # the timeline: red, 60 frames
    win.link_offline("m1")                                        # bands.mp4 as the reference
    assert win.show_offline and win.dual_viewer and win.acts["showoffline"].isChecked()
    assert win.source_label.text() == "OFFLINE · BANDS.MP4"
    for at in (5, 35, 52):
        win.seek(at)
        qapp.processEvents()
        assert close_to(centre(win.source_viewer), band(at)), at   # the reference's own frame at that point
        assert close_to(centre(win.viewer), (255, 0, 0))           # the timeline beside it
    win.undo()                                                    # unlinked: the mode goes with it
    qapp.processEvents()
    win.seek(10)
    qapp.processEvents()
    assert offline.of(win.project) is None and not win.show_offline


def test_a_source_clip_takes_the_viewer_back_and_rules(win, qapp):
    win.append_media("m2")
    win.link_offline("m1")
    win.pool.append.emit("m3")                                    # a source clip: the left viewer is the source again
    assert not win.show_offline and win.viewing == "source"
    assert win.source_label.text() == "SOURCE VIEWER"
    p = win.project
    with pytest.raises(EditError):
        offline.link(p, "nope")
    offline.link(p, "m1", offset=-10)                             # the reference starts 10 frames later
    assert offline.frame_for(p, 5) is None and offline.frame_for(p, 15) == 5
    assert offline.frame_for(p, 200) is None
    win.unlink_offline()
    assert offline.of(win.project) is None
