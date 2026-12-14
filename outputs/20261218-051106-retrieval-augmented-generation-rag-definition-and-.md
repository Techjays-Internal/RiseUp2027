# Retrieval-augmented generation (RAG): definition and limitations

## Summary
RAG is a technique in which a large language model (LLM) first retrieves relevant material from external sources and then generates an answer using both the query and that material. This lets it use private, domain-specific or newer information that was not in its training data [1][3]. It was introduced in a 2020 paper [1]. RAG reduces hallucinations but does not eliminate them, and it adds its own engineering, cost and security problems.

## How it works
- **Retrieve:** the user's query is used to search an index or data store. Documents are typically embedded as vectors in a vector database. Keyword, semantic or hybrid search can also be used [1][3].
- **Augment:** the retrieved passages are combined with the question in the prompt. This is sometimes called "prompt stuffing" [1][3].
- **Generate:** the LLM answers from the augmented prompt. It can cite sources, so users can check them [1][3].
- **Benefits:** it avoids retraining the model when data changes, and it improves transparency [1][3].

## Main limitations
1. **Retrieval quality.** If the retriever returns irrelevant or incomplete passages, answers suffer. Retrievers often struggle with domain-specific language [2][3]. Quality depends on how the data is chunked and indexed, on the embedding model, and on prompt design [3].
2. **Residual hallucination and misreading.** The model may fill gaps with plausible but wrong content or rephrase sources inaccurately [2]. It can also misinterpret correct sources. For example, a rhetorical book title was turned into a false claim about a US president [1].
3. **Latency and cost.** The embedding, search, reranking and context-packaging steps each add delay. Longer prompts raise compute and token costs [2][3].
4. **Debugging and monitoring difficulty.** Errors can come from query interpretation, retrieval, or how the model uses the context. Other failure points include source-document errors, prompt overload, embedding drift and inconsistent answers across runs [2].
5. **Operational complexity.** A RAG system needs an LLM, vector databases, retrievers and orchestration layers. Document-level access control adds further complexity [2].
6. **Security and privacy.** Without access control at retrieval time, grounded answers can leak sensitive content. Prompt injection through retrieved documents is a risk, so retrieved text should be treated as untrusted [2][3].
7. **Regulated domains.** Finance, healthcare and law need auditability, citation fidelity and frequent updates [2]. Reviews of RAG in healthcare note continuing challenges with evaluation and clinical reliability [1].

## Mitigations and trends
- Fine-tuning can complement RAG. It changes model behaviour or style, while RAG supplies fresh knowledge [2][3].
- Agentic RAG breaks a query into sub-queries and retrieves iteratively [2][3].
- Hybrid search, reranking and multimodal retrieval are also used [1][2].
- Long-context models may reduce the need for RAG in some cases, but retrieval remains important for large or changing knowledge bases [2].

## Caveats
Sources [2] and [3] are an analyst article and vendor documentation, so some of the limitations list reflects practitioner experience rather than benchmarks. I did not read the academic surveys that appeared in the search results.

## Sources

1. [Retrieval-augmented generation - Wikipedia](https://en.wikipedia.org/wiki/Retrieval-augmented_generation)
2. [Understanding the limitations and challenges of RAG systems (TechTarget)](https://www.techtarget.com/searchenterpriseai/tip/Understanding-the-limitations-and-challenges-of-RAG-systems)
3. [Retrieval augmented generation (RAG) and indexes in Microsoft Foundry](https://learn.microsoft.com/en-us/azure/foundry/concepts/retrieval-augmented-generation)
