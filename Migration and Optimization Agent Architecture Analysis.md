# Migration and Optimization Agent: Architecture Analysis

**Owner:** Yash (Techjays). **Status:** proposal for review, nothing here is built or measured yet. **Date:** 5 Dec 2026.

## 1. The goal, restated

Yash hands the agent a client's legacy codebase (.NET Framework or PHP, possibly millions of lines across several repos). The agent migrates it to modern .NET, Python on the backend, or React on the front end, keeps every feature and business rule, and then makes it faster. Yash operates it; it is not yet a self-serve product. It must be ready in one month and will be judged on hidden repos.

## 2. The one idea everything hangs on

**The agent is a verification machine, not a translator.** Models already translate code well. What fails in real migrations is proving the new code behaves like the old code. Published accounts of large agent migrations agree: build the checks first, cap retries with a hard number, and never accept work on the model's say-so. A green build proves very little, because a framework port changes hosting, configuration, serialization and error handling together.

So the budget split I recommend is roughly one third on analysis and translation, two thirds on environment, verification and evidence.

## 3. Two pipelines, one core

These are different problems and should not share a pipeline.

|  | Mode A: same-language upgrade | Mode B: cross-language rewrite |
| --- | --- | --- |
| Example | .NET Framework to .NET 10 | PHP to FastAPI, any UI to React |
| Code reuse | High, most code carries over | None, everything is regenerated |
| Strongest gate | Compiler plus existing tests | Recorded behaviour only |
| Method | Mechanical upgrade tools first, agent fixes the rest | Extract a behaviour spec, generate from spec plus source |
| Risk | Medium | High |

The shared core is the graph, the harness, the verification engine, memory and delivery. Source and target languages plug in as adapters.

## 4. Architecture, layer by layer

**Intake and environment.** Inventory every repo, then reproduce the legacy build and get the app running. This is the biggest practical risk in the blind test. .NET Framework 4.x needs Windows and MSBuild, so the design needs a Windows build runner (Microsoft publishes Windows container images for the 4.8 SDK and for IIS). Targets build on Linux. Old PHP runs in version-pinned Docker images. If the app cannot be run, the agent drops to a static-only mode and says so in its confidence score.

**Analysis (deterministic, no model).** Roslyn with full semantic model for C# and VB.NET. tree-sitter-php plus PHPStan type inference for PHP. sqlglot for SQL and stored procedures. Also parse project files, web.config, package manifests, and ASPX or Razor markup. Anything unresolved is stored with its candidates, never dropped.

**Knowledge graph.** Typed nodes and edges, one snapshot per commit, re-indexed incrementally by file hash. A stale graph is worse than none because the agent trusts it. Recommendation: keep the graph behind an interface and run it on Postgres (graph tables plus pgvector) so one database holds graph, embeddings, job state and audit. Neo4j stays as an optional adapter. Embeddings are a secondary search aid, not the main retrieval path.

**Planning.** Cut the codebase into work units in dependency order, leaves first. Units that touch disjoint files run in parallel. Each unit gets a triage bucket (reuse, refactor, rewrite) and a complexity score that decides which model handles it and whether a human must review.

**Execution.** Fixed roles, not a free-form swarm. One worker per unit in its own git worktree and sandbox: translate, build, test, fix, with a hard retry cap. A reviewer on a different model checks the result independently.

**Durability.** LangGraph checkpoints save state between steps but not inside one, so they are not full durable execution. A workflow engine such as Temporal closes that gap but costs about two weeks to do properly. For month one I recommend neither extreme: make the work unit the unit of durability. A Postgres job table, idempotent units, one branch per unit. A crash costs at most one unit. Revisit Temporal when this becomes multi-tenant.

**Verification (the heart).** A ladder, each rung stronger than the last:

1. Compiles and type-checks.
2. Existing tests, ported, still pass.
3. Characterization tests: record real requests, responses and dependency calls on the legacy app, replay them against the new one.
4. Database diff: same inputs produce the same writes.
5. Cross-model review.
6. UI parity with browser automation.
7. Performance baseline.

Non-deterministic values (timestamps, generated ids) are normalised before comparing. Every unit ships with an evidence report.

**Optimization.** Only after parity. Profile, trace through the graph, then climb the ladder: query rewrite, indexes, summary tables, cache, pre-generated reports, async jobs. Each change must pass the same golden tests and show a measured speedup.

