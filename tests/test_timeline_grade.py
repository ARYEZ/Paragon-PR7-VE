"""Resolve's Timeline grade: one grade over the whole open timeline, after every clip's own grade. Checked on real MLT
frames (the build), in the saved file, across timelines, and through the COLOR page's CLIP / TIMELINE switch."""
import json

from test_color import mlt_px, settle, win  # noqa: F401  (the COLOR page's window fixture)

from pr7ve import build, nodes, timelines
from pr7ve.project import TIMELINE_GRADE, Project

GREY = {"saturation": 0.0}


def _project(media):
    p = Project(320, 180)
    p.add_media(str(media["red"]), {"frames": 60, "video": True, "audio": True, "width": 320, "height": 180})
    p.add_media(str(media["blue"]), {"frames": 60, "video": True, "audio": False, "width": 320, "height": 180})
    p.place("m1", "v1", None, 0, 0, 29)
    p.place("m2", "v1", None, 30, 0, 29)
    return p


def _px(eng, p, frame, **kw):
    tl = build.Timeline(eng, p, {}, **kw)
    try:
        return tl.producer.picture(frame, 320, 180).pixel(160, 90)[:3]
    finally:
        tl.close()


def _grey(px):
    return max(px) - min(px) < 12


def test_the_timeline_grade_covers_every_clip(eng, media):
    p = _project(media)
    assert not _grey(_px(eng, p, 10)) and not _grey(_px(eng, p, 40))
    p.set_props([TIMELINE_GRADE], **nodes.node_props(p.timeline_clip(), 0, **GREY))
    assert p.timeline_grade["saturation"] == 0.0
    assert _grey(_px(eng, p, 10)) and _grey(_px(eng, p, 40))       # both clips, red and blue
    # bypass / the COLOR page's before frame leave it out, as they do a clip's
    assert not _grey(_px(eng, p, 10, ungraded={TIMELINE_GRADE}))
    assert not _grey(_px(eng, p, 10, ungraded=build.ALL))


def test_it_runs_after_the_clip_grades(eng, media):
    p = _project(media)
    red = p.track("v1").clips[0]
    p.set_props([red.id], gain=(0.2, 1.0, 1.0))           # the clip's own grade darkens the red ...
    dark = _px(eng, p, 10)
    p.set_props([TIMELINE_GRADE], gain=(2.0, 2.0, 2.0))   # ... and the timeline's then brightens what it made
    both = _px(eng, p, 10)
    assert dark[0] < 90 and abs(both[0] - min(255, dark[0] * 2)) < 30, (dark, both)


def test_saved_undone_and_kept_per_timeline(eng, media):
    p = _project(media)
    p.set_props([TIMELINE_GRADE], **GREY)
    q = Project.from_dict(json.loads(json.dumps(p.to_dict())))
    assert q.timeline_grade == {"saturation": 0.0} and _grey(_px(eng, q, 10))
    first = p.timeline
    second = timelines.new(p, "Timeline 2")
    assert p.timeline == second and p.timeline_grade == {}          # a new timeline starts ungraded
    p.place("m1", "v1", None, 0, 0, 29)
    assert not _grey(_px(eng, p, 10))
    timelines.switch(p, first)
    assert p.timeline_grade == {"saturation": 0.0} and _grey(_px(eng, p, 10))
    copy_id = timelines.duplicate(p, first)
    timelines.switch(p, copy_id)
    assert p.timeline_grade == {"saturation": 0.0}                   # a duplicate keeps it
    # an old project (no timeline_grade) opens with none
    d = p.to_dict()
    d.pop("timeline_grade")
    assert Project.from_dict(d).timeline_grade == {}


def test_the_color_page_switch(win):  # noqa: F811
    win.seek(130)                                          # the red clip (100..159)
    win.acts["page_color"].trigger()
    page = win.color
    red = win.project.track("v1").clips[1]
    page.level_keys["timeline"].click()
    assert page.level == "timeline" and win.acts["timelinegrade"].isChecked()
    assert page.current().id == TIMELINE_GRADE
    assert "TIMELINE GRADE" in page.status()
    page.set_value("saturation", 0.0)                       # a scrub on the timeline grade
    assert win.project.timeline_grade["saturation"] == 0.0
    assert "saturation" not in red.props                    # the clip's own grade is untouched
    assert _grey(page.preview.pixelColor(page.preview.width() // 2, page.preview.height() // 2).getRgb()[:3])
    settle(win)
    assert _grey(mlt_px(win, 130)) and _grey(mlt_px(win, 30))       # every clip, from MLT
    win.undo()
    assert "saturation" not in win.project.timeline_grade and not _grey(mlt_px(win, 130))
    win.redo()
    assert _grey(mlt_px(win, 130))
    page.level_keys["clip"].click()                         # back to the clip: its own (empty) grade
    assert page.level == "clip" and page.current().id == red.id
    assert not win.acts["timelinegrade"].isChecked()
    win.acts["page_edit"].trigger()
    win.acts["timelinegrade"].trigger()                     # the menu from EDIT opens COLOR on the timeline grade
    assert win.page == "COLOR" and page.level == "timeline"
    win.acts["resetgrade"].trigger()
    settle(win)
    assert win.project.timeline_grade.get("saturation", 1.0) == 1.0 and not _grey(mlt_px(win, 130))
