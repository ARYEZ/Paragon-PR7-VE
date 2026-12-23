"""Copy / Paste Timecode (0.442.0): the viewer's timecode on the clipboard as text, and a timecode on the clipboard
taken as where the playhead goes; the right-click menu offers paste only when the clipboard holds one."""
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from pr7ve.main_window import MainWindow


def test_copy_paste(qapp, media):
    w = MainWindow(audio=False)
    w._autosave.stop()
    w.import_media([str(media["red"])])
    w.append_media("m1")
    w.seek(30)
    text = w.copy_timecode()
    assert QApplication.clipboard().text() == text == w.tc.text()
    w.seek(5)
    assert w.paste_timecode() and w.player.position == 30
    QApplication.clipboard().setText("not a timecode")
    w.answers["say"] = lambda kind, t: None
    assert not w.paste_timecode() and w.player.position == 30
    seen = []
    w.answers["tc_menu"] = lambda payload: seen.append(payload) or None
    press = QMouseEvent(QMouseEvent.Type.MouseButtonPress, QPointF(5, 5), QPointF(5, 5),
                        Qt.MouseButton.RightButton, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier)
    w._tc_press(press)
    assert seen == [False]
    w.copy_timecode()
    w.answers["tc_menu"] = "paste"
    w.seek(2)
    w._tc_press(press)
    assert w.player.position == 30                 # the copied frame 30, from frame 2
    QApplication.clipboard().clear()
    w.answers["unsaved"] = "discard"
    w.close()
