"""Select Clips with Clip Color counts the colour a clip shows (its own, else its media pool colour), and Select All
Clips on Track (0.429.0) chooses every clip of a track."""
from pr7ve import edits
from pr7ve.main_window import MainWindow


def test_select_by_colour_and_track(qapp, media):
    w = MainWindow(audio=False)
    w._autosave.stop()
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append(text)
    w.import_media([str(media["bands"]), str(media["red"])])
    bands, red = (m.id for m in w.project.files())

    def build(p):
        p.ids = [p.place(mid, "v1", "a1", s, 0, 9)[0].id for mid, s in ((bands, 0), (red, 20), (bands, 40))]
    w.edit(build, "Place")
    a, b, c = w.project.ids
    w.edit(lambda p: edits.set_clip_color(p, [a, b], "orange"), "Colour")
    w.media_color([bands], "pink")                              # c shows its media's pink, a keeps its own orange
    w.acts["selectcolor_orange"].trigger()
    assert w.tl.selected == {a, b}
    w.acts["selectcolor_pink"].trigger()                       # c and the sound of the bands clips
    assert c in w.tl.selected and a not in w.tl.selected and b not in w.tl.selected
    w.acts["selectcolor_none"].trigger()                       # the red file's sound shows no colour
    assert w.tl.selected and not {a, b, c} & w.tl.selected
    v1 = w.project.track("v1")
    w.track_action("v1", "select_all")
    assert w.tl.selected == {x.id for x in v1.clips} and len(w.tl.selected) == 3
    w.answers["unsaved"] = "discard"
    w.close()
