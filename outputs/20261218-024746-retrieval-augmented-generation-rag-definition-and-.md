# Retrieval-Augmented Generation (RAG): Definition and Main Limitations

## Summary

Retrieval-augmented generation (RAG) is an architecture that connects a large language model (LLM) to an external knowledge source. At question time, the system retrieves relevant documents and passes them to the model, which writes its answer using that material. RAG reduces hallucinations and stale answers and avoids retraining, but it does not eliminate errors. Its quality depends heavily on retrieval, data quality, and how the model uses the retrieved text.

## What RAG is

- **Core idea:** LLMs normally rely only on their static training data. RAG lets them "refer to a specified set of documents, then respond to user queries," so they can use non-public, domain-specific, or updated information [1].
- **Origin:** The term was introduced in a 2020 paper describing a parametric language model combined with non-parametric external memory accessed through retrieval at inference time [1].
- **Typical pipeline:** Source data is converted into embeddings (numerical vectors) and stored in a vector database. For a query, a retriever selects the most relevant documents, which are added to the prompt. The LLM then generates an answer from the query plus the retrieved text. Some systems add re-ranking or context selection [1][2].
- **Why it is used:** Organizations can update knowledge by changing the external data rather than retraining or fine-tuning the model, which saves cost. RAG answers can also cite sources so users can verify them [1][2].

## Main limitations

1. **Retrieval quality limits answer quality.** A RAG system retrieves by semantic similarity and may return documents that look related but are not the right ones for the task. It lacks iterative reasoning, i.e., reformulating the search after reading the user's context [3].
2. **Dependence on how data is organized.** Poorly catalogued, unstructured, or badly tagged data makes retrieval harder and less reliable [3].
3. **Garbage in, garbage out.** Retrieved content can be outdated, incomplete, or biased, and the system has no inherent way to detect this. It passes the flawed content to the model [3].
4. **Errors can still occur even with correct sources.** The model may misinterpret retrieved context. One documented example: a model cited a rhetorical chapter title as fact, producing a false claim even though the source was real [1].
5. **RAG reduces but does not remove hallucination.** IBM notes that while RAG can reduce hallucination risk, it "cannot make a model error-proof" [2].
6. **Security risks of the knowledge store.** Vector databases can be attacked; if breached, especially when unencrypted, embeddings may be reversed to recover original data [2].
7. **Evaluation is hard.** RAG's hybrid structure (retriever plus generator) and dynamic knowledge sources make it difficult to measure relevance, accuracy, and faithfulness. A 2024 survey reviews the limits of current RAG benchmarks [4].
8. **Domain reliability concerns.** In healthcare, for example, reviews note continuing challenges around evaluation, ethics, and clinical reliability [1].

## Notes and uncertainty

- The sources I read describe these limitations qualitatively; none provided comprehensive quantitative error rates, so the relative importance of each limitation will vary by application.
- The Wikipedia article is a secondary, community-edited source; its claims are attributed to other sources where possible, and I used it mainly for definitions and examples.
- One source I attempted (a 2026 WIREs review) was inaccessible (HTTP 403), so I did not rely on it.
- Some sources (e.g., the Towards Data Science article) are opinion/tutorial pieces rather than peer-reviewed studies.

## Sources
[1] Wikipedia, "Retrieval-augmented generation." https://en.wikipedia.org/wiki/Retrieval-augmented_generation
[2] IBM, "What is RAG (Retrieval Augmented Generation)?" https://www.ibm.com/think/topics/retrieval-augmented-generation
[3] Towards Data Science, "The Limitations and Advantages of Retrieval Augmented Generation (RAG)." https://towardsdatascience.com/the-limitations-and-advantages-of-retrieval-augmented-generation-rag-9ec9b4ae3729/
[4] Yu et al., "Evaluation of Retrieval-Augmented Generation: A Survey," arXiv:2405.07437. https://arxiv.org/abs/2405.07437

## Sources

1. [Retrieval-augmented generation - Wikipedia](https://en.wikipedia.org/wiki/Retrieval-augmented_generation)
2. [What is RAG (Retrieval Augmented Generation)? - IBM](https://www.ibm.com/think/topics/retrieval-augmented-generation)
3. [The Limitations and Advantages of Retrieval Augmented Generation (RAG) - Towards Data Science](https://towardsdatascience.com/the-limitations-and-advantages-of-retrieval-augmented-generation-rag-9ec9b4ae3729/)
4. [Evaluation of Retrieval-Augmented Generation: A Survey - arXiv](https://arxiv.org/abs/2405.07437)
