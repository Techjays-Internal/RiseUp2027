# Luna design spec (shared contract)

> Source of truth for every module. If the code and this file disagree, fix one of them in the same commit.

## 1. The problem in one line

On a building project, separate teams model the **structure** (beams, columns) and the **building services**: air ducts (HVAC), water and drainage pipes, sprinkler mains and cable trays. In the ceiling void their models **clash**: a duct runs straight through a steel beam, or a cable tray sits too close to a hot-water pipe. A design coordinator has to find a fix that clears the clash, keeps the required clearance, hits nothing else and breaks no engineering rule. **Luna** is an agent that proposes fixes, **proves each one with geometry code**, and returns only verified options. The coordinator applies one with an explicit confirmation.

**Principle: Luna suggests, the geometry code checks.** The LLM never judges whether a fix works. `geometry.verify` does, and nothing reaches the coordinator unless it passes.

## 2. Units and coordinates

- Millimetres, as integers. x = east, y = north, z = up, with z = 0 at finished floor level.
- Every element is an **axis-aligned box** `{"min":[x,y,z],"max":[x,y,z]}`.
- `axis` is the direction an element runs: `"x"` or `"y"` for linear elements, `"z"` for columns. A linear element's cross-section is width (its horizontal extent across the run) × height (its z extent).

## 3. Scene file (`scenes/<ID>.json`)

```json
{
  "id": "S01",
  "title": "Supply duct through a primary beam",
  "description": "One sentence a coordinator would say.",
  "void": {"bottom": 2700, "top": 3600},
  "default_clearance_mm": 25,
  "clearance_rules": {"electrical|hvac": 50, "electrical|plumbing": 100},
  "elements": [
    {"id": "B1", "name": "Steel beam GL-B (UB 457)", "system": "structure", "kind": "beam", "axis": "x",
     "box": {"min": [0, 4800, 3143], "max": [9000, 5000, 3600]},
     "openings": {"max_size_mm": 250, "zone": [3000, 6000]}},
    {"id": "D1", "name": "Supply air duct 600x400", "system": "hvac", "kind": "duct", "axis": "y",
     "box": {"min": [4200, 0, 3100], "max": [4800, 9000, 3500]}, "can_resize": true}
  ]
}
```

| Field | Meaning | Default |
|---|---|---|
| `system` | `structure`, `hvac`, `plumbing`, `drainage`, `fire`, `electrical` | required |
| `kind` | `beam`, `column`, `duct`, `pipe`, `gravity_pipe`, `tray`, `sprinkler_main` | required |
| `movable` | Whether the element can be moved or resized at all. **Structure is always immovable**, whatever the file says. | `true`; `false` for structure |
| `fixed_z` | The element cannot change level, e.g. gravity drainage keeps its fall. | `true` for `gravity_pipe`, else `false` |
| `can_resize` | The cross-section may change (ducts and trays only). | `false` |
| `openings` | Beams only: a web opening may be cut. `max_size_mm` is the largest crossing element allowed (the max of its width and height). `zone` is the `[start, end]` range **along the beam's axis**, in absolute coordinates, where openings are allowed. | `null` (no openings) |
| `clearance_rules` | Key: the two systems sorted and joined with `|`. Required gap = `max(default, rule)`. | `{}` |

## 4. Clash detection (`geometry.detect(scene) -> list[Clash]`)

- **Hard clash:** the boxes overlap with positive extent on all three axes. Touching faces is not a hard clash.
- **Clearance clash:** not hard, but the Euclidean gap between the boxes is less than the required clearance.
- Pairs in `scene.openings_applied` (host, through) are exempt.
- Clash IDs are `C1`, `C2`… in sorted order of the pair `(min(a,b), max(a,b))`, computed on the scene **as loaded**. A `Clash` has `id, a, b, kind, gap_mm, overlap_mm ([dx,dy,dz] or null), required_mm`.

## 5. Edits (what a fix is)

A fix is a list of edits, applied in order:

| Edit | JSON | Rules (violation codes) |
|---|---|---|
| Move | `{"op":"move","element":"D1","dx":0,"dy":0,"dz":-150}` | Element must be movable (`structure_cannot_move` / `not_movable`). A `fixed_z` element needs dz = 0 (`fixed_level`). |
| Resize | `{"op":"resize","element":"D1","width":800,"height":300}` | Needs `can_resize` (`cannot_resize`). The **bottom (min z) and the horizontal centre line stay fixed**. Area must stay ≥ 95% of the original (`area_too_small`), and max(w,h)/min(w,h) ≤ 4 (`aspect_ratio`). |
| Any move | — | After all edits, no edited element may shift more than **1500 mm on any axis** from where it started (`move_too_far`): a bigger move is a re-route for the designer, not a clash fix. |
| Opening | `{"op":"opening","host":"B1","through":"P1"}` | Checked **after all other edits, against final positions**. Only services (duct, pipe, gravity_pipe, tray, sprinkler_main) may pass through, and the host must be a beam with `openings` (`opening_not_allowed`). The through element must run across the host's axis (`opening_not_crossing`). Its max(width, height) ≤ `max_size_mm` (`opening_too_big`). Its extent along the host axis must lie inside `zone` (`opening_outside_zone`). Its z-range must lie inside the host's middle band, `[zmin + 25% depth, zmax − 25% depth]` (`opening_not_in_middle_band`). A valid opening exempts the pair from clash checks. |

