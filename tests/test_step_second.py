"""Shift+Left / Shift+Right (0.438.0): the playhead a second back or on (Resolve's), held at the start and the end."""


def test_a_second_each_way(qapp, media):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w._autosave.stop()
    w.import_media([str(media["bands"])])
    w.append_media("m1")
    fps = round(w.project.rate)
    assert w.acts["nextsecond"].shortcut().toString() == "Shift+Right"
    assert w.acts["prevsecond"].shortcut().toString() == "Shift+Left"
    w.seek(10)
    w.acts["nextsecond"].trigger()
    assert w.player.position == 10 + fps
    w.acts["prevsecond"].trigger()
    w.acts["prevsecond"].trigger()
    assert w.player.position == 0                        # held at the start
    w.go_end()
    w.acts["nextsecond"].trigger()
    assert w.player.position == w.project.length         # held at the end
    w.answers["unsaved"] = "discard"
    w.close()
