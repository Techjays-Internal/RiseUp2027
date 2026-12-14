# Retrieval-augmented generation (RAG): definition and limitations

## Summary
Retrieval-augmented generation (RAG) lets a large language model (LLM) retrieve information from external sources, such as documents, databases or the web. It uses that information to answer a query, in addition to what it learned in training. The term comes from a 2020 paper [1]. RAG reduces some LLM problems but doesn't remove them.

## What it is
- Source documents are usually converted to embeddings and stored in a vector database. At query time a retriever picks the most relevant documents. They are added to the prompt, and the LLM generates an answer from the query plus that context [1].
- Benefits: access to private or up-to-date data, less need for retraining, fewer hallucinations, and citable sources that users can check [1][3].

## Main limitations
1. **Retrieval quality.** If the retriever misses key documents or returns irrelevant ones, the answer suffers. Domain-specific language is a common trouble spot [2]. Retrieval also depends heavily on how well the data is organised, catalogued and tagged [3].
2. **Residual hallucination and misreading.** RAG reduces hallucinations but doesn't eliminate them. The model may fill gaps with plausible but wrong content or misparaphrase sources [2]. It can also misread correct sources. One example is a rhetorical book title that was turned into a false claim [1].
3. **Garbage in, garbage out.** Retrieval can't tell that source data is outdated, incomplete or biased, so it passes the flaws on to the model [2][3].
4. **Limited reasoning.** Basic RAG retrieves by semantic similarity and lacks iterative reasoning. It can't first work out what is needed and then refine its search [3]. "Agentic" RAG, with multi-step retrieval, is an emerging way to address this [2].
5. **Latency and cost.** Each pipeline stage (embedding, vector search, reranking) adds delay, and longer prompts increase compute cost [2].
6. **Complexity and debugging.** Errors can come from the query, the retrieval or the generation step. Teams must manage vector databases, retrievers and orchestration, and monitor failure modes such as embedding drift, prompt overload and inconsistent answers across runs [2].
7. **Security and privacy.** Access control must be enforced at retrieval time. Prompt injection through retrieved content is a risk. Sending sensitive data to externally hosted models also carries risk [2][3].

## Caveats
Two of the three sources are practitioner or analyst commentary rather than peer-reviewed benchmarks, and one is Wikipedia. They broadly agree, but I didn't quantify how often these failures occur.

## Sources

1. [Retrieval-augmented generation - Wikipedia](https://en.wikipedia.org/wiki/Retrieval-augmented_generation)
2. [Understanding the limitations and challenges of RAG systems (TechTarget)](https://www.techtarget.com/searchenterpriseai/tip/Understanding-the-limitations-and-challenges-of-RAG-systems)
3. [The Limitations and Advantages of Retrieval Augmented Generation (Towards Data Science)](https://towardsdatascience.com/the-limitations-and-advantages-of-retrieval-augmented-generation-rag-9ec9b4ae3729/)
