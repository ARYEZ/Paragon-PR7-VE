"""EDL and FCPXML out and back in: every cut lands on the same frames of the same file, sound stays linked to its picture,
a dissolve comes back as a dissolve, what a format can't hold is listed (never written wrong), and files that can't be
found come in offline. Also reads a hand-written CMX 3600 EDL and a Final Cut Pro style FCPXML."""
import pytest

from pr7ve import interchange as ix, timelines
from pr7ve.project import EditError, Project


def project():
    p = Project(1920, 1080, (25, 1))
    p.add_media("/media/A001.mov", {"frames": 100, "width": 1920, "height": 1080, "audio": True})   # m1
    p.add_media("/media/B roll.mp4", {"frames": 100, "width": 1920, "height": 1080, "audio": True})  # m2
    p.add_media("/media/music.wav", {"frames": 400, "video": False, "audio": True})                # m3
    return p


def cut(p):
    v1, a1 = p.video_tracks()[0].id, p.audio_tracks()[0].id
    p.place("m1", v1, a1, 0, 10, 59)                 # 50 frames from frame 10
    b = p.place("m2", v1, a1, 50, 20, 69)            # straight after
    return v1, a1, b


def layout(p):
    """Each track's clips as (track name, start, media name, src_in, src_out, linked?, transition)."""
    out = []
    for t in p.tracks:
        for c in sorted(t.clips, key=lambda c: c.start):
            out.append((t.name, c.start, p.media[c.media].name, c.src_in, c.src_out, c.link is not None,
                        p.dissolve_frames(t, c)))
    return sorted(out)


def back(p, text, kind):
    parsed = ix.parse_edl(text, p.rate) if kind == "edl" else ix.parse_fcpxml(text, p.rate)
    by_path = {m.path: m.id for m in p.media.values() if m.kind == "file"}
    q = Project.from_dict(p.to_dict())
    tid, offline = ix.build(q, parsed, lambda name, path: by_path.get(path))
    assert offline == [] and q.timeline == tid
    return q


@pytest.mark.parametrize("kind", ["edl", "fcpxml"])
def test_cuts_come_back_on_the_same_frames(kind):
    p = project()
    v1, a1, b = cut(p)
    p.set_transition(b[0].id, 10)                    # a 10-frame cross dissolve on V1's cut
    want = layout(p)
    text, left = (ix.export_edl if kind == "edl" else ix.export_fcpxml)(p, "Cut 1")
    assert left == []
    q = back(p, text, kind)
    assert layout(q) == want
    assert timelines.current(q).name == "Cut 1"


def test_edl_text_is_cmx_3600():
    p = project()
    v1, a1, b = cut(p)
    p.set_transition(b[0].id, 10)
    text, _ = ix.export_edl(p, "Cut 1")
    lines = text.split("\r\n")
    assert lines[:2] == ["TITLE: Cut 1", "FCM: NON-DROP FRAME"]
    events = [x for x in lines if x[:3].isdigit()]
    # the first clip ends where the dissolve starts (frame 45), the second starts there with D 010
    assert events[0].split()[4:] == ["00:00:00:10", "00:00:02:05", "01:00:00:00", "01:00:01:20"]
    assert events[1].split()[3] == "C" and events[1].split()[6] == events[1].split()[7] == "01:00:01:20"
    assert events[2].split()[3:5] == ["D", "010"]
    assert events[2].split()[2] == "B"                # picture and its sound
    assert "* SOURCE FILE: /media/B roll.mp4" in lines


@pytest.mark.parametrize("kind", ["edl", "fcpxml"])
def test_what_cannot_go_out_is_listed(kind):
    p = project()
    v1, a1, b = cut(p)
    p.add_title("text", v1, 120, 25)
    b[0].props["disabled"] = True
    _, left = (ix.export_edl if kind == "edl" else ix.export_fcpxml)(p, "X")
    assert any("title" in x for x in left) and any("switched off" in x for x in left)


def test_fcpxml_keeps_every_track_and_lane():
    p = project()
    v1, a1, b = cut(p)
    v2 = p.add_track("video").id
    a2 = p.add_track("audio").id
    p.place("m2", v2, None, 30, 0, 24)               # picture over the cut
    p.place("m3", None, a2, 5, 100, 299)             # music under everything, longer than the picture
    want = layout(p)
    text, left = ix.export_fcpxml(p, "Layers")
    assert left == []
    assert 'srcEnable="video"' in text and 'lane="-2"' in text and 'lane="1"' in text
    assert layout(back(p, text, "fcpxml")) == want


def test_edl_holds_one_track():
    p = project()
    cut(p)
    v2 = p.add_track("video").id
    p.place("m2", v2, None, 30, 0, 24)
    _, left = ix.export_edl(p, "X")
    assert any("other video tracks" in x for x in left)


