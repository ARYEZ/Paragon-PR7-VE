"""Render in Place and Decompose to Original on real renders: the file holds the clip as it played (grade, speed),
the timeline plays the same after the swap, opacity / composite stay live on the new clip, trims made since survive
Decompose, and the refusals."""
import pytest
from conftest import band, close_to

from pr7ve import build, edits, render_place
from pr7ve.project import EditError, Project


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    for key in ("bands", "red", "blue"):
        p.add_media(media[key], build.probe(eng, media[key]))
    return p                                              # m1 bands (100 f, sound), m2 red (60 f, sound), m3 blue (60 f)


def pixel(eng, p, n):
    return build.Timeline(eng, p).producer.picture(n).pixel(160, 90)


def graded_bands(p):
    edits.overwrite(p, "m1", 0, source=(20, 49))                   # bands 20..49 at 0..29
    c = p.video_tracks()[0].clips[0]
    p.set_props([c.id], gain=(0.5, 0.5, 0.5), opacity=60.0)
    return c.id


def test_the_file_plays_the_clip_as_it_was(eng, proj, tmp_path):
    cid = graded_bands(proj)
    before = [pixel(eng, render_place.isolated(proj, cid), n) for n in (0, 15, 29)]
    out = render_place.out_path(tmp_path, "bands.avi")
    assert out.name == "bands Render in Place.mov"
    assert render_place.render(proj, cid, out)
    assert out.exists() and not list(tmp_path.glob("*.part*"))
    info = build.probe(eng, str(out))
    assert info["frames"] == 30 and not info["audio"]
    m = proj.add_media(str(out), info)
    render_place.swap(proj, cid, m.id)
    c = proj.find(cid)[1]
    assert (c.media, c.start, c.src_in, c.frames) == (m.id, 0, 0, 30)
    assert "gain" not in c.props and c.props["opacity"] == 60.0     # the grade is in the file, opacity stays live
    after = [pixel(eng, render_place.isolated(proj, cid), n) for n in (0, 15, 29)]
    for a, b in zip(before, after):
        assert close_to(a, b, 12)
    assert close_to(before[0], tuple(v // 2 for v in band(20)), 16)  # the file really holds the graded picture
    assert render_place.out_path(tmp_path, "bands.avi").name == "bands Render in Place 2.mov"


def test_decompose_gives_the_original_back_with_later_trims(eng, proj, tmp_path):
    cid = graded_bands(proj)
    out = tmp_path / "r.mov"
    assert render_place.render(proj, cid, out)
    m = proj.add_media(str(out), build.probe(eng, str(out)))
    render_place.swap(proj, cid, m.id)
    proj.trim(cid, "in", 5)                                          # 5 frames off the head since
    proj.set_props([cid], clip_color="orange")
    render_place.decompose(proj, cid)
    c = proj.find(cid)[1]
    assert (c.media, c.start, c.src_in, c.src_out) == ("m1", 5, 25, 49)
    assert c.props["gain"] == (0.5, 0.5, 0.5) and c.props["clip_color"] == "orange"
    assert "rendered_from" not in c.props
    with pytest.raises(EditError, match="wasn't rendered in place"):
        render_place.decompose(proj, cid)


def test_speed_is_baked_too(eng, proj, tmp_path):
    edits.overwrite(proj, "m1", 0, source=(0, 39))
    cid = proj.video_tracks()[0].clips[0].id
    proj.change_speed(cid, 200, False, ripple=True)                  # 40 source frames in 20
    c = proj.find(cid)[1]
    want = [pixel(eng, proj, n) for n in (0, 10, c.frames - 1)]
    out = tmp_path / "fast.mov"
    assert render_place.render(proj, cid, out)
    m = proj.add_media(str(out), build.probe(eng, str(out)))
    render_place.swap(proj, cid, m.id)
    assert "retime" not in proj.find(cid)[1].props
    got = [pixel(eng, proj, n) for n in (0, 10, c.frames - 1)]
    for a, b in zip(want, got):
        assert close_to(a, b, 12)


def test_refusals(proj):
    edits.overwrite(proj, "m1", 0, source=(0, 29))
    sound = proj.audio_tracks()[0].clips[0].id
    with pytest.raises(EditError, match="video clips"):
        render_place.check(proj, sound)
    v = proj.video_tracks()[0]
    v.locked = True
    with pytest.raises(EditError, match="locked"):
        render_place.check(proj, v.clips[0].id)


from pr7ve.main_window import MainWindow  # noqa: E402


@pytest.fixture
def win(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w.resize(1400, 900)
    w.show()
    w.import_media([str(media["bands"])])
    qapp.processEvents()
    yield w
    w.player.stop()
    w.answers["unsaved"] = "discard"
    w.close()


def test_window_render_and_decompose(qapp, win, tmp_path):
    win.append_media("m1")
    cid = win.project.video_tracks()[0].clips[0].id
    win.project.set_props([cid], gain=(0.5, 0.5, 0.5))
    win._rebuild()
    win.tl.selected = set()
    win.acts["renderinplace"].trigger()
    assert "Choose the video clips" in win.said[-1][1]
    asked = []
    win.answers["render_in_place"] = lambda pl: asked.append(pl) or {"format": "h264", "folder": str(tmp_path)}
    win.tl.selected = {cid}
    win.acts["renderinplace"].trigger()
    assert asked[0]["format"] == "dnxhr"
    c = win.project.find(cid)[1]
    m = win.project.media[c.media]
    assert m.path == str(tmp_path / "bands Render in Place.mp4") and (tmp_path / m.name).exists()
    assert "Rendered 1 clip in place" in win.said[-1][1]
    win.acts["renderinplace"].trigger()                                # already rendered: said
    assert "already rendered" in win.said[-1][1]
    win.acts["decomposeoriginal"].trigger()
    c = win.project.find(cid)[1]
    assert c.media == "m1" and c.props["gain"] == (0.5, 0.5, 0.5)
    win.acts["undo"].trigger()                                          # back to the rendered clip
    assert win.project.find(cid)[1].media == m.id
    win.acts["undo"].trigger()                                          # back to before Render in Place
    assert win.project.find(cid)[1].media == "m1"
