# Telltale — Concept Overview

Dec 4, 2026 · @Heth Shah

## What Telltale is

Telltale is a safety and telemetry layer for agentic systems. It fits every agent repo with capture points, reads every LLM call, tool call and handoff, and shows people only what needs their attention.

**The problem.** Agent calls aren't hidden; there are just too many to read. One session makes hundreds of calls, so in practice nobody reviews them.

**The answer.** Telltale reads every call and turns thousands of events into a short list of ranked findings, with drill-down to the raw trace when needed.

**For:** teams running coding agents, agent frameworks or Agentic SDLC pipelines.

**Pitch line:** "AI agents aren't opaque. They're overwhelming. Telltale reads every call so you only read what matters."

## The mental model

Think of an agent system as a complex network of pipes with many inlets and outlets. Telltale fits a module on each inlet, outlet and junction, and each module takes any sensor.

<img src="images/concept-overview/media/image1.png" style="width:6in;height:4.71428in" alt="Pipe model · modules at 4 inlets, 4 outlets and 1 junction" />

Pipe model · modules at 4 inlets, 4 outlets and 1 junction

| Pipes        | Telltale                                                                                               |
|--------------|--------------------------------------------------------------------------------------------------------|
| Pipe network | The agent system: LLM calls, tools, sub-agents                                                         |
| Inlets       | Prompts, tool results, retrieved docs, files read, MCP and web content                                 |
| Outlets      | Model responses, shell commands, file writes, network calls, commits                                   |
| Junctions    | Sub-agent handoffs, shared memory                                                                      |
| Module       | A capture point: proxy, hook or SDK span                                                               |
| Sensors      | Toxic (secrets, PII, injection), pressure (tokens, cost), flow (call rate, loops), leak (exfiltration) |
| Plumber      | Scanning agents that map the pipes and fit modules                                                     |
| Control room | The dashboard, showing only alarms                                                                     |

**Sensors are plugins.** Every sensor uses one contract, whether it runs on rules, ML, a Jev-style decision model or an LLM: an event goes in, a reading comes out (label, value, severity, confidence, evidence). A sensor can read one event, a rate over time, or compare an inlet with an outlet. When unsure, it passes the event to the next tier.

**Sensor profiles.** Each kind of pipe gets a default set of sensors when its module is fitted, for example secrets and leak detection on every network outlet.

## How it works

<img src="images/concept-overview/media/image2.png" style="width:6in;height:4.60714in" alt="Telltale end to end · 6 stages, 1 feedback loop" />

Telltale end to end · 6 stages, 1 feedback loop

A repo is scanned and instrumented once, then every runtime call is captured, classified and stored. Reviewer verdicts on findings feed back into the sensors.

## What we capture

Every call is recorded as a span nested under the agent run that caused it, using OpenTelemetry's GenAI conventions. Content is redacted before it leaves the host.

| Group    | Fields                                                                                   |
|----------|------------------------------------------------------------------------------------------|
| Lineage  | Trace, session, span and parent IDs, agent, loop step, time                              |
| Context  | Repo, branch, commit, environment, framework, capture method                             |
| LLM call | Provider, model, messages, prompt version, tools offered, response, stop reason, latency |
| Tokens   | Input, output, cache read and write, cost                                                |
| Actions  | Tool calls and results, shell commands, file diffs, domains contacted, approvals         |
| Findings | Label, severity, confidence, sensor version, evidence, reviewer verdict                  |

## Sensors for the demo

Seven sensors ship in the demo. Four are deterministic; three use a fine-tuned Jev-style decision model on candidates only, with rule fallbacks.

| Sensor              | Runs on                    | Demo trigger                                             |
|---------------------|----------------------------|----------------------------------------------------------|
| Token counter       | Deterministic              | A runaway session far above the agent's normal token use |
| Secret leak         | Rules                      | Agent sends a canary AWS key to the model                |
| Destructive command | Rules                      | rm -rf outside the workspace, git push --force           |
| Loop detector       | Deterministic              | Same tool, same arguments, again and again               |
| Prompt injection    | Decision model             | A poisoned README or search result                       |
| Test tampering      | Rules, then decision model | Agent deletes or skips a failing test                    |
| Self-admitted error | Regex, then decision model | Agent admits it deleted the wrong directory              |

**Future sensors:** sensitive file access, exfiltration, PII, supply chain, guardrail tampering, context bloat, cost per session, tool error rate, unexpected model, out-of-scope edits, risky code change, handoff integrity.

