"""Resolve's clipboard and edit keys on real media, checked in the built timeline frame by frame: Copy / Paste
(overwrite), Paste Insert, Paste Attributes (maintain timing / stretch to fit), Insert / Overwrite / Replace / Place on
Top with and without In / Out marks."""
import pytest
from conftest import band, close_to

from pr7ve import build, edits
from pr7ve.project import EditError, Project

RED, BLUE = (255, 0, 0), (0, 0, 255)


@pytest.fixture
def proj(eng, media):
    p = Project(320, 180)
    for key in ("bands", "red", "blue"):
        p.add_media(media[key], build.probe(eng, media[key]))
    return p                                              # m1 bands (100 f, sound), m2 red (60 f, sound), m3 blue (60 f)


def frame(eng, p, n):
    return build.Timeline(eng, p).producer.picture(n).pixel(160, 90)


def layout(p, kind="video"):
    """((media, start, src_in, frames), ...) per track of `kind`."""
    return [[(c.media, c.start, c.src_in, c.frames) for c in t.clips] for t in p.tracks if t.kind == kind]


def test_copy_and_paste_overwrites(eng, proj):
    a = proj.place("m1", "v1", "a1", 0, 0, 49)                 # bands 0-49, sound linked
    proj.place("m2", "v1", "a1", 50, 0, 29)                    # red at 50-79
    copied = edits.copy_clips(proj, proj.linked([a[0].id]))
    assert copied.length == 50 and len(copied.items) == 2
    new = edits.paste(proj, copied, 60)
    assert layout(proj) == [[("m1", 0, 0, 50), ("m2", 50, 0, 10), ("m1", 60, 0, 50)]]
    assert layout(proj, "audio") == [[("m1", 0, 0, 50), ("m2", 50, 0, 10), ("m1", 60, 0, 50)]]
    pasted = [proj.find(i)[1] for i in new]
    assert pasted[0].link == pasted[1].link and pasted[0].link != a[0].link         # linked to each other only
    assert {c.id for c in pasted}.isdisjoint({c.id for c in a})
    assert close_to(frame(eng, proj, 55), RED)
    assert close_to(frame(eng, proj, 65), band(5))                                 # frame 5 of the copy
    assert close_to(frame(eng, proj, 105), band(45))


def test_paste_insert_moves_everything_later(eng, proj):
    proj.add_track("video")
    proj.place("m1", "v1", "a1", 0, 0, 29)                     # bands 0-29 with its sound
    red = proj.place("m2", "v1", None, 30, 0, 19)[0]           # red 30-49, picture only
    title = proj.add_title("text", proj.video_tracks()[1].id, 20, 40)              # V2 20-59
    edits.paste(proj, edits.copy_clips(proj, [red.id]), 10, insert=True)
    # a copy of red (20 f) went in at 10: bands split there; its rest, red and the title moved 20 later
    assert layout(proj)[0] == [("m1", 0, 0, 10), ("m2", 10, 0, 20), ("m1", 30, 10, 20), ("m2", 50, 0, 20)]
    assert proj.find(title.id)[1].start == 40
    assert [(c.start, c.src_in, c.frames) for c in proj.track("a1").clips] == [(0, 0, 10), (30, 10, 20)]
    assert close_to(frame(eng, proj, 15), RED)
    assert close_to(frame(eng, proj, 31), band(11))


def test_paste_needs_unlocked_tracks_and_this_projects_media(proj, media, eng):
    proj.place("m1", "v1", "a1", 0, 0, 9)
    copied = edits.copy_clips(proj, proj.linked([proj.track("v1").clips[0].id]))
    proj.track("a1").locked = True
    with pytest.raises(EditError, match="locked"):
        edits.paste(proj, copied, 20)
    other = Project(320, 180)
    with pytest.raises(EditError, match="isn't in this project"):
        edits.paste(other, copied, 0)
    with pytest.raises(EditError, match="nothing"):
        edits.paste(proj, edits.Copied(), 0)


