# Retrieval-Augmented Generation (RAG): definition and limitations

## Summary
RAG combines a language model with an external knowledge source. At query time the system retrieves relevant documents and the model uses them to generate its answer. This differs from relying only on what the model memorized during training.

## What it is
- The term comes from Lewis et al. (2020). They combined a pre-trained seq2seq model (parametric memory) with a dense vector index of Wikipedia (non-parametric memory). A neural retriever accessed that index [1].
- The motivation was that language models are limited in accessing and precisely manipulating knowledge. They also struggle to provide provenance for their outputs and to update their world knowledge [1].
- Reported results: state-of-the-art on three open-domain QA tasks. Generated text was more specific, diverse and factual than that of a parametric-only baseline [1].
- Practical benefits include access to current information beyond the training cutoff, and to domain-specific or confidential data [2].

## Main limitations
These come mainly from one practitioner article [2], so treat them as a partial list.
1. **Weak iterative reasoning.** Basic RAG retrieves what is semantically similar to the query. It does not judge whether that material is what is actually needed, and it does not refine its search over several steps [2].
2. **Dependence on data organization.** Retrieval quality depends on how the data is structured, indexed and tagged. Poorly organized sources make it hard to surface the right documents [2].
3. **Garbage in, garbage out.** The system cannot tell when retrieved content is outdated, incomplete or biased. It passes that content to the model [2].
4. **Security and privacy.** Sending internal data to externally hosted models carries risk [2].

## Caveats
- I read only the original paper and one blog article. I did not read the surveys that turned up in search, for example on agentic RAG. They likely cover further limitations such as retrieval noise, context-length limits, latency and cost, and evaluation difficulty. I did not verify those here.
- Agentic or iterative RAG variants are intended to address the reasoning limitation, but I did not confirm how well they do.

## Sources

1. [Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks](https://arxiv.org/abs/2005.11401)
2. [The Limitations and Advantages of Retrieval Augmented Generation (RAG)](https://towardsdatascience.com/the-limitations-and-advantages-of-retrieval-augmented-generation-rag-9ec9b4ae3729/)
