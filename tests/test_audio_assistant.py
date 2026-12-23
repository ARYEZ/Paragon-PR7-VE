"""Audio Assistant (0.422.0), as Resolve 20's: speech, music and effects files placed on three tracks at levels all
over the place; the assistant classifies them, sets each to its class's loudness for the chosen standard (checked by
measuring the built timeline track by track) and ducks the music under the dialogue track. One Undo step."""
import pytest

from pr7ve import audio, audioclass, build, mixassist
from pr7ve.main_window import MainWindow
from pr7ve.project import Project
from tests.test_audio_class import sounds as made, write


@pytest.fixture
def sounds(tmp_path):
    s = made(seconds=6)
    out = []
    for name, x, k in (("talk", s["speech"], 2.5), ("score", s["music"], 0.3), ("rain", s["noise"], 1.5)):
        write(tmp_path / f"{name}.wav", x * k)
        out.append(str(tmp_path / f"{name}.wav"))
    return out


def test_targets():
    assert mixassist.target("youtube", "dialogue") == -14
    assert mixassist.target("ebu", "music") == -33 and mixassist.target("ebu", "effects") == -29


def test_window_mixes_and_ducks(qapp, eng, sounds):
    w = MainWindow(audio=False)
    w._autosave.stop()
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    try:
        p = Project(320, 180)
        for path in sounds:
            p.add_media(path, build.probe(eng, path))
        p.add_track("audio")
        p.add_track("audio")
        a = [t.id for t in p.audio_tracks()]
        for k, mid in enumerate(["m1", "m2", "m3"]):
            m = p.media[mid]
            p.place(mid, None, a[k], 0, 0, m.frames - 1)
        w._load_project(p)
        steps = len(w.history.undo_stack)
        w.audio_assistant("ebu")
        q = w.project
        assert [audioclass.label(q.media[i]) for i in ("m1", "m2", "m3")] == ["Dialogue", "Music", "Effects"]
        assert w.assistant_result == (3, 1) and len(w.history.undo_stack) == steps + 1
        assert q.track(a[1]).get("duck_source") == a[0]
        for k, want in enumerate((-23, -33, -29)):           # each track alone, measured as the timeline plays
            solo = Project.from_dict(q.to_dict())
            for j, t in enumerate(solo.audio_tracks()):
                t.hidden = j != k
                t.props["duck_source"] = ""
            got = audio.measure(solo.to_dict())["program"]
            assert abs(got - want) < 1.5, (k, got, want)
        w.undo()
        assert not w.project.track(a[1]).get("duck_source")
    finally:
        w.answers["unsaved"] = "discard"
        w.close()
