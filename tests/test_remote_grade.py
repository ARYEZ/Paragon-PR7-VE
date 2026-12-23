"""Resolve's Remote Grades: clips of one file set to use the remote grade share it in every timeline (a grade change on
one reaches the others, also in a stored timeline, and after switching to it); a local clip of the same file keeps its
own grade; switching a clip to remote takes the grade the file's remote clips already have; the COLOR page's menu
items, one Undo step each, and a rendered frame that follows."""
import pytest

from test_color import mlt_px, settle, win  # noqa: F401  (fixture)

from pr7ve import remotegrade, timelines
from pr7ve.project import EditError, Project


def two_uses():
    p = Project()
    m = p.add_media("/x/a.mp4", {"frames": 100, "video": True, "audio": False, "width": 320, "height": 180})
    v1 = p.video_tracks()[0].id
    a = p.place(m.id, v1, None, 0)[0].id
    b = p.place(m.id, v1, None, 100)[0].id
    return p, m, a, b


def test_a_change_reaches_the_other_remote_clips_in_every_timeline():
    p, m, a, b = two_uses()
    first = p.timeline
    other = timelines.new(p, "Edit 2")
    timelines.switch(p, other)
    c = p.place(m.id, p.video_tracks()[0].id, None, 0)[0].id
    assert remotegrade.set_remote(p, [c], True) == 1
    timelines.switch(p, first)
    assert remotegrade.set_remote(p, [a], True) == 1                 # c (stored) was first: a takes its grade
    p.set_props([a], saturation=0.25)
    assert p.find(b)[1].get("saturation") == 1.0                     # local: untouched
    timelines.switch(p, other)
    assert p.find(c)[1].get("saturation") == 0.25                    # the stored timeline's clip followed
    p.set_props([c], gain=(1.2, 1.0, 1.0))
    timelines.switch(p, first)
    assert tuple(p.find(a)[1].get("gain")) == (1.2, 1.0, 1.0)


def test_switching_on_takes_the_remote_grade_and_off_keeps_it():
    p, m, a, b = two_uses()
    remotegrade.set_remote(p, [a], True)
    p.set_props([a], contrast=1.4)
    p.set_props([b], contrast=0.7)
    remotegrade.set_remote(p, [b], True)
    assert p.find(b)[1].get("contrast") == 1.4
    remotegrade.set_remote(p, [b], False)
    p.set_props([a], contrast=1.1)
    assert p.find(b)[1].get("contrast") == 1.4                       # local again: keeps what it had
    assert Project.from_dict(p.to_dict()).find(a)[1].props.get(remotegrade.KEY) is True
    with pytest.raises(EditError):
        remotegrade.set_remote(p, [p.add_title("basic", p.video_tracks()[0].id, 300).id], True)


def test_the_menu_and_a_rendered_frame(win):  # noqa: F811
    win.acts["page_color"].trigger()
    bands, red = win.project.track("v1").clips
    m = win.project.media[bands.media]
    copy_id = win.project.place(m.id, "v1", None, win.project.length)[0].id
    win.edit(lambda p: None, "rebuild")
    for cid in (bands.id, copy_id):
        win.color.choose(cid)
        win.acts["remotegrade"].trigger()
    win.color.choose(bands.id)
    win.color._clip_edit(lambda c: {"saturation": 0.0}, "Grey")
    settle(win)
    copy_clip = win.project.find(copy_id)[1]
    assert copy_clip.get("saturation") == 0.0
    px = mlt_px(win, copy_clip.start + 10)
    assert max(px) - min(px) <= 6                                    # the copy renders grey too
    win.undo()
    assert win.project.find(copy_id)[1].get("saturation") == 1.0
    win.color.choose(copy_id)
    win.acts["localgrade"].trigger()
    assert not remotegrade.is_remote(win.project.find(copy_id)[1])


def test_remote_versions_follow():
    """Remote Versions (0.385.0): a version made or chosen on one remote clip is the file's other remote clips' too;
    a local clip keeps its own."""
    from pr7ve import versions
    p, m, a, b = two_uses()
    c = p.place(m.id, p.video_tracks()[0].id, None, 200)[0].id         # stays local
    remotegrade.set_remote(p, [a, b], True)
    p.set_props([a], saturation=0.5)
    p.set_props([a], **versions.create(p.find(a)[1]))                  # Version 2, a copy, shown
    p.set_props([a], saturation=0.2)
    cb = p.find(b)[1]
    assert [v["name"] for v in versions.listing(cb)] == ["Version 1", "Version 2"]
    assert versions.current(cb) == 1 and cb.get("saturation") == 0.2
    p.set_props([b], **versions.switch(cb, 0))                         # back to Version 1 on the other clip
    ca = p.find(a)[1]
    assert versions.current(ca) == 0 and ca.get("saturation") == 0.5
    assert len(versions.listing(p.find(c)[1])) == 1 and p.find(c)[1].get("saturation") == 1.0