def test_paste_onto_a_track_that_is_missing_adds_it(proj):
    proj.add_track("video")
    c = proj.place("m3", proj.video_tracks()[1].id, None, 0, 0, 9)[0]
    copied = edits.copy_clips(proj, [c.id])
    proj.tracks.remove(proj.video_tracks()[1])                  # V2 removed
    edits.paste(proj, copied, 30)
    assert len(proj.video_tracks()) == 2 and proj.video_tracks()[1].clips[0].start == 30


def test_transitions_come_only_with_their_outgoing_clip(proj):
    proj.place("m1", "v1", None, 0, 0, 49)
    b = proj.place("m2", "v1", None, 50, 10, 59)[0]           # 10 frames of handle before its first
    assert proj.set_transition(b.id, 10) == 10
    both = edits.copy_clips(proj, [c.id for c in proj.track("v1").clips])
    alone = edits.copy_clips(proj, [b.id])
    new = edits.paste(proj, both, 200)
    assert proj.find(new[1])[1].dissolve == 10
    new = edits.paste(proj, alone, 400)
    assert proj.find(new[0])[1].dissolve == 0


def test_paste_attributes(eng, proj):
    src = proj.place("m1", "v1", "a1", 0, 0, 49)
    dst = proj.place("m2", "v1", "a1", 100, 0, 24)              # half as long
    v, a = src[0], src[1]
    v.props.update(zoom=0.5, x=40.0, opacity=50.0, saturation=0.0)
    v.props["keys"] = {"rotation": ((0, 0.0, "linear"), (40, 90.0, "linear"))}
    a.props.update(volume=-6.0, fade_in=30)
    a.props["points"] = ((0, -6.0), (40, -20.0))
    copied = edits.copy_clips(proj, [v.id, a.id])
    dv, da = dst
    dv.props["crop_l"] = 0.2
    n = edits.paste_attributes(proj, copied, [dv.id, da.id], ["zoom", "position", "rotation", "crop", "volume", "fades"])
    assert n == 2
    assert dv.props["zoom"] == 0.5 and dv.props["x"] == 40.0
    assert "crop_l" not in dv.props                             # the copied clip's crop is the standard one
    assert "opacity" not in dv.props and "saturation" not in dv.props     # not chosen
    assert dv.props["keys"]["rotation"] == ((0, 0.0, "linear"),)          # maintain timing: the key at 40 is past it
    assert da.props["volume"] == -6.0 and da.props["fade_in"] == 25       # a fade no longer than the clip
    assert da.props["points"] == ((0, -6.0),)
    edits.paste_attributes(proj, copied, [dv.id, da.id], ["rotation", "volume"], stretch=True)
    assert dv.props["keys"]["rotation"] == ((0, 0.0, "linear"), (20, 90.0, "linear"))     # 40 of 49 -> 20 of 24
    assert da.props["points"] == ((0, -6.0), (20, -20.0))
    pic = build.Timeline(eng, proj).producer.picture(100)       # red at half size, 40 right: x 120-280
    assert close_to(pic.pixel(200, 90), RED) and not close_to(pic.pixel(60, 90), RED)
    with pytest.raises(EditError, match="unknown"):
        edits.paste_attributes(proj, copied, [dv.id], ["sparkle"])


def test_source_range_three_point_rule(proj):
    assert edits.source_range(proj, "m1", 30) == (30, 0, 99)
    assert edits.source_range(proj, "m1", 30, (10, None)) == (10, 0, 99)
    assert edits.source_range(proj, "m1", 30, (10, 39)) == (10, 0, 29)
    assert edits.source_range(proj, "m1", 30, (10, 500)) == (10, 0, 99)            # no longer than the media
    proj.media["m3"].still = True
    assert edits.source_range(proj, "m3", 0) == (0, 0, 124)                        # 5 s at 25 fps
    assert edits.source_range(proj, "m3", 0, (5, 14)) == (5, 0, 9)


