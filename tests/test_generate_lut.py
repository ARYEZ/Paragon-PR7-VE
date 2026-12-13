"""Generate LUT (Resolve's COLOR page): a clip's grade, every switched-on node, written as a .cube. The test proof: the
same footage with that .cube as its only grade looks like the graded clip."""
import numpy as np
import pytest
from test_color import win  # noqa: F401  (the window: bands 0..99, red 100..159)
from test_nodes import frame_rgb, proj  # noqa: F401

from pr7ve import build, grade, lutexport, nodes, settings
from pr7ve.project import EditError

WARM = {"gain": (1.25, 1.0, 0.8), "saturation": 1.3}


def two_nodes(p, c):
    p.set_props([c.id], **WARM)
    props, _ = nodes.add_node(c, 0)
    p.set_props([c.id], **props)
    p.set_props([c.id], **nodes.node_props(c, 1, lift=(0.05, 0.0, -0.03), gamma=(1.1, 1.1, 1.1)))


@pytest.mark.parametrize("size", lutexport.SIZES)
def test_the_cube_plays_like_the_grade(eng, proj, tmp_path, size):  # noqa: F811
    c, _ = proj.place("m1", "v1", "a1", 0, 0, 49)
    two_nodes(proj, c)
    path = tmp_path / "warm.cube"
    assert lutexport.write(c, str(path), size, "warm") == []
    kind, tbl, _dom = grade.read_cube(str(path))
    assert kind == "3d" and tbl.shape[:3] == (size, size, size)
    assert path.read_text().startswith('TITLE "warm"\nLUT_3D_SIZE')
    graded = frame_rgb(build.Timeline(eng, proj).producer, 25)
    proj.set_props([c.id], **nodes.reset_props())
    proj.set_props([c.id], lut=str(path))                     # the .cube alone as the grade
    from_lut = frame_rgb(build.Timeline(eng, proj).producer, 25)
    diff = np.abs(graded.astype(int) - from_lut.astype(int))
    assert diff.mean() < (3 if size > 17 else 5), diff.mean()
    assert np.abs(graded.astype(int) - frame_rgb(build.Timeline(eng, proj, ungraded={c.id}).producer, 25)
                  .astype(int)).mean() > 10                      # and the grade did change the picture


def test_what_a_lut_cant_hold_is_named(proj, tmp_path):  # noqa: F811
    c, _ = proj.place("m1", "v1", "a1", 0, 0, 49)
    with pytest.raises(EditError):
        lutexport.write(c, str(tmp_path / "none.cube"))         # no grade: nothing to bake
    two_nodes(proj, c)
    proj.set_props([c.id], **nodes.set_window(c, 1, {"shape": "circle"}))
    proj.set_props([c.id], blur_radius=0.8)
    missing = lutexport.write(c, str(tmp_path / "a.cube"), 33)
    assert missing == ["Node 01: blur", "Node 02: window"]
    assert not list(tmp_path.glob("*.part"))
    with pytest.raises(EditError):
        lutexport.table(c, 20)


def test_the_menu_saves_it_and_lists_it(win, tmp_path):  # noqa: F811
    win.show_page("COLOR")
    win.seek(10)
    clip = win.color.current()
    win.project.set_props([clip.id], **WARM)
    path = str(tmp_path / "look.cube")
    win.answers["lut_path"] = path
    win.generate_lut(33)
    assert grade.read_cube(path)[1].shape[0] == 33
    assert settings.get_list("luts")[0] == path
    assert win.acts["genlut65"].text() == "65 Point Cube"
