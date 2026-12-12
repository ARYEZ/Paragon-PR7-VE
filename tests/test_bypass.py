"""Bypass Color Grades (Shift+D), as Resolve's: the viewer shows every clip without its grade (inside compound clips
too) while it's on; renders keep the grade; the project isn't changed and Undo has nothing to undo."""
from PySide6.QtGui import QColor, QImage

from pr7ve import build, compound
from pr7ve.main_window import MainWindow



def grey_png(path):
    img = QImage(320, 180, QImage.Format.Format_RGB32)
    img.fill(QColor(100, 100, 100))
    img.save(str(path))
    return path


def centre(tl, frame=5):
    return tl.producer.picture(frame, 320, 180).pixel(160, 90)[:3]


def test_bypass_shows_the_ungraded_picture_and_renders_keep_it(qapp, tmp_path):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append(text)
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    w.resize(1400, 900)
    w.show()
    try:
        w.import_media([str(grey_png(tmp_path / "grey.png"))])
        w.append_media("m1")
        clip = w.project.track("v1").clips[0]
        w.edit(lambda p: p.set_props([clip.id], gain=(2.0, 2.0, 2.0)), "Grade")
        graded = centre(w.timeline)
        assert min(graded) > 150                               # the grade brightens the grey
        steps = len(w.history.undo_stack)
        w.acts["bypassgrades"].trigger()
        assert w.bypass_grades and abs(centre(w.timeline)[0] - 100) <= 3
        assert w.timeline_ungraded() is build.ALL
        # a render builds its own timeline: the grade is still there
        render = build.Timeline(w.engine, w.project)
        assert min(centre(render)) > 150
        render.close()
        assert len(w.history.undo_stack) == steps             # nothing to undo: the project didn't change
        # inside a compound clip too
        w.edit(lambda p: compound.make(p, [clip.id], "Inner"), "Compound")
        assert abs(centre(w.timeline)[0] - 100) <= 3
        w.acts["bypassgrades"].trigger()
        assert not w.bypass_grades and min(centre(w.timeline)) > 150
    finally:
        w.player.stop()
        w.close()


def test_a_wheel_drag_on_the_color_page_stays_ungraded_while_bypassed(qapp, tmp_path):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    w.resize(1400, 900)
    w.show()
    try:
        w.import_media([str(grey_png(tmp_path / "grey.png"))])
        w.append_media("m1")
        w.seek(5)
        w.acts["page_color"].trigger()
        w.acts["bypassgrades"].trigger()
        w.color.set_value("gain", (2.0, 2.0, 2.0))
        img = w.color.preview
        c = img.pixelColor(img.width() // 2, img.height() // 2)
        assert abs(c.red() - 100) <= 3                                   # the viewer stays ungraded
        assert w.project.track("v1").clips[0].get("gain") == (2.0, 2.0, 2.0)    # the grade still changed
        assert "GRADES BYPASSED" in w.status_right.text()
    finally:
        w.player.stop()
        w.close()
