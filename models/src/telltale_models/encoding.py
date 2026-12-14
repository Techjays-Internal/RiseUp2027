"""Tokenisation and chunking shared by training and serving (same ids at both ends).

Each chunk is ``[specials before] + prefix ids + window of context ids + [specials after]``,
where the prefix carries the question name (and, for admission, the prior user message and
prior action). Inputs longer than one window are split into several chunks; the caller keeps
the highest positive probability across chunks (technical doc "Input limit").
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tokenizers import Tokenizer

from telltale_models.questions import format_input

# A context is never cut into more than this many chunks (bounds latency on huge inputs; the
# head and tail windows are kept because injected instructions often sit at either end).
MAX_CHUNKS = 16


@dataclass
class Encoder:
    tokenizer: Tokenizer
    max_length: int
    use_prefix: bool = True
    rule_hits: bool = False  # the model was trained with a ``rule hits: …`` line (H01)

    @classmethod
    def from_file(
        cls, path: str | Path, max_length: int, use_prefix: bool = True, rule_hits: bool = False
    ) -> Encoder:
        tok = Tokenizer.from_file(str(path))
        tok.no_truncation()
        tok.no_padding()
        return cls(tok, max_length, use_prefix, rule_hits)

    def __post_init__(self) -> None:
        specials = self.tokenizer.encode("", add_special_tokens=True).ids
        self._head = specials[:1]
        self._tail = specials[1:]
        pad = self.tokenizer.token_to_id("[PAD]")
        self.pad_id = pad if pad is not None else 0

    def _ids(self, text: str) -> list[int]:
        return self.tokenizer.encode(text, add_special_tokens=False).ids

    def prefix_text(self, question: str, extra: dict[str, Any] | None) -> str:
        if not self.use_prefix:
            return ""
        # format_input with an empty context, minus the trailing context itself.
        return format_input(question, "\x00", extra, rule_hits=self.rule_hits).split("\x00")[0]

    def encode(
        self, question: str, context: str, extra: dict[str, Any] | None = None
    ) -> list[list[int]]:
        """Return one id list per chunk (at least one)."""
        prefix = self._ids(self.prefix_text(question, extra)) if self.use_prefix else []
        budget = self.max_length - len(self._head) - len(self._tail) - len(prefix)
        if budget < 16:  # extremely long prefix (admission extras): trim it, keep context room
            prefix = prefix[: max(0, self.max_length // 2)]
            budget = self.max_length - len(self._head) - len(self._tail) - len(prefix)
        ids = self._ids(context)
        windows = [ids[i : i + budget] for i in range(0, max(len(ids), 1), budget)] or [[]]
        if len(windows) > MAX_CHUNKS:
            half = MAX_CHUNKS // 2
            windows = windows[:half] + windows[-half:]
        return [self._head + prefix + w + self._tail for w in windows]
