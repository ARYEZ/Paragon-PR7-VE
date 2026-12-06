"""The clipboard and edit keys in the real window (offscreen): Ctrl+C / X / V, Ctrl+Shift+V, Alt+V (its dialog's
answer), F9 / F10 / F11 / F12 with the media pool's clip and the timeline's In / Out, the COLOR page keeping Ctrl+C /
Ctrl+V for grades, Undo; checked on the timeline and on the frames it gives."""
import pytest
from conftest import band, close_to

from pr7ve.main_window import MainWindow

RED = (255, 0, 0)


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"]), str(media["red"])])
    w.edit(lambda p: p.place(p.files()[0].id, "v1", "a1", 0, 0, 49), "Place")
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def ids(win):
    bands, red = win.project.files()
    return bands.id, red.id


def px(win, frame):
    return win.timeline.producer.picture(frame, 320, 180).pixel(160, 90)[:3]


def v1(win):
    return [(c.media, c.start, c.src_in, c.frames) for c in win.project.track("v1").clips]


def choose(win, media_id):
    sm = win.pool.view.selectionModel()
    sm.clearSelection()
    for i in range(win.pool.model.rowCount()):
        idx = win.pool.model.index(i)
        if idx.data(256).id == media_id:
            sm.select(idx, sm.SelectionFlag.Select)


def test_keys_are_resolves_and_none_is_used_twice(win):
    keys = {"copy": "Ctrl+C", "cut": "Ctrl+X", "ripplecut": "Ctrl+Shift+X", "paste": "Ctrl+V",
            "pasteinsert": "Ctrl+Shift+V", "pasteattributes": "Alt+V", "insertclip": "F9", "overwriteclip": "F10",
            "replaceclip": "F11", "placeontop": "F12", "append": "Shift+F12"}
    for k, key in keys.items():
        assert win.acts[k].shortcut().toString() == key
    seen = {}
    for a in win.findChildren(type(win.acts["copy"])):
        for s in a.shortcuts():
            assert s.toString() not in seen, f"{s.toString()}: {a.text()} and {seen.get(s.toString())}"
            seen[s.toString()] = a.text()


def test_copy_paste_and_paste_insert(win):
    bands, _red = ids(win)
    win.tl.selected = {win.project.track("v1").clips[0].id}
    win.acts["copy"].trigger()
    assert len(win.clipboard.items) == 2                       # linked selection: its sound came along
    win.go_end()
    assert win.player.position == 50                            # the end: the first frame after the last clip
    win.acts["paste"].trigger()
    assert win.player.position == 100                           # the playhead after what was pasted
    win.acts["paste"].trigger()                                 # again: straight after, nothing overwritten
    assert v1(win) == [(bands, 0, 0, 50), (bands, 50, 0, 50), (bands, 100, 0, 50)]
    assert [c.start for c in win.project.track("a1").clips] == [0, 50, 100]
    assert win.tl.selected == {c.id for t in win.project.tracks for c in t.clips if c.start == 100}
    assert close_to(px(win, 55), band(5))
    win.seek(20)
    win.acts["pasteinsert"].trigger()
    assert v1(win) == [(bands, 0, 0, 20), (bands, 20, 0, 50), (bands, 70, 20, 30), (bands, 100, 0, 50),
                       (bands, 150, 0, 50)]
    assert close_to(px(win, 72), band(22))
    win.acts["undo"].trigger()
    assert v1(win) == [(bands, 0, 0, 50), (bands, 50, 0, 50), (bands, 100, 0, 50)]


def test_cut_and_ripple_cut(win):
    bands, red = ids(win)
    win.edit(lambda p: p.place(red, "v1", "a1", 50, 0, 19), "Place")
    first = win.project.track("v1").clips[0].id
    win.tl.selected = {first}
    win.acts["cut"].trigger()
    assert v1(win) == [(red, 50, 0, 20)]                        # a gap where it was
    win.acts["undo"].trigger()
    win.tl.selected = {win.project.track("v1").clips[0].id}
    win.acts["ripplecut"].trigger()
    assert v1(win) == [(red, 0, 0, 20)]                         # the gap closed
    win.seek(20)
    win.acts["paste"].trigger()
    assert v1(win) == [(red, 0, 0, 20), (bands, 20, 0, 50)]
    assert close_to(px(win, 25), band(5))


