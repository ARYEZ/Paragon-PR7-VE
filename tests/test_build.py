"""Projects built into MLT's timeline and checked frame by frame on real media: which source frame shows where,
gaps, dissolves, layers, transform, grade, volume, pan, hidden / muted tracks, and a render read back."""
import array

import pytest
from conftest import band, close_to

from pr7ve import build
from pr7ve.project import Project


def peak(sound, channel=None):
    a = array.array("h", sound.s16)
    if channel is not None:
        a = a[channel::sound.channels]
    return max((abs(x) for x in a), default=0)


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    for key in ("bands", "red", "blue"):
        m = p.add_media(media[key], build.probe(eng, media[key]))
        assert m.id == {"bands": "m1", "red": "m2", "blue": "m3"}[key]
    return p


def frame(eng, p, n, x=160, y=90):
    return build.Timeline(eng, p).producer.picture(n).pixel(x, y)


def test_probe(eng, media):
    info = build.probe(eng, media["bands"])
    assert info == {"frames": 100, "width": 320, "height": 180, "video": True, "audio": True, "still": False, "tc": -1,
                    "streams": 1}
    assert build.probe(eng, media["blue"])["audio"] is False


def test_trimmed_clips_gaps_and_sound(eng, proj):
    proj.place("m1", "v1", "a1", 0, 20, 49)             # source 20..49 at 0..29
    proj.place("m2", "v1", "a1", 40)                    # a gap 30..39
    tl = build.Timeline(eng, proj)
    assert tl.producer.length == proj.length == 100
    for n in (0, 12, 29):
        assert close_to(tl.producer.picture(n).pixel(160, 90), band(20 + n)), n
    assert close_to(tl.producer.picture(35).pixel(160, 90), (0, 0, 0))
    assert close_to(tl.producer.picture(45).pixel(160, 90), (255, 0, 0))
    assert peak(tl.producer.sound(5)) > 3000
    assert peak(tl.producer.sound(35)) == 0


def test_overwrite_shows_the_new_clip_and_the_rest(eng, proj):
    proj.place("m1", "v1", "a1", 0)
    proj.place("m2", "v1", "a1", 30, 0, 29)
    tl = build.Timeline(eng, proj).producer
    assert close_to(tl.picture(25).pixel(160, 90), band(25))
    assert close_to(tl.picture(45).pixel(160, 90), (255, 0, 0))
    assert close_to(tl.picture(75).pixel(160, 90), band(75))     # the tail keeps its own source frames


def test_dissolve_is_centred_on_the_cut(eng, proj):
    proj.place("m1", "v1", "a1", 0, 20, 49)             # bands 2..4 at 0..29
    b, _ = proj.place("m2", "v1", "a1", 30, 20, 49)     # red at 30..59
    assert proj.set_dissolve(b.id, 20) == 20
    tl = build.Timeline(eng, proj).producer
    assert tl.length == 60                              # the timeline keeps its length
    assert close_to(tl.picture(15).pixel(160, 90), band(35))        # before the dissolve: clip A
    mid = tl.picture(30).pixel(160, 90)                              # the cut: half A, half red
    a = band(50)                                                     # A runs on into its handle
    assert abs(mid[0] - (a[0] + 255) / 2) < 30 and abs(mid[1] - a[1] / 2) < 30, mid
    assert close_to(tl.picture(42).pixel(160, 90), (255, 0, 0))      # after it: red
    assert close_to(tl.picture(21).pixel(160, 90), band(41), tol=40)  # the dissolve's first frames: mostly A


def test_layers_hidden_tracks_and_transform(eng, proj):
    v2 = proj.add_track("video")
    proj.place("m1", "v1", "a1", 0, 0, 49)
    c, = proj.place("m2", v2.id, None, 0, 0, 49)
    assert close_to(frame(eng, proj, 10), (255, 0, 0))              # V2 covers V1
    proj.set_props([c.id], zoom=0.5)                                  # half size, centred
    assert close_to(frame(eng, proj, 10), (255, 0, 0))
    assert close_to(frame(eng, proj, 10, 10, 10), band(10))         # V1 shows round it
    proj.set_props([c.id], x=80.0, y=45.0)                           # moved right and up
    assert close_to(frame(eng, proj, 10, 230, 40), (255, 0, 0))
    assert close_to(frame(eng, proj, 10, 100, 130), band(10))
    proj.set_props([c.id], zoom=1.0, x=0.0, y=0.0, opacity=50.0)     # half see-through over V1
    px = frame(eng, proj, 10)
    want = [(r + v) / 2 for r, v in zip((255, 0, 0), band(10))]
    assert close_to(px, want, tol=35), (px, want)
    proj.set_props([c.id], zoom=0.5)                                  # smaller and see-through: the border
    assert close_to(frame(eng, proj, 10, 10, 10), band(10))         # round it stays clear
    v2.hidden = True
    assert close_to(frame(eng, proj, 10), band(10))


def test_grade(eng, proj):
    c, _ = proj.place("m2", "v1", "a1", 0, 0, 9)
    proj.set_props([c.id], gain=(0.5, 1.0, 1.0))
    px = frame(eng, proj, 5)
    assert 90 < px[0] < 170 and px[1] < 30, px
    proj.set_props([c.id], gain=(1.0, 1.0, 1.0), lift=(0.0, 0.0, 0.5))
    px = frame(eng, proj, 5)
    assert px[0] > 220 and px[2] > 35, px                             # lift raises the blacks: blue comes up


def test_volume_pan_and_mute(eng, proj):
    _, a = proj.place("m1", "v1", "a1", 0, 0, 49)
    full = peak(build.Timeline(eng, proj).producer.sound(10))
    proj.set_props([a.id], volume=-6.0)
    half = peak(build.Timeline(eng, proj).producer.sound(10))
    assert 0.4 < half / full < 0.6, (half, full)
    proj.set_props([a.id], volume=0.0, pan=-1.0)                     # all the way left
    s = build.Timeline(eng, proj).producer.sound(10)
    assert peak(s, 0) > 3000 and peak(s, 1) < 300
    proj.track("a1").hidden = True
    assert peak(build.Timeline(eng, proj).producer.sound(10)) == 0


def test_render_reads_back(eng, proj, tmp_path):
    proj.place("m1", "v1", "a1", 0, 50, 79)
    proj.place("m2", "v1", "a1", 30, 0, 19)
    out = tmp_path / "cut.mp4"
    build.Timeline(eng, proj).producer.render(out, crf=12)
    back = eng.media(out)
    assert back.length == 50
    assert close_to(back.picture(5).pixel(160, 90), band(55))
    assert close_to(back.picture(40).pixel(160, 90), (255, 0, 0))
