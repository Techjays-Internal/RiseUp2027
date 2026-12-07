# Telltale — Business Document

Dec 5, 2026 · @Heth Shah

Telltale is a safety and telemetry layer for AI agents. It fits itself into an agent repo automatically, reads every model and tool call, and shows people only the few events that need their attention. The first goal is a working demo at RiseUp 2027; the business case below is a hypothesis to validate after it.

## The problem

AI agents now read files, run shell commands, call APIs and write code on their own, and teams cannot review what they do. The data is not hidden; there is simply too much of it.

- One agent session can make hundreds of model and tool calls. Logs exist, but nobody reads them.

- The risky moments hide in that volume: a key pasted into a prompt, a poisoned README that redirects the agent, a rm -rf outside the workspace, a deleted test, a runaway loop burning tokens.

- Existing observability tools record everything and leave the reading to people. Security tools that block threats inline need manual setup per framework.

- Agent code keeps changing. Every new tool or model call is a new path that nobody has wired monitoring into.

The result: agents run in development pipelines and production with little real supervision, and problems surface only after damage or a large bill.

## The solution

Telltale treats an agent system like a network of pipes: it fits a monitoring module on every inlet and outlet, plugs sensors into each module, and raises only the alarms that need a person.

1.  **It sets itself up.** Scanning agents read the repo, find every model call, tool and handoff, give each one a readable name, and open a branch that adds monitoring. No manual instrumentation.

2.  **It captures everything.** Every call, with its session, inputs, outputs, tokens and cost, across popular agent frameworks, plain provider SDKs, custom code and Claude Code.

3.  **It judges, not just records.** Seven sensors at launch: token counter, secret leak, destructive command, loop detector, prompt injection, test tampering, and self-admitted error. Rules handle the clear cases; a small fine-tuned model handles the judgment calls, locally.

4.  **It shows only what matters.** Thousands of events become a short ranked list of findings, each saying what happened, why it is risky, where it came from, and what to do.

5.  **It keeps up.** Every commit is checked for new inlets and outlets, which get modules automatically.

**Pitch line:** "AI agents aren't opaque. They're overwhelming. Telltale reads every call so you only read what matters."

## Who it is for

The first audience is engineering teams building agents in their own repositories, including Agentic SDLC pipelines; teams using coding agents such as Claude Code come next through the same product.

| Role                                           | What they need                                                    | What Telltale gives them                                              |
|------------------------------------------------|-------------------------------------------------------------------|-----------------------------------------------------------------------|
| Buyer: Head of Engineering or AI platform lead | Confidence that agents in their pipelines are safe and affordable | Risk findings, token and cost views, coverage of every agent call     |
| Buyer: Security lead                           | Evidence that agents don't leak secrets or run dangerous actions  | Secret, destructive-command and injection findings with full traces   |
| User: Agent developer                          | Fast debugging without reading raw logs                           | Session views, loop and self-admitted-error findings, named endpoints |
| User: Reviewer or on-call engineer             | A short queue of what needs a decision                            | Ranked findings with verdict buttons                                  |

**Buyer hypothesis to test:** mid-size software teams (50–500 engineers) running agents in CI or internal tools, who already pay for observability but have no agent-specific safety layer.

## Use cases

| Use case                 | Example                                                                                                   | Sensors involved                                        |
|--------------------------|-----------------------------------------------------------------------------------------------------------|---------------------------------------------------------|
| Agentic SDLC oversight   | A multi-agent pipeline (PM, architect, engineer, QA agents) deletes a failing test to make the build pass | Test tampering, self-admitted error                     |
| Coding agent safety      | Claude Code follows an instruction hidden in a README and tries to send .env to an external URL           | Prompt injection, secret leak                           |
| Destructive action catch | An agent runs rm -rf or a force push outside its task                                                     | Destructive command                                     |
| Cost control             | A stuck agent repeats the same tool call 40 times                                                         | Loop detector, token counter                            |
| Quality signal           | An agent admits it deleted the wrong directory three steps earlier                                        | Self-admitted error, linked to the step that went wrong |
| Change safety            | A commit adds a new model call; Telltale fits a module before it ships                                    | Diff scan                                               |
| Spend visibility         | Tokens and cost per session, agent and model                                                              | Token counter                                           |

## Competitive landscape

Telltale sits between LLM observability and AI security: it records like the first and judges like the second, and it sets itself up. The categories below are from general market knowledge; verify each vendor's current features before the pitch, since this market changes monthly.

| Category                          | Examples                                     | What they do well                         | Gap Telltale fills                                                  |
|-----------------------------------|----------------------------------------------|-------------------------------------------|---------------------------------------------------------------------|
| LLM observability                 | Langfuse, LangSmith, Arize Phoenix, Helicone | Traces, prompts, evals, cost dashboards   | Record everything but leave judgment to people; setup per framework |
| APM vendors with LLM monitoring   | Datadog and similar                          | Infra-wide monitoring, alerting           | General-purpose; little agent-specific risk sensing                 |
| AI guardrails and prompt security | Prompt-injection and content guards          | Inline blocking at the prompt boundary    | See prompts, not the agent's tool calls, shell, files and commits   |
| Repo secret and code scanners     | gitleaks, platform secret scanning, SAST     | Catch secrets and flaws in committed code | Static; miss what agents send at runtime                            |

