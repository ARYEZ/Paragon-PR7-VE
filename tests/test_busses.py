"""Submix busses (busses.py, build.py): tracks routed to a bus play through its level and mute, then MAIN; measured
on what MLT plays. Plus the bus list's edits (names, removing, routing back to MAIN, inside compound clips) and the
file round trip."""
import pytest
from test_audio import SAMPLE_PEAK_8K, media_id, peak_db, proj, tones  # noqa: F401

from pr7ve import build, busses
from pr7ve.project import EditError, Project


def two_tracks(p):
    p.place(media_id(p, "1k"), None, "a1", 0)                    # -12 dBFS
    a2 = p.add_track("audio")
    p.place(media_id(p, "8k"), None, a2.id, 0)                   # -12 dBFS, 8 kHz
    return a2


def test_a_bus_sets_the_level_of_its_tracks(eng, proj):  # noqa: F811
    a2 = two_tracks(proj)
    proj.track("a1").hidden = True                               # listen to A2 alone first
    assert peak_db(eng, proj, 30) == pytest.approx(-12 + SAMPLE_PEAK_8K, abs=0.2)
    bus = busses.add(proj)
    assert bus["name"] == "Bus 1"
    busses.route(proj, a2.id, bus["id"])
    assert peak_db(eng, proj, 30) == pytest.approx(-12 + SAMPLE_PEAK_8K, abs=0.2)   # 0 dB bus: as it was
    busses.change(proj, bus["id"], level=-10.0)
    assert peak_db(eng, proj, 30) == pytest.approx(-22 + SAMPLE_PEAK_8K, abs=0.2)
    proj.set_track_props(a2.id, fader=-6.0)                     # the track's own fader comes first: they add up
    assert peak_db(eng, proj, 30) == pytest.approx(-28 + SAMPLE_PEAK_8K, abs=0.2)
    busses.change(proj, bus["id"], mute=True)
    assert peak_db(eng, proj, 30) < -80


def test_only_the_routed_tracks_and_the_meter(eng, proj):  # noqa: F811
    a2 = two_tracks(proj)
    bus = busses.add(proj, "Dialogue")
    busses.route(proj, a2.id, bus["id"])
    busses.change(proj, bus["id"], mute=True)
    assert peak_db(eng, proj, 30) == pytest.approx(-12, abs=0.2)            # A1 (MAIN) still plays
    proj.track("a1").hidden = True
    busses.change(proj, bus["id"], mute=False, level=-4.0)
    tl = build.Timeline(eng, proj)
    tl.producer.frame(30, picture=False, levels=True)
    lv = tl.levels()
    assert lv[a2.id][0] == pytest.approx(-12 + SAMPLE_PEAK_8K, abs=0.3)      # the track's meter: before the bus
    assert lv["main"][0] == pytest.approx(-16 + SAMPLE_PEAK_8K, abs=0.3)     # MAIN hears the bus's level
    tl.close()


def test_edits_and_file(proj, eng):  # noqa: F811
    a2 = two_tracks(proj)
    b1 = busses.add(proj, "Dialogue")
    b2 = busses.add(proj)
    assert b2["name"] == "Bus 2"
    with pytest.raises(EditError):
        busses.add(proj, "dialogue")                             # names are unique, any case
    with pytest.raises(EditError):
        busses.route(proj, "v1", b1["id"])                       # pictures don't go to busses
    busses.route(proj, a2.id, b1["id"])
    q = Project.from_dict(proj.to_dict())
    assert q.busses == proj.busses and busses.of(q, q.track(a2.id)) == b1["id"]
    assert busses.change(proj, b1["id"], level=40)["level"] == busses.LEVEL_MAX
    busses.remove(proj, b1["id"])
    assert busses.of(proj, proj.track(a2.id)) == "" and "bus" not in proj.track(a2.id).props
    busses.replace(proj, [{"id": None, "name": "Music", "level": -3.0, "mute": False},
                          {"id": b2["id"], "name": "Effects", "level": 0.0, "mute": True}])
    assert [(b["name"], b["level"], b["mute"]) for b in proj.busses] == [("Music", -3.0, False),
                                                                          ("Effects", 0.0, True)]
    with pytest.raises(EditError):
        busses.replace(proj, [{"id": None, "name": "A"}, {"id": None, "name": "a"}])


def test_removing_a_bus_frees_tracks_inside_compound_clips(proj):  # noqa: F811
    a2 = two_tracks(proj)
    bus = busses.add(proj)
    busses.route(proj, a2.id, bus["id"])
    proj.compounds["c9"] = {"tracks": [{"id": "a1", "kind": "audio", "name": "A1", "hidden": False, "locked": False,
                                        "props": {"bus": bus["id"]}, "clips": []}], "markers": {}}
    busses.remove(proj, bus["id"])
    assert "bus" not in proj.compounds["c9"]["tracks"][0]["props"]


def test_the_window_assigns_and_formats_busses(qapp, media):
    from pr7ve.bus_dialog import BusDialog
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    try:
        w.import_media([str(media["bands"])])
        w.append_media("m1")
        tid = w.project.audio_tracks()[0].id
        w.answers["bus_name"] = "Dialogue"
        w.track_action(tid, "bus_new")                          # head menu > Bus > New Bus…: made and routed
        (bus,) = w.project.busses
        assert bus["name"] == "Dialogue" and busses.of(w.project, w.project.track(tid)) == bus["id"]
        assert w.history.steps()[-1][0] == "New Bus"
        w.track_action(tid, "bus_main")
        assert busses.of(w.project, w.project.track(tid)) == ""
        w.track_action(tid, "bus_" + bus["id"])
        w.answers["bus_format"] = lambda rows: [dict(rows[0], level=-6.0, mute=True),
                                                {"id": None, "name": "Music", "level": 0.0, "mute": False}]
        w.bus_format()
        assert [(b["name"], b["level"], b["mute"]) for b in w.project.busses] == [("Dialogue", -6.0, True),
                                                                                  ("Music", 0.0, False)]
        w.answers["bus_format"] = lambda rows: rows[1:]          # Dialogue removed: its track goes back to MAIN
        w.bus_format()
        assert [b["name"] for b in w.project.busses] == ["Music"] and busses.of(w.project, w.project.track(tid)) == ""
        w.undo()
        assert busses.of(w.project, w.project.track(tid)) == w.project.busses[0]["id"]
        w.answers["bus_format"] = lambda rows: [dict(r, name="Same") for r in rows]    # two the same: refused
        w.bus_format()
        assert [b["name"] for b in w.project.busses] == ["Dialogue", "Music"]
        assert any("same name" in t for _, t in w.said)
        d = BusDialog(w, [dict(b) for b in w.project.busses])   # the real dialog: rows, add, remove
        d._add(None)
        assert [r["name"] for r in d.rows()] == ["Dialogue", "Music", "Bus 1"]
        d._remove(d.lines[0])
        assert [r["name"] for r in d.rows()] == ["Music", "Bus 1"] and d.rows()[0]["id"] == w.project.busses[1]["id"]
        d.reject()
    finally:
        w.player.stop()
        w.answers["unsaved"] = "discard"
        w.close()
