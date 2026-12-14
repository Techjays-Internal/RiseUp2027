"""The mailbox as embeddings, for the semantic ranking the page shows.

`make index` embeds every message once and saves the vectors next to the
mailbox. A run then embeds only its trigger and ranks by cosine. The index
is a reference ranking: the agents do not search with it.

Two files per embedding model, in one folder:

- `<model>.json`: the model, the vector size, the message ids in order and
  the checksum of the mailbox file the vectors were made from.
- `<model>.f32`: the vectors, 32-bit floats, each already of length one.

No numpy: 5,532 dot products per run take well under a second.
"""

import array
import hashlib
import json
import math
import pathlib
import re
from typing import Protocol

from utility_driven_rag_agent.gathering.application import ingestion
from utility_driven_rag_agent.gathering.domain import mail

# What of a message is embedded. Embedding models read a few thousand
# tokens at most, and the start of a mail says what it is about.
TEXT_CHARS = 4000

_UNSAFE = re.compile(r"[^a-z0-9]+")
_WORD = re.compile(r"[a-z0-9]+")


class Embedder(Protocol):
    """Port: turns text into vectors."""

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embeds texts that will be searched."""
        ...

    async def embed_query(self, text: str) -> list[float]:
        """Embeds a text to search with."""
        ...


def text_of(message: mail.Message) -> str:
    """The text of a message that is embedded."""
    text = f"{message.subject}\n{message.body}\n{message.quoted}"
    return text.strip()[:TEXT_CHARS]


def _unit(vector: list[float]) -> list[float]:
    length = math.sqrt(math.sumprod(vector, vector))
    return [value / length for value in vector] if length else vector


def _stem(model: str) -> str:
    return _UNSAFE.sub("-", model.lower()).strip("-")


class EmbeddingIndex:
    """Every message's vector, held in memory."""

    def __init__(
        self,
        *,
        model: str,
        dimensions: int,
        ids: list[str],
        vectors: array.array[float],
    ) -> None:
        """Initializes the index.

        Args:
            model: The embedding model the vectors come from.
            dimensions: The size of one vector.
            ids: The message ids, in the order of the vectors.
            vectors: All vectors end to end, each of length one.
        """
        self.model = model
        self.ids = ids
        self._dimensions = dimensions
        self._vectors = vectors
        self._position = {message_id: i for i, message_id in enumerate(ids)}

    def scores(self, query: list[float], ids: list[str]) -> dict[str, float]:
        """The cosine between the query and each of the messages.

        Args:
            query: The query's vector, of any length.
            ids: The messages to score. Unknown ids are left out.
        """
        unit = _unit(query)
        size = self._dimensions
        found: dict[str, float] = {}
        for message_id in ids:
            position = self._position.get(message_id)
            if position is None:
                continue
            start = position * size
            found[message_id] = math.sumprod(
                unit, self._vectors[start : start + size]
            )
        return found


def save(
    folder: pathlib.Path,
    *,
    model: str,
    checksum: str,
    ids: list[str],
    vectors: list[list[float]],
) -> pathlib.Path:
    """Writes an index and returns the path of its description file.

    Args:
        folder: Where the two files go. Made if missing.
        model: The embedding model the vectors come from.
        checksum: SHA-256 of the mailbox file the messages were read from.
        ids: The message ids, in the order of the vectors.
        vectors: One vector per id, all the same size.
    """
    folder.mkdir(parents=True, exist_ok=True)
    flat = array.array("f")
    for vector in vectors:
        flat.extend(_unit(list(vector)))
    stem = _stem(model)
    (folder / f"{stem}.f32").write_bytes(flat.tobytes())
    described = folder / f"{stem}.json"
    described.write_text(
        json.dumps(
            {
                "model": model,
                "dimensions": len(vectors[0]) if vectors else 0,
                "mailbox_sha256": checksum,
                "ids": ids,
            }
        )
        + "\n",
        "utf-8",
    )
    return described


def load(
    folder: pathlib.Path, *, model: str, checksum: str
) -> EmbeddingIndex | None:
    """Reads the index for a model, or None when there is none to use.

    None when no index was built for this model, or when it was built from
    a different mailbox file. The caller then shows no semantic ranking,
    and says so, instead of ranking with vectors that may not match.
    """
    stem = _stem(model)
    described = folder / f"{stem}.json"
    stored = folder / f"{stem}.f32"
    if not described.is_file() or not stored.is_file():
        return None
    about = json.loads(described.read_text("utf-8"))
    if about["model"] != model or about["mailbox_sha256"] != checksum:
        return None
    vectors = array.array("f")
    vectors.frombytes(stored.read_bytes())
    if len(vectors) != about["dimensions"] * len(about["ids"]):
        return None
    return EmbeddingIndex(
        model=model,
        dimensions=about["dimensions"],
        ids=about["ids"],
        vectors=vectors,
    )


class FileVectorCache:
    """The saved index read as a cache for ingestion.

    Implements `ingestion.VectorCache`. It reports what the files say
    and judges nothing: whether the cache may be used is decided by
    `ingestion.cache_verdict`.
    """

    def __init__(self, folder: pathlib.Path) -> None:
        """Initializes the cache on the folder `make index` writes to."""
        self._folder = folder

    def read(self, model: str) -> ingestion.CachedVectors | None:
        """Returns what is saved for a model, or None when nothing is."""
        stem = _stem(model)
        described = self._folder / f"{stem}.json"
        stored = self._folder / f"{stem}.f32"
        if not described.is_file() or not stored.is_file():
            return None
        about = json.loads(described.read_text("utf-8"))
        ids: list[str] = about["ids"]
        size: int = about["dimensions"]
        raw = stored.read_bytes()
        flat = array.array("f")
        whole = size > 0 and len(raw) == 4 * size * len(ids)
        if whole:
            flat.frombytes(raw)
        # An id listed twice has two vectors and nothing says which is
        # its own. Neither is handed on.
        seen: set[str] = set()
        repeated: list[str] = []
        for message_id in ids:
            if message_id in seen and message_id not in repeated:
                repeated.append(message_id)
            seen.add(message_id)
        return ingestion.CachedVectors(
            model=about["model"],
            mailbox_checksum=about["mailbox_sha256"],
            dimensions=size,
            whole=whole,
            repeated_ids=tuple(repeated),
            vectors={
                message_id: tuple(flat[at * size : (at + 1) * size])
                for at, message_id in enumerate(ids)
                if message_id not in repeated
            }
            if whole
            else {},
        )


def checksum_of(path: pathlib.Path) -> str:
    """SHA-256 of a file, as the index and the answer key record it."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


class HashingEmbedder:
    """A fake embedder with no network: each word adds to one of 64 slots.

    Texts that share words get similar vectors, so tests can tell a near
    text from a far one. It says nothing about meaning. Implements
    `Embedder`.
    """

    DIMENSIONS = 64

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self.DIMENSIONS
        for word in _WORD.findall(text.lower()):
            digest = hashlib.md5(word.encode(), usedforsecurity=False).digest()
            slot = digest[0] % self.DIMENSIONS
            vector[slot] += 1.0 if digest[1] % 2 else -1.0
        return _unit(vector)

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embeds texts that will be searched."""
        return [self._embed(text) for text in texts]

    async def embed_query(self, text: str) -> list[float]:
        """Embeds a text to search with."""
        return self._embed(text)
