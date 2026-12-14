# Retrieval-augmented generation (RAG): definition and limitations

## Summary
RAG is a technique that connects a large language model (LLM) to an external knowledge source at query time. The system retrieves relevant documents, adds them to the prompt, and the LLM generates an answer grounded in that material. This means the model's weights don't need retraining to reflect new or proprietary content. It also reduces hallucinations and can use up-to-date or confidential data [1][3]. I did not fetch a primary source such as the original RAG paper. The definition above is my synthesis of the fetched sources, which are all secondary.

## Main limitations
- **Retrieval quality is the bottleneck.** The retriever can miss key documents or return irrelevant ones, especially with domain-specific language [1]. It can confuse words with several meanings, match on broad similarity rather than specifics, and struggle to separate closely related topics in large corpora [2].
- **Hallucination is reduced, not eliminated.** If the retrieved context is incomplete or ambiguous, the model may fill gaps with plausible but wrong content. It can also misrepresent the sources [1].
- **Garbage in, garbage out.** RAG cannot tell whether source data is outdated, incomplete or biased, so it passes flaws through [3]. Poorly organised data and poor metadata also hurt retrieval [3].
- **Weak reasoning on complex queries.** Naive RAG lacks iterative reasoning. It fetches the semantically closest documents rather than first understanding the problem and then refining its search [3]. Augmentation can also be shallow [2]. Agentic or multi-step RAG is an emerging mitigation [1].
- **Context-window limits.** Prompts have a token limit, and excessive context can be truncated or corrupt the input. The order of the retrieved passages can also affect the answer [1][2].
- **Latency and cost.** Embedding, vector search, reranking and longer prompts each add delay and compute cost [1][2].
- **Debugging and operational complexity.** Errors can come from query interpretation, retrieval, or generation. The system needs many components (vector database, retriever, orchestration), and monitoring for issues such as embedding drift and inconsistent outputs [1].
- **Security and privacy.** Teams must enforce access control at retrieval time and guard against prompt injection hidden in retrieved content. Sending sensitive data to externally hosted LLMs carries risk [1][3].

## Caveats
The sources are practitioner and analyst articles, not systematic benchmarks. They agree broadly, but their lists of limitations are not exhaustive. The TechTarget and UnfoldAI pages also recommend mitigations, such as fine-tuning, reranking, query decomposition and caching. I did not verify these mitigations independently.

## Sources

1. [Understanding the limitations and challenges of RAG systems (TechTarget)](https://www.techtarget.com/searchenterpriseai/tip/Understanding-the-limitations-and-challenges-of-RAG-systems)
2. [Retrieval Augmented Generation (RAG) limitations (UnfoldAI)](https://unfoldai.com/rag-limitations/)
3. [The Limitations and Advantages of RAG (Towards Data Science)](https://towardsdatascience.com/the-limitations-and-advantages-of-retrieval-augmented-generation-rag-9ec9b4ae3729/)
