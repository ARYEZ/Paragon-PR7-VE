"""Resolve's Take Selector (0.330.0): a timeline clip holds alternative takes and shows one at a time, keeping its
place and length; the linked sound follows; Finalize keeps the take shown. Checked on what MLT plays."""
import pytest

from pr7ve import build, takes
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError, Project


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
    w.import_media([str(media["bands"]), str(media["red"]), str(media["blue"])])
    w.append_media("m1")
    w.marks[:] = [None, None]
    w.seek(10)                                               # the playhead over the clip
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def px(win, frame):
    return win.timeline.producer.picture(frame, 320, 180).pixel(160, 90)[:3]


def red(c):
    return c[0] > 150 and c[1] < 80 and c[2] < 80


def shorten(win):
    """The bands clip cut to 40 frames (its linked sound too), so the 60-frame takes fit."""
    v = win.project.track("v1").clips[0]
    win.edit(lambda p: p.trim(v.id, "out", -60), "Trim")             # linked clips trim alike
    win.seek(10)
    return win.project.track("v1").clips[0]


def test_add_switch_and_finalize(win):
    v = shorten(win)
    assert v.frames == 40
    win.pool.view.clearSelection()
    win.pool.reveal(["m2"])
    win.tl.selected = {v.id}
    win.acts["addtake"].trigger()
    v = win.project.track("v1").clips[0]
    assert takes.label(win.project, v) == "TAKE 1/2" and v.media == "m1"
    win.acts["nexttake"].trigger()
    v = win.project.track("v1").clips[0]
    a = win.project.track("a1").clips[0]
    assert v.media == "m2" and v.start == 0 and v.frames == 40
    assert a.media == "m2" and a.frames == 40                 # the linked sound switched too
    assert red(px(win, 20))
    win.acts["prevtake"].trigger()
    assert win.project.track("v1").clips[0].media == "m1" and not red(px(win, 20))
    win.acts["nexttake"].trigger()
    win.acts["finalizetakes"].trigger()
    v = win.project.track("v1").clips[0]
    assert v.media == "m2" and takes.of(v) == []
    win.undo()
    assert takes.label(win.project, win.project.track("v1").clips[0]) == "TAKE 2/2"


def test_refusals(win):
    v = win.project.track("v1").clips[0]                     # 100 frames: the 60-frame red file is too short
    win.pool.reveal(["m2"])
    win.tl.selected = {v.id}
    win.acts["addtake"].trigger()
    assert "shorter than the clip" in win.said[-1][1]
    v = shorten(win)
    win.tl.selected = {v.id}
    win.pool.reveal(["m3"])                                  # blue has no sound: the linked sound can't follow
    win.acts["addtake"].trigger()
    win.acts["nexttake"].trigger()
    assert "no sound" in win.said[-1][1]
    assert win.project.track("v1").clips[0].media == "m1"


def test_the_take_left_remembers_its_in():
    p = Project(320, 180)
    from pr7ve.project import Media
    p.media["a"] = Media("a", "/a.mp4", "a", 200, audio=False)
    p.media["b"] = Media("b", "/b.mp4", "b", 200, audio=False)
    c = p.place("a", "v1", None, 0, 10, 49)[0]
    assert takes.add(p, c.id, "b", src_in=100) == 1
    takes.select(p, c.id, 1)
    assert (c.media, c.src_in, c.src_out) == ("b", 100, 139)
    c.src_in, c.src_out = 120, 159                          # a slip while take 2 shows
    takes.select(p, c.id, 0)
    assert (c.media, c.src_in) == ("a", 10)
    takes.select(p, c.id, 1)
    assert c.src_in == 120
    with pytest.raises(EditError):
        takes.select(p, c.id, 5)
