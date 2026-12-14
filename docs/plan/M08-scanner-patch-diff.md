# M08 — Scanner: patch, verify and diff scans

- **Purpose:** The write half of the scanner: plan the least invasive capture per endpoint, patch the repo with LibCST on a branch, verify the patch (allowed edits only, tests pass, spans appear), loop on failure, and keep up with repo updates through diff and targeted scans.
- **Depends on:** M01 (SDK to verify spans), M07 (graph, repo model, manifest)
- **Provides:** Plan, Patch, Verify, Write nodes; `telltale scan`, `telltale scan --diff`, `telltale install-hook`; targeted scan on unfitted pipes.
- **Owns folders:** `scanner/plan/`, `scanner/patch/`, `scanner/verify/`, `scanner/diff/`
- **Design refs:** LLD "Scanner" (edit rules, diff scans); Technical doc "Scanner discovery agents" (planner ladder, verification checks).

---

## Tasks

### - [x] M08-T01 — Planner
**Subtasks**
- [x] Rule table ladder per endpoint: proxy only → provider instrumentor → framework callback → `@telltale.capture` → manual span
- [x] Output `PatchStep` list: add `init()` at each entry point, decorators for L3 endpoints, config edits
- [x] LLM only for endpoints with no rule match (writes a plan entry with justification)

**Test cases**
- [x] M08-T01-G1 LangGraph repo → plan = `init()` only (instrumentors cover it)
- [x] M08-T01-G2 Custom-loop repo → plan includes decorators on the custom client and tools
- [x] M08-T01-B1 Endpoint already decorated → no duplicate step
- [x] M08-T01-B2 Repo with no entry point detected → plan fails with a clear message listing candidates

---

### - [x] M08-T02 — LibCST patcher
**Subtasks**
- [x] Transformers: add `import telltale`; insert `telltale.init(...)` at top of entry point (after imports, inside `if __name__ == "__main__"` or app factory as detected); add `@telltale.capture(endpoint=..., kind=...)`
- [x] Generate `parse=` mapping for unknown response shapes (LLM-assisted, validated by executing against a recorded sample)
- [x] Config edits: `telltale-sdk` in `pyproject.toml`/`requirements.txt`, `.env.example` entries, `telltale.yaml`
- [x] Patches applied on branch `telltale/instrument-<scan_id>`; never on the current branch
- [x] Idempotent: re-running produces no further changes

**Test cases**
- [x] M08-T02-G1 Patched file keeps original formatting and comments (byte diff only at insertions)
- [x] M08-T02-G2 Async functions and class methods decorated correctly
- [x] M08-T02-G3 Re-running patcher on a patched repo → zero diff
- [x] M08-T02-B1 Function already wrapped by another decorator → Telltale decorator placed outermost, behaviour unchanged
- [x] M08-T02-B2 Repo on a dirty working tree → patcher refuses with a message
- [x] M08-T02-B3 `requirements.txt` and `pyproject.toml` both present → dependency added where the project actually installs from

---

### - [x] M08-T03 — Verify node and fix loop
**Subtasks**
- [x] AST diff check: only imports, `init()` calls, Telltale decorators and listed config files may change; anything else fails
- [x] Run the target's tests (`pytest`, timeout) in the sandbox
- [x] Smoke run: execute entry point with the mock model server (or cassette) and a file exporter; assert spans exist with session ID, endpoint IDs, parent links
- [x] Coverage check vs proxy spans when available
- [x] On failure: feed errors back to Patch, max 3 attempts, then mark scan `needs_human` with report

**Test cases**
- [x] M08-T03-G1 Clean patch on golden repo → verify passes all checks
- [x] M08-T03-G2 Smoke run spans carry endpoint IDs matching the manifest
- [x] M08-T03-B1 Injected faulty patch changing a business line → AST check fails with the offending line
- [x] M08-T03-B2 Patch that breaks an import → tests fail → fix loop retries → stops after 3 with `needs_human`
- [x] M08-T03-B3 Target tests already failing before patching → recorded as baseline failures, not blamed on the patch

