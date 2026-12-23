"""Find in Timeline (0.428.0), the media pool's: every clip of the open timeline using the chosen media (its subclips
too) is chosen on the timeline and the playhead goes to the next one after it, round to the first; media the timeline
doesn't use is said; the pool menu offers it only when there's a use."""
from pr7ve.main_window import MainWindow


def test_find_uses_and_step(qapp, media):
    w = MainWindow(audio=False)
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append(text)
    w.import_media([str(media["bands"]), str(media["red"])])
    bands, red = (m.id for m in w.project.files())

    def build(p):
        p.ids = [p.place(bands, "v1", "a1", s, 0, 9)[0].id for s in (0, 40)]
        p.place(red, "v1", "a1", 20, 0, 9)
    w.edit(build, "Place")
    first, second = w.project.ids
    w.seek(5)
    got = w.find_in_timeline([bands])                          # pictures and their sound
    assert len(got) == 4 and got[0] == first and {first, second} <= set(got)
    assert w.tl.selected == set(got) and w._tl_frame() == 40
    w.find_in_timeline([bands])
    assert w._tl_frame() == 0                                  # past the last: round to the first
    assert "4 USES" in w.status_left.text()
    seen = {}
    w.answers["pool_menu"] = lambda info: seen.update(info) or None
    w.pool.selected = lambda: [w.project.media[red]]
    w.proxy.pool_menu(None)
    assert seen["findtimeline"] is True
    w.edit(lambda p: p.delete([c.id for t in p.tracks for c in t.clips if c.media == red]), "Remove")
    w.proxy.pool_menu(None)
    assert seen["findtimeline"] is False
    assert w.find_in_timeline([red]) == [] and "doesn't use" in w.said[-1]
    w.answers["unsaved"] = "discard"
    w.close()
