"""Where plain search puts a message, for the trigger of a run.

Two rankings over the mail sent before `as_of`: text search (the BM25 the
baseline's tool uses) and semantic search (cosine of embeddings). Neither
is used by an agent. They are the yardstick the page holds the agents'
finds against. `domain/references.py` has the rule.

The embedding model runs in Ollama, through Pydantic AI's embeddings.
"""

from pydantic_ai import embeddings
from pydantic_ai.embeddings import openai as openai_embeddings
from pydantic_ai.providers import ollama as ollama_providers

from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.application import utility_loop
from utility_driven_rag_agent.gathering.domain import references
from utility_driven_rag_agent.gathering.infrastructure import embedding_index
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox

FAKE_EMBED_MODEL = "test"

# How many texts go to the model in one request.
BATCH = 16

# EmbeddingGemma was trained with these prefixes, and Ollama does not add
# them. Without them the semantic ranking would be weaker than it can be,
# which would flatter the agents.
_PREFIXES = {
    "embeddinggemma": ("task: search result | query: ", "title: none | text: "),
}


class OllamaEmbedder:
    """An embedding model in Ollama. Implements `embedding_index.Embedder`."""

    def __init__(self, model: str, base_url: str) -> None:
        """Initializes the embedder.

        Args:
            model: The model's name in Ollama, such as "embeddinggemma".
            base_url: Ollama's OpenAI-compatible address, ending in /v1.
        """
        self._embedder = embeddings.Embedder(
            openai_embeddings.OpenAIEmbeddingModel(
                model,
                provider=ollama_providers.OllamaProvider(
                    base_url=base_url.rstrip("/")
                ),
            )
        )
        family = model.split(":")[0]
        self._query_prefix, self._document_prefix = _PREFIXES.get(
            family, ("", "")
        )

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embeds texts that will be searched."""
        vectors: list[list[float]] = []
        for start in range(0, len(texts), BATCH):
            batch = [
                f"{self._document_prefix}{text}"
                for text in texts[start : start + BATCH]
            ]
            result = await self._embedder.embed_documents(batch)
            vectors += [list(vector) for vector in result.embeddings]
        return vectors

    async def embed_query(self, text: str) -> list[float]:
        """Embeds a text to search with."""
        result = await self._embedder.embed_query(f"{self._query_prefix}{text}")
        return list(result.embeddings[0])


def build_embedder(embed_model: str, base_url: str) -> embedding_index.Embedder:
    """Builds the embedder from the `EMBED_MODEL` setting.

    Args:
        embed_model: "test" for the fake embedder, or `ollama:<name>`.
        base_url: Ollama's OpenAI-compatible address, ending in /v1.

    Raises:
        ValueError: `embed_model` is neither.
    """
    if embed_model == FAKE_EMBED_MODEL:
        return embedding_index.HashingEmbedder()
    if embed_model.startswith("ollama:"):
        return OllamaEmbedder(embed_model.removeprefix("ollama:"), base_url)
    raise ValueError(
        f"EMBED_MODEL is {embed_model!r}. Use 'test' or 'ollama:<name>'."
    )


class ReferenceSearch:
    """Ranks mail against a trigger the way plain search would."""

    def __init__(
        self,
        mailbox: jsonl_mailbox.JsonlMailbox,
        *,
        embedder: embedding_index.Embedder,
        index: embedding_index.EmbeddingIndex | None,
    ) -> None:
        """Initializes the search.

        Args:
            mailbox: The mail to rank.
            embedder: Embeds the trigger and the goal.
            index: The embedded mail, or None when `make index` was not
                run for this model and mailbox. Then only text ranks exist.
        """
        self._mailbox = mailbox
        self._embedder = embedder
        self._index = index

    @property
    def semantic(self) -> bool:
        """Whether there is a semantic ranking at all."""
        return self._index is not None

    def _visible(self, request: gathering_service.RunRequest) -> list[str]:
        trigger = request.trigger_message
        return [
            message_id
            for message_id in self._mailbox.ids_before(request.as_of)
            if trigger is None or message_id != trigger.id
        ]

    def _by_text(
        self, query: str, visible: frozenset[str], as_of: str | None
    ) -> dict[str, int]:
        scores = self._mailbox.text_scores(query, as_of)
        kept = {key: score for key, score in scores.items() if key in visible}
        return references.ranked(kept, matches_only=True)

    async def _by_meaning(
        self, query: str, visible: list[str]
    ) -> dict[str, int]:
        if self._index is None:
            return {}
        vector = await self._embedder.embed_query(query)
        return references.ranked(self._index.scores(vector, visible))

    async def ranks(
        self, request: gathering_service.RunRequest, ids: list[str]
    ) -> list[references.SearchRank]:
        """Where each of `ids` ranks for this run's trigger.

        A rank is the better of two: against the trigger's own text, and
        against the goal. Only mail sent before `as_of` is ranked, and
        never the trigger itself. An id outside that mail gets no rank.

        Args:
            request: The run: its trigger, goal and `as_of`.
            ids: The messages to place.
        """
        visible = self._visible(request)
        seen = frozenset(visible)
        trigger = request.trigger_message
        text = [
            self._by_text(
                utility_loop.lookup_text(request), seen, request.as_of
            )
        ]
        meaning = [
            await self._by_meaning(
                embedding_index.text_of(trigger)
                if trigger is not None
                else request.trigger,
                visible,
            )
        ]
        if request.goal:
            text.append(self._by_text(request.goal, seen, request.as_of))
            meaning.append(await self._by_meaning(request.goal, visible))
        return [
            references.SearchRank(
                message_id=message_id,
                text_rank=references.best(
                    *(found.get(message_id) for found in text)
                ),
                semantic_rank=references.best(
                    *(found.get(message_id) for found in meaning)
                ),
                semantic=self.semantic,
            )
            for message_id in ids
        ]
