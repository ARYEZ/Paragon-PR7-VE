"""Titles on real MLT frames: drawn where titles.box says, over the video (see-through elsewhere), the same place at
another render size, title cards, scrolls that rise across frame-sized pages, fades, and edits (blade, trim, Undo)."""
from pathlib import Path

import pytest
from conftest import band, close_to

from pr7ve import build, mlt, titles
from pr7ve.project import History, Project

W, H = 320, 180


@pytest.fixture
def proj(eng, media, qapp):
    p = Project(W, H)
    p.add_media(media["bands"], build.probe(eng, media["bands"]))
    p.place("m1", "v1", None, 0, 0, 99)
    p.top = p.add_track("video").id         # the titles' track, over the video
    return p


def pic(eng, p, n):
    return build.Timeline(eng, p).producer.picture(n)


def bright(picture, x0=0, x1=None, y0=0, y1=None, level=200) -> list[int]:
    """Rows holding near-white pixels (title text) in a box."""
    x1, y1 = x1 or picture.width, y1 or picture.height
    return [y for y in range(y0, y1) if any(min(picture.pixel(x, y)[:3]) >= level for x in range(x0, x1, 2))]


def inside(box):
    """A point inside a box, off its text: the padding at the right, halfway down (left-aligned text)."""
    return int(box.right()) - 2, int(box.center().y())


def test_lower_third_box_over_the_video(eng, proj):
    c = proj.add_title("lower_left", proj.top, 0, 50)
    box = titles.box(c, W, H)
    assert 0 < box.left() < W / 2 and H / 2 < box.top() < H         # lower left, as the preset says
    f = pic(eng, proj, 25)
    x, y = inside(box)
    under = band(25)
    # the box: #0C0A0C at 75% over the band
    want = tuple(round(0.75 * b + 0.25 * u) for b, u in zip((12, 10, 12), under))
    assert close_to(f.pixel(x, y), want, 12), (f.pixel(x, y), want)
    assert close_to(f.pixel(W - 20, 20), under)                      # outside: the video, untouched
    assert bright(f, int(box.left()), int(box.right()), int(box.top()), int(box.bottom()))   # the name, in white
    # the rule: the family gradient down the box's left edge (red at the top)
    r, g, b, _ = f.pixel(int(box.left()) + 1, int(box.top()) + 3)
    assert r > 150 and g < 60 and b < 90
    assert close_to(pic(eng, proj, 60).pixel(x, y), band(60))        # after the title: the video again


def test_same_place_at_another_size(proj, qapp):
    c = proj.add_title("lower_left", proj.top, 0, 50)
    box = titles.box(c, W, H)
    big = mlt.Engine(W * 2, H * 2, (25, 1))
    try:
        f = build.Timeline(big, proj).producer.picture(25)
        x, y = inside(box)
        assert f.width == W * 2
        dark = f.pixel(x * 2, y * 2)
        assert max(dark[:3]) < 80, dark                                 # the box, at twice the coordinates
        assert close_to(f.pixel(W * 2 - 30, 30), band(25))
    finally:
        big.close()


def test_title_card_fills_the_frame(eng, proj):
    c = proj.add_title("card", proj.top, 0, 50)
    f = pic(eng, proj, 10)
    assert close_to(f.pixel(10, 10), (0x1A, 0x12, 0x14), 4)          # the card's colour hides the video
    assert close_to(f.pixel(W - 10, H - 10), (0x1A, 0x12, 0x14), 4)
    box = titles.box(c, W, H)
    assert bright(f, int(box.left()), int(box.right()), int(box.top()), int(box.bottom()))


