"""Timeline markers to and from an EDL in Resolve's form (|C:ResolveColor… |M:name |D:duration), against the
timeline's Starting Timecode; a Resolve file starting at 01:00:00:00 lands on a timeline starting at 0."""
import pytest

from pr7ve import markeredl, markers, starttc
from pr7ve.project import EditError, Project

RESOLVE = """TITLE: Timeline 1
FCM: NON-DROP FRAME

001  001      V     C        01:00:02:00 01:00:02:01 01:00:02:00 01:00:02:01  
 |C:ResolveColorBlue |M:Wide shot |D:1

002  001      V     C        01:00:04:10 01:00:05:10 01:00:04:10 01:00:05:10  
 |C:ResolveColorRed |M:Hold here |D:25
"""


def test_reads_resolves_file():
    p = Project(320, 180, (25, 1))
    found = markeredl.parse(RESOLVE, p)
    assert found == {50: {"name": "Wide shot", "note": "", "color": "pearl", "frames": 1},
                     110: {"name": "Hold here", "note": "", "color": "red", "frames": 25}}
    starttc.set_start(p, "01:00:00:00")                  # same timeline start as Resolve's: same frames
    assert set(markeredl.parse(RESOLVE, p)) == {50, 110}


def test_round_trip_keeps_names_colours_durations_and_notes():
    p = Project(320, 180, (25, 1))
    starttc.set_start(p, "00:59:50:00")
    markers.add(p, 0, name="Top", color="orange")
    markers.add(p, 260, name="Look | here", color="peach", frames=12, note="the clap")
    text = markeredl.export(p, "Cut 3")
    assert "00:59:50:00 00:59:50:01" in text and "|C:ResolveColorSand |M:Top |D:1" in text
    assert "|M:Look / here |D:12" in text and "* the clap" in text
    q = Project(320, 180, (25, 1))
    starttc.set_start(q, "00:59:50:00")
    back = markeredl.parse(text, q)
    assert back[0]["name"] == "Top" and back[0]["color"] == "orange"
    assert back[260] == {"name": "Look / here", "note": "the clap", "color": "peach", "frames": 12}
    assert markeredl.import_into(q, back) == 2 and markers.of(q, 260)["frames"] == 12


def test_refusals():
    p = Project(320, 180, (25, 1))
    with pytest.raises(EditError):
        markeredl.export(p, "x")
    with pytest.raises(EditError):
        markeredl.parse("TITLE: nothing\n", p)


def test_the_file_menu_round_trip(qapp, media, tmp_path):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w.analyser.sync = True
    said = []
    w.answers["say"] = lambda kind, text: said.append(text)
    try:
        w.import_media([str(media["bands"])])
        w.append_media("m1")
        markers.add(w.project, 30, name="Clap", color="amber")
        f = tmp_path / "m.edl"
        w.answers["markers_path"] = str(f)
        w.acts["export_markers_edl"].trigger()
        assert "|C:ResolveColorYellow |M:Clap |D:1" in f.read_text(encoding="utf-8")
        w.project.markers.clear()
        w.answers["markers_edl_open"] = str(f)
        w.acts["import_markers_edl"].trigger()
        assert markers.of(w.project, 30)["name"] == "Clap" and "1 marker imported" in said[-1]
        w.undo()
        assert 30 not in w.project.markers
    finally:
        w.player.stop()
        w.answers["unsaved"] = "discard"
        w.close()