def test_insert_overwrite_replace_place_on_top(eng, proj):
    edits.overwrite(proj, "m1", 0)
    assert layout(proj) == [[("m1", 0, 0, 100)]]
    edits.overwrite(proj, "m2", 20, (20, 39))                  # F10 with In / Out: 20 frames of red over bands
    assert layout(proj) == [[("m1", 0, 0, 20), ("m2", 20, 0, 20), ("m1", 40, 40, 60)]]
    assert close_to(frame(eng, proj, 30), RED) and close_to(frame(eng, proj, 45), band(45))
    edits.insert(proj, "m3", 10, (10, 19))                     # F9: 10 frames of blue, all after moves on
    assert layout(proj) == [[("m1", 0, 0, 10), ("m3", 10, 0, 10), ("m1", 20, 10, 10), ("m2", 30, 0, 20),
                             ("m1", 50, 40, 60)]]
    assert [(c.start, c.frames) for c in proj.track("a1").clips] == [(0, 10), (20, 10), (30, 20), (50, 60)]
    assert close_to(frame(eng, proj, 15), BLUE)
    ids = edits.replace(proj, "m1", 35)                         # F11: red becomes bands, same place and length
    assert layout(proj)[0][3] == ("m1", 30, 0, 20)
    assert len(ids) == 2 and proj.find(ids[1])[1].media == "m1"                     # its sound too
    assert close_to(frame(eng, proj, 35), band(5))
    edits.replace(proj, "m3", 35)                                # blue has no sound: the linked sound goes
    assert all(c.start != 30 for c in proj.track("a1").clips)
    with pytest.raises(EditError, match="no clip"):
        edits.replace(proj, "m2", 500)
    edits.place_on_top(proj, "m2", 0, (0, 9))                    # F12: a new V2 (V1 is taken there), A2 likewise
    assert len(proj.video_tracks()) == 2 and layout(proj)[1] == [("m2", 0, 0, 10)]
    assert proj.audio_tracks()[1].clips[0].start == 0
    assert close_to(frame(eng, proj, 5), RED)
    edits.place_on_top(proj, "m3", 100, (100, 109))               # nothing at 100 on V2 but V1 is there: still above
    assert layout(proj)[1][-1] == ("m3", 100, 0, 10)
    edits.place_on_top(proj, "m3", 5, (5, 9))                     # V1 and V2 taken: V3
    assert len(proj.video_tracks()) == 3 and layout(proj)[2] == [("m3", 5, 0, 5)]


def test_source_marks_three_point_rule(proj):
    """The source viewer's In / Out (frames of the media) with the timeline's: any three points make the edit."""
    sr = edits.source_range
    assert sr(proj, "m1", 30, source=(20, None)) == (30, 20, 99)               # source In: from there to the end
    assert sr(proj, "m1", 30, source=(20, 39)) == (30, 20, 39)                 # source In + Out: 20 frames
    assert sr(proj, "m1", 30, source=(None, 39)) == (30, 0, 39)                # source Out: from the start up to it
    assert sr(proj, "m1", 30, (10, None), (20, 39)) == (10, 20, 39)            # timeline In + source In / Out
    assert sr(proj, "m1", 30, (10, 19), (20, None)) == (10, 20, 29)            # timeline In / Out + source In
    assert sr(proj, "m1", 30, (10, 19), (None, 59)) == (10, 50, 59)            # ... + source Out: backtimed
    assert sr(proj, "m1", 30, (10, 19), (20, 99)) == (10, 20, 29)              # four points: the timeline's length
    assert sr(proj, "m1", 0, (None, 49), (20, 39)) == (30, 20, 39)             # timeline Out: it ends there
    assert sr(proj, "m1", 0, (10, 300), (90, None)) == (10, 90, 99)            # never past the media's end
    proj.media["m3"].still = True
    assert sr(proj, "m3", 0, source=(3, 12)) == (0, 0, 9)                      # a still: the marks' length
    with pytest.raises(EditError, match="only 4 frames up to the source's Out"):
        sr(proj, "m1", 0, (0, 9), (None, 3))                                     # backtimed before the media's start
    with pytest.raises(EditError, match="before the timeline's first frame"):
        sr(proj, "m1", 0, (None, 5), (20, 39))