---

### - [x] M08-T04 — Write node and full `telltale scan`
**Subtasks**
- [x] Commit patch on the branch with message `telltale: instrument <n> endpoints (scan <id>)`
- [x] Write manifest, sync endpoints to storage (via M09 API if running, else write scan report file for later import)
- [x] Final scan report: coverage before/after, endpoints, patches, verification, gaps, tokens and cost
- [x] `telltale scan <path>` runs the full graph end to end and prints a summary; `--json` for machines

**Test cases**
- [x] M08-T04-G1 Full scan on 3 golden repos → branch created, manifest valid, verify passed
- [x] M08-T04-G2 Scan report JSON validates against `core.models.ScanReport`
- [x] M08-T04-B1 Server not running → report written to `.telltale/scans/<id>.json`, CLI says how to import
- [x] M08-T04-B2 Interrupted scan → no half-applied patch on the branch (atomic commit)

---

### - [x] M08-T05 — Diff scans (repo updates)
**Subtasks**
- [x] `last_scanned_sha` from the latest successful scan (storage or `.telltale/state.json`)
- [x] `git diff --name-status last..HEAD`; add importers via import graph
- [x] Run discovery on that file set; aggregate vs manifest: new → name + patch + verify; changed code hash → rename unless locked, keep ID if file+symbol same; moved symbol → match by code similarity, carry ID, record history; deleted → `removed`; missing decorator/init where expected → regression alert
- [x] Dependency, lock or `.env.example` changes → force full scan
- [x] `telltale install-hook` (git post-commit) and `telltale scan --diff` for CI

**Test cases**
- [x] M08-T05-G1 Commit adding a new tool function → one new endpoint, named and decorated
- [x] M08-T05-G2 Commit editing a tool body → same ID, new code hash, renamed (not locked)
- [x] M08-T05-G3 Commit renaming a function → ID carried over, history row written
- [x] M08-T05-G4 Commit deleting a tool → endpoint `removed`
- [x] M08-T05-B1 Commit removing a Telltale decorator → regression alert raised
- [x] M08-T05-B2 Commit changing only `pyproject.toml` (adds `crewai`) → full scan triggered
- [x] M08-T05-B3 Commit touching only docs → diff scan finishes with "no change" under 10 s
- [x] M08-T05-B4 Changed helper imported by an agent file → agent file rescanned too

---

### - [x] M08-T06 — Targeted scans for unfitted pipes
**Subtasks**
- [x] Consume unfitted events (M03) with frame info; scan only that file and its callers
- [x] Create endpoint (provisional name after first 3 calls if code not found, e.g. runtime-chosen model) or patch if code found

**Test cases**
- [x] M08-T06-G1 Unfitted frame in `utils/llm.py:ask` → endpoint created and decorated on a branch
- [x] M08-T06-B1 Frame points to a file outside the repo → provisional runtime endpoint, no patch

---

## Module demo — `make demo-M08`
```
$ make demo-M08
telltale scan fixtures/repos/custom_loop
plan: init() in main.py, @capture on 3 functions, 1 parse mapping
patch: branch telltale/instrument-sc_8f21 (+14 lines, 4 files)
verify: AST ok | tests 12/12 | smoke spans 9 (session ok, endpoints 4/4) | attempts 1
coverage: 0.00 → 1.00
--- commit a new tool to the repo ---
telltale scan --diff
diff: 1 file changed (+importers: 1)
new endpoint ep_5c0d77 custom-agent › refund_order → decorated, verified
timeline: 2 scans recorded
```

## Acceptance
- [x] Full scan instruments 3 golden repos with verify passing
- [x] Diff scans handle add, change, rename, delete, regression, dependency change
- [x] No patch ever changes business logic (AST check enforced in tests)
