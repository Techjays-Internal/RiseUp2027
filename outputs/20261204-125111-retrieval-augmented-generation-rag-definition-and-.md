# Retrieval-augmented generation (RAG): definition and limitations

## Summary
Retrieval-augmented generation (RAG) lets a large language model (LLM) retrieve information from external sources, such as documents, databases or the web. The model then uses that information to answer a query, in addition to what it learned in training [1]. The term comes from a 2020 paper that combined a parametric language model with a non-parametric external memory accessed at inference time [1].

## How it works
- Source data is typically converted to embeddings and stored in a vector database [1].
- For a query, a retriever selects the most relevant documents. These are added to the prompt, and the LLM generates an answer from the query plus the retrieved text [1].
- Benefits: it can use private or up-to-date data without retraining the model. It can cite sources so users can verify them, and it tends to reduce hallucinations [1].

## Main limitations
- **RAG reduces hallucination but does not eliminate it.** An LLM can still misread correct sources. Wikipedia gives an example where a rhetorical book title was turned into a false statement [1]. If the retrieved content is incomplete or ambiguous, the model may fill the gaps with plausible but wrong text [2].
- **Retrieval quality limits answer quality.** Retrievers can struggle with domain-specific language and miss key documents or return irrelevant ones [2]. Other retrieval problems include ambiguous words (for example "apple"), matching on broad similarity instead of specific details, and trouble telling closely related topics apart [3]. Errors in the source documents carry through to the answer [2].
- **Weak augmentation and generation.** Naive RAG can fail to synthesize the retrieved data, giving superficial answers [3]. Prompt token limits restrict how much context can be supplied, and the order of retrieved passages can change the response [3].
- **Latency and cost.** Embedding, vector search, reranking and context packaging each add delay. Longer prompts increase compute time and cost [2][3].
- **Hard to debug and evaluate.** Failures can come from query misinterpretation, poor retrieval or a mismatch between the retrieved context and the generation. This requires tracing across the whole pipeline [2].
- **Operational complexity and monitoring.** A RAG system needs vector stores, retrievers and orchestration layers, plus document-level access control. Failure points include prompt overload, embedding drift and inconsistent answers across runs [2].
- **Security and privacy.** Access control must be enforced at the retrieval step. Prompt injection through retrieved content or user queries is a risk. Regulated sectors such as finance, healthcare and law add compliance demands [2].

## Mitigations
Sources suggest the following:
- Hybrid and semantic search, query expansion and reranking.
- Multi-hop or agentic retrieval, and combining RAG with fine-tuning.
- Data cleaning and verification.
- Caching and human review.
- Continuous evaluation and monitoring.

TechTarget says longer-context models may sometimes reduce the need for RAG. It adds that retrieval remains important for large or frequently changing knowledge bases [2].

Caveat: these sources are general overviews rather than benchmarks, so the limitations above are qualitative. I did not find measured rates.

## Sources

1. [Retrieval-augmented generation - Wikipedia](https://en.wikipedia.org/wiki/Retrieval-augmented_generation)
2. [Understanding the limitations and challenges of RAG systems - TechTarget](https://www.techtarget.com/searchenterpriseai/tip/Understanding-the-limitations-and-challenges-of-RAG-systems)
3. [Retrieval Augmented Generation (RAG) limitations - UnfoldAI](https://unfoldai.com/rag-limitations/)
