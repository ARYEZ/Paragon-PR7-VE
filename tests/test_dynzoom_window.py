"""Dynamic Zoom in the real window (offscreen): the inspector's DYNAMIC ZOOM section turns it on, a START / END slider
drag is one Undo step, SWAP and the ease change it, and MLT's frames show it (an end box past the picture's right edge
leaves black there on the last frame)."""
from test_fx_window import video_clip, win  # noqa: F401  (the effects tests' window fixture)

from pr7ve import dynzoom


def px(win, frame, fx):
    return win.timeline.producer.picture(frame, 320, 180).pixel(int(320 * fx), 90)[:3]


def black(c):
    return max(c) < 40


def red(c):
    return c[0] > 180 and c[1] < 70


def test_inspector_section_turns_it_on_and_the_frames_follow(qapp, win):
    win.append_media("m2")                                    # red, 60 frames
    c = video_clip(win)
    win.tl.selected = {c.id}
    win._selection_changed()
    panel = win.inspector.dynzoom
    assert panel.isVisibleTo(win.inspector) and not panel.body.isVisibleTo(win.inspector)
    panel.on_key.click()                                      # ON: Resolve's default push in
    assert dynzoom.of(video_clip(win)) is not None and panel.body.isVisibleTo(win.inspector)
    assert red(px(win, 59, 0.9))                              # the default end box (0.8) is inside the picture
    panel.begin.emit()                                        # a slider's press, then its moves: one Undo step
    for v in (0.7, 0.85, 1.0):
        panel.change.emit("end", 0, v)                        # the end box's centre to the right edge
    win._knob_timer.stop()
    win._rebuild()
    d = dynzoom.of(video_clip(win))
    assert d["end"][0] == 1.0
    assert red(px(win, 59, 0.2)) and black(px(win, 59, 0.9)) # past the picture's edge: black
    assert red(px(win, 0, 0.9))                               # the start box: all of it
    win.undo()                                                # the whole drag
    assert dynzoom.of(video_clip(win))["end"][0] == 0.5
    win.redo()
    panel.swap.emit()                                         # SWAP: black on the first frame instead
    assert black(px(win, 0, 0.9)) and red(px(win, 59, 0.9))
    panel.ease_box.setCurrentIndex(panel.ease_box.findData("inout"))
    panel.ease.emit("inout")
    assert dynzoom.of(video_clip(win))["ease"] == "inout"
    assert panel.ease_box.currentData() == "inout"
    panel.on_key.click()                                      # off: the plain picture, settings kept
    assert dynzoom.of(video_clip(win)) is None and red(px(win, 0, 0.9))
    assert video_clip(win).props["dynamic_zoom"]["ease"] == "inout"
