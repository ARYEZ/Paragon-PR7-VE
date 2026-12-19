"""Color Space Transform effect (0.342.0): a camera's log picture through the same transform as the COLOR page's node
(grade.color_space), as an effect a clip or an adjustment clip can carry. Read back from the built timeline."""
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPainter
from test_fx_flicker_emboss import H, W, eng, one_clip, rgb  # noqa: F401

from pr7ve import build, effects, fx, grade

# S-Log3 code values: black (95 / 1023), mid grey (420 / 1023), a highlight 4 stops over grey
SLOG = {"black": 95 / 1023, "grey": 420 / 1023, "bright": (420 + 261.5 * np.log10((0.18 * 16 + 0.01) / 0.19)) / 1023}


@pytest.fixture
def log_card(tmp_path):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    p = QPainter(img)
    for i, v in enumerate(SLOG.values()):
        c = round(v * 255)
        p.fillRect(i * W // 3, 0, W // 3 + 1, H, QColor(c, c, c))
    p.end()
    path = tmp_path / "slog.png"
    assert img.save(str(path))
    return path


def render(eng, path, **params):
    p, clip = one_clip(eng, path)
    if params is not None:
        fx.add(p, clip.id, "cst")
        fx.change(p, clip.id, 0, **params)
    tl = build.Timeline(eng, p)
    a = rgb(tl.producer, 3)
    tl.close()
    return [a[90, x] for x in (50, 160, 270)]


def expected(kind, tone, v):
    out = grade.color_space({"cst_in": kind, "cst_tone": tone}, np.full((1, 3), round(v * 255) / 255, np.float32))
    return out[0] * 255


def test_slog3_to_rec709(eng, log_card):
    got = render(eng, log_card, input=1.0, tone=1.0)
    for px, v in zip(got, SLOG.values()):
        assert np.abs(px - expected("slog3", "simple", v)).max() <= 4
    black, grey, bright = (float(np.mean(x)) for x in got)
    assert black < 12 and 100 < grey < 140 and bright > 230             # contrast restored; grey ~0.18 ^ (1 / 2.4)


def test_tone_off_clips_and_other_inputs_differ(eng, log_card):
    simple = render(eng, log_card, input=1.0, tone=1.0)
    hard = render(eng, log_card, input=1.0, tone=0.0)
    assert np.abs(hard[2] - expected("slog3", "none", SLOG["bright"])).max() <= 4
    assert np.abs(simple[1] - hard[1]).max() <= 6                       # mid grey kept either way
    for i, kind in ((2, "vlog"), (3, "logc3")):                        # each input reads the log its own way
        got = render(eng, log_card, input=float(i), tone=1.0)
        for px, v in zip(got, SLOG.values()):
            assert np.abs(px - expected(kind, "simple", v)).max() <= 4
    logc = render(eng, log_card, input=3.0, tone=1.0)
    assert float(np.mean(logc[1])) - float(np.mean(simple[1])) > 5


def test_grade_keys_and_lut_cache():
    e = {**fx.new("cst"), "input": 3.0, "tone": 0.0}
    assert fx.cst_grade(e) == {"cst_in": "logc3", "cst_tone": "none"}
    assert fx.cst_lut(e) == fx.cst_lut(dict(e))
    assert fx.cst_lut(e) != fx.cst_lut({**e, "tone": 1.0})


def test_tile():
    assert effects.preview("fx.cst") is not None
