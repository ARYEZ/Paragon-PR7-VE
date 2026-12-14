"""The EDIT page's TRANSCRIPT panel (Resolve 19's Audio Transcription window): a file's words as paragraphs. A click
on a word moves the source viewer there; a selection marks the source's In / Out over those words, ready for INSERT
(F9) or APPEND (Shift+F12); the search finds words (Enter goes to the next one) and the word being played is
underlined as the source plays. TRANSCRIBE asks Whisper for the words (transcripts.py, transcribe.py)."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QTextEdit, QVBoxLayout,
                               QWidget)

from . import theme, transcripts


class TranscriptPanel(QWidget):
    seek = Signal(int)                 # a word index: the source viewer goes to its start
    chosen = Signal(int, int)          # first / last word: the source's In / Out
    transcribe = Signal()
    insert = Signal()
    append = Signal()

    def __init__(self):
        super().__init__()
        self.media_id = None
        self.words: list = []
        self.spans: list = []
        self.hits: list = []
        self.hit = -1
        self.playing_word = None
        self._quiet = False
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        top = QHBoxLayout()
        self.title = QLabel("")
        self.title.setProperty("role", "field")
        top.addWidget(self.title, 1)
        self.count = QLabel("")
        self.count.setProperty("role", "dim")
        top.addWidget(self.count)
        v.addLayout(top)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search the transcript")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _t: self.find(restart=True))
        self.search.returnPressed.connect(lambda: self.find())
        v.addWidget(self.search)
        self.text = QPlainTextEdit()
        self.text.setObjectName("transcript")          # Inter, not the code boxes' fixed-width font
        self.text.setReadOnly(True)
        self.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse
                                          | Qt.TextInteractionFlag.TextSelectableByKeyboard)
        self.text.selectionChanged.connect(self._selected)
        self.text.cursorPositionChanged.connect(self._moved)
        v.addWidget(self.text, 1)
        self.empty = QLabel("")
        self.empty.setWordWrap(True)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(self.empty, 1)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.keys = {}
        for key, label in (("transcribe", "TRANSCRIBE"), ("insert", "INSERT"), ("append", "APPEND")):
            k = QPushButton(label)
            k.setObjectName("bin")
            k.setCursor(Qt.CursorShape.PointingHandCursor)
            k.clicked.connect(getattr(self, key).emit)
            row.addWidget(k)
            self.keys[key] = k
        row.addStretch(1)
        v.addLayout(row)
        self.show_media(None, None)

    # ------------------------------------------------------------------ what it shows
    def show_media(self, project, media_id):
        """The file's transcript (or what to do to get one); called after every change, so it keeps the place."""
        m = project.media.get(media_id) if project is not None and media_id else None
        ws = transcripts.words(project, media_id) if m is not None else []
        same = media_id == self.media_id and ws == self.words
        self.media_id = media_id if m is not None else None
        self.title.setText(m.name if m is not None else "TRANSCRIPT")
        can = m is not None and transcripts.can_transcribe(m)
        self.keys["transcribe"].setEnabled(can)
        self.keys["transcribe"].setToolTip("Read the words again with Whisper" if ws else "Read the words with Whisper")
        has = bool(ws)
        for k in ("insert", "append"):
            self.keys[k].setEnabled(has)
        self.text.setVisible(has)
        self.search.setEnabled(has)
        self.empty.setVisible(not has)
        if m is None:
            self.empty.setText("Choose a clip in the media pool, or open one in the source viewer, to see its words.")
        elif not can:
            self.empty.setText("Only files with sound can be transcribed.")
        elif project.transcripts.get(media_id) is not None:
            self.empty.setText("No speech was found in this clip.")
        else:
            self.empty.setText("This clip has no transcript yet. TRANSCRIBE reads its words with Whisper.")
        if same:
            return
        self.words = ws
        text, self.spans, _starts = transcripts.layout(ws)
        self._quiet = True
        self.text.setPlainText(text)
        self._quiet = False
        self.playing_word = None
        self.count.setText(f"{len(ws)} WORD{'' if len(ws) == 1 else 'S'}" if has else "")
        self.find(restart=True)

    # ------------------------------------------------------------------ the reader's moves
    def _selected(self):
        if self._quiet or not self.spans:
            return
        c = self.text.textCursor()
        if not c.hasSelection():
            return
        got = transcripts.words_in(self.spans, c.selectionStart(), c.selectionEnd())
        if got is not None:
            self.chosen.emit(*got)

    def _moved(self):
        if self._quiet or not self.spans or self.text.textCursor().hasSelection():
            return
        i = transcripts.word_at(self.spans, self.text.textCursor().position())
        if i is not None:
            self.seek.emit(i)

    def select_words(self, first: int, last: int, emit: bool = True):
        """Selects words as a drag over them would (tests and the search's Enter)."""
        c = self.text.textCursor()
        c.setPosition(self.spans[first][0])
        c.setPosition(self.spans[last][1], QTextCursor.MoveMode.KeepAnchor)
        self._quiet = not emit
        self.text.setTextCursor(c)
        self._quiet = False
        if emit:
            self.chosen.emit(first, last)

    def click_word(self, i: int):
        c = self.text.textCursor()
        c.setPosition(self.spans[i][0] + 1 if self.spans[i][1] > self.spans[i][0] else self.spans[i][0])
        self.text.setTextCursor(c)

    # ------------------------------------------------------------------ search and the word being played
    def find(self, restart: bool = False):
        self.hits = transcripts.search(self.words, self.search.text())
        if restart:
            self.hit = -1
        if self.hits:
            self.hit = (self.hit + 1) % len(self.hits)
            if not restart:
                self.select_words(*self.hits[self.hit])
        self._paint()

    def follow(self, word: int | None):
        """The word at the source viewer's playhead, underlined (only repainted when it changes)."""
        if word != self.playing_word:
            self.playing_word = word
            self._paint()

    def _paint(self):
        marks = []
        hit = QTextCharFormat()
        hit.setBackground(QColor(theme.LED_ORANGE))
        hit.setForeground(QColor(theme.BACKGROUND))
        for a, b in self.hits:
            s = QTextEdit.ExtraSelection()
            c = self.text.textCursor()
            c.setPosition(self.spans[a][0])
            c.setPosition(self.spans[b][1], QTextCursor.MoveMode.KeepAnchor)
            s.cursor, s.format = c, hit
            marks.append(s)
        if self.playing_word is not None and 0 <= self.playing_word < len(self.spans):
            now = QTextCharFormat()
            now.setFontUnderline(True)
            now.setUnderlineColor(QColor(theme.ACCENT))
            now.setForeground(QColor(theme.ACCENT))
            s = QTextEdit.ExtraSelection()
            c = self.text.textCursor()
            c.setPosition(self.spans[self.playing_word][0])
            c.setPosition(self.spans[self.playing_word][1], QTextCursor.MoveMode.KeepAnchor)
            s.cursor, s.format = c, now
            marks.append(s)
        self.text.setExtraSelections(marks)
