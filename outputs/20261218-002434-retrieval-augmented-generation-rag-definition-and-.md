# Retrieval-augmented generation (RAG): definition and limitations

## Summary
RAG is a technique that lets a large language model (LLM) look up information in external sources before it answers. The model then bases its answer on that material as well as on its training data [1][3]. The idea was introduced in a 2020 paper [1]. RAG reduces hallucinations, but it doesn't remove them. Its quality depends heavily on retrieval, and it adds cost, latency and complexity.

## What it is and how it works
- **Retrieve:** the system queries an index or data store for content relevant to the user's question. Content is typically chunked and turned into embeddings in a vector database. Keyword, semantic or hybrid search can also be used [1][3].
- **Augment:** the question and the retrieved passages are combined into one prompt [1][3].
- **Generate:** the LLM answers using that grounding data and can cite its sources [1][3].
- **Benefits:**
  - It gives access to private or up-to-date data without retraining the model [1][3].
  - It lets the answer cite sources, so users can check them [1].
  - It can reduce hallucinations [1].
- **Newer variant:** agentic RAG uses a model to split a complex request into several sub-queries and run them in parallel [3].

## Main limitations
1. **Retrieval quality.** If the retriever misses key documents or returns irrelevant ones, answers suffer. This is especially likely with domain-specific language [2][3]. Poor chunking, embedding choices or index design make it worse [3].
2. **Residual hallucination and misreading.**
   - RAG reduces hallucination but doesn't eliminate it [1][2].
   - If the retrieved context is incomplete or ambiguous, the model may fill the gaps with plausible but wrong content [2].
   - The model can also misread correct sources. One example is a response that took a rhetorical book title as a statement of fact [1].
3. **Latency and cost.** Embedding, vector search, reranking and longer prompts all add delay and token cost [2][3].
4. **Debugging and monitoring difficulty.**
   - Errors can come from query interpretation, retrieval or generation [2].
   - Other failure modes include errors in source documents, prompt overload, embedding drift and inconsistent answers across runs [2].
5. **Operational complexity.** A RAG system has many parts: the LLM, vector stores, retrievers and orchestration. Document-level access control adds more [2].
6. **Security and privacy.**
   - Without access control at retrieval time, grounded answers can leak sensitive content [2][3].
   - Retrieved text can carry prompt-injection attacks, so it should be treated as untrusted input [2][3].
7. **Regulated domains.** Finance, healthcare and law need auditability, citation fidelity and frequent updates [2].

## Caveats
Sources agree on the main limitations. The TechTarget article [2] and the Microsoft documentation [3] are practitioner and vendor guidance, not benchmarks. This report doesn't quantify how often these failures occur. Wikipedia [1] is a secondary source.

## Sources

1. [Retrieval-augmented generation - Wikipedia](https://en.wikipedia.org/wiki/Retrieval-augmented_generation)
2. [Understanding the limitations and challenges of RAG systems (TechTarget)](https://www.techtarget.com/searchenterpriseai/tip/Understanding-the-limitations-and-challenges-of-RAG-systems)
3. [Retrieval augmented generation (RAG) and indexes in Microsoft Foundry](https://learn.microsoft.com/en-us/azure/foundry/concepts/retrieval-augmented-generation)