def test_scroll_rises_through_the_frame(eng, proj):
    c = proj.add_title("scroll", proj.top, 0, 100)
    c.props["text"] = "\n".join(f"Line {i}" for i in range(16))     # taller than the frame: several pages
    v = titles.values(c)
    paths, text_h = titles.scroll_files(v, W, H, W, H)
    assert text_h > H and len(paths) == -(-text_h // H)
    tl = build.Timeline(eng, proj)
    first = []
    for n in (0, 20, 40, 60, 80, 99):
        f = tl.producer.picture(n)
        rows = bright(f, W // 4, 3 * W // 4)
        first.append(rows[0] if rows else None)
        if n == 0 or n == 99:
            assert not rows, n                                        # below the frame at the start, gone at the end
    tops = [r for r in first[1:-1]]
    assert all(t is not None for t in tops)
    assert tops[0] > H / 2 and tops == sorted(tops, reverse=True)     # entering from below, then moving up
    # the middle of the roll: text across the whole frame, the page seam included (no gap a page tall)
    rows = bright(tl.producer.picture(50), W // 4, 3 * W // 4)
    gaps = [b - a for a, b in zip(rows, rows[1:])]
    assert rows[0] < 30 and rows[-1] > H - 30 and max(gaps) < 30


def test_fades(eng, proj):
    c = proj.add_title("lower_left", proj.top, 10, 40)
    c.props.update(title_in=10, title_out=10)
    x, y = inside(titles.box(c, W, H))
    tl = build.Timeline(eng, proj)

    def darkness(n):
        u, px = band(n), tl.producer.picture(n).pixel(x, y)
        return sum(u) - sum(px[:3])

    assert close_to(tl.producer.picture(10).pixel(x, y), band(10))    # starts see-through
    assert 0 < darkness(15) < darkness(25)                            # halfway in
    full = darkness(25)
    assert full > 120
    assert darkness(44) < full                                        # fading out
    assert close_to(tl.producer.picture(49).pixel(x, y), band(49), 20)


def test_blade_trim_and_undo(eng, proj):
    hist = History(proj)
    hist.before()
    c = proj.add_title("lower_left", proj.top, 0, 60)
    c.props.update(text="Ana Lopez\nDirector", title_in=8, title_out=8)
    hist.before()
    right_id = proj.blade(30, [proj.top])[0]
    t = proj.track(proj.top)
    left, right = t.clips
    assert right.id == right_id and right.props["text"] == "Ana Lopez\nDirector"
    assert "title_out" not in left.props and "title_in" not in right.props
    assert left.props["title_in"] == 8 and right.props["title_out"] == 8
    x, y = inside(titles.box(right, W, H))
    assert max(pic(eng, proj, 31).pixel(x, y)[:3]) < 80               # no fade at the cut
    proj.trim(right.id, "out", 20)                                    # a title has no source end
    assert right.frames == 50
    assert max(pic(eng, proj, 70).pixel(x, y)[:3]) < 80
    back = hist.undo()
    assert len(back.track(proj.top).clips) == 1
    only = back.track(proj.top).clips[0]
    assert only.props["text"] == "Ana Lopez\nDirector" and back.is_title(only)
    assert back.files() == [m for m in back.media.values() if m.id == "m1"]
    loaded = Project.from_dict(back.to_dict())
    assert loaded.is_title(loaded.track(proj.top).clips[0])


def test_pictures_are_cached_by_look(qapp):
    p = Project(W, H)
    c = p.add_title("text", "v1", 0, 25)
    v = titles.values(c)
    a = titles.image_file(v, W, H, W, H)
    assert titles.image_file(dict(v), W, H, W, H) == a
    assert titles.image_file(dict(v, text="Other"), W, H, W, H) != a
    assert titles.image_file(v, W * 2, H * 2, W, H) != a
    assert Path(a).parent == Path(titles.folder())


def test_ffmpeg_picture_holds_past_its_first_frame(eng, tmp_path, qapp):
    """Windows' engine reads pictures with FFmpeg, which must only be asked for frame 0: `build.still` plays its frame 0
    over and over; asked at another size (the viewer's), in any order, it's still there."""
    from PySide6.QtGui import QColor, QImage
    img = QImage(W, H, QImage.Format.Format_ARGB32)
    img.fill(QColor("#CD6619"))
    path = tmp_path / "orange.png"
    img.save(str(path))
    p = build.still(eng, f"avformat:{path}")
    assert p.source["mlt_service"] == "avformat" and p.length == build.STILL_FRAMES
    for n in (40, 3, 0, 500, build.STILL_FRAMES - 1):
        assert close_to(p.picture(n).pixel(10, 10), (0xCD, 0x66, 0x19), 6), n
        # scaled, Windows' FFmpeg 9.1 rounds the colour a little (196, 97, 30): the bug was white / empty pictures
        assert close_to(p.picture(n, W * 3, H * 3).pixel(30, 30), (0xCD, 0x66, 0x19), 12), n


def test_still_only_ever_reads_frame_0(eng, media):
    """The repeat is what keeps FFmpeg on frame 0: built from the colour bands (a new colour every 10 frames), every
    frame of the still is frame 0's colour, at any size and in any order."""
    from pr7ve import mlt as m
    p = eng.media(f"avformat:{media['bands']}")
    pl = eng.playlist()
    pl.append(p, 0, 0)
    pl.repeat(0, 100)
    assert isinstance(pl, m.Playlist) and pl.length == 100
    for n in (45, 12, 0, 99):
        assert close_to(pl.picture(n).pixel(160, 90), band(0)), n
        assert close_to(pl.picture(n, 64, 36).pixel(32, 18), band(0)), n
