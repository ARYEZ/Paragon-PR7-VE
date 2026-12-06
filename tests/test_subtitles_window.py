"""Subtitles in the real window (offscreen): Add Subtitle Track and its lane on top, Add Subtitle at the playhead (its
words asked for, cancel leaves nothing), double-click to edit, what the viewer shows, Import / Export Subtitle (and
what's hard to read said), media refused on a subtitle lane, and DELIVER's Subtitles choice."""
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from pr7ve import subtitles
from pr7ve.main_window import MainWindow
from pr7ve.timeline_view import NAME_H

SRT = "1\n00:00:00,400 --> 00:00:01,200\nFirst\n\n2\n00:00:02,000 --> 00:00:02,200\nToo quick\n\n"


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["red"])])
    w.edit(lambda p: p.place(p.files()[0].id, "v1", "a1", 0), "Place")
    w.tl.ppf = 12.0
    w.tl.first = 0
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def captions(win):
    return [(c.start, c.end, subtitles.text(c)) for t in subtitles.tracks(win.project) for c in t.clips]


def test_add_track_add_caption_and_cancel(win):
    win.acts["addsubtitletrack"].trigger()
    assert [t.name for t in win.tl.lanes()] == ["ST1", "V1", "A1"]                    # Resolve's: subtitles on top
    win.seek(10)
    steps = len(win.history.undo_stack)
    win.answers["caption"] = lambda a: a["text"].replace("Subtitle", "Hello\n  there ")
    win.acts["addsubtitle"].trigger()
    assert captions(win) == [(10, 85, "Hello\nthere")]                                # trimmed, one line break kept
    assert len(win.history.undo_stack) == steps + 2                                    # add, then its words
    assert subtitles.at(win.project, 20) == ["Hello\nthere"]
    win.seek(100)
    win.answers["caption"] = None                                                       # cancelled: nothing left
    win.acts["addsubtitle"].trigger()
    assert captions(win) == [(10, 85, "Hello\nthere")]
    win.answers["caption"] = ""                                                         # emptied: nothing left either
    win.acts["addsubtitle"].trigger()
    assert len(captions(win)) == 1


def test_add_subtitle_makes_a_track_and_double_click_edits(win, qapp):
    win.answers["caption"] = "Made"
    win.seek(5)
    win.acts["addsubtitle"].trigger()                                                   # no subtitle track yet: ST1
    assert [t.name for t in subtitles.tracks(win.project)] == ["ST1"] and captions(win)[0][2] == "Made"
    asked = []
    win.answers["caption"] = lambda a: (asked.append(a), "Changed")[1]
    i = [t.kind for t in win.tl.lanes()].index("subtitle")
    c = subtitles.tracks(win.project)[0].clips[0]
    r = win.tl.clip_rect(i, c)
    QTest.mouseDClick(win.tl, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                      QPoint(int(r.center().x()), int(r.top() + NAME_H)))
    assert asked[0]["text"] == "Made" and asked[0]["where"] == "00:00:00:05"
    assert captions(win)[0][2] == "Changed" and win.tl.selected == {c.id}
    win.acts["undo"].trigger()
    assert captions(win)[0][2] == "Made"


def test_import_export_and_problems(win, tmp_path):
    src = tmp_path / "in.srt"
    src.write_text(SRT, encoding="utf-8")
    win.answers["subtitle_open_path"] = str(src)
    win.acts["import_subtitle"].trigger()
    assert captions(win) == [(10, 30, "First"), (50, 55, "Too quick")]
    assert win.said[-1][0] == "warning" and "less than 0.8 s" in win.said[-1][1] and "2 subtitles are on ST1" in \
        win.said[-1][1]
    win.answers["subtitle_save_path"] = lambda name: str(tmp_path / f"{name}.srt")
    win.acts["export_subtitle"].trigger()
    assert (tmp_path / "ST1.srt").read_bytes() == SRT.replace("\n", "\r\n").encode()
    bad = tmp_path / "bad.srt"
    bad.write_text("nothing here", encoding="utf-8")
    steps = len(win.history.undo_stack)
    win.import_subtitle(str(bad))
    assert "no subtitles" in win.said[-1][1] and len(win.history.undo_stack) == steps   # refused: no Undo step
    win.edit(lambda p: p.tracks.remove(subtitles.tracks(p)[0]), "Remove")
    win.acts["export_subtitle"].trigger()
    assert "no subtitles" in win.said[-1][1]


def test_media_is_refused_on_a_subtitle_lane_and_deliver_choice(win, qapp):
    win.acts["addsubtitletrack"].trigger()
    from PySide6.QtCore import QMimeData, QPointF
    from PySide6.QtGui import QDragMoveEvent
    from pr7ve.timeline_view import MEDIA_MIME
    md = QMimeData()
    md.setData(MEDIA_MIME, win.project.files()[0].id.encode())
    y = win.tl.lane_rect(0).center().y()                                                # ST1, the top lane
    e = QDragMoveEvent(QPointF(300, y).toPoint(), Qt.DropAction.CopyAction, md, Qt.MouseButton.LeftButton,
                       Qt.KeyboardModifier.NoModifier)
    win.tl.dragMoveEvent(e)
    assert win.tl._drop is None
    win.show_page("DELIVER")
    combo = win.deliver.combos["subtitles"]
    assert combo.currentData() == "off"
    combo.setCurrentIndex(combo.findData("burn"))
    assert win.deliver.settings.subtitles == "burn"
