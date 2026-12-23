"""Aux sends (0.394.0, Resolve's Fairlight Aux busses): a track's send adds a copy of its sound (after its own fader),
scaled by the send level, through the aux's effects and level, beside the dry track; mute / no send = nothing added;
removing an aux clears every send to it; saved with the project."""
import numpy as np
import pytest
from test_audio import samples, tones  # noqa: F401  (fixture)
from test_window import win  # noqa: F401  (fixture)

from pr7ve import auxsends, build
from pr7ve.project import EditError, Project


def project(eng, path):
    p = Project(320, 180)
    p.add_media(path, build.probe(eng, path))
    p.place("m1", None, "a1", 0, 0, 49)
    return p


def rms(eng, p):
    s = samples(eng, p, 10, 30, 0)
    return float(np.sqrt(np.mean(np.square(s))))


def test_a_send_adds_the_wet_copy(eng, tones):  # noqa: F811
    p = project(eng, tones["1k"])
    dry = rms(eng, p)
    aux = auxsends.add(p)
    assert aux["name"] == "Aux 1" and auxsends.active(p) == []
    auxsends.set_send(p, "a1", aux["id"], -6.0)
    assert auxsends.sends_of(p.track("a1")) == {"aux1": -6.0}
    both = rms(eng, p)
    assert both / dry == pytest.approx(1 + 10 ** (-6 / 20), rel=0.03)       # in phase: the levels add
    auxsends.change(p, aux["id"], level=-6.0)                                 # the aux's own fader
    assert rms(eng, p) / dry == pytest.approx(1 + 10 ** (-12 / 20), rel=0.03)
    p.track("a1").props["fader"] = -6.0                                       # post-fader: the send follows it
    assert rms(eng, p) / dry == pytest.approx(10 ** (-6 / 20) * (1 + 10 ** (-12 / 20)), rel=0.03)
    auxsends.change(p, aux["id"], mute=True)
    assert rms(eng, p) / dry == pytest.approx(10 ** (-6 / 20), rel=0.03)


def test_aux_effects_and_removal(eng, tones):  # noqa: F811
    p = project(eng, tones["1k"])
    dry = rms(eng, p)
    aux = auxsends.add(p, "Verb")
    with pytest.raises(EditError):
        auxsends.add(p, "verb")
    auxsends.set_send(p, "a1", aux["id"], 0.0)
    e = auxsends.add_effect(p, aux["id"], "reverb")
    assert e["kind"] == "reverb" and auxsends.effect_filters(aux)
    wet = rms(eng, p)
    assert wet != pytest.approx(2 * dry, rel=0.03)                            # the reverb changed the copy
    with pytest.raises(EditError):
        auxsends.add_effect(p, aux["id"], "blur")
    back = Project.from_dict(p.to_dict())
    assert back.auxes == p.auxes and auxsends.sends_of(back.track("a1")) == {aux["id"]: 0.0}
    auxsends.remove(p, aux["id"])
    assert p.auxes == [] and "sends" not in p.track("a1").props
    assert rms(eng, p) == pytest.approx(dry, rel=0.01)
    with pytest.raises(EditError):
        auxsends.set_send(p, "a1", "aux9", 0.0)


def test_the_window_sends_and_formats(win, eng, tones):  # noqa: F811
    p = project(eng, tones["1k"])
    win._load_project(p)
    win.answers["aux_name"] = "Room"
    win.track_action("a1", "send_new")
    aux = win.project.auxes[0]
    assert aux["name"] == "Room" and auxsends.effect_kind(aux) == "reverb"
    assert auxsends.sends_of(win.project.track("a1")) == {aux["id"]: 0.0}
    assert win.history.steps()[-1][0] == "New Aux"
    win.answers["send_level"] = -9.0
    win.track_action("a1", "send_" + aux["id"])
    assert auxsends.sends_of(win.project.track("a1")) == {aux["id"]: -9.0}
    win.answers["aux_format"] = [{"id": aux["id"], "name": "Hall", "level": -3.0, "mute": False, "effect": "echo"}]
    win.aux_format()
    aux = win.project.auxes[0]
    assert (aux["name"], aux["level"], auxsends.effect_kind(aux)) == ("Hall", -3.0, "echo")
    win.answers["send_level"] = "remove"
    win.track_action("a1", "send_" + aux["id"])
    assert auxsends.sends_of(win.project.track("a1")) == {}
    win.undo()
    assert auxsends.sends_of(win.project.track("a1")) == {aux["id"]: -9.0}
    win.answers["aux_format"] = []
    win.aux_format()
    assert win.project.auxes == [] and auxsends.sends_of(win.project.track("a1")) == {}
