"""Resolve's COLOR grade commands (0.143.0): "-" applies the grade from two clips prior, Reset Grades and Keep Nodes
neutralises every node but keeps the node graph (windows, labels), Reset Selected Node Grade touches one node."""
from test_color import settle, win  # noqa: F401  (fixture)

from pr7ve import grade, nodes


def clips(win):
    return win.project.track("v1").clips


def test_two_clips_prior(win):
    win.append_media("m2")                                 # a third clip: 160..219
    win.acts["page_color"].trigger()
    win.color.choose(clips(win)[0].id)
    win.color.set_value("gain", (1.3, 1.0, 0.7))
    settle(win)
    win.color.choose(clips(win)[1].id)
    win.color.set_value("saturation", 0.4)
    settle(win)
    win.color.choose(clips(win)[2].id)
    win.acts["twopriorgrade"].trigger()                    # "-": the first clip's grade, not the second's
    third = clips(win)[2]
    assert tuple(third.get("gain")) == (1.3, 1.0, 0.7) and third.get("saturation") == 1.0
    win.undo()
    assert grade.neutral(grade.of(clips(win)[2]))
    win.color.choose(clips(win)[1].id)                     # only one clip before it: nothing happens, it says why
    win.said_list.clear()
    win.acts["twopriorgrade"].trigger()
    assert clips(win)[1].get("saturation") == 0.4 and win.said_list


def test_reset_keep_nodes_and_reset_node(win):
    win.seek(30)
    win.acts["page_color"].trigger()
    win.color.set_value("gain", (1.2, 1.0, 0.9))
    win.color.add_node()                                   # node 02 with a window and its own grade
    win.color.set_value("saturation", 1.5)
    c = clips(win)[0]
    win.edit(lambda p: p.set_props([c.id], **nodes.set_window(p.find(c.id)[1], 1, {"shape": "circle"})), "w")
    settle(win)
    c = clips(win)[0]
    assert len(nodes.chain(c)) == 2 and nodes.node_grade(c, 1).get("saturation") == 1.5
    win.color.choose_node(1)
    win.acts["resetnode"].trigger()                        # node 02's colour only
    c = clips(win)[0]
    assert nodes.node_grade(c, 1).get("saturation", 1.0) == 1.0 and tuple(c.get("gain")) == (1.2, 1.0, 0.9)
    assert nodes.chain(c)[1]["window"] is not None
    win.undo()
    win.acts["resetkeepnodes"].trigger()                   # every node neutral, the graph kept
    c = clips(win)[0]
    assert len(nodes.chain(c)) == 2 and nodes.chain(c)[1]["window"] is not None
    assert tuple(c.get("gain")) == (1.0, 1.0, 1.0)
    assert nodes.node_grade(c, 1).get("saturation", 1.0) == 1.0
    win.undo()
    assert nodes.node_grade(clips(win)[0], 1).get("saturation") == 1.5


def test_node_menu_reset_touches_that_node(win):
    """The node's right-click Reset Node Grade (broken from 0.143.0 to 0.358.0: a newer method with the same name
    took no node and the menu's call raised)."""
    win.seek(30)
    win.acts["page_color"].trigger()
    win.color.add_node()
    win.color.set_value("saturation", 1.5)                 # node 02
    win.color.choose_node(0)
    win.color.set_value("gain", (1.2, 1.0, 0.9))           # node 01
    settle(win)
    win.answers["node_menu"] = "reset"
    win.color.node_menu(1)                                 # node 02's menu while node 01 is shown
    c = clips(win)[0]
    assert nodes.node_grade(c, 1).get("saturation", 1.0) == 1.0 and tuple(c.get("gain")) == (1.2, 1.0, 0.9)


def test_no_name_is_defined_twice():
    """A second def with the same name silently replaces the first (how the bug above happened)."""
    import ast
    import pathlib
    found = []
    for f in sorted((pathlib.Path(__file__).parent.parent / "pr7ve").glob("*.py")):
        def scan(body, where):
            seen = set()
            for n in body:
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    plain = not any(isinstance(d, ast.Attribute) or (isinstance(d, ast.Name) and d.id == "overload")
                                    for d in n.decorator_list)
                    if n.name in seen and plain:
                        found.append(f"{f.name}: {where}.{n.name} line {n.lineno}")
                    seen.add(n.name)
                    if isinstance(n, ast.ClassDef):
                        scan(n.body, n.name)
        scan(ast.parse(f.read_text(encoding="utf-8")).body, "")
    assert not found
