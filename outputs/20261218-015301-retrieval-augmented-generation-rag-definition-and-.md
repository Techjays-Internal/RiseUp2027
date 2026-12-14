# Retrieval-augmented generation (RAG): definition and limitations

## Summary
RAG is a technique in which a large language model (LLM) is given relevant material retrieved from an external source (documents, databases, web). The model uses that material to answer, instead of relying only on its training data. The idea was introduced in a 2020 paper [1]. RAG reduces hallucination but doesn't eliminate it. It also adds quality, cost, complexity and security issues.

## What it is and how it works
- RAG lets an LLM use private, domain-specific or newly updated information that wasn't in its training data. It can also cite sources, so users can check the answers [1].
- Typical flow: **retrieve** (query an index or vector store, with documents usually stored as embeddings), **augment** (put the question and retrieved passages into the prompt), **generate** (the LLM answers using that context) [1][3].
- Compared with retraining or fine-tuning, RAG is cheaper for keeping knowledge current. You update the knowledge base, not the model [1]. Microsoft suggests fine-tuning to change model behaviour or style, and RAG for private or frequently changing data [3].
- Newer "agentic RAG" breaks a complex question into several sub-queries and runs them, often in parallel [2][3].

## Main limitations
1. **Retrieval quality.** Answers are only as good as the retrieved passages. Retrievers can miss key documents or return irrelevant ones, especially with domain-specific language [2]. Poor chunking, embeddings, indexing or prompt design also hurts results [3].
2. **Residual hallucination and misreading.** If the context is incomplete or ambiguous, the model may fill gaps with plausible but wrong content or misparaphrase the sources [2]. It can state falsehoods even from correct sources by misreading context. One example is a book chapter title phrased as a rhetorical question, which the model turned into a false claim [1].
3. **Latency and cost.** Embedding, vector search, reranking and longer prompts each add delay, compute and token cost [2][3].
4. **Debugging and monitoring difficulty.** Errors can come from query interpretation, retrieval, or how the model uses the context. Other failure modes include source-document errors, prompt overload, embedding drift and inconsistent answers across runs [2].
5. **Operational complexity.** A RAG system has many parts: LLM, vector database, retriever and orchestration. Document-level access control adds more work [2].
6. **Security and privacy.** Without retrieval-time access control, sensitive content can leak. Retrieved text can carry prompt-injection attacks, so it should be treated as untrusted input [2][3].
7. **Regulated domains.** Finance, healthcare and law need auditability, citation fidelity and up-to-date sources [2]. Healthcare reviews note continuing concerns about evaluation, ethics and clinical reliability [1].

## Caveats
Sources agree on the broad points. The TechTarget and Microsoft pages are practitioner and vendor guidance, not benchmarks, and I found no quantitative comparison of how much RAG reduces errors. My reading of the Microsoft page was truncated, so its mitigation section isn't covered. Mitigations such as hybrid search, reranking, agentic retrieval and fine-tuning are only mentioned briefly [1][2][3].

## Sources

1. [Retrieval-augmented generation - Wikipedia](https://en.wikipedia.org/wiki/Retrieval-augmented_generation)
2. [Understanding the limitations and challenges of RAG systems (TechTarget)](https://www.techtarget.com/searchenterpriseai/tip/Understanding-the-limitations-and-challenges-of-RAG-systems)
3. [Retrieval augmented generation (RAG) and indexes in Microsoft Foundry](https://learn.microsoft.com/en-us/azure/foundry/concepts/retrieval-augmented-generation)
