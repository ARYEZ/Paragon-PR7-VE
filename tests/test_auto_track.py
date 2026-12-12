"""Resolve's Auto Track Selector (0.57.0): a track with it off stays put on ripple trims, inserts, paste insert,
Delete Gaps, Trim to the playhead and Select Clips Forward, while the tracks being edited still make room or close up
(nothing overlaps); the box in the track head switches it, as one Undo step, and it's saved with the project."""
import pytest
from conftest import band, close_to

from pr7ve import build, edits, trims
from pr7ve.main_window import MainWindow
from pr7ve.project import EditError, Project


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    for key in ("bands", "red", "blue"):
        p.add_media(media[key], build.probe(eng, media[key]))
    a = p.place("m1", "v1", "a1", 0, 20, 49)            # bands at 0-29, sound linked
    r = p.place("m2", "v1", "a1", 30, 10, 39)           # red at 30-59, sound linked
    music = p.add_track("audio")
    m = p.place("m1", None, music.id, 0, 0, 89)[0]      # a music bed under both, 0-89
    p.ids = {"a": a[0].id, "r": r[0].id, "r_snd": r[1].id, "music": m.id, "music_track": music.id}
    return p


def start(p, key):
    return p.find(p.ids[key])[1].start


def test_ripple_trim_leaves_a_switched_off_track(proj):
    music = proj.track(proj.ids["music_track"])
    assert edits.set_auto(proj, music.id) is False and music.props["auto"] == "off"
    assert trims.ripple_trim(proj, proj.ids["a"], "out", -10) == -10
    assert start(proj, "r") == 20 and start(proj, "r_snd") == 20        # the edited tracks close up
    assert start(proj, "music") == 0                                    # the bed stays put
    p2 = Project.from_dict(proj.to_dict())
    assert p2.track(music.id).props.get("auto") == "off"                 # saved with the project
    assert edits.set_auto(proj, music.id) is True and "auto" not in music.props


def test_ripple_trim_with_it_on_is_limited_by_the_bed(proj):
    # On (the default): the bed would have to move too; it starts before the edit, so it isn't "after" and stays;
    # a clip after the edit on that track does move.
    later = proj.place("m1", None, proj.ids["music_track"], 95, 0, 9)[0]
    trims.ripple_trim(proj, proj.ids["a"], "out", 5)
    assert proj.find(later.id)[1].start == 100
    edits.set_auto(proj, proj.ids["music_track"], False)
    trims.ripple_trim(proj, proj.ids["a"], "out", 5)
    assert proj.find(later.id)[1].start == 100                         # off: not moved this time


def test_insert_cuts_and_moves_only_selected_tracks(eng, proj):
    edits.set_auto(proj, proj.ids["music_track"], False)
    edits.insert(proj, "m3", 10, source=(0, 9))                          # 10 frames of blue at 10 on V1
    assert start(proj, "r") == 40 and start(proj, "r_snd") == 40
    bed = proj.track(proj.ids["music_track"]).clips
    assert len(bed) == 1 and bed[0].start == 0 and bed[0].frames == 90  # not cut, not moved
    pic = build.Timeline(eng, proj).producer.picture(15).pixel(160, 90)
    assert close_to(pic, (0, 0, 255))
    assert close_to(build.Timeline(eng, proj).producer.picture(25).pixel(160, 90), band(35))


def test_paste_insert_and_delete_gaps(proj):
    edits.set_auto(proj, proj.ids["music_track"], False)
    copied = edits.copy_clips(proj, [proj.ids["a"]])
    edits.paste(proj, copied, 0, insert=True)
    assert start(proj, "a") == 30 and start(proj, "r") == 60 and start(proj, "music") == 0
    proj.delete([proj.ids["a"]])                                         # a 30-frame gap at 30-59 on V1 / A1
    assert edits.gaps(proj) == [(30, 60)]                               # the bed under it doesn't count
    assert edits.delete_gaps(proj) == 30
    assert start(proj, "r") == 30 and start(proj, "music") == 0


def test_trim_to_playhead_and_select_forward_skip_it(proj):
    edits.set_auto(proj, proj.ids["music_track"], False)
    ids = edits.clips_from(proj, 40, True)
    assert proj.ids["music"] not in ids and proj.ids["r"] in ids
    assert proj.ids["music"] in edits.clips_from(proj, 40, True, proj.ids["music_track"])  # one track asked: kept
    edits.trim_to_playhead(proj, 40, "end", ripple=False)
    assert proj.find(proj.ids["r"])[1].end == 40
    assert proj.find(proj.ids["music"])[1].end == 90                     # untouched


def test_subtitle_tracks_have_none(proj):
    st = proj.add_track("subtitle")
    with pytest.raises(EditError):
        edits.set_auto(proj, st.id)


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


def test_clicking_the_box_switches_it_as_one_undo_step(qapp, win):
    from PySide6.QtCore import QRectF
    win.append_media("m1")
    tl = win.tl
    a1 = win.project.audio_tracks()[0]
    i = tl.lanes().index(a1)
    lane = tl.lane_rect(i)
    head = QRectF(4, lane.top(), tl.HEAD - 10, lane.height())
    tl._head_click(tl.auto_rect(head).center())
    assert win.project.audio_tracks()[0].props.get("auto") == "off"
    win.acts["undo"].trigger()
    assert win.project.audio_tracks()[0].props.get("auto") is None
