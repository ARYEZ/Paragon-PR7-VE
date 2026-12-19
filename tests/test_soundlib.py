"""Fairlight's Sound Library: folders of sound files indexed once (outside every project), searched by name, previewed
in the source viewer and imported only when used. Real WAV files in temp folders, the real window."""
import os
import struct
import wave

import pytest

from pr7ve import soundlib, storage
from test_color import win  # noqa: F401  (the window fixture)


def tone(path, seconds=0.5):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(48000)
        w.writeframes(struct.pack("<h", 1000) * int(48000 * seconds))
    return path


@pytest.fixture
def sfx(tmp_path):
    d = tmp_path / "SFX"
    tone(d / "Door_Slam-02.wav")
    tone(d / "Door creak 10.wav")
    tone(d / "Door creak 2.wav")
    tone(d / "Rain" / "Rain on roof.wav")
    tone(d / ".hidden.wav")
    (d / "readme.txt").write_text("not a sound")
    return d


def test_scan_finds_sounds_in_sub_folders_in_natural_order(sfx):
    names = [s["name"] for s in soundlib.Library.scan(str(sfx))]
    assert names == ["Door creak 2.wav", "Door creak 10.wav", "Door_Slam-02.wav", "Rain on roof.wav"]
    with pytest.raises(OSError):
        soundlib.Library.scan(str(sfx / "nope"))


def test_library_is_kept_outside_the_project_and_searched_by_words(sfx, tmp_path):
    lib = soundlib.Library()
    assert lib.add_folder(str(sfx)) == 4
    again = soundlib.Library()                                  # read back from <data>/soundlibrary.json
    assert again.folders == [str(sfx)] and len(again.sounds) == 4
    assert [s["name"] for s in again.search("door")] == ["Door creak 2.wav", "Door creak 10.wav", "Door_Slam-02.wav"]
    assert [s["name"] for s in again.search("slam door")] == ["Door_Slam-02.wav"]    # every word, any order
    assert [s["name"] for s in again.search("ROOF")] == ["Rain on roof.wav"]
    assert again.search("thunder") == []
    other = tmp_path / "Ambience"
    tone(other / "Wind.wav")
    again.add_folder(str(other))
    assert [s["name"] for s in again.search("", folder=str(other))] == ["Wind.wav"]
    assert len(again.search("")) == 5
    tone(sfx / "Door knock.wav")                                # a new file: found after RESCAN
    assert again.rescan() == 6 and again.search("knock")
    assert again.remove_folder(str(other)) and not again.search("wind")
    assert (sfx / "Door knock.wav").exists() and (other / "Wind.wav").exists()       # files never touched
    assert soundlib.words_of("Door_Slam-02.wav") == "door slam 02 wav"


def test_window_adds_a_library_previews_and_imports(win, sfx):  # noqa: F811
    win.answers["sound_folder"] = str(sfx)
    assert win.add_sound_library() == 4
    panel = win.storage
    assert panel.mode == "sounds" and win.left.currentWidget() is panel
    assert panel.sound_note.text() == "4 SOUNDS"
    panel.sound_search.setText("rain")
    assert [s["name"] for s in panel.sound_model.sounds] == ["Rain on roof.wav"]
    before = len(win.project.media)
    panel.preview.emit(panel.sound_model.sounds[0]["path"])          # a double-click: the source viewer
    assert win.viewing == "source" and win.source["name"] == "Rain on roof.wav"
    assert len(win.project.media) == before                          # previewed, not imported
    panel.sound_search.setText("door")
    panel.choose_sounds(["Door_Slam-02.wav", "Door creak 2.wav"])
    panel.add_sounds()                                               # ADD TO MEDIA POOL
    paths = sorted(m.path for m in win.project.media.values() if m.path.endswith(".wav"))
    assert [os.path.basename(p) for p in paths] == ["Door creak 2.wav", "Door_Slam-02.wav"]   # Windows: backslashes
    win.undo()
    assert len(win.project.media) == before
    panel.libraries.setCurrentIndex(1)
    panel.remove_library()
    assert not panel.library.folders and panel.sound_note.text().startswith("NO SOUND LIBRARY")
    panel.set_mode("folders")
    assert panel.pages.currentIndex() == 0 and panel.mode_keys["folders"].isChecked()
    assert storage.kind_of("x.wav") == "audio"


def test_unreadable_folder_is_said(win, tmp_path):  # noqa: F811
    assert win.add_sound_library(str(tmp_path / "gone")) is None
    assert win.said and "can't read" in win.said[-1][1]
