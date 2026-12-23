"""Resolve's Detail Zoom: about DETAIL_SECONDS either side of the playhead fill the timeline, the playhead in the
middle; pressed again it goes back to the zoom it came from; another zoom forgets the way back."""
from test_window import win  # noqa: F401  (fixture)


def test_detail_zoom_and_back(win):  # noqa: F811
    tl = win.tl
    tl.fit()
    before = (tl.ppf, tl.first)
    tl.playhead = 60
    win.acts["detailzoom"].trigger()
    fps = win.project.rate
    shown = tl.visible_frames()
    assert abs(shown - 2 * tl.DETAIL_SECONDS * fps) <= 2
    assert abs(tl.first + shown / 2 - 60) <= 2
    win.acts["detailzoom"].trigger()
    assert (tl.ppf, tl.first) == before
    win.acts["detailzoom"].trigger()
    tl.zoom(1.5)
    after = (tl.ppf, tl.first)
    win.acts["detailzoom"].trigger()                 # a new close look, not a way back
    assert (tl.ppf, tl.first) != after
