"""A function that imports a name the module already imports makes that name local to the whole function: any use
outside the importing branch then fails (UnboundLocalError). That broke every question box in `MainWindow._ask` from
0.125.0 to 0.257.0 (closing with unsaved changes among them); the tests answer questions themselves, so only this
check and the real boxes below can see it."""
import ast
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parent.parent / "pr7ve"


def _key(node, alias):
    if isinstance(node, ast.ImportFrom):
        return ("from", node.level, node.module, alias.name)
    return ("import", alias.name)


def test_no_function_imports_a_module_level_name_again():
    found = []
    for path in sorted(PACKAGE.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        top = {}
        for n in tree.body:
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                for a in n.names:
                    top[a.asname or a.name] = _key(n, a)
        for fn in ast.walk(tree):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for n in ast.walk(fn):
                if isinstance(n, (ast.Import, ast.ImportFrom)):
                    for a in n.names:
                        if (a.asname or a.name) in top:
                            found.append(f"{path.name}:{n.lineno} {fn.name} {a.asname or a.name}")
    assert not found, "imported again inside a function (it's at the top already): " + ", ".join(found)


def test_real_question_boxes_open(qapp, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from pr7ve.main_window import MainWindow
    monkeypatch.setattr(QMessageBox, "exec", lambda self: int(QMessageBox.StandardButton.No))
    w = MainWindow(audio=False)
    w._autosave.stop()
    w.answers.pop("unsaved", None)                                 # conftest answers it; this test wants the box
    try:
        assert w._ask("unsaved") == "cancel"                       # the box ran; nothing was pressed
        assert w._ask("delete_cache", "cache") is False
    finally:
        w.answers["unsaved"] = "discard"
        w.close()
