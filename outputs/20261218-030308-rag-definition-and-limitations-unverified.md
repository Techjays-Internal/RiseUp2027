# RAG: definition and limitations (unverified)

**Status: I could not read any source pages.** Every page fetch failed with a network error, so none of this is verified against a source I read, and I cite no sources. The search results only gave titles and snippets. The rest of this report comes from my general background knowledge. Treat it as unverified.

**What RAG is.** Retrieval-augmented generation pairs a language model with a retrieval step. The system searches an external knowledge source, such as a vector index or document store, for passages relevant to the query. It adds those passages to the prompt, and the model writes its answer from them. This lets the model use current or private data without retraining. It also tends to reduce hallucinations, and it lets answers point back to their sources.

**Main limitations (from general knowledge):**
- **Retrieval quality limits answer quality.** If the system retrieves irrelevant or incomplete passages, or misses the right one, the answer suffers. Chunking choices, embedding mismatches and ambiguous queries all contribute.
- **Hallucination is reduced, not removed.** The model can ignore the retrieved context, misread it, or blend it with its own memory. Conflicting or outdated documents make this worse.
- **Weak on multi-hop and aggregate questions.** Questions that need reasoning across many documents, or a summary of a whole corpus, work poorly with top-k passage retrieval.
- **Context window limits.** Only a limited amount of text fits in the prompt. Long contexts can also hide relevant details ("lost in the middle").
- **Cost and latency.** Each query adds retrieval, and often reranking and a longer prompt.
- **Data engineering burden.** Messy formats such as PDFs, tables and slides, plus index freshness, access control and privacy, take real work to handle.
- **Hard to evaluate.** You have to measure retrieval and generation separately.

The search results listed a paper titled "Seven Failure Points When Engineering a Retrieval Augmented Generation System" (arXiv 2401.05856). It would be a good primary source to check, but I did not read it.

## Sources

_No reliable sources were found._