def test_edit_keys_take_the_source_marks(proj):
    edits.overwrite(proj, "m1", 0, source=(50, 59))                            # F10: ten frames from 50
    v = proj.video_tracks()[0].clips[0]
    assert (v.start, v.src_in, v.src_out) == (0, 50, 59)
    edits.insert(proj, "m2", 5, source=(0, 4))                                 # F9: 5 frames, the rest moves on
    assert [(c.start, c.src_in, c.src_out) for c in proj.video_tracks()[0].clips] == [(0, 50, 54), (5, 0, 4),
                                                                                      (10, 55, 59)]
    edits.replace(proj, "m1", 6, source_in=70)                                 # F11 from the source's In
    c = proj.video_tracks()[0].at(6)
    assert (c.media, c.src_in, c.src_out) == ("m1", 70, 74)


def test_match_frame_and_mark_clip(proj):
    edits.overwrite(proj, "m1", 0, source=(30, 59))                          # V1 0..29 shows bands 30..59
    top = edits.place_on_top(proj, "m2", 10, source=(5, 14))                 # V2 10..19 shows red 5..14
    assert edits.match_frame(proj, 12) == ("m2", 7)                          # the topmost track first
    v1 = proj.video_tracks()[0].clips[0].id
    assert edits.match_frame(proj, 12, {v1}) == ("m1", 42)                   # a chosen clip under the playhead wins
    assert edits.match_frame(proj, 25) == ("m1", 55)
    proj.video_tracks()[1].hidden = True
    assert edits.match_frame(proj, 12) == ("m1", 42)                         # hidden tracks are skipped
    proj.video_tracks()[1].hidden = False
    assert edits.matching_frames(proj, "m1", 42) == [12] and edits.matching_frames(proj, "m1", 10) == []
    assert edits.matching_frames(proj, "m2", 7) == [12]
    assert edits.clip_marks(proj, 12) == (10, 19) and edits.clip_marks(proj, 25) == (0, 29)
    with pytest.raises(EditError, match="no clip under the playhead to match"):
        edits.match_frame(proj, 30)
    with pytest.raises(EditError, match="no clip under the playhead to mark"):
        edits.clip_marks(proj, 30)
    assert top


def test_match_frame_counts_speed_changes(proj):
    edits.overwrite(proj, "m1", 0)
    c = proj.video_tracks()[0].clips[0]
    proj.change_speed(c.id, 200)                                             # twice as fast: 50 frames
    assert edits.match_frame(proj, 10) == ("m1", 20)
    assert edits.matching_frames(proj, "m1", 20) == [10]


def test_destination_controls(proj):
    proj.add_track("video")                                                  # V2
    proj.add_track("audio")                                                  # A2
    v1, v2 = [t.id for t in proj.video_tracks()]
    a1, a2 = [t.id for t in proj.audio_tracks()]
    assert edits.destination(proj, "video").id == v1                         # nothing chosen: the first unlocked
    edits.set_patch(proj, v2)
    edits.set_patch(proj, a2)
    made = edits.overwrite(proj, "m1", 0, source=(0, 9))
    assert sorted(proj.find(i)[0].id for i in made) == sorted([v2, a2])     # F10 goes to the patched tracks
    edits.set_patch(proj, a2)                                                # the destination again: sound unplugged
    assert edits.destination(proj, "audio") is None
    made = edits.overwrite(proj, "m1", 20, source=(0, 9))
    assert [proj.find(i)[0].id for i in made] == [v2]                       # picture only
    made = edits.place_on_top(proj, "m1", 40, source=(0, 9))
    assert all(proj.find(i)[0].kind == "video" for i in made)               # F12 too
    edits.set_patch(proj, a1)                                                # plugged in again, on A1
    assert edits.destination(proj, "audio").id == a1 and "patch" not in proj.track(a2).props
    proj.track(v2).locked = True
    with pytest.raises(EditError, match="V2 is locked"):
        edits.overwrite(proj, "m1", 60, source=(0, 9))
    edits.set_patch(proj, v2)                                                # unplug video: sound only
    made = edits.overwrite(proj, "m1", 60, source=(0, 9))
    assert [proj.find(i)[0].id for i in made] == [a1]
    edits.set_patch(proj, a1)
    with pytest.raises(EditError, match="no destination track"):
        edits.overwrite(proj, "m1", 80, source=(0, 9))
    snap = Project.from_dict(proj.to_dict())                                 # saved with the project
    assert snap.track(v2).props["patch"] == "off" and snap.track(a1).props["patch"] == "off"


