"""Data Burn-In (Resolve's Workspace > Data Burn-In): fields drawn over the picture by FFmpeg's drawtext, in the viewer
and in renders. The numbers are checked by rendering the same place with the literal text expected: the pictures must
be identical."""
import pytest

from pr7ve import build, burnin, deliver
from pr7ve.project import Project


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    p.add_media(media["red"], build.probe(eng, media["red"]))
    p.add_media(media["blue"], build.probe(eng, media["blue"]))
    p.place("m1", "v1", None, 0, 0, 29)                  # red 0..29 from source 0
    p.place("m2", "v1", None, 30, 12, 41)                # blue 30..59 from source 12
    return p


def picture(eng, p, frame, on=True):
    tl = build.Timeline(eng, p, burnin=on)
    img = tl.producer.picture(frame, 320, 180)
    tl.close()
    return img


def band(img, top=True):
    """The rows a top / bottom line of text uses, as bytes."""
    rows = range(0, 40) if top else range(140, 180)
    return bytes(v for y in rows for x in range(320) for v in img.pixel(x, y)[:3])


def literal(p, item, text, pos="top"):
    """The same project with `item` drawn at `pos` replaced by the custom text `text`."""
    q = Project.from_dict(p.to_dict())
    q.burnin = {"on": True, "items": {"custom": pos}, "custom": text, "size": 6, "opacity": 0.5}
    return q


def test_settings_and_expressions():
    d = burnin.normal({"on": 1, "items": {"record_tc": "top", "x": "top", "clip_name": "middle"}, "size": 99,
                       "opacity": -3})
    assert d["items"] == {"record_tc": "top"} and d["size"] == burnin.SIZE[1] and d["opacity"] == 0
    assert burnin.normal(None) == burnin.default() and not burnin.active(burnin.default())
    assert burnin.escape("100% \\ ok") == "100\\% \\\\ ok"
    b = burnin.normal({"on": True, "items": {"record_tc": "bottom", "clip_name": "bottom", "custom": "top"}})
    assert burnin.layout(b) == {"bottom": ["record_tc", "clip_name"]}      # empty custom text: left out
    assert burnin._uncovered(0, 99, [(10, 19), (50, 200)]) == [(0, 9), (20, 49)]


def test_record_timecode_is_the_frame(eng, proj):
    proj.burnin = {"on": True, "items": {"record_tc": "top"}, "size": 6, "opacity": 0.5}
    for frame, tc in ((37, "00:00:01:12"), (3, "00:00:00:03"), (55, "00:00:02:05")):   # out of order: seeks
        got = band(picture(eng, proj, frame))
        assert got == band(picture(eng, literal(proj, "record_tc", tc), frame)), tc
        assert got != band(picture(eng, literal(proj, "record_tc", "00:00:00:00"), frame))
    assert band(picture(eng, proj, 37, on=False)) != band(picture(eng, proj, 37))   # off unless asked


def test_source_fields_follow_each_clip(eng, proj):
    proj.burnin = {"on": True, "items": {"source_tc": "top"}, "size": 6, "opacity": 0.5}
    assert band(picture(eng, proj, 5)) == band(picture(eng, literal(proj, "", "00:00:00:05"), 5))
    assert band(picture(eng, proj, 40)) == band(picture(eng, literal(proj, "", "00:00:00:22"), 40))  # 12 + 10
    proj.burnin = {"on": True, "items": {"clip_name": "bottom"}, "size": 6, "opacity": 0.5}
    assert band(picture(eng, proj, 40), top=False) == \
        band(picture(eng, literal(proj, "", "blue.mp4", "bottom"), 40), top=False)
    assert band(picture(eng, proj, 10), top=False) == \
        band(picture(eng, literal(proj, "", "red.mp4", "bottom"), 10), top=False)


def test_deliver_renders_it_unless_none(eng, proj, tmp_path):
    proj.burnin = {"on": True, "items": {"custom": "top"}, "custom": "DRAFT", "size": 10, "opacity": 1.0}
    for on in (True, False):
        s = deliver.Settings(name=f"b{on}", folder=str(tmp_path), hardware=False, burnin=on)
        job = deliver.make_job(proj, s)
        deliver.render(job)
        assert job.state == "done", job.note
        px = eng.media(tmp_path / f"b{on}.mp4").picture(10).pixel(160, 12)
        assert (max(px[:3]) < 40) == on, px                # the opaque black box behind DRAFT, or the red


def test_the_menu_sets_it_with_undo(qapp, proj):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    try:
        w._load_project(proj)
        plain = band(w.timeline.producer.picture(10, 320, 180))
        w.answers["data_burnin"] = {"on": True, "items": {"record_tc": "top"}, "size": 6, "opacity": 0.5}
        w.acts["databurnin"].trigger()
        assert w.project.burnin["items"] == {"record_tc": "top"}
        assert band(w.timeline.producer.picture(10, 320, 180)) != plain     # the viewer shows it
        assert Project.from_dict(w.project.to_dict()).burnin["on"]          # saved with the project
        w.undo()
        assert not burnin.active(burnin.normal(w.project.burnin))
        assert band(w.timeline.producer.picture(10, 320, 180)) == plain
        w.answers["data_burnin"] = None                                     # cancelled: nothing changes
        w.acts["databurnin"].trigger()
        assert not burnin.active(burnin.normal(w.project.burnin))
    finally:
        w.close()


def test_dialog_round_trip(qapp):
    from pr7ve.burnin_dialog import BurninDialog
    d = BurninDialog(None, {"on": True, "items": {"clip_name": "top_left"}, "custom": "A", "size": 5, "opacity": 0.25})
    assert d.value() == burnin.normal({"on": True, "items": {"clip_name": "top_left"}, "custom": "A", "size": 5,
                                       "opacity": 0.25})
    d.ticks["record_tc"].setChecked(True)
    d.where["record_tc"].setCurrentIndex(burnin.POSITIONS.index("bottom_right"))
    assert d.value()["items"] == {"record_tc": "bottom_right", "clip_name": "top_left"}
