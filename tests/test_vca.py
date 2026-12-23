"""Fairlight's VCA masters (track menu > VCA Master, Timeline > VCA Masters…): a master turns its tracks up or down on
what MLT really plays, on top of their faders and their automation, without moving them; saved with the project; the
window's fader is one Undo step."""
import numpy as np
import pytest

from pr7ve import automation, build, vca
from pr7ve.project import EditError, Project
from test_audio import samples, tone_wav
from test_window import win  # noqa: F401  (the window fixture)


@pytest.fixture(scope="module")
def tone(tmp_path_factory):
    return tone_wav(tmp_path_factory.mktemp("vca") / "tone.wav", 1000, -12, seconds=1.0)


def peak_db(x) -> float:
    return 20 * np.log10(np.abs(x).max())


def test_a_master_turns_its_tracks_down(eng, tone):
    p = Project(320, 180)
    m = p.add_media(str(tone), build.probe(eng, str(tone)))
    a1 = p.audio_tracks()[0]
    p.place(m.id, None, a1.id, 0, 0, 20)
    base = peak_db(samples(eng, p))
    assert base == pytest.approx(-12, abs=0.3)
    vca.assign(p, a1.id, "2")
    vca.set_level(p, "2", -6)
    assert peak_db(samples(eng, p)) == pytest.approx(-18, abs=0.3)
    p.set_track_props(a1.id, fader=-3.0)                         # its own fader still counts
    assert peak_db(samples(eng, p)) == pytest.approx(-21, abs=0.3)
    assert p.track(a1.id).get("fader") == -3.0                   # and the master never moved it
    p.track(a1.id).props[automation.KEY] = [[0, -10.0], [20, -10.0]]
    assert peak_db(samples(eng, p)) == pytest.approx(-28, abs=0.5)   # on top of automation too
    q = Project.from_dict(p.to_dict())
    assert vca.level(q, "2") == -6 and vca.of(q.track(a1.id)) == "2"
    vca.set_level(p, "2", 0)
    assert p.vcas == {}
    vca.assign(p, a1.id, "")
    assert vca.of(p.track(a1.id)) == "" and vca.members(p, "2") == []
    with pytest.raises(EditError):
        vca.assign(p, "v1", "1")
    with pytest.raises(EditError):
        vca.set_level(p, "9", -3)


def test_the_window_assigns_and_moves_a_master(win):  # noqa: F811
    a = win.project.audio_tracks()[0]
    win.answers["track_menu"] = "vca_3"
    win.track_menu(a.id, None)
    assert vca.of(win.project.track(a.id)) == "3"
    panel = win.vca_masters(show=False)
    assert win.project.track(a.id).name in panel.names["3"].text()
    panel.sliders["3"].setValue(-80)                             # a click (no drag): -8 dB, one Undo step
    assert vca.level(win.project, "3") == -8.0
    win.undo()
    assert vca.level(win.project, "3") == 0.0 and vca.of(win.project.track(a.id)) == "3"
    panel.set_level("3", -2.5)
    assert vca.level(win.project, "3") == -2.5
