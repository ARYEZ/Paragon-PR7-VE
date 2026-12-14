"""Set / Clear Poster Frame (0.170.0, the media pool's right-click, as Resolve): the pool's thumbnail shows the chosen
frame of the clip (read again from the file: bands change colour every 10 frames), taken from where the pointer scrubs
the thumbnail or the source viewer's playhead; saved, one Undo step, cleared back to the automatic frame."""
from test_color import win  # noqa: F401  (fixture)

from pr7ve import edits
from pr7ve.project import EditError, Project


def thumb_colour(win, mid):
    img = win.analyser.thumbs[mid]
    c = img.pixelColor(img.width() // 2, img.height() // 2)
    return c.red(), c.green(), c.blue()


def source_colour(win, frame):
    pic = win.timeline.producer.picture(frame, 320, 180)          # m1 sits at 0..99 on the timeline
    return pic.pixel(160, 90)[:3]


def near(a, b, tol=12):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def test_edit_rules(win):
    p = win.project
    assert edits.set_poster(p, ["m1"], 500) == 1 and p.media["m1"].poster == 99      # clamped to the clip
    q = Project.from_dict(p.to_dict())
    assert q.media["m1"].poster == 99                                                # saved with the project
    assert edits.set_poster(p, ["m1"], None) == 1 and p.media["m1"].poster == -1
    try:
        edits.set_poster(p, ["m1"], None)
        raise AssertionError("expected EditError")
    except EditError:
        pass


def test_hover_frame_sets_the_thumbnail(win):
    auto = thumb_colour(win, "m1")
    assert near(auto, source_colour(win, 10))                 # a tenth of the way in
    win.pool.hover = ("m1", 0.555)                            # the pointer scrubbing the thumbnail
    assert win.poster_frame("m1") == 55
    win.set_poster("m1")
    assert win.project.media["m1"].poster == 55
    assert near(thumb_colour(win, "m1"), source_colour(win, 55))
    win.undo()                                                 # Undo reads the automatic frame again
    assert win.project.media["m1"].poster == -1 and near(thumb_colour(win, "m1"), auto)
    win.redo()
    win.clear_poster(["m1"])
    assert win.project.media["m1"].poster == -1 and near(thumb_colour(win, "m1"), auto)


def test_source_viewer_playhead_or_a_hint(win):
    win.pool.hover = None
    win.set_poster("m1")                                       # nothing points at a frame: it says how
    assert win.said_list and win.project.media["m1"].poster == -1
    win.load_source("m1")
    win.show_viewer("source")
    win.player.seek(72)
    assert win.poster_frame("m1") == 72
