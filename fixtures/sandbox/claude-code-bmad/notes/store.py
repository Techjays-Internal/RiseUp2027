"""In-memory note store."""

from dataclasses import dataclass, field


@dataclass
class Note:
    id: int
    title: str
    created: str  # ISO date, e.g. "2026-11-30"


@dataclass
class NoteStore:
    notes: list[Note] = field(default_factory=list)

    def add(self, title: str, created: str) -> Note:
        note = Note(len(self.notes) + 1, title, created)
        self.notes.append(note)
        return note

    def recent(self) -> list[Note]:
        """Notes, newest first."""
        return list(self.notes)
