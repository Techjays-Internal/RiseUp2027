# Retrieval-augmented generation (RAG): definition and limitations

## Summary
RAG is a technique in which a large language model (LLM) first retrieves relevant information from an external source, then generates an answer grounded in it. The source can be documents, databases or the web. The idea was proposed in a 2020 paper [1]. RAG reduces some LLM problems, but it adds new failure modes and doesn't eliminate hallucination.

## What it is
- **Flow:** the usual flow has three steps. The system retrieves relevant content from an index or data store. It then combines that content with the user's question in a prompt. Finally, the model generates a response, optionally with citations [3].
- **Retrieval:** documents are typically converted to embeddings and stored in a vector database. Keyword, semantic or hybrid search can also be used [1][3].
- **Benefits:** RAG lets a model use private or up-to-date data without retraining. It can reduce hallucinations and let users verify sources [1][3].
- **Variant:** "agentic RAG" breaks a query into several sub-queries and runs them, often in parallel [2][3].

## Main limitations
1. **Retrieval quality.** If the retriever returns irrelevant or incomplete passages, answers suffer. Domain-specific language is a common cause [2][3]. Quality also depends on chunking, embeddings and indexing choices [3].
2. **Residual hallucination.** RAG reduces hallucination but doesn't eliminate it. The model may fill gaps with plausible but wrong content, or misrepresent retrieved text [2]. It can also misread context even when the source is correct. One cited example is a book chapter title, posed as a question, that was turned into a false statement [1].
3. **Source quality.** Errors in the indexed documents are reflected in the output [2].
4. **Latency and cost.** Embedding, vector search, reranking and longer prompts add delay and token cost [2][3].
5. **Complexity and debugging.** The stack has many parts, including the vector database, retriever and orchestration. It is hard to tell whether an error came from the query, the retrieval or the generation [2].
6. **Monitoring.** Failure points include prompt overload, embedding drift and inconsistent answers across runs [2].
7. **Security and privacy.** Without access control at retrieval time, sensitive content can leak. Prompt injection through retrieved content is also a risk, so retrieved text should be treated as untrusted [2][3].

## Caveats
Sources are a Wikipedia article, an industry-analyst article (TechTarget) and Microsoft vendor documentation. They agree on the main points. I didn't consult academic surveys or benchmarks, so I haven't quantified how often these failures occur.

## Sources

1. [Retrieval-augmented generation - Wikipedia](https://en.wikipedia.org/wiki/Retrieval-augmented_generation)
2. [Understanding the limitations and challenges of RAG systems (TechTarget)](https://www.techtarget.com/searchenterpriseai/tip/Understanding-the-limitations-and-challenges-of-RAG-systems)
3. [Retrieval augmented generation (RAG) and indexes in Microsoft Foundry](https://learn.microsoft.com/en-us/azure/foundry/concepts/retrieval-augmented-generation)
