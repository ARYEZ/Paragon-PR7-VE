"""The Inspector's clip EQ (0.169.0, Resolve's Audio > EQ): Low Cut and four bands on one sound clip, played by SoX
before the track's own EQ. Measured on what MLT plays: a band cut at the tone's frequency lowers it by about the cut,
a boost far away leaves it alone, Low Cut removes a low hum; the inspector's knobs change it as one Undo step, and
Paste Attributes' EQ carries it."""
import numpy as np

from test_audio_fx import files, played, project, wav  # noqa: F401  (files is a fixture)
from test_color import win  # noqa: F401  (fixture)

from pr7ve import audio, edits


def db(x):
    return 20 * np.log10(np.sqrt(np.mean(x[2000:-2000] ** 2)) + 1e-12)


def test_flat_plays_nothing_extra(eng, files):
    p, c = project(eng, files["tone"])
    assert audio.eq_effects(c, "ceq") == []
    c.props.update(ceq2_freq=1000.0, ceq2_gain=-12.0, ceq_hp=80.0)
    assert audio.eq_effects(c, "ceq") == ["highpass 80 0.707q", "equalizer 1000 1q -12"]


def test_a_cut_at_the_tone_lowers_it(eng, files):
    p, c = project(eng, files["tone"])                       # 1 kHz at -12 dBFS
    plain = db(played(eng, p, 5, 40))
    c.props.update(ceq2_freq=1000.0, ceq2_gain=-12.0)
    cut = db(played(eng, p, 5, 40))
    assert 9 < plain - cut < 15, (plain, cut)
    c.props.update(ceq2_gain=0.0, ceq4_freq=12000.0, ceq4_gain=12.0)   # a boost far above: about the same
    assert abs(db(played(eng, p, 5, 40)) - plain) < 1.5


def test_low_cut_removes_hum(eng, tmp_path):
    p, c = project(eng, wav(tmp_path / "hum.wav", -12, 3.0, 3.0, freq=50))
    plain = db(played(eng, p, 5, 40))
    c.props["ceq_hp"] = 400.0
    assert plain - db(played(eng, p, 5, 40)) > 20


def test_paste_attributes_carries_the_eq(eng, files):
    p, c = project(eng, files["tone"])
    m = p.media[c.media]
    other = p.place(m.id, None, "a1", c.end + 1)
    other = next(cl for t in p.audio_tracks() for cl in t.clips if cl.id != c.id)
    c.props.update(ceq3_freq=3000.0, ceq3_gain=6.0)
    edits.paste_attributes(p, edits.copy_clips(p, [c.id]), [other.id], {"clip_eq"})
    assert other.get("ceq3_freq") == 3000.0 and other.get("ceq3_gain") == 6.0


def test_inspector_knobs(qapp, win):
    win.append_media("m1")
    a = next(cl for t in win.project.audio_tracks() for cl in t.clips)
    win.tl.selected = {a.id}
    win._rebuild()
    knob = win.inspector.knobs[("audio", "ceq2_gain")]
    knob.begin.emit()
    knob.change.emit(-6.0)
    a = win.project.find(a.id)[1]
    assert a.get("ceq2_gain") == -6.0 and "keys" not in a.props
    win.undo()
    assert win.project.find(a.id)[1].get("ceq2_gain") == 0.0
