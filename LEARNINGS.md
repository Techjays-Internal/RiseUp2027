# Learning log: Week 3

Public projects studied this week, what we took into BOS, what we changed and why.
All facts below were read from the project's own README, docs or source on 2026-12-18 (URLs given);
anything I could not verify is marked *unverified*. **No code was copied** from either project: we took patterns only,
so there is nothing to attribute beyond this log. Both are Apache License 2.0.

---

## HolmesGPT (github.com/HolmesGPT/holmesgpt) — Apache-2.0

**What we read:** the README, the `holmes/plugins/toolsets/` tree, `kubernetes.yaml`, and the evals docs
(`docs/development/evaluations/`) with the `tests/llm/fixtures/test_ask_holmes/01_how_many_pods` example.

**What it does (verified):**
- An agentic loop that queries live observability data through **toolsets**
  ([README](https://raw.githubusercontent.com/HolmesGPT/holmesgpt/master/README.md)).
- Toolsets are declared either as YAML (e.g. `kubernetes.yaml`, `docker.yaml`, `helm.yaml`) or as code directories (`prometheus`, `grafana`, ...)
  ([toolsets dir](https://github.com/HolmesGPT/holmesgpt/tree/master/holmes/plugins/toolsets)). A YAML toolset has `description`, `prerequisites`,
  `llm_instructions` and `tools`; each tool has `name`, `description`, `parameters` and a fixed `command` or `script`
  ([kubernetes.yaml](https://raw.githubusercontent.com/HolmesGPT/holmesgpt/master/holmes/plugins/toolsets/kubernetes.yaml)).
- Limiting actions: the README says "By design, HolmesGPT has read-only access and respects RBAC permissions". In `kubernetes.yaml` the guardrails are namespace-regex
  validation, a comment about sanitising shell params, a *disabled* generic HTTP-GET tool (kept off so the LLM does not get arbitrary HTTP), and output summarisation.
  The README also lists a remediation toolset (scaling, rollbacks, resource edits) and PR creation, and I found **no per-tool approval step** described.
- Evals: fixtures under `tests/llm/fixtures/`, each case with `test_case.yaml` (`user_prompt`, `expected_output` as a list of required elements, `before_test`/`after_test`, tags)
  ([adding-evals](https://raw.githubusercontent.com/HolmesGPT/holmesgpt/master/docs/development/evaluations/adding-evals.md)). **"An LLM judges whether tests pass."** Runs are repeated
  (`ITERATIONS=10` recommended) and tracked in Braintrust. The example case applies Kubernetes manifests in `before_test`, i.e. it needs a live cluster.
  Whether tool outputs can be replayed offline: *unverified* (the docs I read do not mention mocks).

**What we took into BOS:**
1. **Declarative, read-only evidence tools with a fixed shape** (name, description, typed params). Ours are Python methods with a TOOL_SPECS allow-list instead of YAML,
   because our "cluster" is a recorded incident directory, not a live system. `call_tool()` refuses any name not in the allow-list.
2. **A deliberately *disabled* generic tool.** Holmes keeps arbitrary HTTP GET off. Our equivalent: no tool takes a path, URL or command; services are matched against a fixed list
   (tested against traversal in `tests/test_store.py`).
3. **Eval cases as data with expected facts.** Our `answers/<id>.json` plays the role of `expected_output`.

**What we changed and why:**
- **Scoring is deterministic, not LLM-judged.** Holmes needs a judge model (and a classifier key for non-OpenAI models). We constrain the agent to a fixed root-cause taxonomy and compare ids,
  so the score is reproducible with no judge and no key.
- **Replayable evals.** Holmes' evals run against live clusters and live models. We record every LLM request/response in a cassette and replay it, so a reviewer with no GPU and no account
  regenerates the exact numbers.
- **Approval gate in code.** Holmes advertises read-only by design but lists write toolsets with no approval step. BOS's agent can only *propose* a runbook; execution needs a signed, expiring, single-use human approval.

**What we did NOT copy:** its write toolsets (remediation, PR creation) and the LLM judge.

---

## K8sGPT (github.com/k8sgpt-ai/k8sgpt) — Apache-2.0

**What we read:** the README, `pkg/analyzer/analyzer.go`, `pkg/analyzer/pod.go`, `pkg/common/types.go`.

**What it does (verified):**
- Evidence comes from **compiled-in analyzers** (`coreAnalyzerMap` with 14, `additionalAnalyzerMap` with 20; each is an `IAnalyzer`)
  ([analyzer.go](https://raw.githubusercontent.com/k8sgpt-ai/k8sgpt/main/pkg/analyzer/analyzer.go)). The README says SRE experience is "codified into its analyzers". It documents **no metrics or deploy-history source**.
- `pod.go` only calls `Pods().List` and `Events().List` (read calls), but the README has **no explicit read-only guarantee**; read-only is my inference from the files I read.
- Output is a `Result` (`kind`, `name`, `error []Failure`, `details` = the AI explanation) with `Failure{Text, KubernetesDoc, Sensitive[]}`
  ([types.go](https://raw.githubusercontent.com/k8sgpt-ai/k8sgpt/main/pkg/common/types.go)). **There is no confidence field.**
- Remediation is text only (`--explain`); I found no auto-apply. Anonymisation is opt-in (`--anonymize`) and the README lists kinds that are not masked (Pod, Log, ReplicaSet, PVC, Events).
- An evaluation harness: *unverified* (not looked at).

**What we took into BOS:**
1. **Deterministic findings first, LLM second.** K8sGPT's analyzers produce the facts; the LLM only explains. We copy the *shape*: every tool returns facts with stable evidence ids, and a hypothesis
   is only accepted if every id it cites was actually returned by a tool (`validate_final`, "grounded" column in the results). Our rule-based baseline (`bosops/rules_agent.py`) is the
   "analyzer-only" version of the same idea, and the LLM has to beat it.
2. **Structured result with explicit failure entries.** Our hypothesis object adds what K8sGPT lacks: `confidence`, `confirm_with` and `rule_out_if` (the playbook requires them).

**What we changed and why:** K8sGPT has no confidence and no way to say "not enough evidence". We added an `insufficient_evidence` outcome (low confidence, no action) and report
calibration (Brier, confident-wrong count) so a wrong-but-sure agent is visible.

**Warning we took from its README:** anonymisation misses events/logs. BOS data sent to a *hosted* model could leak names. We therefore run the agent on a **local** model and use synthetic data.

---

## Not studied this week (said plainly)
Langfuse/Dify-style packaging and terraform-aws-modules were Week 1 topics; Week 1 was skipped and Terraform is on hold (HCSEC-2026-64).
