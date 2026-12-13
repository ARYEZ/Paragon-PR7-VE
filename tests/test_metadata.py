"""Clip metadata (Resolve's Metadata panel): stored on the media, saved and undone with the project, shared fields for
several items, keywords cleaned, and searchable through smart bins."""
import pytest

from pr7ve import metadata, smartbins
from pr7ve.project import EditError, Project


@pytest.fixture
def proj(media):
    p = Project()
    a = p.add_media(media["bands"], {"frames": 100, "width": 320, "height": 180, "video": True, "audio": True})
    b = p.add_media(media["red"], {"frames": 60, "width": 320, "height": 180, "video": True, "audio": True})
    return p, a, b


def test_values_kept_cleaned_and_saved(proj):
    p, a, b = proj
    n = metadata.set_values(p, [a.id], {"scene": " 12 ", "take": "3", "keywords": "Beach, sunset ,beach,,",
                                        "good_take": True, "comments": ""})
    assert n == 1
    assert a.meta == {"scene": "12", "take": "3", "keywords": "Beach, sunset", "good_take": True}
    q = Project.from_dict(p.to_dict())
    assert q.media[a.id].meta == a.meta and q.media[b.id].meta == {}
    assert metadata.set_values(p, [a.id], {"scene": "12"}) == 0          # nothing new
    metadata.set_values(p, [a.id], {"scene": "", "good_take": False})
    assert "scene" not in a.meta and "good_take" not in a.meta           # emptied fields aren't kept
    assert "Keywords: Beach, sunset" in metadata.describe(a)


def test_shared_fields_and_mixed(proj):
    p, a, b = proj
    metadata.set_values(p, [a.id, b.id], {"scene": "7", "shot": None})
    metadata.set_values(p, [a.id], {"shot": "A"})
    shared = metadata.common([a, b])
    assert shared["scene"] == "7" and shared["shot"] is None and shared["good_take"] is False
    metadata.set_values(p, [a.id, b.id], {"take": "1", "shot": None})    # None leaves each its own shot
    assert a.meta["shot"] == "A" and "shot" not in b.meta and b.meta["take"] == "1"


def test_refusals(proj):
    p, a, _ = proj
    with pytest.raises(EditError):
        metadata.set_values(p, [a.id], {"colour": "x"})
    with pytest.raises(EditError):
        metadata.set_values(p, [], {"scene": "1"})


def test_smart_bins_read_metadata(proj):
    p, a, b = proj
    metadata.set_values(p, [a.id], {"keywords": "beach, Sunset", "good_take": True, "scene": "12A"})
    metadata.set_values(p, [b.id], {"keywords": "city", "scene": "4"})

    def shown(rules, match="all"):
        sb = smartbins.check(p, {"name": "S", "match": match, "rules": rules})
        return [m.id for m in smartbins.items(p, sb)]

    assert shown([{"field": "keywords", "op": "has", "value": "sunset"}]) == [a.id]
    assert b.id in shown([{"field": "keywords", "op": "lacks", "value": "sunset"}]) and a.id not in shown(
        [{"field": "keywords", "op": "lacks", "value": "sunset"}])
    assert shown([{"field": "keywords", "op": "has", "value": "sun"}]) == []      # whole keywords only
    assert shown([{"field": "good_take", "op": "is", "value": "yes"}]) == [a.id]
    assert shown([{"field": "scene", "op": "starts", "value": "12"}]) == [a.id]
    assert shown([{"field": "scene", "op": "is", "value": "4"},
                  {"field": "good_take", "op": "is", "value": "yes"}], "any") == [a.id, b.id]


def test_window_edits_with_undo(qapp, proj):
    from pr7ve.main_window import MainWindow
    p, a, b = proj
    w = MainWindow(audio=False)
    w.sync = True
    w.said = []
    w.answers["say"] = lambda kind, text: w.said.append((kind, text))
    w.answers["unsaved"] = "discard"
    w._autosave.stop()
    try:
        w._load_project(p)
        seen = []

        def answer(payload):
            seen.append(payload)
            return {"scene": "9", "keywords": "hero", "good_take": True, "shot": None}
        w.answers["clip_metadata"] = answer
        w.edit_metadata([a.id, b.id])
        names, shared = seen[0]
        assert len(names) == 2 and shared["scene"] == ""
        for mid in (a.id, b.id):
            assert w.project.media[mid].meta == {"scene": "9", "keywords": "hero", "good_take": True}
        assert "Scene: 9" in w.pool.model.data(w.pool.model.index(0, 0), 3)          # ToolTipRole
        w.undo()
        assert w.project.media[a.id].meta == {}
        w.answers["clip_metadata"] = None                                           # Cancel: no Undo step
        steps = len(w.history.undo_stack)
        w.edit_metadata([a.id])
        assert len(w.history.undo_stack) == steps
    finally:
        w.close()
