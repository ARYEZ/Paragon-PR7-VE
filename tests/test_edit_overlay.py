"""Resolve's edit overlay (0.431.0): a media pool clip dragged onto the timeline viewer shows the edit zones; dropping on
one makes that edit (from the pool even while the source viewer holds another clip), off the zones it overwrites; the
overlay is offered only while the viewer shows the timeline on EDIT / CUT."""
from PySide6.QtCore import QMimeData, QPointF, Qt
from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent

from pr7ve import player
from pr7ve.main_window import MainWindow
from pr7ve.timeline_view import MEDIA_MIME, SOURCE_MIME


def drop(w, how, mid, source=False):
    md = QMimeData()
    md.setData(MEDIA_MIME, mid.encode())
    if source:
        md.setData(SOURCE_MIME, b"{}")
    v = w.viewer
    rect = next(r for h, _l, r in v.zone_rects() if h == how) if how else None
    pos = rect.center() if rect else QPointF(2, 2)
    act, btn, mods = Qt.DropAction.CopyAction, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    enter = QDragEnterEvent(pos.toPoint(), act, md, btn, mods)
    v.dragEnterEvent(enter)
    if not enter.isAccepted():
        return False
    v.dragMoveEvent(QDragMoveEvent(pos.toPoint(), act, md, btn, mods))
    assert v._drop_hover == (how or "")
    v.dropEvent(QDropEvent(pos, act, md, btn, mods))
    return True


def test_mimes_match():
    assert player.DROP_MIME == MEDIA_MIME and player.DROP_SOURCE_MIME == SOURCE_MIME


def test_zones_make_edits(qapp, media):
    w = MainWindow(audio=False)
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"]), str(media["red"])])
    bands, red = (m.id for m in w.project.files())
    assert [h for h, _l, _r in w.viewer.zone_rects()] == ["insert", "overwrite", "replace", "fit", "top", "append",
                                                             "ripple"]
    w.edit(lambda p: p.place(bands, "v1", "a1", 0, 0, 49), "Place")
    w.pool.selected = lambda: [w.project.media[red]]
    w.seek(20)
    assert drop(w, "insert", red)
    v1 = sorted((c.start, c.media, c.frames) for c in w.project.track("v1").clips)
    assert (20, red, 60) in v1 and v1[-1][0] == 80                   # bands' second half moved on by red's 60 frames
    n = len(w.project.track("v1").clips)
    assert drop(w, "append", red)
    assert len(w.project.track("v1").clips) == n + 1 and w.project.track("v1").clips[-1].start == 110
    w.seek(0)
    assert drop(w, None, red)                                        # off the zones: overwrite at the playhead
    assert sorted(c.start for c in w.project.track("v1").clips)[0] == 0
    assert w.project.track("v1").clips[0].media == red or any(c.start == 0 and c.media == red
                                                              for c in w.project.track("v1").clips)
    w.viewer._drop_hover = "insert"                                  # the overlay paints (zones, the lit one)
    img = w.viewer.grab().toImage()
    rect = next(r for h, _l, r in w.viewer.zone_rects() if h == "insert")
    c = img.pixelColor(int(rect.left() + 8), int(rect.center().y()))
    assert c.red() > 150 and c.blue() < 120                         # the family gradient
    w.viewer._drop_hover = None
    w.show_page("COLOR")
    assert not drop(w, "insert", red)
    w.answers["unsaved"] = "discard"
    w.close()