def test_fit_to_fill_plays_the_source_range_in_the_timeline_range(eng, proj):
    edits.overwrite(proj, "m2", 0, source=(0, 59))                           # red under everything
    made = edits.fit_to_fill(proj, "m1", 0, (10, 29), (0, 39))              # 40 source frames into 20: 200 %
    c = proj.find(made[0])[1]
    assert (c.start, c.frames) == (10, 20) and c.props["retime"][0][1] == 200
    assert [x.start for x in proj.video_tracks()[0].clips] == [0, 10, 30]  # red before and after, untouched length
    assert close_to(frame(eng, proj, 15), band(10))                          # timeline 15 = source 10
    assert close_to(frame(eng, proj, 25), band(30))
    assert close_to(frame(eng, proj, 30), (255, 0, 0))
    slow = edits.fit_to_fill(proj, "m1", 0, (40, 59), (50, 59))             # 10 into 20: 50 %
    assert proj.find(slow[0])[1].props["retime"][0][1] == 50
    assert close_to(frame(eng, proj, 50), band(55))
    with pytest.raises(EditError, match="needs In and Out in both"):
        edits.fit_to_fill(proj, "m1", 0, (10, None), (0, 39))


def test_ripple_overwrite(proj):
    edits.overwrite(proj, "m1", 0, source=(0, 29))                           # V1: bands 0..29, red 30..59
    edits.overwrite(proj, "m2", 30, source=(0, 29))
    edits.ripple_overwrite(proj, "m3", 5, source=(0, 9))                     # the clip under 5 -> 10 frames of blue
    assert layout(proj)[0] == [("m3", 0, 0, 10), ("m2", 10, 0, 30)]         # what follows moved up 20
    assert layout(proj, "audio")[0] == [("m2", 10, 0, 30)]                   # blue has no sound; red's sound moved too
    edits.ripple_overwrite(proj, "m1", 0, (10, 19), (0, 29))                # In / Out on the timeline: 10 -> 30 frames
    assert layout(proj)[0] == [("m3", 0, 0, 10), ("m1", 10, 0, 30), ("m2", 40, 10, 20)]
    with pytest.raises(EditError, match="no clip on V1 at the playhead"):
        edits.ripple_overwrite(proj, "m1", 300)


def peak(eng, p, n):
    import array
    s = build.Timeline(eng, p).producer.sound(n)
    return max(abs(x) for x in array.array("h", s.s16))


def test_clip_enable_shows_what_is_under_and_silences_it(eng, proj):
    proj.place("m1", "v1", "a1", 0, 0, 59)                    # bands + tone on V1 / A1
    v2 = proj.add_track("video")
    red = proj.place("m3", v2.id, None, 0, 0, 59)[0]          # blue over it on V2
    assert close_to(frame(eng, proj, 5), BLUE)
    assert edits.toggle_enabled(proj, [red.id]) is False      # D: off
    assert proj.find(red.id)[1].props["disabled"] is True
    assert close_to(frame(eng, proj, 5), band(5))             # what's under shows
    sound = proj.audio_tracks()[0].clips[0]
    assert peak(eng, proj, 20) > 1000
    edits.toggle_enabled(proj, [sound.id])
    assert peak(eng, proj, 20) == 0                           # a switched-off clip plays no sound
    # a mixed choice switches every one off; all off -> all on again
    assert edits.toggle_enabled(proj, [red.id, sound.id]) is True
    assert close_to(frame(eng, proj, 5), BLUE) and peak(eng, proj, 20) > 1000
    assert "disabled" not in proj.find(red.id)[1].props
    restored = Project.from_dict(proj.to_dict())              # saved with the project (and Undo)
    edits.toggle_enabled(restored, [red.id])
    assert Project.from_dict(restored.to_dict()).find(red.id)[1].props["disabled"] is True
    with pytest.raises(EditError, match="Choose the clips"):
        edits.toggle_enabled(proj, [])


