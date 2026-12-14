# Retrieval-augmented generation (RAG): definition and limitations

## Summary
RAG is a technique that supplies a large language model (LLM) with information retrieved from an external knowledge source (documents, databases) at query time. The model then grounds its answer in that information. It was developed to address LLM problems such as hallucination, outdated knowledge, and untraceable reasoning [1]. It can also bring in domain-specific or confidential data and keep answers current without retraining the model [1][3]. Typical pipelines involve embedding, vector search, reranking, and packing context into the prompt [2].

## Main limitations
- **Retrieval quality.** Output is only as good as what the retriever finds. Retrievers can miss key documents or return irrelevant ones, especially with domain-specific language [2].
- **Residual hallucination.** RAG reduces hallucinations but does not eliminate them. If the retrieved context is incomplete or ambiguous, the model may fill the gaps with plausible but wrong content, or misparaphrase the sources [2].
- **Data quality and organization.** Outdated, incomplete, or biased source data is passed through unchecked. Poorly structured or poorly tagged corpora also degrade retrieval [3].
- **Limited iterative reasoning.** Standard RAG retrieves by semantic similarity to the query. It does not reason about what it actually needs, as when a question depends on first understanding a specific document [3]. Agentic RAG, which uses multi-step retrieval and sub-queries, is an emerging response [2].
- **Latency and cost.** Each pipeline stage adds delay, and longer prompts increase compute time and cost [2].
- **Complexity and debugging.** Errors can come from query interpretation, retrieval, or generation. Systems have many failure points, such as embedding drift, prompt overload, and inconsistent answers across runs. Observability is hard [2].
- **Security and privacy.** Access control must be enforced at retrieval time. Prompt injection through retrieved content is a risk. Sending sensitive data to externally hosted models carries risk [2][3].

## Caveats
The sources are an analyst article and a blog post, plus a survey abstract. The survey says it discusses challenges, but I read only its abstract, not the full text. The limitations above come mainly from [2] and [3]. Claims about emerging mitigations such as agentic RAG and long-context models are also from [2] and are not independently verified.

The survey also covers the naive, advanced, and modular RAG paradigms [1].

## Sources

1. [Retrieval-Augmented Generation for Large Language Models: A Survey (arXiv)](https://arxiv.org/abs/2312.10997)
2. [Understanding the limitations and challenges of RAG systems (TechTarget)](https://www.techtarget.com/searchenterpriseai/tip/Understanding-the-limitations-and-challenges-of-RAG-systems)
3. [The Limitations and Advantages of Retrieval Augmented Generation (RAG) (Towards Data Science)](https://towardsdatascience.com/the-limitations-and-advantages-of-retrieval-augmented-generation-rag-9ec9b4ae3729/)
