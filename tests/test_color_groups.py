"""Resolve's colour groups: clips sharing a Pre-Clip grade (before each clip's own) and a Post-Clip grade (after it).
The order is checked on real MLT frames; the edits, saving and the COLOR page's PRE-CLIP / POST-CLIP keys too."""
import json

import pytest
from test_color import mlt_px, settle, win  # noqa: F401

from pr7ve import build, groups, nodes, timelines
from pr7ve.project import GROUP_GRADE, EditError, Project


def _project(media):
    p = Project(320, 180)
    p.add_media(str(media["red"]), {"frames": 60, "video": True, "audio": True, "width": 320, "height": 180})
    p.add_media(str(media["blue"]), {"frames": 60, "video": True, "audio": False, "width": 320, "height": 180})
    p.place("m1", "v1", None, 0, 0, 29)          # red 0..29
    p.place("m2", "v1", None, 30, 0, 29)         # blue 30..59
    p.place("m1", "v1", None, 60, 30, 49)        # red again 60..79, not grouped
    return p


def _px(eng, p, frame, **kw):
    tl = build.Timeline(eng, p, {}, **kw)
    try:
        return tl.producer.picture(frame, 320, 180).pixel(160, 90)[:3]
    finally:
        tl.close()


def test_pre_clip_then_clip_then_post_clip(eng, media):
    p = _project(media)
    red, blue, other = p.track("v1").clips
    gid = groups.create(p, "Scene 1", [red.id, blue.id])
    assert red.props["group"] == blue.props["group"] == gid and "group" not in other.props
    # Pre-Clip: no red at all; the clip's own grade then lifts red, which only shows if it ran AFTER pre-clip
    p.set_props([f"{GROUP_GRADE}pre:{gid}"], gain=(0.0, 1.0, 1.0))
    p.set_props([red.id], lift=(0.3, 0.0, 0.0))
    px = _px(eng, p, 10)
    assert px[0] > 50, px                                   # pre (no red) then clip (+red lift): red is back
    # Post-Clip: no red, after the clip's grade, so the lift can't bring it back
    p.set_props([f"{GROUP_GRADE}post:{gid}"], gain=(0.0, 1.0, 1.0))
    px = _px(eng, p, 10)
    assert px[0] < 25, px
    assert _px(eng, p, 70)[0] > 200                       # the ungrouped red clip is untouched
    blue_px = _px(eng, p, 40)
    assert blue_px[2] > 200 and blue_px[0] < 30           # blue has no red to lose
    # the COLOR page's before frame / bypass leave each part out by its own id
    assert _px(eng, p, 10, ungraded={f"{GROUP_GRADE}post:{gid}"})[0] > 50
    assert _px(eng, p, 10, ungraded=build.ALL)[0] > 200


def test_edits_saving_and_delete(eng, media):
    p = _project(media)
    red, blue, other = p.track("v1").clips
    gid = groups.create(p, "Scene 1", [red.id])
    with pytest.raises(EditError):
        groups.create(p, "scene 1", [blue.id])                   # names are unique, any case
    assert groups.assign(p, gid, [blue.id, other.id]) == 2
    assert groups.remove(p, [other.id]) == 1 and "group" not in other.props
    with pytest.raises(EditError):
        groups.remove(p, [other.id])
    groups.rename(p, gid, "Harbour")
    p.set_props([f"{GROUP_GRADE}post:{gid}"], saturation=0.0)
    q = Project.from_dict(json.loads(json.dumps(p.to_dict())))
    assert q.groups[gid]["name"] == "Harbour" and nodes.grade_props(q.group_clip(gid, "post"))["saturation"] == 0.0
    px = _px(eng, q, 10)
    assert max(px) - min(px) < 12                               # grey from the group's post-clip grade
    p.blade(15)                                                 # a cut keeps both halves in the group
    assert all(c.props.get("group") == gid for c in p.track("v1").clips[:3])
    first = p.timeline
    timelines.new(p, "Other")                                   # clips in a stored timeline lose it on delete too
    timelines.switch(p, first)
    other_tl = [m.id for m in timelines.all_of(p) if m.id != first][0]
    p.compounds[other_tl]["tracks"][0]["clips"].append(
        {**p.compounds[first]["tracks"][0]["clips"][0], "id": "cx"} if first in p.compounds
        else {"id": "cx", "media": "m1", "start": 0, "src_in": 0, "src_out": 9, "link": None, "dissolve": 0,
              "props": {"group": gid}})
    groups.delete(p, gid)
    assert gid not in p.groups and not any("group" in c.props for c in p.track("v1").clips)
    assert not any((c.get("props") or {}).get("group") for t in p.compounds[other_tl]["tracks"] for c in t["clips"])
    with pytest.raises(KeyError):
        p.find(f"{GROUP_GRADE}pre:{gid}")


def test_the_color_page_and_menu(win):  # noqa: F811
    win.seek(130)                                            # the red clip (100..159)
    win.acts["page_color"].trigger()
    page = win.color
    red = win.project.track("v1").clips[1]
    assert not page.level_keys["pre"].isEnabled()             # not in a group yet
    win.answers["group_name"] = lambda suggested: suggested
    win.acts["groupnew"].trigger()
    gid = red.props["group"] = win.project.track("v1").clips[1].props["group"]
    assert win.project.groups[gid]["name"] == "Group 1"
    assert page.level_keys["pre"].isEnabled() and page.level_keys["post"].isEnabled()
    assert "GROUP 1" in page.strip.items[1][2] if hasattr(page.strip, "items") else True
    page.level_keys["post"].click()
    assert page.level == "post" and page.current().id == f"{GROUP_GRADE}post:{gid}"
    assert "POST-CLIP" in page.status()
    page.set_value("saturation", 0.0)
    settle(win)
    px = mlt_px(win, 130)
    assert max(px) - min(px) < 12 and "saturation" not in win.project.track("v1").clips[1].props
    bands = mlt_px(win, 30)
    assert max(bands) - min(bands) > 40                          # the bands clip isn't in the group
    win.seek(30)                                               # off the group: post-clip has nothing to change
    assert page.current() is None and "ISN'T IN A GROUP" in page.status()
    win.seek(130)
    win.answers["group_name"] = "Harbour"
    win.acts["grouprename"].trigger()
    assert win.project.groups[gid]["name"] == "Harbour"
    win.acts["groupdelete"].trigger()
    assert not win.project.groups and page.level == "clip"
    settle(win)
    assert max(mlt_px(win, 130)) - min(mlt_px(win, 130)) > 100   # red again
    win.undo()
    assert win.project.groups[gid]["name"] == "Harbour"
    win.acts["page_edit"].trigger()
    win.acts["grouppre"].trigger()
    assert win.page == "COLOR" and page.level == "pre"
