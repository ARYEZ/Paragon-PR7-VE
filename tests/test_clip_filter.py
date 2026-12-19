"""The COLOR page's clip filter (Resolve's thumbnail timeline filter): the clip strip and the Lightbox show all clips,
the current track's, graded or ungraded ones, flagged ones or ones with markers; the current clip always stays; the
choice is remembered."""
from test_color import settle, win  # noqa: F401  (fixture)

from pr7ve import clipfilter, flags, settings


def strip_ids(win):
    return [it[0].id for it in win.color.strip.items]


def test_filters(win):
    win.acts["page_color"].trigger()
    bands, red = win.project.track("v1").clips
    win.color.choose(red.id)
    win.edit(lambda p: p.find(red.id)[1].props.update({"saturation": 0.0}), "Grey")
    settle(win)
    assert strip_ids(win) == [bands.id, red.id]
    win.acts["clipfilter_graded"].trigger()
    assert strip_ids(win) == [red.id] and settings.get("color_clip_filter") == "graded"
    assert win.acts["clipfilter_graded"].isChecked() and not win.acts["clipfilter_all"].isChecked()
    win.color.choose(bands.id)                                    # the current clip stays, ungraded or not
    assert strip_ids(win) == [bands.id, red.id]
    win.color.choose(red.id)
    win.acts["clipfilter_ungraded"].trigger()
    assert strip_ids(win) == [bands.id, red.id]                   # bands (ungraded) + red (current)
    win.color.set_clip_filter("flagged")
    assert strip_ids(win) == [red.id]
    win.edit(lambda p: flags.toggle(p, [bands.id], "orange"), "Flag")
    win.color.fill()
    assert strip_ids(win) == [bands.id, red.id]
    win.color.toggle_lightbox(True)
    assert [it[0].id for it in win.color._lightbox_items()] == [bands.id, red.id]
    win.color.toggle_lightbox(False)
    win.color.set_clip_filter("all")
    assert strip_ids(win) == [bands.id, red.id]


def test_current_track(win):
    p = win.project
    bands, red = p.track("v1").clips
    v2 = p.add_track("video")
    p.place(bands.media, v2.id, None, 300, 0, 9)
    top = p.track(v2.id).clips[0]
    clips = [bands, red, top]
    assert clipfilter.shown(p, clips, "track", red) == [bands, red]
    assert clipfilter.shown(p, clips, "track", top) == [top]
    assert clipfilter.shown(p, clips, "marked", None) == []