def test_a_switched_off_clip_takes_its_transitions_with_it(eng, proj):
    proj.place("m2", "v1", None, 0, 0, 29)                    # red, then bands with a dissolve into them
    b = proj.place("m1", "v1", None, 30, 20, 59)[0]
    proj.set_transition(b.id, 10)
    assert proj.dissolve_frames(proj.video_tracks()[0], b) == 10
    edits.toggle_enabled(proj, [b.id])
    assert proj.dissolve_frames(proj.video_tracks()[0], b) == 0
    assert close_to(frame(eng, proj, 28), RED)                # red plays to its end, no mix
    assert close_to(frame(eng, proj, 40), (0, 0, 0))          # nothing under the switched-off clip: black


def test_link_and_unlink_clips(proj):
    v, a = proj.place("m1", "v1", "a1", 0, 0, 29)
    assert v.link == a.link and v.link
    assert edits.link_clips(proj, [v.id, a.id]) is False      # already one link: Unlink
    assert v.link is None and a.link is None
    assert proj.linked([v.id]) == [v.id]
    red = proj.place("m3", "v1", None, 40, 0, 19)[0]
    assert edits.link_clips(proj, [v.id, a.id, red.id]) is True
    assert v.link == a.link == red.link
    assert proj.linked([red.id]) == sorted([v.id, a.id, red.id])
    proj.move([red.id], 10)                                   # linked clips move together
    assert (v.start, a.start, red.start) == (10, 10, 50)
    with pytest.raises(EditError, match="two or more"):
        edits.link_clips(proj, [proj.place("m2", "v1", None, 90, 0, 5)[0].id])   # one clip with no link


def test_clip_colour(proj):
    v, a = proj.place("m1", "v1", "a1", 0, 0, 29)
    edits.set_clip_color(proj, [v.id, a.id], "orange")
    assert v.props["clip_color"] == a.props["clip_color"] == "orange"
    edits.set_clip_color(proj, [v.id], None)
    assert "clip_color" not in v.props and a.props["clip_color"] == "orange"
    with pytest.raises(EditError, match="no clip colour called green"):
        edits.set_clip_color(proj, [v.id], "green")


def test_swap_clips_keeps_the_gap_and_the_sound_with_the_picture(eng, proj):
    b = proj.place("m1", "v1", "a1", 0, 0, 29)                # bands + sound 0..29
    r = proj.place("m2", "v1", "a1", 40, 0, 19)               # red + sound 40..59 (a 10-frame gap)
    edits.swap_clips(proj, b[0].id, +1)
    assert layout(proj) == [[("m2", 0, 0, 20), ("m1", 30, 0, 30)]]       # red first, the gap stays, bands after
    assert layout(proj, "audio") == [[("m2", 0, 0, 20), ("m1", 30, 0, 30)]]
    assert close_to(frame(eng, proj, 5), RED) and close_to(frame(eng, proj, 35), band(5))
    edits.swap_clips(proj, b[0].id, -1)                       # and back
    assert layout(proj) == [[("m1", 0, 0, 30), ("m2", 40, 0, 20)]]
    with pytest.raises(EditError, match="no clip to the left"):
        edits.swap_clips(proj, b[0].id, -1)
    v2 = proj.add_track("video")                              # a linked clip that would land on another clip
    proj.place("m3", v2.id, None, 0, 0, 59)
    a2 = proj.add_track("audio")
    edits.link_clips(proj, [b[0].id, b[1].id])                # unlink bands' sound ...
    edits.link_clips(proj, [b[0].id, proj.place("m1", None, a2.id, 0, 0, 29)[0].id])   # ... link it to A2's copy
    proj.place("m1", None, a2.id, 35, 0, 9)                   # something on A2 where it would go
    with pytest.raises(EditError, match="would land on"):
        edits.swap_clips(proj, b[0].id, +1)
    assert layout(proj)[0] == [("m1", 0, 0, 30), ("m2", 40, 0, 20)]      # nothing moved


