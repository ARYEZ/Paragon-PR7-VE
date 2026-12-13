"""OpenTimelineIO (.otio, Resolve 18.5's File > Export / Import > Timeline): every cut back on the same frames of the
same file, picture and sound linked again, a dissolve back as a dissolve, other tracks kept, what can't go out listed.
When the official `opentimelineio` library is installed (a test-only check), it must read our files and we must read
its files."""
import json

import pytest
from test_interchange import cut, layout, project

from pr7ve import interchange as ix, timelines
from pr7ve.project import EditError, Project


def back(p, text):
    parsed = ix.parse_otio(text, p.rate)
    by_path = {m.path: m.id for m in p.media.values() if m.kind == "file"}
    q = Project.from_dict(p.to_dict())
    tid, offline = ix.build(q, parsed, lambda name, path: by_path.get(path))
    assert offline == [] and q.timeline == tid
    return q


def test_cuts_come_back_on_the_same_frames():
    p = project()
    v1, a1, b = cut(p)
    p.set_transition(b[0].id, 10)
    v2 = p.add_track("video").id
    a2 = p.add_track("audio").id
    p.place("m2", v2, None, 30, 0, 24)
    p.place("m3", None, a2, 5, 100, 299)
    want = layout(p)
    text, left = ix.export_otio(p, "Cut 1")
    assert left == []
    doc = json.loads(text)
    assert doc["OTIO_SCHEMA"] == "Timeline.1" and doc["global_start_time"]["value"] == 90000
    kinds = [t["kind"] for t in doc["tracks"]["children"]]
    assert kinds == ["Video", "Video", "Audio", "Audio"]
    q = back(p, text)
    assert layout(q) == want
    assert timelines.current(q).name == "Cut 1"


def test_what_cannot_go_out_is_listed():
    p = project()
    v1, a1, b = cut(p)
    p.add_title("text", v1, 120, 25)
    b[0].props["disabled"] = True
    _, left = ix.export_otio(p, "X")
    assert any("title" in x for x in left) and any("switched off" in x for x in left)


def test_reads_a_hand_written_file_at_another_rate():
    """A 50 fps file, a clip whose media starts at a timecode (available_range), the old Clip.1 form, a nested stack."""
    rt = lambda v, r=50: {"OTIO_SCHEMA": "RationalTime.1", "rate": r, "value": v}
    doc = {"OTIO_SCHEMA": "Timeline.1", "name": "Edit", "tracks": {"OTIO_SCHEMA": "Stack.1", "children": [
        {"OTIO_SCHEMA": "Track.1", "kind": "Video", "children": [
            {"OTIO_SCHEMA": "Gap.1", "source_range": {"start_time": rt(0), "duration": rt(20)}},
            {"OTIO_SCHEMA": "Clip.1", "name": "A001", "source_range": {"start_time": rt(180020), "duration": rt(40)},
             "media_reference": {"OTIO_SCHEMA": "ExternalReference.1", "target_url": "file:///media/A001.mov",
                                 "available_range": {"start_time": rt(180000), "duration": rt(1000)}}},
            {"OTIO_SCHEMA": "Stack.1", "name": "nest", "source_range": {"start_time": rt(0), "duration": rt(10)}}]},
        {"OTIO_SCHEMA": "Stack.1", "name": "inner", "children": []}]}}
    parsed = ix.parse_otio(json.dumps(doc), 25)
    assert parsed.name == "Edit"
    [it] = parsed.items
    assert (it.kind, it.lane, it.start, it.src_in, it.frames, it.path) == ("video", 1, 10, 10, 20, "/media/A001.mov")
    assert len(parsed.skipped) == 2                   # the nested stack inside the track, the stack among tracks


def test_bad_files_are_refused(tmp_path):
    with pytest.raises(EditError):
        ix.parse_otio("{not json", 25)
    with pytest.raises(EditError):
        ix.parse_otio(json.dumps({"OTIO_SCHEMA": "Clip.2"}), 25)
    p = project()
    cut(p)
    out = tmp_path / "cut.otio"
    assert ix.export(p, out, "Cut") == []
    assert ix.parse(out, p.rate).items and not list(tmp_path.glob("*.part"))


def test_the_official_library_agrees():
    otio = pytest.importorskip("opentimelineio")
    p = project()
    v1, a1, b = cut(p)
    p.set_transition(b[0].id, 10)
    text, _ = ix.export_otio(p, "Cut 1")
    tl = otio.adapters.read_from_string(text, "otio_json")
    v = tl.video_tracks()[0]
    clips = list(v.find_clips())
    assert [c.name for c in clips] == ["A001.mov", "B roll.mp4"]
    assert clips[0].source_range.start_time.value == 10 and clips[1].trimmed_range_in_parent().start_time.value == 50
    assert isinstance(v[1], otio.schema.Transition)
    assert clips[1].media_reference.target_url.endswith("/media/B%20roll.mp4")
    # and a file the library writes comes in here
    made = otio.schema.Timeline(name="From OTIO")
    tr = otio.schema.Track(kind=otio.schema.TrackKind.Video)
    made.tracks.append(tr)
    tr.append(otio.schema.Gap(source_range=otio.opentime.TimeRange(otio.opentime.RationalTime(0, 25),
                                                                   otio.opentime.RationalTime(5, 25))))
    tr.append(otio.schema.Clip(name="A001.mov", media_reference=otio.schema.ExternalReference(
        target_url="file:///media/A001.mov"), source_range=otio.opentime.TimeRange(
        otio.opentime.RationalTime(30, 25), otio.opentime.RationalTime(12, 25))))
    parsed = ix.parse_otio(otio.adapters.write_to_string(made, "otio_json"), 25)
    [it] = parsed.items
    assert (it.start, it.src_in, it.frames, it.path, parsed.name) == (5, 30, 12, "/media/A001.mov", "From OTIO")