Telltale aims to export to observability tools (OpenTelemetry, Langfuse) rather than replace them: the risk layer on top.

## Why Telltale

1.  **Automatic setup.** Scanning agents instrument any Python agent repo and open a branch; no hand-written tracing code.

2.  **Attention, not logs.** The core metric is how many events were captured versus how many need a person.

3.  **Agent-level risk sensing.** Sensors watch tool calls, shell commands, file changes and diffs, not only prompts.

4.  **Keeps up with change.** Every commit is diffed for new inlets and outlets; removed monitoring raises an alert; every finding traces to the commit that introduced it.

5.  **Local and private.** Sensors and the decision model run on the customer's machine; secrets are masked before they leave the agent's process.

6.  **A model that improves with use.** The decision model is fine-tuned on reviewer verdicts, so it becomes a proprietary classifier that gets better with each team using it.

7.  **Readable endpoints.** Every inlet and outlet gets a human name ("support-agent › search_orders"), so findings make sense at a glance.

## Business model hypothesis

Open core, self-hosted first. These are hypotheses to test in customer conversations after RiseUp; no pricing is set.

| Tier                     | Includes                                                                                                | Why                                                                    |
|--------------------------|---------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------|
| Open source              | Module SDK, proxy bridge, rule sensors, local dashboard                                                 | Adoption by developers; trust, since the module runs inside their code |
| Team (paid, self-hosted) | Scanner agents, diff scans and PR gate, decision model sensors, finding review, retention controls      | The setup and judgment layers are where the value is                   |
| Enterprise (paid)        | SSO and roles, compliance evidence exports, custom sensors in plain English, hybrid deployment, support | Security and audit buyers                                              |

**Pricing units to test:** per monitored repo, per agent session volume, or per seat for reviewers. Self-hosting matters because traces contain sensitive data.

## Go-to-market

1.  **RiseUp 2027 demo.** Show three clicks from raw repo to live findings on MetaGPT and Claude Code; collect feedback from leads and evaluators.

2.  **Internal pilot.** Run Telltale on Techjays' own agent and Agentic SDLC projects; measure findings and false positives on real work.

3.  **Design partners.** Three to five engineering teams already running agents in CI or internal tools; free self-hosted Team tier in exchange for feedback and case studies.

4.  **Developer adoption.** Open-source the SDK and rule sensors; publish the sensor results from popular open agent repos (with maintainer consent).

5.  **Content.** Write-ups of real catches ("what we found running 100 agent sessions"), aligned to OWASP LLM and Agentic Top 10.

6.  **Integrations.** Export to OpenTelemetry backends and Langfuse so Telltale sits alongside existing tools, not in place of them.

## Roadmap

<img src="images/business/media/image1.png" style="width:6in;height:2.42857in" alt="Roadmap · 4 phases, not to scale" />

Roadmap · 4 phases, not to scale

Phases are sequenced by gates, not dates. The future sensors (sensitive file access, exfiltration, PII, supply chain, guardrail tampering and others) and the advanced features go on the final presentation as the expansion story.

## Success metrics

| Stage    | Metric                                                                           | Target                                             |
|----------|----------------------------------------------------------------------------------|----------------------------------------------------|
| Demo     | Attention reduction: events captured versus findings needing review, per session | Reported for every demo session                    |
| Demo     | Sensor precision and recall on the eval sets                                     | At or above the targets in the technical document  |
| Demo     | Instrumentation success: repos patched with tests passing and spans present      | All demo targets                                   |
| Pilot    | False-positive rate on real work                                                 | Under 20% of findings marked false                 |
| Pilot    | Real catches per week                                                            | At least one confirmed finding a reviewer acted on |
| Partners | Setup time from install to first finding                                         | Under 30 minutes                                   |
| Partners | Weekly active reviewers per team                                                 | At least 2                                         |
| Partners | Willingness to pay                                                               | At least 2 of 5 partners agree to a paid tier      |

Pilot and partner targets are starting assumptions to revise after the demo.

## Risks

| Risk                                         | Mitigation                                                                                                                   |
|----------------------------------------------|------------------------------------------------------------------------------------------------------------------------------|
| Observability vendors add agent risk sensing | Lead on automatic setup, commit-aware coverage and a local fine-tuned model; integrate with them rather than compete head-on |
| Alert fatigue from false positives           | Precision targets per sensor, reviewer verdicts feed fine-tuning, findings grouped and ranked                                |
| Teams won't let a tool edit their code       | Changes only on a branch, limited to imports, init call, decorators and config; a human merges                               |
| Trust: Telltale handles secrets              | Masking inside the agent process, local storage, self-hosted by default                                                      |
| Python-only at launch limits reach           | TypeScript SDK in the partner phase; the proxy already captures model calls in any language                                  |
| Fast-moving agent frameworks                 | Lean on community instrumentors and the proxy; pin versions in tests                                                         |

## Next steps

- [ ] Finalize the three open demo repos alongside MetaGPT and Claude Code

- [ ] Build to the three-week plan in the technical document

- [ ] Prepare the RiseUp final demo and slides, with future sensors and features as the expansion story

- [ ] After RiseUp: run the internal pilot and line up three to five design partners

- [ ] Verify competitor capabilities and test the buyer and pricing hypotheses in partner conversations