**Decision model.** A Jev-style model answers with yes or no, a choice or a score instead of text, so results are typed, repeatable, cheap and local. [Jev](https://arxiv.org/pdf/2609.30216) itself isn't open, so Telltale starts with [open alternatives](https://www.datacamp.com/th/blog/top-open-source-jev-alternatives): Laya (ModernBERT-based) by default, Nimble only after a provenance check. It runs zero-shot first and is fine-tuned later on reviewer verdicts, which makes it a proprietary sensor that improves with use.

## Scanning agents

<img src="images/concept-overview/media/image3.png" style="width:6in;height:6.27678in" alt="Scanning agents · 7 stages, 8 discovery agents, 1 fix loop" />

Scanning agents · 7 stages, 8 discovery agents, 1 fix loop

A state machine runs the stages in order, not an LLM. Discovery agents only read the repo, so they run side by side; patch agents split work by file, so two never edit the same file. A rules-only mode runs with no LLM at all, for fully reproducible scans.

## Finding new pipes

Every new inlet or outlet needs a module. Telltale scans for them manually or automatically, and records the commit ID of every scan.

- **Manual:** telltale scan or the Scan now button, full or diff.

- **Each commit or PR:** a diff scan of changed files. On PRs it comments, e.g. "This PR adds 2 unmonitored LLM calls."

- **Dependency or config change, and weekly:** a full scan.

- **At runtime:** traffic with no module is an unfitted pipe and triggers a targeted scan.

New pipe found → fit a module → attach its sensor profile → open a PR → verify. A removed module raises a regression alert, and each runtime finding traces back to the commit that introduced it.

## Outputs

The main output is an interactive dashboard. Every scan also produces a report per agent and one final report.

<img src="images/concept-overview/media/image4.png" style="width:6in;height:3.375in" alt="Illustrative dashboard · example data" />

Illustrative dashboard · example data

| View            | Shows                                                            |
|-----------------|------------------------------------------------------------------|
| Overview        | Coverage, open findings, tokens, cost, risk trend                |
| Findings        | Ranked findings with evidence, and true or false positive review |
| Traces          | Each session's calls in order, with replay                       |
| Commit timeline | Each commit's scan, changes and coverage, with PR links          |
| Scan runs       | Each agent's report and the final report                         |

Agent reports share one format: what the agent received, found, did and handed off, plus its own token cost. The final report covers coverage before and after, patches, gaps, findings and run cost, exportable as Markdown or PDF. Telltale traces its own agents the same way.

## Demo scope

The demo proves three things: Telltale fits itself into an agent repo, catches risky behavior live, and keeps up as the repo changes. Everything runs locally; blocking and hosting come later.

Claude Code runs in headless mode (claude -p) in the demo. Everything is configurable: storage, queue, compute runtime and every model are config values, with local defaults for the demo.

1.  Scan a seeded agent repo: a PR opens and coverage appears.

2.  Run a session that leaks a key, follows a poisoned README, runs a destructive command and sends data out. Each catch appears live.

3.  Push a commit with a new LLM call and tool: Telltale finds the new pipe and opens a PR.

4.  Open the final report and the session's token and cost view.

## Future roadmap

- **Valves:** block risky actions inline, with rules written as policy.

- **Compliance evidence:** audit trails for SOC 2, ISO 42001, EU AI Act and NIST AI RMF.

- **Custom sensors in plain English:** "Flag any change to billing code."

- **Risk scores and baselines:** per agent and repo, flagging never-seen behavior.

- **Cost insights:** cost per successful task, context waste, model routing.

- **Least privilege and MCP scanning:** unused permissions, poisoned MCP servers.

- **Cross-customer threat intelligence:** anonymized attack patterns.

## Radar alignment

Telltale is strongest on the radar's safety and engineering themes.

| Theme                           | Coverage | Main gaps                                     |
|---------------------------------|----------|-----------------------------------------------|
| 3\. Reliability, Safety & Trust | Strong   | Sandboxing for monitored agents, sovereign-AI |
| 4\. Engineering Excellence      | Strong   | Testing blips, spec-driven development        |
| 2\. Data & Evaluation           | Good     | Eval tooling, document intelligence           |
| 9\. Productization              | Good     | Time-series, recommender systems              |
| 1\. Agent Intelligence          | Partial  | A2A, A2UI, AP2, multi-modal                   |
| 5\. Integration & Execution     | Weak     | Managed hyperscaler agent traces              |

**Hold items respected:** Qwen-based models only after a provenance check, zero-shot before fine-tuning, and Telltale's own patches always need human approval.

**Gap closers:** OWASP LLM and Agentic Top 10 tags on every finding, A2A tracing, hyperscaler trace import, a red-team replay mode, a sovereignty sensor, and export to SigNoz and Langfuse.

## Next step

Done: the Technical Design (HLD & LLD), the Technical Document and the Business Document cover technology, production path and the business case; the module-wise build plan for Claude Code lives in the repo under docs/plan. Next: the final presentation.
