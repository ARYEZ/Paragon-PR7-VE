"""Resolve's Gallery (COLOR page): Grab Still keeps the graded frame and the whole grade, a double-click applies it to
another clip (checked on MLT's own frame), the reference wipe shows the still on the left, labels, delete, Undo, and
stills saved in the .pr7ve file."""

from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest

from test_color import settle, win  # noqa: F401  (the COLOR page's window fixture)

from pr7ve import gallery
from pr7ve.project import EditError, Project
import pytest


def px(win, frame, fx=0.5, fy=0.5):
    return win.timeline.producer.picture(frame, 320, 180).pixel(int(320 * fx), int(180 * fy))[:3]


def grey(c, tol=30):
    return max(c) - min(c) <= tol


def red(c):
    return c[0] > 150 and c[1] < 80 and c[2] < 80


def test_gallery_engine_labels_apply_and_file(tmp_path):
    p = Project(320, 180)
    m = p.add_media(str(tmp_path / "a.mp4"), {"frames": 50, "width": 320, "height": 180, "audio": False,
                                               "video": True})
    p.place(m.id, "v1", None, 0)
    clip = p.tracks[0].clips[0]
    with pytest.raises(EditError):
        gallery.grab(p, clip, 0, b"")
    clip.props.update(saturation=0.0, nodes=[{"grade": {"gain": [1.2, 1, 1]}, "window": None, "on": True}])
    s1 = gallery.grab(p, clip, 10, b"\xff\xd8jpeg")
    s2 = gallery.grab(p, clip, 20, b"\xff\xd8jpeg2")
    assert [s1["label"], s2["label"]] == ["1.1.1", "1.2.1"] and s1["id"] != s2["id"]
    assert gallery.picture(s2) == b"\xff\xd8jpeg2"
    clip.props.update(saturation=1.0, nodes=[])               # the clip changes; the still keeps its grade
    assert s1["grade"]["saturation"] == 0.0 and s1["grade"]["nodes"][0]["grade"]["gain"] == [1.2, 1, 1]
    assert gallery.apply(p, s1["id"], [clip.id]) == 1
    assert clip.get("saturation") == 0.0 and len(clip.get("nodes")) == 1
    gallery.rename(p, s1["id"], "  hero   look ")
    assert s1["label"] == "hero look"
    with pytest.raises(EditError):
        gallery.rename(p, s1["id"], "  ")
    again = Project.from_dict(p.to_dict())                    # stills travel in the file, pictures included
    assert [s["label"] for s in again.stills] == ["hero look", "1.2.1"]
    assert gallery.picture(again.stills[1]) == b"\xff\xd8jpeg2"
    assert gallery.next_label(again) == "1.3.1"
    gallery.delete(again, [s1["id"]])
    assert [s["id"] for s in again.stills] == [s2["id"]]
    with pytest.raises(EditError):
        gallery.apply(again, s1["id"], [clip.id])             # gone
    with pytest.raises(EditError):
        gallery.apply(again, s2["id"], ["nope"])              # no video clip to apply to
    assert again.new_id("g") not in {s["id"] for s in again.stills}


def test_grab_apply_wipe_undo(win, tmp_path):
    win.seek(130)                                             # the red clip (100..159)
    win.acts["page_color"].trigger()
    win.color.set_value("saturation", 0.0)                    # the red clip graded grey
    settle(win)
    assert grey(px(win, 130))
    win.player.show_current()
    win.acts["grabstill"].trigger()                           # Ctrl+Alt+G
    stills = win.project.stills
    assert len(stills) == 1 and stills[0]["label"] == "1.1.1" and stills[0]["grade"]["saturation"] == 0.0
    assert win.color.strips.currentWidget() is win.color.gallery   # the gallery opens
    still = win.color.still_image(stills[0]["id"])
    assert still is not None and grey(still.pixelColor(still.width() // 2, still.height() // 2).getRgb()[:3])
    win.undo()                                                # Grab Still is one Undo step
    assert win.project.stills == []
    win.redo()
    assert len(win.project.stills) == 1

    win.seek(50)                                              # the colour bands clip: ungraded
    win.player.show_current()
    before = px(win, 50)
    assert not grey(before)
    g = win.color.gallery
    x = 4 + 10
    QTest.mouseDClick(g, Qt.MouseButton.LeftButton, pos=QPointF(x, 20).toPoint())   # double-click = Apply Grade
    settle(win)
    assert win.project.track("v1").clips[0].get("saturation") == 0.0
    assert grey(px(win, 50))                                  # MLT's frame: the still's grade on the bands
    win.undo()
    settle(win)
    assert px(win, 50) == before

    win.seek(130)
    win.player.show_current()
    win.color.set_value("saturation", 1.0)                    # red again, so the wipe shows grey | red
    settle(win)
    win.player.show_current()
    win.acts["wipe"].trigger()                                # Ctrl+W
    assert win.color.wipe_key.isChecked() and win.viewer.split == 0.5 and win.viewer.split_label == "STILL 1.1.1"
    win.viewer.grab()                                         # paints the line and the still's name
    img = win.viewer.image
    left = img.pixelColor(img.width() // 4, img.height() // 2).getRgb()[:3]
    right = img.pixelColor(3 * img.width() // 4, img.height() // 2).getRgb()[:3]
    assert grey(left) and red(right)
    win.acts["wipe"].trigger()
    assert win.viewer.split is None
    right_only = win.viewer.image.pixelColor(img.width() // 4, img.height() // 2).getRgb()[:3]
    assert red(right_only)

    sid = win.project.stills[0]["id"]
    win.answers["still_menu"] = "rename"
    win.answers["still_label"] = "GREY LOOK"
    win.color.still_menu(sid)
    assert win.project.stills[0]["label"] == "GREY LOOK" and g.items[0][1] == "GREY LOOK"
    path = tmp_path / "graded.pr7ve"
    win.project.save(path)
    assert Project.load(path).stills[0]["label"] == "GREY LOOK"
    win.answers["still_menu"] = "delete"
    win.color.still_menu(sid)
    assert win.project.stills == [] and g.items == [] and not win.color.wipe_key.isEnabled()
    win.acts["wipe"].trigger()                                # nothing to wipe against: said
    assert any("Grab a still first" in t for t in win.said_list)


def test_stills_live_on_the_page_only(win):
    win.seek(130)
    win.acts["grabstill"].trigger()                           # on the EDIT page: nothing happens
    assert win.project.stills == []
