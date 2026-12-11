"""Smart bins on real media: every field's rules (name / extension text, type, used anywhere incl. compound clips and
other timelines, duration, bin, proxy), all vs any, what `check` refuses and how it tidies values, change / remove,
the tooltip wording, saving and Undo."""
import pytest

from pr7ve import build, compound, smartbins, timelines
from pr7ve.project import EditError, History, Project


@pytest.fixture
def proj(eng, media, tmp_path):
    p = Project(320, 180)
    for key in ("bands", "red", "blue"):
        p.add_media(media[key], build.probe(eng, media[key]))   # m1 bands (100 frames), m2 red, m3 blue
    p.media["m3"].bin = "B-roll"
    p.bins.append("B-roll")
    return p


def names(p, sb):
    return [m.name for m in smartbins.items(p, smartbins.check(p, sb))]


def rule(field, op, value):
    return {"name": "X", "match": "all", "rules": [{"field": field, "op": op, "value": value}]}


def test_each_field(proj):
    assert names(proj, rule("name", "contains", "RE")) == ["red.mp4"]                    # any case
    assert names(proj, rule("name", "not_contains", "a")) == ["red.mp4", "blue.mp4", "Timeline 1"]
    assert names(proj, rule("name", "starts", "b")) == ["bands.mp4", "blue.mp4"]
    assert names(proj, rule("name", "ends", ".MP4")) == ["bands.mp4", "red.mp4", "blue.mp4"]
    assert names(proj, rule("name", "is", "timeline 1")) == ["Timeline 1"]
    assert names(proj, rule("extension", "is", ".mp4")) == ["bands.mp4", "red.mp4", "blue.mp4"]
    assert names(proj, rule("type", "is", "timeline")) == ["Timeline 1"]
    assert names(proj, rule("type", "is_not", "video")) == ["Timeline 1"]
    assert names(proj, rule("bin", "is", "b-roll")) == ["blue.mp4"]
    assert names(proj, rule("bin", "is_not", "B-roll")) == ["bands.mp4", "red.mp4", "Timeline 1"]
    proj.media["m2"].proxy = "/somewhere/red.mov"
    assert names(proj, rule("proxy", "is", "linked")) == ["red.mp4"]
    assert names(proj, rule("duration", "greater", 3)) == ["bands.mp4"]                  # 4 s; red / blue 2.4 s
    assert names(proj, rule("duration", "less", 3)) == ["red.mp4", "blue.mp4", "Timeline 1"]   # (empty: 1 frame)


def test_usage_follows_every_timeline(proj):
    unused = rule("usage", "is", "unused")
    assert names(proj, unused) == ["bands.mp4", "red.mp4", "blue.mp4", "Timeline 1"]
    proj.place("m1", "v1", "a1", 0)
    assert names(proj, unused) == ["red.mp4", "blue.mp4", "Timeline 1"]
    v, _a = compound.make(proj, [proj.track("v1").clips[0].id])                # bands now only inside a compound
    assert "bands.mp4" not in names(proj, unused) and "Compound Clip 1" not in names(proj, unused)
    timelines.new(proj, "Other")
    proj.place("m2", "v1", None, 0)
    timelines.switch(proj, "t1")                                                # red only in a timeline not open
    assert names(proj, unused) == ["blue.mp4", "Timeline 1", "Other"]
    assert names(proj, rule("usage", "is", "used")) == ["bands.mp4", "red.mp4", "Compound Clip 1"]


def test_all_or_any(proj):
    rules = [{"field": "name", "op": "starts", "value": "b"}, {"field": "bin", "op": "is", "value": "B-roll"}]
    assert names(proj, {"name": "X", "match": "all", "rules": rules}) == ["blue.mp4"]
    rules[0]["value"] = "r"
    assert names(proj, {"name": "X", "match": "any", "rules": rules}) == ["red.mp4", "blue.mp4"]


def test_check_change_remove_and_words(proj):
    with pytest.raises(EditError, match="needs a name"):
        smartbins.check(proj, rule("name", "contains", "a") | {"name": " "})
    with pytest.raises(EditError, match="already"):
        smartbins.check(proj, rule("name", "contains", "a") | {"name": "b-roll"})
    with pytest.raises(EditError, match="one rule"):
        smartbins.check(proj, {"name": "Y", "rules": []})
    with pytest.raises(EditError, match="seconds"):
        smartbins.check(proj, rule("duration", "greater", "long"))
    with pytest.raises(EditError, match="type what"):
        smartbins.check(proj, rule("name", "contains", "  "))
    with pytest.raises(EditError, match="can't be"):
        smartbins.check(proj, rule("type", "is", "sound"))
    tidy = smartbins.check(proj, rule("duration", "greater", "2,5") | {"name": "  Long  "})
    assert tidy["name"] == "Long" and tidy["rules"][0]["value"] == 2.5
    smartbins.add(proj, tidy)
    with pytest.raises(EditError, match="already"):
        smartbins.add(proj, rule("name", "contains", "a") | {"name": "LONG"})
    smartbins.change(proj, "Long", tidy | {"name": "Long"})                     # its own name is fine
    smartbins.change(proj, "Long", rule("type", "is_not", "still") | {"name": "Clips", "match": "any"})
    assert [s["name"] for s in proj.smart_bins] == ["Clips"]
    assert smartbins.describe(proj.smart_bins[0]) == "Type is not still"
    two = {"name": "Z", "match": "any", "rules": [{"field": "duration", "op": "less", "value": 3.0},
                                                  {"field": "name", "op": "contains", "value": "red"}]}
    assert smartbins.describe(smartbins.check(proj, two)) == "Duration shorter than 3 s or Name contains 'red'"
    smartbins.remove(proj, "Clips")
    assert proj.smart_bins == []
    with pytest.raises(EditError):
        smartbins.remove(proj, "Clips")


def test_saved_and_undone(tmp_path, proj):
    h = History(proj)
    h.before()
    smartbins.add(h.project, rule("name", "contains", "red") | {"name": "Reds"})
    h.project.save(tmp_path / "p.pr7ve")
    back = Project.load(tmp_path / "p.pr7ve")
    assert back.smart_bins == h.project.smart_bins
    assert [m.name for m in smartbins.items(back, back.smart_bins[0])] == ["red.mp4"]
    h.undo()
    assert h.project.smart_bins == []
