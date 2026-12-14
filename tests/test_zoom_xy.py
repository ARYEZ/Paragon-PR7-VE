"""Zoom X / Zoom Y (0.165.0, Resolve's chain in Transform): linked, Zoom Y follows Zoom X (a stored zoom_y is
ignored); unlinked, the picture stretches: a rendered frame is full width and half height. Unlinking starts Zoom Y
where Zoom X is (keys too), linking drops it; the inspector's key is one Undo step; the on-screen box follows."""
from pr7ve import build, edits, keys, onscreen
from test_composite import near, pics, stack  # noqa: F401  (pics is a fixture)
from test_flip import quarters, win  # noqa: F401  (fixtures)

W, H = 320, 180
ORANGE, GREY = (255, 128, 64), (128, 128, 128)


def px(eng, p, x, y, n=30):
    return build.Timeline(eng, p).producer.picture(n).pixel(x, y)[:3]


def test_linked_ignores_a_stored_zoom_y(eng, pics):
    p, c = stack(eng, pics, "normal")
    c.props["zoom_y"] = 0.5                      # left over: linked clips play `zoom` both ways
    assert keys.zoom_xy(c, 0) == (1.0, 1.0)
    assert near(px(eng, p, 160, 20), ORANGE)


def test_unlinked_stretches_the_picture(eng, pics):
    p, c = stack(eng, pics, "normal")
    c.props.update(zoom_unlinked=True, zoom=1.0, zoom_y=0.5)
    assert near(px(eng, p, 160, 20), GREY)       # above the half-height picture
    assert near(px(eng, p, 160, 160), GREY)
    assert near(px(eng, p, 5, 90), ORANGE)       # still full width
    assert near(px(eng, p, 314, 90), ORANGE)
    c.props.update(zoom=0.5, zoom_y=1.0)
    assert near(px(eng, p, 30, 90), GREY) and near(px(eng, p, 160, 5), ORANGE)


def test_unlink_copies_zoom_and_link_drops_zoom_y(eng, pics):
    p, c = stack(eng, pics, "normal")
    c.props["zoom"] = 1.4
    keys.put(c, "zoom", 0, 1.0)
    keys.put(c, "zoom", 20, 2.0)
    assert edits.set_zoom_link(p, {c.id}, False) == 1
    assert c.get("zoom_unlinked") and c.props["zoom_y"] == 1.4
    assert c.props["keys"]["zoom_y"] == c.props["keys"]["zoom"]
    assert keys.zoom_key(c, "zoom_y") == "zoom_y"
    edits.set_zoom_link(p, {c.id}, True)
    assert "zoom_y" not in c.props and "zoom_y" not in c.props["keys"] and not c.get("zoom_unlinked")
    assert keys.zoom_key(c, "zoom_y") == "zoom"
    try:
        edits.set_zoom_link(p, {c.id}, True)     # nothing to change
        raise AssertionError("expected EditError")
    except edits.EditError:
        pass


def test_box_and_corner_drag(eng, pics):
    p, c = stack(eng, pics, "normal")
    c.props.update(zoom_unlinked=True, zoom=1.0, zoom_y=0.5)
    corners, centre = onscreen.box(c, 30, W, H)
    assert centre == (160, 90) and corners[0] == (0, 45) and corners[2] == (320, 135)
    out = onscreen.dragged({"zoom": 1.0, "zoom_y": 0.5}, "corner2", (320, 135), (160, 45), (160, 90))
    assert out == {"zoom": 2.0, "zoom_y": 1.0}


def test_paste_attributes_carries_the_chain(eng, pics):
    p, c = stack(eng, pics, "normal")
    other = p.video_tracks()[1].clips[0]
    c.props.update(zoom_unlinked=True, zoom=1.0, zoom_y=0.5)
    edits.paste_attributes(p, edits.copy_clips(p, [c.id]), [other.id], {"zoom"})
    assert other.get("zoom_unlinked") and other.get("zoom_y") == 0.5


def test_inspector_link_key_and_zoom_y_knob(qapp, win):
    win.append_media("m1")
    cid = win.project.video_tracks()[0].clips[0].id
    win.tl.selected = {cid}
    win._rebuild()
    ins = win.inspector
    assert ins.link_key.isChecked()
    ins.knobs[("video", "zoom_y")].begin.emit()
    ins.knobs[("video", "zoom_y")].change.emit(1.5)          # linked: Zoom Y moves Zoom X
    c = win.project.find(cid)[1]
    assert c.get("zoom") == 1.5 and not c.get("zoom_unlinked")
    ins.link_key.click()                                       # unlink
    c = win.project.find(cid)[1]
    assert c.get("zoom_unlinked") and c.get("zoom_y") == 1.5 and not ins.link_key.isChecked()
    ins.knobs[("video", "zoom_y")].begin.emit()
    ins.knobs[("video", "zoom_y")].change.emit(0.75)
    c = win.project.find(cid)[1]
    assert c.get("zoom") == 1.5 and c.get("zoom_y") == 0.75
    win.acts["undo"].trigger()
    win.acts["undo"].trigger()
    c = win.project.find(cid)[1]
    assert not c.get("zoom_unlinked") and c.get("zoom") == 1.5 and ins.link_key.isChecked()
    assert not win.said
