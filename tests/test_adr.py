"""Fairlight's ADR (Fairlight > ADR…): a cue list per timeline (add, edit, delete, CSV in and out with the timeline's
starting timecode), takes recorded against a cue with In / Out set to it, star ratings, and USE TAKE putting a take on
a track in the cue's place. The cue maths on a project, then the window with a stand-in microphone."""
import pytest

from pr7ve import adr, recording, starttc, timelines
from pr7ve.project import EditError, Project
from test_recording import Tone
from test_window import win  # noqa: F401  (the window fixture)


def project():
    p = Project(320, 180)
    p.add_media("/x/take1.wav", {"frames": 50, "video": False, "audio": True})
    p.add_media("/x/take2.wav", {"frames": 200, "video": False, "audio": True})
    return p


def test_cues_takes_and_ratings():
    p = project()
    a1 = next(t for t in p.tracks if t.kind == "audio")
    late = adr.add_cue(p, 100, 160, "Maya", "Where were you?")
    early = adr.add_cue(p, 10, 40, " Joe ", "Nowhere.")
    assert [c["id"] for c in adr.cues(p)] == [early, late]
    assert adr.find(p, early)["character"] == "Joe"
    with pytest.raises(EditError):
        adr.add_cue(p, 50, 50)
    adr.edit_cue(p, late, end=170, line="Where WERE you?")
    assert adr.find(p, late)["end"] == 170 and adr.find(p, late)["line"] == "Where WERE you?"
    with pytest.raises(EditError):
        adr.edit_cue(p, late, start=200)
    assert adr.add_take(p, late, "m1") == 0 and adr.add_take(p, late, "m2") == 1
    adr.rate(p, late, 0, 4)
    adr.rate(p, late, 1, 9)                                     # kept to five stars
    assert [t["stars"] for t in adr.find(p, late)["takes"]] == [4, 5] and adr.best(adr.find(p, late)) == 1
    clips = adr.use_take(p, late, 1, a1.id)                       # longer than the cue: cut to it
    assert (clips[0].start, clips[0].frames, clips[0].media) == (100, 70, "m2")
    adr.use_take(p, late, 0, a1.id)                               # shorter: its own length
    got = [c for c in a1.clips if c.media == "m1"][0]
    assert (got.start, got.frames) == (100, 50) and adr.find(p, late)["chosen"] == 0
    with pytest.raises(EditError):
        adr.use_take(p, late, 0, "v1")
    q = Project.from_dict(p.to_dict())                            # saved with the project
    assert adr.cues(q) == adr.cues(p)
    adr.delete_cue(p, early)
    assert [c["id"] for c in adr.cues(p)] == [late]
    timelines.new(p, "Other")                                     # each timeline shows its own cues
    assert adr.cues(p) == []
    assert adr.add_cue(p, 0, 10) not in (early, late)


def test_csv_in_and_out():
    p = project()
    starttc.set_start(p, "01:00:00:00")
    n = adr.import_csv(p, "\ufeffCue In,Cue Out,Character,Dialogue\r\n"
                          "01:00:04:00,01:00:06:12,Maya,\"Well, hello.\"\r\n"
                          "01:00:01:00,01:00:02:00,Joe,Hi\r\n")
    assert n == 2
    first, second = adr.cues(p)
    assert (first["start"], first["end"], first["character"]) == (25, 50, "Joe")
    assert (second["start"], second["end"], second["line"]) == (100, 162, "Well, hello.")
    text = adr.export_csv(p)
    assert text.splitlines()[0] == "Cue In,Cue Out,Character,Dialogue"
    assert text.splitlines()[2] == '01:00:04:00,01:00:06:12,Maya,"Well, hello."' and "\r\n" in text
    for bad in ("01:00:02:00,01:00:01:00,a,b", "nonsense,01:00:01:00", "Cue In,Cue Out\r\n"):
        with pytest.raises(EditError):
            adr.parse_csv(p, bad)


def test_the_adr_window_records_takes_against_a_cue(win, media, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(recording, "folder", lambda path, chosen=None: tmp_path)
    win.import_media([str(media["bands"])])
    win.append_media("m1")                                       # a picture to dub: 100 frames
    p = win.project
    a1 = next(t for t in p.tracks if t.kind == "audio")
    win.arm_track(a1.id)
    panel = win.adr_panel(show=False)
    win.marks = [10, 34]
    panel.add_cue()                                              # from In / Out
    cue = adr.cues(win.project)[0]
    assert (cue["start"], cue["end"]) == (10, 35)
    panel.set_field("character", "Maya")
    panel.set_field("line", "Where were you?")
    assert adr.cues(win.project)[0]["line"] == "Where were you?"
    win.recording_input = Tone()
    win.set_record_countdown(0)
    panel.record_take()                                          # In / Out set to the cue, recording from In
    assert win._rec is not None and tuple(win.marks) == (10, 34)
    win.recording_input.feed()
    made = win.stop_recording()
    cue = adr.cues(win.project)[0]
    assert made is not None and [t["media"] for t in cue["takes"]] == [made.id] and cue["chosen"] == 0
    assert any(c.media == made.id and c.start == 10 for c in win.project.track(a1.id).clips)
    win.recording_input = Tone(0.4)
    panel.record_take()
    win.recording_input.feed()
    second = win.stop_recording()
    panel.rate(0, 5)
    panel.use_take(0)                                            # the first take back in the cue's place
    clip = [c for c in win.project.track(a1.id).clips if c.start == 10][0]
    assert clip.media == made.id and adr.cues(win.project)[0]["takes"][0]["stars"] == 5
    win.undo()
    assert [c for c in win.project.track(a1.id).clips if c.start == 10][0].media == second.id
    win.answers["adr_csv_save"] = str(tmp_path / "cues.csv")
    panel.export_csv()
    assert "Where were you?" in (tmp_path / "cues.csv").read_text(encoding="utf-8")
    panel.delete_cue()
    assert adr.cues(win.project) == []
    win.answers["adr_csv_open"] = str(tmp_path / "cues.csv")
    panel.import_csv()
    assert [c["line"] for c in adr.cues(win.project)] == ["Where were you?"]