def test_paste_attributes_through_its_dialog(win):
    bands, red = ids(win)
    win.edit(lambda p: p.place(red, "v1", "a1", 60, 0, 29), "Place")
    src, dst = win.project.track("v1").clips
    win.edit(lambda p: p.set_props([src.id], zoom=0.5, opacity=40.0), "Look")
    win.tl.selected = {src.id}
    win.acts["copy"].trigger()
    asked = []
    win.answers["paste_attributes"] = lambda info: asked.append(info) or (["zoom"], False)
    win.tl.selected = {dst.id}
    win.acts["pasteattributes"].trigger()
    assert asked[0]["name"] == "bands.mp4" and asked[0]["video"] and asked[0]["audio"]
    d = win.project.find(dst.id)[1]
    assert d.props.get("zoom") == 0.5 and "opacity" not in d.props
    pic = win.timeline.producer.picture(70, 320, 180)
    assert close_to(pic.pixel(160, 90)[:3], RED) and not close_to(pic.pixel(20, 20)[:3], RED)   # red, half size
    win.answers["paste_attributes"] = None                      # Cancel: nothing changes
    n = len(win.history.undo_stack)
    win.acts["pasteattributes"].trigger()
    assert len(win.history.undo_stack) == n


def test_edit_keys_with_the_pool_and_marks(win):
    bands, red = ids(win)
    win.acts["insertclip"].trigger()                            # nothing chosen in the pool: says so
    assert "media pool" in win.said[-1][1]
    choose(win, red)
    win.seek(10)
    win.mark(0)
    win.seek(19)
    win.mark(1)                                                 # In 10, Out 19
    win.acts["overwriteclip"].trigger()                         # F10: 10 frames of red at 10
    assert v1(win) == [(bands, 0, 0, 10), (red, 10, 0, 10), (bands, 20, 20, 30)]
    assert win.marks == [None, None] and win.player.position == 20
    assert close_to(px(win, 15), RED) and close_to(px(win, 25), band(25))
    win.seek(5)
    win.acts["insertclip"].trigger()                            # F9 at the playhead: all 60 frames, the rest later
    assert v1(win)[:3] == [(bands, 0, 0, 5), (red, 5, 0, 60), (bands, 65, 5, 5)]
    assert win.player.position == 65
    choose(win, bands)
    win.seek(30)
    win.acts["replaceclip"].trigger()                           # F11: the red at 5-64 becomes bands, 60 frames
    assert v1(win)[1] == (bands, 5, 0, 60)
    assert close_to(px(win, 30), band(25))
    choose(win, red)
    win.seek(0)
    win.acts["placeontop"].trigger()                            # F12: a V2 over everything
    v2 = win.project.video_tracks()[1]
    assert [(c.media, c.start, c.frames) for c in v2.clips] == [(red, 0, 60)]
    assert close_to(px(win, 3), RED)


def test_color_page_keeps_its_grade_keys(win, qapp):
    _bands, red = ids(win)
    win.edit(lambda p: p.place(red, "v1", "a1", 50, 0, 29), "Place")
    first, second = win.project.track("v1").clips
    win.edit(lambda p: p.set_props([first.id], saturation=0.0), "Grade")
    win.show_page("COLOR")
    win.color.choose(first.id)
    qapp.processEvents()
    win.acts["copy"].trigger()                                  # Ctrl+C on COLOR: the grade, not clips
    assert not win.clipboard and win.color.clipboard["saturation"] == 0.0
    win.color.choose(second.id)
    win.acts["paste"].trigger()                                 # Ctrl+V: the grade onto the chosen clip
    assert win.project.find(second.id)[1].get("saturation") == 0.0
    assert len(win.project.track("v1").clips) == 2              # no clips pasted
