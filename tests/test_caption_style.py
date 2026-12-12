"""A subtitle track's caption style (Resolve's Track tab), from the track menu's Caption Style…: the burned-in
captions really change (a bigger size covers more rows, a higher position moves them up, the text colour is used),
values are checked and clamped, a default value isn't stored, and it's one Undo step."""
import pytest

from pr7ve import subtitles
from pr7ve.edits import EditError
from pr7ve.main_window import MainWindow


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
    st = w.project.add_track("subtitle")
    subtitles.add(w.project, st.id, 0, 50, "HELLO THERE")
    w.project.track(st.id).props.update(bg=0.0)                 # no box: the text alone shows
    w._rebuild()
    w.st = st.id
    qapp.processEvents()
    yield w
    w.player.stop()
    w.close()


def text_rows(win, test=lambda c: c.red() > 160 and c.green() > 160 and c.blue() > 160):
    win.seek(10)
    img = win.viewer.image
    rows = [y for y in range(img.height()) if any(test(img.pixelColor(x, y)) for x in range(0, img.width(), 2))]
    return rows


def test_size_position_and_colour_change_the_burned_captions(qapp, win):
    before = text_rows(win)
    assert before
    s = subtitles.style(win.project.track(win.st))
    win.answers["caption_style"] = dict(s, size=s["size"] * 2)
    win.track_action(win.st, "caption_style")
    bigger = text_rows(win)
    assert len(bigger) > len(before) * 1.6                         # about twice as tall
    win.answers["caption_style"] = dict(subtitles.style(win.project.track(win.st)), position=0.3)
    win.track_action(win.st, "caption_style")
    higher = text_rows(win)
    assert max(higher) < min(bigger)                                # moved up, clear of where it was
    win.answers["caption_style"] = dict(subtitles.style(win.project.track(win.st)), color="#FF6A00")
    win.track_action(win.st, "caption_style")
    assert not text_rows(win)                                       # no white text left ...
    assert text_rows(win, lambda c: c.red() > 200 and 60 < c.green() < 150 and c.blue() < 60)   # ... orange now
    win.acts["undo"].trigger()
    assert subtitles.style(win.project.track(win.st))["color"] == "#FFFFFF"


def test_values_are_checked(qapp, win):
    p = win.project
    subtitles.set_style(p, win.st, size=9999, position=-1)
    s = subtitles.style(p.track(win.st))
    assert s["size"] == subtitles.STYLE_RANGES["size"][1] and s["position"] == 0.0
    subtitles.set_style(p, win.st, size=subtitles.STYLE["size"])
    assert "size" not in p.track(win.st).props                      # back to the default: not stored
    with pytest.raises(EditError):
        subtitles.set_style(p, win.st, color="red")
    with pytest.raises(EditError):
        subtitles.set_style(p, p.video_tracks()[0].id, size=50)
