"""A sound-only file in the source viewer shows its waveform (0.283.0), as Resolve's viewer does for an audio clip:
the media pool's peaks, the played part brighter, In / Out shaded; a file with a picture and the timeline show the
picture. Checked on what the viewer paints."""
import numpy as np
from PySide6.QtGui import QImage
from test_audio_fx import wav
from test_window import win  # noqa: F401  (the window fixture)

from pr7ve import build, waveview


def test_bars():
    assert waveview.bars([0.1, 0.9, 0.2, 0.3], 2) == [0.9, 0.3]
    assert waveview.bars([0.5], 4) == [0.5, 0.5, 0.5, 0.5]
    assert waveview.bars([], 3) == []
    assert waveview.x_of(5, 10, 100, 200) == 200


def grab(viewer) -> np.ndarray:
    img = viewer.grab().toImage().convertToFormat(QImage.Format.Format_RGB888)
    return np.frombuffer(img.constBits(), np.uint8).reshape(img.height(), img.bytesPerLine())[:, : img.width() * 3] \
        .reshape(img.height(), img.width(), 3).astype(int)


def orange(a):                                     # the waveform's bars: red well above blue
    return (a[..., 0] > 200) & (a[..., 2] < 160) & (a[..., 0] - a[..., 2] > 80)


def test_a_sound_file_shows_its_waveform(win, tmp_path):  # noqa: F811
    path = wav(tmp_path / "loud then quiet.wav", -3, 1.0, 2.0)      # a second of tone, a second of silence
    m = win.project.add_media(str(path), build.probe(win.engine, str(path)))
    win.analyser.add(m)
    assert win.load_source(m.id)
    win.seek(win.source["length"] // 4)
    w = win.viewer.wave
    assert w is not None and len(w["peaks"]) == m.frames and max(w["peaks"]) > 0.5
    px = grab(win.viewer)
    r = win.viewer.picture_rect()
    left = px[int(r.top()):int(r.bottom()), int(r.left()) + 4:int(r.center().x()) - 4]
    right = px[int(r.top()):int(r.bottom()), int(r.center().x()) + 4:int(r.right()) - 4]
    assert orange(left).sum() > 40 * left.shape[1] // 2         # the loud half has tall bars
    assert orange(right).sum() < orange(left).sum() / 10         # the silent half almost none
    win.show_viewer("timeline")                                  # the timeline: the picture again
    win.seek(0)
    assert win.viewer.wave is None


def test_a_file_with_a_picture_shows_it(win, media):  # noqa: F811
    m = win.import_media([str(media["red"])])[0]
    assert win.load_source(m.id)
    win.seek(1)
    assert win.viewer.wave is None