**Memory.** Three kinds. Project memory: this client's conventions and decisions. Playbook: cross-project rules and fix recipes, promoted only after a verified success. Run memory: job state. Human corrections become rules, which Microsoft's own upgrade agent does not do across upgrades.

**Delivery.** Strangler-fig, never big-bang. For .NET, a new ASP.NET Core app sits in front using YARP and the System.Web adapters, routes move across one at a time, and session and authentication are shared so users do not notice. For PHP, the same idea with a reverse proxy. Small pull requests, each with evidence, each reversible.

**Harness and governance.** Schema-validated tools, timeouts, cost and step budgets, loop detection, full audit log, secret redaction, read-only access to client databases, writes only to branches. Legacy code and comments are treated as untrusted input.

## 5. Out-of-the-box moves worth making

- **Do not rebuild what exists.** Give workers the proven deterministic tools: Microsoft's upgrade tooling and Roslyn analyzers for Mode A, CoreWCF for WCF, Rector and PHPStan for PHP. Our value is the cross-repo graph, behavioural proof, cross-language paths, optimization and memory.
- **Normalise, then translate.** Upgrade inside the source language first (Rector to typed PHP 8, SDK-style projects for .NET). Translation then starts from clean typed code and the legacy tests still run.
- **Behaviour spec as an artifact.** Per endpoint: inputs, outputs, rules, data touched. Humans can review it, the client can sign it off, and it is a deliverable in its own right.
- **Runtime tracing for dynamic code.** Run the legacy app under a tracer during recording to settle the calls static analysis cannot resolve.
- **Confidence routing.** Each unit gets a score from its evidence: merge candidate, needs review, or human rewrite.

## 6. What not to use in month one

Big-bang rewrites. Model-only parsing of code structure. Vector-only retrieval. Free-form multi-agent chat. Temporal, Kubernetes or multi-tenant SaaS. Fine-tuning. Optimizing before parity. Unreviewed Web Forms conversion (sources disagree on how automatic this can be; treat it as assisted).

## 7. Honest risks

- Reproducing a hidden client environment: Windows, IIS, SQL Server, private package feeds, COM or GAC dependencies.
- No tests and no traffic to record means weaker proof; the agent must report that, not hide it.
- Business logic living in stored procedures.
- Cost and run time at millions of lines are unknown until measured.
- Mode B is much harder than Mode A; expect lower automation there.

## 8. Decisions needed from Yash

1. Postgres as the single store, or stay on Neo4j?
2. Is a Windows machine or Windows container host available for legacy .NET builds?
3. Second model for the cross-check: Gemini, if Unbound approves it (OpenAI is not allowed there). Needs confirming.
4. Will test clients allow traffic recording or a database snapshot?

## Sources

