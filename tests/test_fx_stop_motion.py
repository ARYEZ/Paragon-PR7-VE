"""ResolveFX Stop Motion (0.174.0): every shown frame held for a few, counted from the clip's In; read back from
MLT on the colour bands (a new colour every 10 source frames)."""
from pr7ve import build, fx
from pr7ve.project import Project
from pr7ve.sample import band


def close(a, b, tol=24):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def placed(eng, media, src_in=7, hold=None):
    p = Project(320, 180)
    m = p.add_media(str(media["bands"]), build.probe(eng, str(media["bands"])))
    c = p.place(m.id, "v1", None, 0, src_in, src_in + 29)[0]
    if hold:
        fx.change(p, c.id, fx.add(p, c.id, "stop_motion"), frames=hold)
    return p, c


def shown(eng, p, k):
    tl = build.Timeline(eng, p)
    try:
        return tl.producer.picture(k).pixel(160, 90)[:3]
    finally:
        tl.close()


def test_runs():
    assert fx.stop_runs(10, 20, 4, 10) == [(10, 4), (14, 4), (18, 3)]
    assert fx.stop_runs(8, 20, 4, 10) == [(8, 2), (10, 4), (14, 4), (18, 3)]      # a handle before the In
    assert sum(n for _f, n in fx.stop_runs(0, 99, 3, 5)) == 100


def test_frames_are_held(eng, media):
    p, _c = placed(eng, media)
    assert close(shown(eng, p, 3), band(10))                       # plain: frame 3 is source 10, the next band
    p, c = placed(eng, media, hold=4)
    assert fx.stop_motion(c) == 4
    assert close(shown(eng, p, 3), band(7))                        # held: still source 7
    assert close(shown(eng, p, 4), band(11))                       # the next step shows source 11
    assert p.length == 30                                          # the clip keeps its length


def test_off_plays_every_frame(eng, media):
    p, c = placed(eng, media, hold=4)
    c.props["fx"][0]["on"] = False
    assert fx.stop_motion(c) == 1
    assert close(shown(eng, p, 3), band(10))
