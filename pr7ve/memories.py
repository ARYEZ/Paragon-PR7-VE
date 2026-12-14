"""Grade memories (Resolve's COLOR page Memories A..H), no Qt, no MLT.

`project.memories` = {letter: grade} where a grade is `nodes.grade_props`' shape (node 01's GRADE keys, window,
qualifier, the other nodes). Save Memory (Alt+1..8 on COLOR) keeps the current clip's whole grade under a letter;
Load Memory (Ctrl+1..8) puts it on the current clip, or on every chosen clip. Saved in the project, part of Undo."""
from __future__ import annotations

import copy

from . import gallery, nodes
from .project import EditError

LETTERS = "ABCDEFGH"


def letter_of(n: int) -> str:
    """1..8 -> "A".."H"."""
    if not 1 <= n <= len(LETTERS):
        raise ValueError(n)
    return LETTERS[n - 1]


def save(p, letter: str, clip) -> None:
    if letter not in LETTERS:
        raise EditError(f"There's no memory {letter}.")
    p.memories[letter] = copy.deepcopy(nodes.grade_props(clip))


def load(p, letter: str, clip_ids) -> int:
    grade = p.memories.get(letter)
    if grade is None:
        raise EditError(f"Memory {letter} is empty: save a grade there first (Alt+{LETTERS.index(letter) + 1}).")
    return gallery.apply_grade(p, copy.deepcopy(grade), clip_ids)


def clear(p) -> None:
    p.memories.clear()


def filled(p) -> list[str]:
    return [x for x in LETTERS if x in p.memories]
