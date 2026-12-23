"""Fairlight's track type (0.435.0): a Mono track plays left and right summed, the same in both channels, and the pan
then places that one voice; Stereo plays the file as recorded. Measured on what MLT plays."""
import wave

import numpy as np
import pytest

from pr7ve import build
from pr7ve.project import Project

RATE = 48000


@pytest.fixture(scope="module")
def left_only(tmp_path_factory):
    path = tmp_path_factory.mktemp("tt") / "left.wav"
    t = np.arange(RATE * 2) / RATE
    x = (0.4 * np.sin(2 * np.pi * 500 * t) * 32767).astype(np.int16)
    both = np.stack([x, np.zeros_like(x)], axis=1)                  # a tone on the left, silence on the right
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(both.tobytes())
    return path


def rms(eng, p, frames=range(5, 20)):
    tl = build.Timeline(eng, p)
    x = np.concatenate([np.frombuffer(tl.producer.sound(k).s16, np.int16).reshape(-1, 2) for k in frames]) / 32768
    tl.close()
    return np.sqrt((x ** 2).mean(axis=0))


def test_mono_track_sums_both_channels(eng, left_only):
    p = Project(320, 180)
    m = p.add_media(str(left_only), build.probe(eng, str(left_only)))
    p.place(m.id, None, "a1", 0)
    left, right = rms(eng, p)
    assert left > 0.25 and right < 0.002                            # stereo: as recorded
    p.set_track_props("a1", format="mono")
    left, right = rms(eng, p)
    assert abs(left - right) < 0.003 and abs(left - 0.4 / 2 / np.sqrt(2)) < 0.01      # half the tone in each
    p.set_track_props("a1", pan=-1.0)                               # the pan places the mono voice
    left, right = rms(eng, p)
    assert left > 0.1 and right < 0.01
    assert Project.from_dict(p.to_dict()).track("a1").get("format") == "mono"


def test_track_menu_sets_it(qapp, media):
    from pr7ve.main_window import MainWindow
    w = MainWindow(audio=False)
    w._autosave.stop()
    w.import_media([str(media["bands"])])
    w.append_media("m1")
    tid = w.project.audio_tracks()[0].id
    assert (w.project.track(tid).get("format") or "stereo") == "stereo"
    w.track_action(tid, "format_mono")
    assert w.project.track(tid).get("format") == "mono"
    assert w.history.steps()[-1][0] == "Track type"
    w.track_action(tid, "format_mono")                              # no change: no Undo step
    assert w.history.steps()[-1][0] == "Track type" and len([s for s in w.history.steps()
                                                               if s[0] == "Track type"]) == 1
    w.undo()
    assert (w.project.track(tid).get("format") or "stereo") == "stereo"
    w.answers["unsaved"] = "discard"
    w.close()
