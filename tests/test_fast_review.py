"""Resolve's Fast Review (CUT page, 0.347.0): the clip played through faster the longer it is, In to Out when marked,
stopping at its end; played for real by the player thread."""
import pytest
from conftest import wait

from pr7ve import fastreview
from pr7ve.main_window import MainWindow


def test_speed_and_span():
    assert fastreview.speed(100, 25) == 1.0                      # 4 s: its own pace
    assert fastreview.speed(250 * 6, 25) == 6.0                  # a minute in ten seconds
    assert fastreview.speed(25 * 3600, 25) == fastreview.MAX_SPEED
    assert fastreview.span(100, [None, None], 50) == (0, 99)
    assert fastreview.span(100, [10, 40], 0) == (10, 40)
    assert fastreview.span(100, [10, None], 0) == (10, 99)
    assert fastreview.span(100, [40, 40], 0) is None and fastreview.span(0, [None, None], 0) is None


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
    w.import_media([str(media["bands"])])
    w.append_media("m1")
    qapp.processEvents()
    yield w
    w.player.stop()
    w.close()


def test_reviews_in_to_out_and_stops(qapp, win, monkeypatch):
    monkeypatch.setattr(fastreview, "REVIEW_SECONDS", 0.5)
    win.show_page("cut")
    assert "review" in win.cut_page.keys
    win.marks = [5, 40]
    win.seek(70)
    seen = []
    win.player.shown.connect(lambda _img, pos: seen.append(pos))
    win.cut_page.keys["review"].click()
    assert win.player.playing and win.player.speed > 1
    wait(lambda: not win.player.playing, 20)
    assert seen and min(seen) >= 5 and max(seen) == 40
    assert win.player.position == 40


def test_nothing_to_review(qapp, win):
    win.marks = [30, 30]
    win.acts["fastreview"].trigger()
    assert not win.player.playing and win.said[-1] == ("info", "There's nothing to review.")
