"""Proxy media on real files: sizes, where they go, making them in each format (frame n of the proxy is frame n of
the original, sound kept), finding and checking them, which media play from a proxy under each Proxy Handling, the
build reading them, Undo keeping links, and DELIVER rendering the originals unless told otherwise."""
import shutil
from pathlib import Path

import pytest
from conftest import FPS, H, W, band, close_to

from pr7ve import build, deliver, proxies
from pr7ve.project import History, Project
from pr7ve.sample import write



def green(px):
    """Pure green comes back as about (0, 215, 0): video's limited range."""
    return px[1] > 150 and px[0] < 50 and px[2] < 50


def project_with(media, *names):
    p = Project(W, H, FPS)
    from pr7ve import mlt
    e = mlt.Engine(W, H, FPS)
    ms = [p.add_media(str(media[n]), build.probe(e, str(media[n]))) for n in names]
    e.close()
    return p, ms


@pytest.fixture
def clip(tmp_path, media):
    """bands.mp4 copied into a folder of its own (its Proxy folder is the test's)."""
    d = tmp_path / "card"
    d.mkdir()
    shutil.copy(media["bands"], d / "bands.mp4")
    return d / "bands.mp4"


def test_sizes():
    assert proxies.size_for(1920, 1080) == (960, 540)              # automatic: half for HD
    assert proxies.size_for(3840, 2160) == (960, 540)              # a quarter for UHD
    assert proxies.size_for(1280, 720) == (640, 360)
    assert proxies.size_for(1920, 1080, "original") == (1920, 1080)
    assert proxies.size_for(1920, 1080, "quarter") == (480, 270)
    assert proxies.size_for(1918, 1078, "half") == (960, 540)      # even numbers
    assert proxies.size_for(1920, 1080, "sixteenth") == (120, 68)
    assert proxies.at_least("dnxhr", 120, 68) == (256, 146)          # DNxHR's smallest, the shape kept
    assert proxies.at_least("h264", 120, 68) == (120, 68)


def test_where_they_go(clip, monkeypatch, tmp_path):
    assert proxies.target(str(clip)) == clip.parent / "Proxy" / "bands.mov"
    assert proxies.target(str(clip), "h264") == clip.parent / "Proxy" / "bands.mp4"
    chosen = proxies.target(str(clip), "dnxhr", str(tmp_path / "mine"))
    assert chosen.parent == tmp_path / "mine" and chosen.name.startswith("bands-") and chosen.suffix == ".mov"
    monkeypatch.setattr(proxies, "writable", lambda folder: False)          # a read-only card
    t = proxies.target(str(clip))
    assert t.parent == proxies.fallback_dir() and t.name.startswith("bands-")
    other = proxies.target(str(tmp_path / "other" / "bands.mp4"))
    assert other != t                                                       # two bands.mp4: two proxies


