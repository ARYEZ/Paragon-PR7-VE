"""Drop-frame timecode (0.412.0, Resolve's "Use drop frame timecode"): at 29.97 / 59.94 the labels ;00 ;01 (;00..;03)
are skipped at each minute but every tenth, so an hour of frames reads 01:00:00;00; other rates are untouched; the
project setting drives every timecode shown and typed, and the file's timecode tag."""
import pytest
from test_window import win  # noqa: F401  (fixture)

from pr7ve import deliver, dropframe, starttc
from pr7ve.edits import EditError
from pr7ve.project import Project
from pr7ve.timeline_view import timecode

NTSC = 30000 / 1001


def test_labels_and_back():
    assert dropframe.text(1799, NTSC) == "00:00:59;29"
    assert dropframe.text(1800, NTSC) == "00:01:00;02"                 # ;00 and ;01 skipped
    assert dropframe.text(17982, NTSC) == "00:10:00;00"                # not at the tenth minute
    assert dropframe.text(107892, NTSC) == "01:00:00;00"               # an hour of frames = an hour on the clock
    assert dropframe.text(3600, 60000 / 1001) == "00:01:00;04"         # 59.94 skips four
    for n in range(0, 40000, 7):
        h, m, s, f = (int(x) for x in dropframe.text(n, NTSC).replace(";", ":").split(":"))
        assert dropframe.frames_of(h, m, s, f, NTSC) == n
    with pytest.raises(ValueError):
        dropframe.frames_of(0, 1, 0, 1, NTSC)
    assert dropframe.applies(NTSC) and dropframe.applies(60000 / 1001)
    assert not dropframe.applies(30) and not dropframe.applies(25) and not dropframe.applies(24000 / 1001)


def test_the_project_switches_every_timecode():
    p = Project(320, 180, (30000, 1001))
    p.start_tc = 107892
    assert starttc.at(p, 0) == "00:59:56:12"                           # off: an hour of frames lags the clock
    p.drop_frame = True
    dropframe.use(p)
    assert starttc.at(p, 0) == "01:00:00;00" and timecode(1800, p.rate) == "00:01:00;02"
    assert starttc.frames_of("00:01:00;02", p.rate) == 1800
    with pytest.raises(EditError):
        starttc.frames_of("00:01:00;00", p.rate)
    s = deliver.Settings(format="mov")
    assert deliver.timecode_props(s, p, 0) == {"meta.attr.timecode.markup": "01:00:00;00"}
    assert Project.from_dict(p.to_dict()).drop_frame
    q = Project(320, 180, (25, 1))
    q.drop_frame = True
    dropframe.use(q)
    assert timecode(1800, q.rate) == "00:01:12:00"                      # 25 fps has no drop-frame


def test_the_settings_box_sets_it(win):  # noqa: F811
    from pr7ve import project_settings
    p = win.project
    a = {"width": p.width, "height": p.height, "fps": (30000, 1001), "live_save": False, "backups": True,
         "minutes": 10, "keep": 20, "resize": p.resize_filter, "space": p.output_space, "drop": True}
    win.answers["project_settings"] = a
    win.project_settings()
    assert win.project.drop_frame and tuple(win.project.fps) == (30000, 1001)
    assert dropframe.active(win.project.rate) and win.tc.text().endswith(";00")
    assert not project_settings.has_clips(win.project)


def test_edls_say_drop_frame_and_come_back_on_the_same_frames():
    from pr7ve import interchange as ix
    p = Project(1920, 1080, (30000, 1001))
    p.add_media("/media/A001.mov", {"frames": 4000, "width": 1920, "height": 1080, "audio": True})
    v1, a1 = p.video_tracks()[0].id, p.audio_tracks()[0].id
    p.place("m1", v1, a1, 0, 1700, 1899)                      # across the first minute's skipped labels
    p.place("m1", v1, a1, 200, 3000, 3099)
    p.drop_frame = True
    dropframe.use(p)
    text, _ = ix.export_edl(p, "Cut 1")
    assert "FCM: DROP FRAME" in text and "00:00:56;20 00:01:03;12" in text
    q = Project.from_dict(p.to_dict())
    tid, _ = ix.build(q, ix.parse_edl(text, p.rate), lambda name, path: "m1")
    got = sorted((c.start, c.src_in, c.src_out) for c in q.track(q.video_tracks()[0].id).clips)
    assert got == [(0, 1700, 1899), (200, 3000, 3099)]


def test_burn_in_timecode_counts_drop_frame():
    from pr7ve import burnin
    dropframe.ON = True
    text = burnin.tc_text(NTSC)
    assert ";%{eif:" in text and "trunc" in text
    dropframe.ON = False
    assert ";" not in burnin.tc_text(NTSC)