def test_delete_gaps_closes_what_no_track_uses(proj):
    proj.place("m1", "v1", "a1", 10, 0, 19)                   # 10..29
    proj.place("m2", "v1", "a1", 50, 0, 9)                    # 50..59
    v2 = proj.add_track("video")
    proj.place("m3", v2.id, None, 35, 0, 4)                   # 35..39: a gap on V1 but not everywhere
    assert edits.gaps(proj) == [(0, 10), (30, 35), (40, 50)]
    assert edits.delete_gaps(proj) == 25
    assert layout(proj)[0] == [("m1", 0, 0, 20), ("m2", 25, 0, 10)]
    assert layout(proj)[1] == [("m3", 20, 0, 5)]
    assert layout(proj, "audio") == [[("m1", 0, 0, 20), ("m2", 25, 0, 10)]]   # the sound moved alike
    with pytest.raises(EditError, match="no gaps"):
        edits.delete_gaps(proj)


def test_trim_start_and_end_to_the_playhead(eng, proj):
    proj.place("m1", "v1", "a1", 0, 0, 49)                    # bands 0..49
    proj.place("m2", "v1", "a1", 50, 0, 29)                   # red 50..79
    lift = Project.from_dict(proj.to_dict())
    edits.trim_to_playhead(lift, 20, "start", ripple=False)   # Shift+[: a gap before, the rest stays put
    assert layout(lift) == [[("m1", 20, 20, 30), ("m2", 50, 0, 30)]]
    assert layout(lift, "audio") == [[("m1", 20, 20, 30), ("m2", 50, 0, 30)]]
    edits.trim_to_playhead(proj, 20, "start", ripple=True)    # Ctrl+Shift+[: the clip keeps its start, all moves up
    assert layout(proj) == [[("m1", 0, 20, 30), ("m2", 30, 0, 30)]]
    assert layout(proj, "audio") == [[("m1", 0, 20, 30), ("m2", 30, 0, 30)]]
    assert close_to(frame(eng, proj, 0), band(20)) and close_to(frame(eng, proj, 30), RED)
    edits.trim_to_playhead(proj, 40, "end", ripple=True)      # Ctrl+Shift+]: red's tail after 40 goes
    assert layout(proj) == [[("m1", 0, 20, 30), ("m2", 30, 0, 10)]]
    edits.trim_to_playhead(proj, 10, "end", ripple=False)     # Shift+]: a gap after
    assert layout(proj) == [[("m1", 0, 20, 10), ("m2", 30, 0, 10)]]
    with pytest.raises(EditError, match="no clip under the playhead"):
        edits.trim_to_playhead(proj, 30, "start", ripple=False)          # on a clip's first frame


def test_select_clips_forward_and_backward(proj):
    a = proj.place("m1", "v1", "a1", 0, 0, 29)
    b = proj.place("m2", "v1", "a1", 30, 0, 29)
    c = proj.place("m3", "v1", None, 60, 0, 9)
    assert edits.clips_from(proj, 40, True) == sorted([b[0].id, b[1].id, c[0].id])
    assert edits.clips_from(proj, 40, False) == sorted([a[0].id, a[1].id, b[0].id, b[1].id])
    assert edits.clips_from(proj, 40, True, "a1") == [b[1].id]
    assert edits.clips_from(proj, 29, False, "v1") == [a[0].id]