@pytest.mark.parametrize("fmt", list(proxies.FORMATS))
def test_make_each_format(clip, eng, fmt):
    out = proxies.target(str(clip), fmt)
    seen = []
    assert proxies.make(str(clip), out, 160, 90, FPS, fmt, True, lambda d, t: seen.append((d, t)))
    assert out.is_file() and not list(out.parent.glob("*.part*"))
    info = build.probe(eng, str(out))
    w, h = proxies.at_least(fmt, 160, 90)
    assert (info["frames"], info["width"], info["height"], info["audio"]) == (100, w, h, True)
    assert seen and seen[-1][1] == 100
    p = eng.media(str(out))
    try:
        for n in (5, 47, 95):                                    # frame n is the original's frame n
            assert close_to(p.picture(n, W, H).pixel(W // 2, H // 2), band(n), 30), (fmt, n)
    finally:
        p.close()
    assert proxies.fits(eng, out, 100) and not proxies.fits(eng, out, 60)


def test_stopped_leaves_nothing(clip):
    import threading
    stop = threading.Event()
    stop.set()
    out = proxies.target(str(clip))
    assert proxies.make(str(clip), out, 160, 90, FPS, stop=stop) is False
    assert not out.exists() and not list(out.parent.glob("*.part*"))


def green_proxy(original: Path, frames=100, ext=".mov") -> Path:
    """A stand-in proxy that looks nothing like the original, so a test can tell which file played."""
    out = original.parent / "Proxy" / (original.stem + ext)
    out.parent.mkdir(exist_ok=True)
    write(out, [("#00ff00", frames)], 440)
    return out


def test_find_link_and_build(clip, eng, tmp_path):
    p, (m,) = project_with({"b": clip}, "b")
    p.place(m.id, "v1", "a1", 0, 0, 99)
    assert proxies.find(eng, m) == ""
    (clip.parent / "Proxy").mkdir()
    write(clip.parent / "Proxy" / "bands.mp4", [("#00ff00", 60)], None)       # the wrong length: not it
    assert proxies.find(eng, m) == ""
    proxy = green_proxy(clip)
    assert proxies.link_found(eng, p) == [m.id] and m.proxy == str(proxy)
    assert proxies.chosen(p, "prefer") == {m.id: str(proxy)}
    assert proxies.chosen(p, "originals") == {} and proxies.chosen(p, "off") == {}
    tl = build.Timeline(eng, p, proxies=proxies.chosen(p))
    assert green(tl.producer.picture(40, W, H).pixel(W // 2, H // 2))
    sources = tl.sources
    tl.close()
    tl = build.Timeline(eng, p, sources, proxies={})                   # Disable All Proxies: the original again
    assert close_to(tl.producer.picture(40, W, H).pixel(W // 2, H // 2), band(40))
    build.prune(sources, tl)
    assert not any("proxy" in k for k in sources)                      # the proxy's producer is closed
    tl.close()


def test_offline_original_plays_proxy_with_sound(clip, eng):
    p, (m,) = project_with({"b": clip}, "b")
    p.place(m.id, "v1", "a1", 0, 0, 99)
    m.proxy = str(green_proxy(clip))
    clip.rename(clip.with_name("gone.mp4"))                            # the card's been taken out
    used = proxies.chosen(p, "originals")
    assert used == {m.id: m.proxy}
    tl = build.Timeline(eng, p, proxies=used)
    assert tl.path(m.id, "audio") == m.proxy                           # its sound too
    assert green(tl.producer.picture(40, W, H).pixel(W // 2, H // 2))
    tl.close()


def test_undo_keeps_links(clip, eng):
    p, (m,) = project_with({"b": clip}, "b")
    h = History(p)
    h.before()
    p.place(m.id, "v1", "a1", 0, 0, 99)
    p.media[m.id].proxy = "/proxies/bands.mov"                        # made while the edit stood
    h.undo()
    assert h.project.media[m.id].proxy == "/proxies/bands.mov" and not h.project.video_tracks()[0].clips
    h.redo()
    assert h.project.media[m.id].proxy == "/proxies/bands.mov" and h.project.video_tracks()[0].clips
    again = Project.from_dict(h.project.to_dict())                     # saved with the project
    assert again.media[m.id].proxy == "/proxies/bands.mov"
    d = h.project.to_dict()
    for x in d["media"]:
        x.pop("proxy")
    assert Project.from_dict(d).media[m.id].proxy == ""                # 0.7's files open


def test_queue(clip, eng):
    q = proxies.Queue()
    q.sync = True
    news = []
    q.changed = lambda j: news.append(j and j.state)
    p, (m,) = project_with({"b": clip}, "b")
    out = proxies.target(m.path)
    assert q.add(proxies.Job(m.id, m.name, m.path, str(out), 160, 90, FPS, frames=m.frames))
    j = q.job_for(m.id)
    assert j.state == "done" and j.fraction == 1.0 and out.is_file()
    assert "making" in news and news[-1] is None
    bad = proxies.Job("x", "gone.mp4", str(clip.parent / "gone.mp4"), str(clip.parent / "Proxy" / "gone.mov"),
                      160, 90, FPS, frames=10)
    q.add(bad)
    assert bad.state == "failed" and bad.note and not Path(bad.out).exists()


def test_deliver_renders_originals(clip, tmp_path, eng):
    p, (m,) = project_with({"b": clip}, "b")
    p.place(m.id, "v1", "a1", 0, 0, 99)
    m.proxy = str(green_proxy(clip))
    for use, want in ((False, lambda px: close_to(px, band(40))), (True, green)):
        s = deliver.Settings(name=f"out{use}", folder=str(tmp_path), use_proxies=use, hardware=False)
        job = deliver.Job(s, p.to_dict(), 0, 99)
        deliver.render(job)
        assert job.state == "done", job.note
        r = eng.media(str(s.path))
        try:
            assert want(r.picture(40, W, H).pixel(W // 2, H // 2)), use
        finally:
            r.close()
