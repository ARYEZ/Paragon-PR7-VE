"""Resolve's Render Cache (user mode): a marked clip's picture rendered once to a cache file and played from it,
the timeline itself untouched; any change makes a new key, so a stale file is never shown."""
import numpy as np

from test_color import win  # noqa: F401
from test_nodes import frame_rgb, proj  # noqa: F401

from pr7ve import build, rendercache
from pr7ve.project import EditError

import pytest


def graded(p):
    c, _ = p.place("m1", "v1", "a1", 10, 0, 39)
    p.set_props([c.id], gain=(1.0, 0.4, 0.4), opacity=60.0)
    return c


def test_marking_and_keys(proj):  # noqa: F811
    c = graded(proj)
    assert rendercache.marked(proj) == []
    assert rendercache.set_marked(proj, [c.id], True) == 1
    assert rendercache.marked(proj) == [c.id]
    a1 = next(x for x in proj.track("a1").clips)
    with pytest.raises(EditError):
        rendercache.set_marked(proj, [a1.id], True)             # sound isn't cached
    k = rendercache.key(proj, c.id)
    proj.set_props([c.id], opacity=30.0, clip_color="orange")   # kept live: same picture, same key
    proj.move([c.id], 5)                                      # where it sits doesn't matter
    assert rendercache.key(proj, c.id) == k
    proj.set_props([c.id], gain=(1.0, 0.5, 0.4))                # the grade changed: a new key
    assert rendercache.key(proj, c.id) != k


def test_the_cache_plays_like_the_clip_and_keeps_opacity_live(eng, proj):  # noqa: F811
    c = graded(proj)
    rendercache.set_marked(proj, [c.id], True)
    assert rendercache.missing(proj) == [c.id] and rendercache.cached(proj) == {}
    out = rendercache.render(proj, c.id)
    assert out.exists() and out.parent == rendercache.folder()
    files = rendercache.cached(proj)
    assert files == {c.id: str(out)} and rendercache.missing(proj) == []
    q = rendercache.swapped(proj, files)
    qc = q.find(c.id)[1]
    assert q.media[qc.media].path == str(out) and qc.get("opacity") == 60.0 and "gain" not in qc.props
    assert proj.find(c.id)[1].media == "m1"                     # the project itself is untouched
    live = build.Timeline(eng, proj)
    fast = build.Timeline(eng, q)
    for n in (12, 25, 48):
        a, b = frame_rgb(live.producer, n).astype(int), frame_rgb(fast.producer, n).astype(int)
        assert np.abs(a - b)[10:170, 10:310].mean() < 4, n      # same picture (DNxHR round trip)
    live.close()
    fast.close()
    proj.set_props([c.id], saturation=0.0)
    assert rendercache.cached(proj) == {}                       # stale: not shown, waiting again


def test_a_clip_with_a_transition_plays_live(proj):  # noqa: F811
    c = graded(proj)
    d = proj.place("m1", "v1", None, 50, 40, 79)[0]
    proj.set_transition(d.id, 10)
    rendercache.set_marked(proj, [c.id], True)
    assert rendercache.has_transition(proj, c.id)
    q = rendercache.swapped(proj, {c.id: "/nowhere/x.mov"})
    assert q.find(c.id)[1].media == "m1"


def test_the_window_caches_marked_clips_and_plays_them(win):  # noqa: F811
    win.sync = True
    red = win.project.track("v1").clips[1]
    win.tl.selected = {red.id}
    win.toggle_cache_output()
    assert win.project.find(red.id)[1].props.get(rendercache.PROP) is True
    assert win.history.steps()[-1][0] == "Render cache clip output"
    assert win.timeline.project.find(red.id)[1].media == red.media      # None: everything still live
    assert any("Render Cache is Smart or User" in t for t in win.said_list)
    before = win.timeline.producer.picture(130, 320, 180).pixel(160, 90)[:3]
    win.set_render_cache("user")                         # the cache is written (inline here), then played
    shown = win.timeline.project.find(red.id)[1]
    assert shown.media.startswith("cache:") and win.tl.cache_state == {red.id: "done"}
    assert win.project.find(red.id)[1].media == red.media              # the project itself is untouched
    after = win.timeline.producer.picture(130, 320, 180).pixel(160, 90)[:3]
    assert max(abs(a - b) for a, b in zip(before, after)) < 12
    win.edit(lambda p: p.set_props([red.id], saturation=0.0), "Grade")  # a change: a new cache, written again
    assert win.tl.cache_state == {red.id: "done"}
    grey = win.timeline.producer.picture(130, 320, 180).pixel(160, 90)[:3]
    assert max(grey) - min(grey) < 30
    assert len(list(rendercache.folder().glob("*.mov"))) == 2
    win.answers["delete_cache"] = True
    win.set_render_cache("none")
    win.delete_render_cache()
    assert list(rendercache.folder().glob("*.mov")) == []
    assert win.tl.cache_state == {}


@pytest.mark.skipif(not __import__("shutil").which("ffprobe"), reason="needs ffprobe")
def test_the_cache_file_is_lossless_rgb(proj):  # noqa: F811
    """A YUV cache (DNxHR) read back 43 levels off on Windows' MLT, tagged or not (0.131.0's CI): the cache is RGB."""
    import json
    import subprocess
    c = graded(proj)
    out = rendercache.render(proj, c.id)
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(out)],
                                     capture_output=True, text=True, check=True).stdout)["streams"][0]
    assert info["codec_name"] == "qtrle" and info["pix_fmt"] == "rgb24"
    assert (info["width"], info["height"]) == (proj.width, proj.height)


def test_smart_mode_caches_heavy_clips_on_its_own(win):  # noqa: F811
    """0.392.0, Resolve's Smart render cache: clips with effects / nodes / windows / speed are cached without being
    marked; plain clips stay live; User mode ignores them."""
    win.sync = True
    p = win.project
    plain, heavy = p.track("v1").clips[0], p.track("v1").clips[1]
    assert not rendercache.heavy(p, plain)
    win.edit(lambda q: q.set_props([heavy.id], fx=[{"kind": "blur", "on": True, "params": {}}]), "Effect")
    heavy = win.project.find(heavy.id)[1]
    assert rendercache.heavy(win.project, heavy)
    assert rendercache.marked(win.project) == [] and rendercache.marked(win.project, smart=True) == [heavy.id]
    win.set_render_cache("user")
    assert win.tl.cache_state == {}                                   # User: only marked clips
    win.set_render_cache("smart")
    assert win.acts["rendercache_smart"].isChecked()
    assert win.tl.cache_state == {heavy.id: "done"}
    assert win.timeline.project.find(heavy.id)[1].media.startswith("cache:")
    assert win.timeline.project.find(plain.id)[1].media == plain.media
    win.edit(lambda q: q.set_props([heavy.id], fx=[{"kind": "blur", "on": False, "params": {}}]), "Effect off")
    assert win.tl.cache_state == {}                                   # switched off: plays live again
    win.set_render_cache("none")