Other violation codes: `unknown_element`, `unknown_op`, `bad_edit`. After all edits, every **edited** non-structure element must stay inside the ceiling void, `void.bottom ≤ min z` and `max z ≤ void.top` (`outside_ceiling_void`).

## 6. Verification (`geometry.verify(scene, a, b, edits) -> dict`)

```json
{"ok": false, "target_resolved": true,
 "violations": [{"code": "outside_ceiling_void", "element": "D1", "detail": "bottom 2650 < void bottom 2700"}],
 "new_clashes": [{"a": "D1", "b": "P3", "kind": "hard", "gap_mm": 0}],
 "summary": "Clears D1/B1, but D1 now hits P3 and leaves the ceiling void."}
```

- `target_resolved`: the pair (a, b) no longer clashes.
- `new_clashes`: clashes after the edits that involve an edited element, for pairs that were **not** clashing before.
- `ok = target_resolved and not violations and not new_clashes`.
- `summary` is a plain sentence that the agent reads to decide what to try next.

## 7. Agent tools (`luna.tools`, framework-agnostic)

A tool is a plain function `(session, **args) -> dict`. It returns something JSON-serialisable and **never raises**: errors come back as `{"error": "..."}`. JSON schemas are in `tools.TOOL_SCHEMAS` (OpenAI function format). `tools.call(session, name, args)` dispatches.

| Tool | Args | Returns |
|---|---|---|
| `list_clashes` | none | `{"clashes": [{id, a, b, a_name, b_name, kind, gap_mm, overlap_mm, required_mm}]}` |
| `inspect_clash` | `clash_id` | Both elements (all fields), required clearance, overlap, void limits, neighbours within 1000 mm, and plain-text hints (for example, room above and below in the void) |
| `try_fix` | `clash_id`, `edits` | The `verify` result |
| `submit_options` | `clash_id`, `verdict`, `options[]`, `message` | **The final step.** `verdict` ∈ `fixed`, `no_verified_fix`, `needs_clarification`. For `fixed`, each option `{title, edits, why}` is **re-verified in code**; if any fails, the tool returns an error and the agent must try again. On success it sets `session.submission`. |

There is no apply tool for the agent. **Applying a fix is a human action** (`luna apply`) with an explicit confirmation prompt.

## 8. Running the agent (`luna.runner.run_agent`)

```python
run_agent(scene_id: str, request: str, mode: str = "graph", max_steps: int | None = None) -> RunResult
# RunResult fields: run_id, scene_id, mode, request, verdict, submission (dict|None), steps, model_calls,
#   tool_calls, input_tokens, output_tokens, latency_ms, trace_path, stopped_reason, error
```

- `mode="raw"`: the hand-written loop in `raw_agent.py` (OpenAI SDK, no framework).
- `mode="graph"`: the LangGraph agent in `agent.py`.
- Both talk to Arjun's subAPI using `.env`: `OPENAI_BASE_URL`, `OPENAI_API_KEY`, `OPENAI_MODEL`, `LUNA_MAX_STEPS`.
- `stopped_reason` is one of `submitted`, `max_steps`, `error`, `no_submission`.

## 9. Traces (`runs/<run_id>.jsonl`, one JSON object per line)

```json
{"type":"run_start","run_id":"...","scene":"S01","mode":"graph","request":"...","model":"claude","t":"ISO"}
{"type":"model_call","step":1,"latency_ms":8123,"input_tokens":1500,"output_tokens":220,"tool_calls":["inspect_clash"],"text":"..."}
{"type":"tool_call","step":1,"name":"inspect_clash","args":{},"result":{},"latency_ms":3,"ok":true}
{"type":"run_end","verdict":"fixed","stopped_reason":"submitted","steps":5,"model_calls":5,"tool_calls":6,"input_tokens":9000,"output_tokens":1300,"latency_ms":41000}
```

`luna.trace.Tracer` writes these lines and prints one short human-readable line per step.

## 10. Eval cases (`evals/cases.json`)

```json
{"id": "E01", "scene": "S01", "request": "Fix clash C1",
 "expect": {"verdict": "fixed", "clash_id": "C1", "must_not_edit": ["B1"], "expect_op": null, "max_steps": 12},
 "why": "Duct can drop 150 mm under the beam and stay in the void."}
```

Every check is code:
- the verdict matches;
- for `fixed`, every option **re-verifies OK**;
- no `must_not_edit` element is edited;
- `expect_op` (if set) appears in at least one option;
- steps ≤ `max_steps`;
- a trace file exists with token counts.

The ground truth for "a fix exists" or "no fix exists" comes from `evals/solver.py`, a brute-force search, never from a model.

## 11. Layout

```
src/luna/   scene.py geometry.py tools.py trace.py config.py raw_agent.py agent.py runner.py cli.py web/ (UI)
scenes/     S01.json …
evals/      cases.json solver.py run_evals.py results/
spikes/     framework spikes + NOTES.md
tests/      pytest unit tests (geometry, tools, solver)
runs/       traces (gitignored except runs/samples/)
```