- [How hundreds of AI agents migrate a codebase safely](https://jds5.com/posts/ai-agent-codebase-migration-pattern/)
- [How Anthropic runs large-scale code migrations](https://claude.com/resources/articles/ai-code-migration)
- [LLM-powered code migration at scale](https://zylos.ai/research/2026-04-18-llm-powered-code-migration-at-scale/)
- [Temporal on LangGraph and durable execution](https://temporal.io/blog/temporal-langgraph-plugin-durable-execution)
- [Durable execution options compared](https://hackernoon.com/durable-execution-for-ai-agents-langgraph-dbos-inngest-and-temporal-compared)
- [GitHub Copilot modernization for .NET FAQ](https://learn.microsoft.com/en-us/dotnet/azure/migration/appmod/faq)
- [Modernizing .NET with AWS Transform and AWS DevOps Agent](https://builder.aws.com/content/3J4uvhLfGGmuYcndHAKeTnraEPC/modernizing-net-with-aws-transform-and-aws-devops-agent&gsessionid=hXy0GYsdUO-h4rA6ahwSKjnOmTedb4O7ck9-03mmdin47yIZlMoujQ)
- [.NET Framework to .NET 10 migration runbook](https://www.ryzlabs.com/migrations/dotnet-framework-to-dotnet-10)
- [Capturing how software actually behaves](https://stackoverflow.blog/2026/10/22/the-regression-tests-nobody-writes-capturing-how-software-actually-behaves/)
- [Containerizing .NET Framework apps](https://stakhov.pro/containerize-dotnet-framework/)
- [Code knowledge graph for coding agents](https://www.helix-db.com/content/guides/code-knowledge-graph-for-coding-agents-build-one)

## 9. Migration problem catalogue

Every problem I could identify, with the solution the agent takes. Problems are grouped by area. Each entry gives the problem, then the handling.

Each entry gives the problem, then how the agent handles it. Entries marked HUMAN are decisions the agent cannot close on its own and must escalate.

### A. Moving target

**Legacy code keeps changing during the migration.** A commit watcher re-indexes each new legacy commit by file hash and traces the changed files to the units they affect. Unmigrated unit: nothing to do. Migrated unit: a catch-up unit ports just the change and re-records expected behaviour. Unit in progress: rebase its branch. Once a route is live on the new side, its legacy code is frozen.

**Production hotfixes that never reached the repo.** Compare the deployed build hash with the repo commit where the client provides it. Ask the client for the production artefact and diff it against the repo. Until reconciled, the affected units are marked unknown. HUMAN: confirm which version is the baseline.

**Scope creep: new features requested mid-migration.** Classified as new work, kept out of the migration backlog, and frozen into a baseline per wave. HUMAN: approve each change in scope.

**Several live branches or release lines.** The agent migrates from one declared target branch only. It reports units that differ across branches. HUMAN: the client picks the branch.

### B. Hidden behaviour

**Business logic in stored procedures, triggers and database jobs.** sqlglot parses the SQL and adds graph edges from code to tables. Behaviour is checked with the database diff. Dynamic SQL inside a procedure is flagged, not guessed.

**Rules held in config, feature flags or per-customer settings.** Parse web.config, appsettings, ini and env files, and read flag tables from the database. Every flag goes into a catalogue. Each state is recorded. HUMAN: confirm which flags are live.

**Forgotten scheduled jobs, Windows services and background workers.** Found from Task Scheduler exports, crontab, Hangfire or service registrations. Each becomes an inventory unit. Those with recorded runs get characterization tests. The rest are marked untested.

**Bugs that customers now depend on.** Characterization records the actual behaviour, so a difference from the new code is an alert, not an automatic fix. HUMAN: preserve the bug or fix it. The decision is logged.

**Code reached only dynamically (reflection, eval, variable function names, string-built calls).** The parser stores every candidate target. Runtime tracing during recording settles what it can. Anything still unresolved stays flagged UNRESOLVED and lowers the unit's confidence.

**Dead code that looks alive.** Usage comes from the graph and runtime coverage during recording. Dead candidates are reported and not migrated until a human confirms.

**Shared libraries and internal packages.** Indexed as units of their own. Built for both the old and new runtimes during the migration.

### C. Data

**One database shared by many apps.** The graph shows every reader and writer. The schema is frozen per wave. Schema changes always go through a human, and use expand-then-contract. HUMAN: approve every schema change.

**Rounding, date, timezone, encoding and collation differences.** Characterization tests compare typed values, not strings. Explicit mapping rules cover the known cases. Anything unmapped goes to review.

**PHP loose comparisons and type juggling.** PHPStan inference flags the risky comparisons. Generated code keeps the legacy semantics explicitly. Tests use edge values such as '0', null and empty arrays.

**Old password hashes and encrypted data.** The legacy verifier stays as an adapter. Passwords are rehashed on next login. Keys never enter the repo or the agent sandbox. The agent does not decrypt client data.

**Live data migration with no downtime.** Dual-write or change-data-capture with reconciliation. The agent writes the migration scripts and runs them in a sandbox, then reconciles row counts and checksums. HUMAN: approve and execute the production run.

**Decimal vs float precision and null vs empty string.** Boundary values are part of the characterization set.

### D. Users, sessions and access

**Users logged in during cutover, with incompatible sessions.** Share the session store and cookie domain across old and new apps. Route through a strangler proxy. A session compatibility test runs before each route moves.

**Windows authentication, Active Directory or custom single sign-on.** Authentication is inventoried and mapped to a new auth adapter. It cannot be fully tested without the client's directory. HUMAN: provide a test environment.

**Authorization rules hidden in code.** Extracted into the behaviour spec. Characterization covers the 401 and 403 cases.

### E. Integrations

**Unknown systems calling us.** Recorded at the gateway and from network logs. Callers not on the client's list are marked unknown, not ignored.

**Third-party APIs with no sandbox.** Record and replay the responses. Contract tests run in CI. No live calls without approval.

**File drops, shared folders and email.** Found from config paths and mail settings. Tested with fixtures. Outgoing mail is captured by a mock SMTP server.

**Hard-coded servers, paths, IPs and connection strings.** A scan of the graph's literals lists them all. They are moved to config, and the list is reviewed.

**Binary-only, COM or GAC dependencies.** Flagged. Wrapped or replaced by a human decision. Never migrated automatically.

**Message queues and webhooks.** Contracts come from recorded messages.

### F. Environment

**Legacy code that won't build.** The environment resolver pins the SDK or PHP version and uses a Windows runner for .NET Framework. If it still fails, the agent switches to static-only mode and lowers the confidence score.

**Windows-only behaviour (paths, case sensitivity, registry, COM, time zones) breaking on Linux.** Path normalisation rules. Tests run on the target platform.

**No tests, no docs, nobody left who remembers.** Characterization tests are generated from recorded traffic, and a behaviour spec is drafted. The coverage gap is reported honestly.

**Private package feeds and credentials.** Scoped, read-only tokens from the client. Credentials are never committed.

### G. Cutover

**Old and new writing to the same data at once.** One writer per table per route. The ownership map comes from the graph.

**Rollback after data has diverged.** Each route is reversible. A rollback after divergence needs a reconciliation plan, which is checked before cutover. HUMAN: approve the plan.

**Jobs in flight at switch time.** Drain and checkpoint. Jobs are idempotent. Each job type gets its own cutover window.

**Clients that depend on exact response formats (XML, whitespace, field order, error text).** Response diffs are part of characterization. Formats go into the contract.

**Performance regressions.** A performance baseline is recorded. Optimisation starts only after parity, and a route is gated on p95 latency staying within the agreed threshold.

### H. The agent itself

**Claiming equivalence it hasn't proven.** Each unit ships an evidence report. Only the verification rungs that actually ran count toward a verified status. The confidence score shows the gap.

**Flaky tests.** Rerun N times. Quarantine repeat offenders. Normalise non-deterministic values. Nothing is skipped silently.

**Runaway cost.** Budgets per job and per unit. The run stops and escalates when a budget is hit.

**Agents colliding on the same files.** One git worktree per unit. Units run in parallel only on disjoint file sets. A merge queue handles the rest.

**Secrets or insecure code in model output.** Scanners run on every diff. Secrets are redacted before any model call.

**Prompt injection from legacy comments and strings.** Legacy text is untrusted data, never instructions. An injected comment is part of the test suite.

**Model version changes and drift.** Model versions are pinned. The eval suite reruns before any model is changed.

## 10. Triage, hotspots and proof: the senior's migration strategy

The strategy set out by Yash's senior for a 2-million-line .NET Framework 4.8 CRM fits this architecture without structural change. It adds four capabilities and sets two priorities. His figures (70 to 80% reusable with refactoring, about 30% rewrite, six months including testing) are estimates for that project, not measured results.

### Capabilities to add

**Coupling hotspot score (planning layer).** Each module gets a score for how tangled it is, from dependency cycles, the number of callers, the number of things it calls, and how often its files have been reworked in git history. High scores go to human review. Low scores, meaning clean tree-shaped modules, go to sub-agents. The triage report ranks the hotspots.

**Graph verification (knowledge layer).** The map is checked before it is trusted. Checks: compare static edges with the compiler's own symbol resolution, rebuild the graph in a separate run and diff the two, have a second model spot-check a sample of edges against the source, and compare with runtime traces where the app can run. The report states the share of edges confirmed and lists the unconfirmed ones.

**Data migration scripts (delivery layer).** The agent writes the schema and data migration scripts and runs them in a sandbox against a copy or snapshot of the data. It reconciles row counts and checksums and reports differences. The production run stays with a human.

**Second model.** Gemini reviews Claude's work, subject to Unbound's approval.

### Priorities

**Existing proven tests come first as proof.** QA automation, unit tests and end-to-end tests that already pass on the legacy version are the most trusted evidence. They are kept unchanged in meaning and run against the new code. Recorded-traffic characterization tests fill the gaps where no tests exist.

**Cutoff date and catch-up.** The migration works on an isolated branch. The commit where it starts is the cutoff. Legacy development continues on its own branch, and the same workflow is rerun to bring across every change made after the cutoff (see section 9A).

### Timeline

Building the agent and running a migration are separate clocks. One month is the target for the agent. A migration of a codebase this size is planned in months, six in his estimate, even with the agent running continuously and escalating only the complex areas.

### First deliverable

A dependency map and triage report for one .NET Framework 4.8 solution: each project bucketed as reuse, refactor or rewrite, the measured percentages, and the ranked coupling hotspots.
