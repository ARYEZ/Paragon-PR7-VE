"""Project Notes (0.432.0), Resolve's File > Project Notes: free text saved in the project file, one Undo
step, the first line shown in the Project Manager."""
import json

from pr7ve import projects
from pr7ve.main_window import MainWindow
from pr7ve.project import Project


def test_notes_saved_undone_and_listed(qapp, tmp_path):
    w = MainWindow(audio=False)
    w.answers["project_notes"] = "Client wants the logo bigger\r\nSecond pass Friday  "
    assert w.project_notes()
    assert w.project.notes == "Client wants the logo bigger\nSecond pass Friday"
    assert not w.project_notes(w.project.notes)                  # unchanged: no Undo step
    path = tmp_path / "Notes.pr7ve"
    w.project.save(str(path))
    assert json.loads(path.read_text())["notes"].startswith("Client")
    assert Project.from_dict(json.loads(path.read_text())).notes == w.project.notes
    (e,) = [x for x in projects.listing(tmp_path) if x.name == "Notes"]
    assert e.notes == w.project.notes
    w.undo()
    assert w.project.notes == ""
    w.answers["project_notes"] = None                            # cancelled
    assert not w.project_notes()
    old = json.loads(path.read_text())
    del old["notes"]                                             # a file from before 0.432.0
    assert Project.from_dict(old).notes == ""
    w.answers["unsaved"] = "discard"
    w.close()