def test_missing_files_come_in_offline():
    p = project()
    cut(p)
    text, _ = ix.export_fcpxml(p, "Cut")
    q = Project(1920, 1080, (25, 1))
    tid, offline = ix.build(q, ix.parse_fcpxml(text, 25), lambda name, path: None)
    assert sorted(offline) == ["A001.mov", "B roll.mp4"]
    names = {q.media[c.media].name: q.media[c.media] for t in q.tracks for c in t.clips}
    assert names["A001.mov"].path == "/media/A001.mov" and names["A001.mov"].frames >= 60
    assert names["B roll.mp4"].kind == "file"


HAND_EDL = """TITLE: From Avid
FCM: NON-DROP FRAME

001  A001     V     C        10:00:00:00 10:00:02:00 00:00:00:00 00:00:02:00
* FROM CLIP NAME:  shot one.mov
002  A002     AA/V  C        00:00:04:00 00:00:05:00 00:00:02:00 00:00:03:00
* FROM CLIP NAME: shot two.mov
003  BL       V     C        00:00:00:00 00:00:01:00 00:00:03:00 00:00:04:00
004  A001     A     C        10:00:01:00 10:00:02:00 00:00:04:00 00:00:05:00
* FROM CLIP NAME: shot one.mov
"""


def test_reads_a_hand_written_edl():
    parsed = ix.parse_edl(HAND_EDL, 25)
    assert parsed.name == "From Avid"
    got = [(i.kind, i.start, i.name, i.src_in, i.frames, i.group is not None) for i in parsed.items]
    assert got == [("video", 0, "shot one.mov", 10 * 3600 * 25, 50, True),
                   ("video", 50, "shot two.mov", 100, 25, True), ("audio", 50, "shot two.mov", 100, 25, True),
                   ("audio", 100, "shot one.mov", 10 * 3600 * 25 + 25, 25, True)]
    assert any("black" in s for s in parsed.skipped)


FCP = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE fcpxml>
<fcpxml version="1.10">
  <resources>
    <format id="r1" frameDuration="1/25s" width="1920" height="1080"/>
    <asset id="r2" name="Interview" start="3600s" duration="120s" hasVideo="1" hasAudio="1" format="r1">
      <media-rep kind="original-media" src="file:///C:/Users/me/Footage/Interview%201.mov"/>
    </asset>
    <asset id="r3" name="Wide" start="0s" duration="60s" hasVideo="1" hasAudio="0" format="r1"
           src="file:///Volumes/Drive/Wide.mov"/>
    <effect id="r4" name="Basic Title" uid=".../Titles.localized/Basic Title.moti"/>
  </resources>
  <library>
    <event name="Day 1">
      <project name="Edit">
        <sequence format="r1" duration="20s" tcStart="0s">
          <spine>
            <asset-clip ref="r2" offset="0s" name="Interview" start="3610s" duration="8s">
              <asset-clip ref="r3" lane="1" offset="3612s" name="Wide" start="5s" duration="2s"/>
              <title ref="r4" lane="2" offset="3610s" name="Name" duration="3s"/>
            </asset-clip>
            <transition name="Cross Dissolve" offset="7s" duration="1s"/>
            <clip name="Wide clip" offset="8s" start="10s" duration="4s">
              <video ref="r3" offset="0s" start="0s" duration="60s"/>
            </clip>
          </spine>
        </sequence>
      </project>
    </event>
  </library>
</fcpxml>
"""


def test_reads_final_cut_fcpxml():
    parsed = ix.parse_fcpxml(FCP, 25)
    assert parsed.name == "Edit"
    got = sorted((i.kind, i.lane, i.start, i.name, i.src_in, i.frames, i.dissolve) for i in parsed.items)
    assert got == [("audio", 1, 0, "Interview", 250, 200, 0),            # 3610 s into a clip starting at 3600 s
                   ("video", 1, 0, "Interview", 250, 200, 0),
                   ("video", 1, 200, "Wide", 250, 100, 25),             # FCP's clip: start 10 s, dissolve 1 s
                   ("video", 2, 50, "Wide", 125, 50, 0)]                # connected 2 s in, from 5 s
    paths = {i.name: i.path for i in parsed.items}
    assert paths["Interview"].replace("\\", "/") == "C:/Users/me/Footage/Interview 1.mov"
    assert paths["Wide"] == "/Volumes/Drive/Wide.mov"
    assert any("title" in s for s in parsed.skipped)


def test_bad_files_are_refused():
    with pytest.raises(EditError):
        ix.parse_fcpxml("<nope", 25)
    with pytest.raises(EditError):
        ix.parse_edl("TITLE: x\n", 25)
    with pytest.raises(EditError):
        ix.parse("cut.txt", 25)


def test_export_writes_through_a_part_file(tmp_path):
    p = project()
    cut(p)
    out = tmp_path / "cut.edl"
    assert ix.export(p, out, "Cut") == []
    assert out.read_text().startswith("TITLE: Cut") and not list(tmp_path.glob("*.part"))
    parsed = ix.parse(out, 25)
    assert len([i for i in parsed.items if i.kind == "video"]) == 2
