"""Edit > Remove Attributes (Resolve): chosen settings and their keyframes go back to standard on the chosen clips;
other settings stay; one Undo step; the dialog offers no keyframe choice and ticks nothing."""
import pytest

from pr7ve import edits
from pr7ve.main_window import MainWindow
from pr7ve.paste_dialog import PasteAttributesDialog
from pr7ve.project import Media, Project


@pytest.fixture
def p():
    p = Project()
    p.media["m1"] = Media("m1", "/x/a.mov", "a.mov", 100)
    p.place("m1", p.video_tracks()[0].id, p.audio_tracks()[0].id, 0, 0, 49)
    return p


def test_groups_and_keys_go_back_to_standard(p):
    v, a = p.video_tracks()[0].clips[0], p.audio_tracks()[0].clips[0]
    v.props.update({"zoom": 1.5, "x": 20, "opacity": 50, "keys": {"zoom": ((0, 1.0, ""), (10, 2.0, "")),
                                                                     "opacity": ((0, 0, ""),)}})
    a.props.update({"volume": -6, "pan": 0.5})
    n = edits.remove_attributes(p, [v.id, a.id], ["zoom", "volume"])
    assert n == 2
    assert "zoom" not in v.props and v.props["x"] == 20 and v.props["opacity"] == 50
    assert v.props["keys"] == {"opacity": ((0, 0, ""),)}
    assert "volume" not in a.props and a.props["pan"] == 0.5
    assert edits.remove_attributes(p, [v.id], ["pan"]) == 0          # an audio group on a video clip: nothing
    edits.remove_attributes(p, [v.id], ["opacity"])
    assert "keys" not in v.props


def test_dialog_in_remove_mode(qapp):
    d = PasteAttributesDialog(None, "2 clips chosen", True, False, remove=True)
    assert d.windowTitle() == "Remove attributes" and d.values() == ([], False)
    assert d.maintain.parent() is None or not d.maintain.isVisibleTo(d)
    d.boxes["fx"].setChecked(True)
    assert d.values()[0] == ["fx"]


def test_in_the_window(qapp, media):
    w = MainWindow(audio=False)
    w.analyser.sync = True
    w.sync = True
    w.answers["unsaved"] = "discard"
    try:
        w.import_media([str(media["bands"])])
        w.append_media("m1")
        v = w.project.video_tracks()[0].clips[0]
        w.edit(lambda p: p.find(v.id)[1].props.update({"zoom": 2.0, "rotation": 15}), "set")
        w.tl.selected = {v.id}
        asked = []
        w.answers["remove_attributes"] = lambda payload: asked.append(payload) or (["zoom"], False)
        w.acts["removeattributes"].trigger()
        assert asked[0]["video"] and asked[0]["audio"] and asked[0]["remove"]      # linked selection: its sound too
        c = w.project.find(v.id)[1]
        assert "zoom" not in c.props and c.props["rotation"] == 15
        w.acts["undo"].trigger()
        assert w.project.find(v.id)[1].props["zoom"] == 2.0
    finally:
        w.player.stop()
        w.close()
