"""Every tool result is recorded here; findings may only quote what is recorded."""
import re

MIN_QUOTE_CHARS = 8
MIN_QUOTE_WORDS = 2


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


class EvidenceLedger:
    def __init__(self) -> None:
        self._sources: dict[str, tuple[str, str]] = {}  # id -> (tool, text)
        self._turn_of: dict[str, int] = {}
        self.turn = 0  # set by the loop; evidence is only citable from earlier turns

    def add(self, tool: str, text: str) -> str:
        sid = f"S{len(self._sources) + 1}"
        self._sources[sid] = (tool, text)
        self._turn_of[sid] = self.turn
        return sid

    def seen_before_this_turn(self, source_id: str) -> bool:
        return source_id in self._turn_of and (self.turn == 0 or self._turn_of[source_id] < self.turn)

    def verify(self, source_id: str, quote: str) -> bool:
        q = norm(quote)
        if source_id not in self._sources or len(q) < MIN_QUOTE_CHARS or len(q.split(" ")) < MIN_QUOTE_WORDS:
            return False
        # Whole-word match: a quote may not start or end in the middle of a word.
        return re.search(rf"(?<!\w){re.escape(q)}(?!\w)", norm(self._sources[source_id][1])) is not None

    def lines_with(self, source_id: str, quote: str) -> list[str]:
        """The source lines a verified quote sits on (a quote may span lines; then the whole source is returned)."""
        q, text = norm(quote), self._sources.get(source_id, (None, ""))[1]
        hits = [ln for ln in text.splitlines() if q in norm(ln)]
        return hits or [text]

    def items(self) -> dict[str, tuple[str, str]]:
        return dict(self._sources)

    def tool_of(self, source_id: str) -> str | None:
        return self._sources.get(source_id, (None, ""))[0]
