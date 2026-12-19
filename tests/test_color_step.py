"""Up / Down on the COLOR page (Resolve's previous / next clip): the playhead goes to the start of the clip before /
after the current one in the clip strip's order, following the clip filter; elsewhere they stay Previous / Next Edit."""
from test_color import win  # noqa: F401  (fixture)

from pr7ve import settings


def test_up_and_down_step_through_clips(win):
    p = win.project
    bands, red = p.track("v1").clips
    v2 = p.add_track("video")
    p.place(bands.media, v2.id, None, red.start + 5, 0, 9)      # a clip on V2 starting inside red
    win._rebuild()
    top = p.track(v2.id).clips[0]
    win.acts["page_color"].trigger()
    win.seek(0)
    win.acts["nextedit"].trigger()                              # Down
    assert win.player.position == red.start and win.color.clip_here().id == red.id
    win.acts["nextedit"].trigger()
    assert win.player.position == top.start and win.color.clip_here().id == top.id
    win.acts["nextedit"].trigger()                              # the last clip: stays
    assert win.player.position == top.start
    win.acts["prevedit"].trigger()                              # Up
    assert win.color.clip_here().id == red.id
    settings.set("color_clip_filter", "track")                  # the filter: V1's clips only
    win.acts["nextedit"].trigger()
    assert win.color.clip_here().id == red.id
    win.acts["prevedit"].trigger()
    assert win.player.position == 0 and win.color.clip_here().id == bands.id
    settings.set("color_clip_filter", "all")


def test_edit_page_keeps_previous_next_edit(win):
    bands, red = win.project.track("v1").clips
    win.seek(5)
    win.acts["nextedit"].trigger()
    assert win.player.position == bands.end
