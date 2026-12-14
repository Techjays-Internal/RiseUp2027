# References

The published work these pages build on, grouped by the page that uses it.
Each entry was checked on 2026-12-04 against its publisher, arXiv or
standards page. The one book chapter (Tulving) was checked against
independent bibliographic listings. Each entry has one line on why it
matters here.

These works support the ideas. None of them establishes that the approach
in this repo works. That is still a hypothesis
(see [08](08-scope-success-risks.md#hypotheses)).

## Why similarity falls short (page 02)

<a id="smyth-keane-1998"></a>
**Smyth, B. and Keane, M. T. (1998).** Adaptation-guided retrieval:
questioning the similarity assumption in reasoning. *Artificial
Intelligence*, 102(2), 249-293.
[doi:10.1016/S0004-3702(98)00059-9](https://doi.org/10.1016/S0004-3702(98)00059-9).
Why here: the most similar past case is not necessarily the most useful one.

<a id="gentner-1983"></a>
**Gentner, D. (1983).** Structure-mapping: a theoretical framework for
analogy. *Cognitive Science*, 7(2), 155-170.
[doi:10.1207/s15516709cog0702_3](https://doi.org/10.1207/s15516709cog0702_3).
Why here: a useful analogy matches relationships, not surface features.

<a id="zhang-2026"></a>
**Zhang, H., Tang, M., Bi, K. and Guo, J. (2026).** Beyond relevance:
utility-centric retrieval in the LLM era. Tutorial, accepted at SIGIR 2026.
[arXiv:2604.08920](https://arxiv.org/abs/2604.08920).
Why here: frames the shift from "is it on topic?" to "does it help the task?".

<a id="chopra-2026"></a>
**Chopra, H., Chintalapudi, K. K., Nath, S., White, R. W. and Shah, C.
(2026).** Thinking ahead: prospection-guided retrieval of memory with
language models. Preprint.
[arXiv:2605.14177](https://arxiv.org/abs/2605.14177).
Why here: finds memories far from the query by imagining the next steps of
the task and searching for those.

## Representing knowledge (page 03)

<a id="prov-o"></a>
**W3C (2013).** PROV-O: the PROV ontology. W3C Recommendation, 30 April
2013. [w3.org/TR/prov-o](https://www.w3.org/TR/prov-o/).
Why here: a standard vocabulary for what an item was derived from, what
produced it, and who is responsible.

<a id="doyle-1979"></a>
**Doyle, J. (1979).** A truth maintenance system. *Artificial
Intelligence*, 12(3), 231-272.
[doi:10.1016/0004-3702(79)90008-0](https://doi.org/10.1016/0004-3702(79)90008-0).
Why here: keep the reasons for each belief, so beliefs can be revised
without rewriting history.

<a id="tulving-1972"></a>
**Tulving, E. (1972).** Episodic and semantic memory. In E. Tulving and W.
Donaldson (Eds.), *Organization of Memory* (pp. 381-403). Academic Press.
Why here: memory of specific events and general knowledge are different
things, and the store keeps both.

<a id="edge-2024"></a>
**Edge, D., Trinh, H., Cheng, N., Bradley, J., Chao, A., and others
(2024).** From local to global: a graph RAG approach to query-focused
summarization. [arXiv:2404.16130](https://arxiv.org/abs/2404.16130).
Why here: shows that a model can turn raw text into a graph of entities,
relations and summaries, aimed at questions about a whole corpus.

<a id="bao-2026"></a>
**Bao, Z., Zhang, S., Zhang, H., Lou, S., Wen, M. and Luo, M. (2026).** Is
complex agentic memory always needed? Naive RAG is stronger than we
thought. Preprint. [arXiv:2610.30755](https://arxiv.org/abs/2610.30755).
Why here: a plain retrieval baseline over raw history ranked first in six
of seven settings. Keep the raw records, and use a strong baseline. Also
used on page 08.

## Gathering by utility (page 04)

<a id="russell-norvig"></a>
**Russell, S. and Norvig, P.** *Artificial Intelligence: A Modern
Approach*, 4th edition. Chapter 16, "Making Simple Decisions".
[aima.cs.berkeley.edu](https://aima.cs.berkeley.edu/).
Why here: the definition of the value of information, and the agent that
gathers evidence only while it is worth its cost.

<a id="golovin-krause-2010"></a>
**Golovin, D. and Krause, A. (2010).** Adaptive submodularity: theory and
applications in active learning and stochastic optimization.
[arXiv:1003.3967](https://arxiv.org/abs/1003.3967).
Why here: when picking one item at a time is provably close to the best
set, and the condition that requires. Cited by its arXiv record, first
posted in 2010, because that is the record that was checked.

<a id="qu-2025"></a>
**Qu, C., Dai, S., Cai, H., Cheng, Y., Xu, J., Wang, S. and Yin, D.
(2025).** Uplift-RAG: uplift-driven knowledge preference alignment for
retrieval-augmented generation. *Findings of the Association for
Computational Linguistics: EMNLP 2025*, 9632-9644.
[aclanthology.org/2025.findings-emnlp.511](https://aclanthology.org/2025.findings-emnlp.511/).
Why here: defines a document's utility as its marginal benefit over what
the model already knows, and selects documents by it.

<a id="nogueira-2019"></a>
**Nogueira, R., Yang, W., Lin, J. and Cho, K. (2019).** Document expansion
by query prediction. [arXiv:1904.08375](https://arxiv.org/abs/1904.08375).
Why here: predicting at indexing time which queries a document might
answer, the precedent for tagging claims with their future uses.
