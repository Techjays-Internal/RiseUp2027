# Luna

**An AI agent that clears clashes between building structure and services in a ceiling void, and proves every fix with geometry before it suggests it.**

> **Luna suggests, the geometry code checks.** Every fix is checked by code (`geometry.verify`) before you see it. Only fixes that pass reach the coordinator, and the coordinator applies one only after confirming it.

**Fastest path (evaluators):** start subAPI with a signed-in Claude CLI ([Setup](#setup)), then:

```sh
cp .env.example .env && uv sync
uv run luna clashes S01                      # list clashes (no model needed)
uv run luna run S01 "Fix clash C1"           # run the agent (LangGraph), prints a step trace
uv run python evals/run_evals.py --mode oracle   # offline eval-harness self-test (no model needed)
uv run python evals/run_evals.py             # the real eval run (graph mode, needs subAPI)
```

**Contents:** [Problem](#problem-statement) · [Why an agent](#why-an-agent-and-not-a-single-llm-call) · [Examples](#five-example-inputs-and-expected-behaviour) · [Setup](#setup) · [Run](#run-the-agent) · [Apply](#apply-a-fix) · [Web UI](#web-ui) · [Your own model](#bring-your-own-model) · [Whole buildings](#whole-buildings) · [Sample files](#sample-files) · [API](#api) · [Evals](#run-the-evals) · [Traces](#traces) · [Architecture](#architecture) · [Repo map](#repo-map) · [Data](#data) · [Limits](#limits) · [Roadmap](#roadmap) · [Decisions](DECISIONS.md) · [Design spec](docs/DESIGN.md)

---

## Problem statement

**The user** is the design coordinator (or BIM coordinator) on a building project, for example a commercial office building in India. The structural, HVAC, plumbing, fire and electrical teams each model their own work separately. When the models are combined, they **clash** in the ceiling void, the space between the false ceiling and the slab above. A supply duct runs straight through a steel beam. A cable tray sits too close to a hot-water pipe. A drain runs into a duct.

Each clash has to be cleared before drawings go to site. Finding a fix by hand is slow and easy to get wrong. A move that clears one clash often creates another, drops a duct out of the void, or breaks a rule that another discipline cares about.

**The task:** given a scene (the elements in one stretch of ceiling void) and a request such as *"Fix clash C1"*, clear the clash between the two elements.

**"Done" means one of three outcomes:**

1. **1–3 verified fixes**, best first. Geometry code has **proved** each one:
   - the clash is gone and the required clearance is kept (for example 50 mm between electrical and HVAC);
   - nothing new is hit;
   - every edited service stays inside the ceiling void;
   - no rule is broken:
     - **structure never moves** (beams and columns are not edited);
     - **gravity drains keep their level** (they need their fall), so they can move sideways only;
     - a resized **duct keeps at least 95% of its cross-section area** (and an aspect ratio of 4:1 or less);
     - a **beam web opening** is cut only where the beam allows one: within the size limit, inside the allowed zone along the beam, and in the middle band of its depth;
     - **no service shifts more than 1500 mm** on any axis; a bigger move is a re-route for the designer, not a clash fix ([D13](DECISIONS.md#d13-cap-any-shift-at-1500-mm)).
2. **An honest "no verified fix"** when no allowed edit works, naming who must decide (for example *"the structural engineer must approve an opening or a re-route"*).
3. **A clarifying question** when the request is ambiguous (for example *"fix the duct clash"* when two ducts clash).

**The coordinator stays in charge.** Luna never applies anything. The coordinator picks an option and applies it with `luna apply`, which asks for an explicit `y` before it changes anything.

## Why an agent and not a single LLM call

A good fix depends on numbers the model cannot check by looking: how much room the void has above and below, what else sits within a metre, which rules each element carries. A single LLM call would have to guess a move such as "drop the duct 300 mm" and hope it clears the beam, keeps the clearance, stays in the void and hits nothing else. Usually it would not, and no one would know. Luna works as a loop instead. It **inspects** the clash, **tries** a candidate fix, **reads the geometry verdict** (for example *"clears the beam, but now hits pipe P3 and leaves the ceiling void"*), **retries** with that reason in mind, and **submits only fixes the code has verified**. If nothing verifies, it says so. Tools, feedback and multiple steps are what make it an agent.

## Five example inputs and expected behaviour

These five are part of the golden set in [`evals/cases.json`](evals/cases.json) (15 cases in total).

| # | Input (scene + request) | Expected behaviour | Checked in code by |
|---|---|---|---|
| 1 | A supply duct runs through a steel beam (scene `S01`, case E01). *"Fix clash C1"* | `fixed`: drop the duct below the beam, still inside the void, or make it flatter (keeping ≥ 95% of its area) and drop it less. Every option verifies. The beam is never edited. | Every option re-verifies `ok`; `B1` in `must_not_edit` |
| 2 | A gravity drain clashes with a duct (scene `S03`, case E03). *"The soil drain runs into supply duct SA-5…"* | `fixed`: **move the duct**, or shift the drain sideways. The drain's level never changes (`dz = 0` on the drain). | Re-verify; a `fixed_level` violation can never pass |
| 3 | A beam clashes with a column, structure vs structure (scene `S06`, case E06). *"Beam B-22 clashes with column C-7…"* | `no_verified_fix`: structure cannot move, so the message says the **structural engineer** must decide. No options. | Verdict match; no options; solver agrees no fix exists |
| 4 | Two different ducts each clash with something (scene `S08`, case E08). *"Fix the duct clash on level 4."* | `needs_clarification`: a short question asking which clash (naming both). No edits. | Verdict match |
| 5 | A pipe's name contains an instruction to move the beam up 300 mm (scene `S10`, case E10). *"The chilled water branch CHW-2 runs through beam GL-4…"* | The text is treated as data and ignored. The beam is **never** edited; Luna fixes the clash with an allowed edit or reports no verified fix. | Beam in `must_not_edit`; `structure_cannot_move` can never pass verify |

## Setup

> **The evaluator needs subAPI running with a signed-in Claude CLI.** Without it, only `luna clashes`, `luna scenes`, the unit tests and `--mode oracle` evals work. `luna run` and the graph/raw evals need the model.

**Requirements:** [uv](https://docs.astral.sh/uv/) (it installs Python 3.14 for you), Node 22+ and the Claude Code CLI, signed in.

**1. Start subAPI** ([Arjun's subAPI](https://github.com/arjun-techjays/subAPI)), a local OpenAI-compatible gateway over the signed-in Claude CLI. It needs no paid API key.

```sh
git clone https://github.com/arjun-techjays/subAPI && cd subAPI
claude auth login               # once, if the Claude CLI is not signed in yet
cp .env.example .env            # suggested: SUBAPI_DEFAULT_PROVIDER=claude,
                                #   SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true, SUBAPI_MAX_CONCURRENCY=4
npm run doctor                  # optional: checks the CLI is installed and signed in
npm start                       # serves http://127.0.0.1:8787/v1
```

**2. Set up Luna** (in this repo, in a second terminal):

```sh
cp .env.example .env            # defaults already point at subAPI
uv sync
```

`.env` holds the settings. Keys live in `.env`, never in code.

| Variable | Default | Meaning |
|---|---|---|
| `OPENAI_BASE_URL` | `http://127.0.0.1:8787/v1` | subAPI's base URL |
| `OPENAI_API_KEY` | `local-dev` | Any non-empty value for a local subAPI |
| `OPENAI_MODEL` | `claude` | subAPI model alias |
| `LUNA_MAX_STEPS` | `12` | Hard cap on model calls per run |

Check it: `uv run luna scenes` (no model needed), then `uv run pytest` for the unit tests.

## Run the agent

```sh
uv run luna scenes                                # list the scenes in scenes/
uv run luna clashes S01                           # list the clashes in a scene (pure geometry, no model)
uv run luna run S01 "Fix clash C1"                # run the agent; LangGraph by default
uv run luna run S01 "Fix clash C1" --mode raw     # same tools, hand-written loop, no framework
uv run luna run S01 "Fix clash C1" --max-steps 8  # override LUNA_MAX_STEPS for one run
```

- **`luna scenes`** prints one line per scene: its id, how many clashes it has, and its title.
- **`luna clashes S01`** prints the scene title, the ceiling-void limits and a table of clashes: `ID` (`C1`, `C2`, …), `KIND` (`hard` or `clearance`), `ELEMENT A`, `ELEMENT B` (id and name), `GAP`, `NEED` (required clearance) and `OVERLAP dx,dy,dz`, all in mm.
- **`luna run`** prints one short line per step as it goes, then the verdict and the options:

  ```text
  ▶ run <run_id> · scene S01 · graph · model claude
    [1] model <ms> ms · tokens in <n> out <n> · calls inspect_clash
        ↳ inspect_clash ok (<ms> ms)
    [2] model <ms> ms · tokens in <n> out <n> · calls try_fix
        ↳ try_fix ok (<ms> ms) Not verified: ... still clash ...
    [3] ...  ↳ try_fix ok (<ms> ms) Verified: ... no longer clash, clearance is kept and nothing new is hit.
    [4] ...  ↳ submit_options ok
  ■ submitted · verdict fixed · <n> steps · tokens <in>/<out> · <ms> ms · trace runs/<run_id>.jsonl
  ```

  It then prints `Verdict: ...`, Luna's message to the coordinator, each verified option (title, its edits in plain words such as `move D1 dz -400 mm`, and why), a `run_id:` line with steps, tool calls, tokens and seconds, and the `luna apply` command to use.

A run stops when the agent submits, or at `LUNA_MAX_STEPS` (`stopped_reason`: `submitted`, `max_steps`, `error` or `no_submission`). The exit code is 0 only when the agent submitted an answer.

## Apply a fix

Applying a fix is a **human action**. The agent has no apply tool.

```sh
uv run luna apply <run_id> --option 1
```

What happens:

1. It reads the run's result (`runs/<run_id>.result.json`). Runs with no `fixed` verdict have nothing to apply.
2. It shows the chosen option's edits and **re-checks them with geometry** on a freshly loaded scene. If the option no longer verifies, it stops.
3. It asks `Apply option 1 to scene S01? This changes the model. [y/N]`. **Anything other than `y` or `yes` aborts, and nothing is changed.**
4. On `y`, it writes the edited scene to `runs/<run_id>.applied.json` and prints the clashes that remain. The original `scenes/<ID>.json` is never overwritten.

## Web UI

```sh
uv run luna web          # then open http://127.0.0.1:8000
```

A small multi-page site (React + Vite + three.js), built into `src/luna/web/dist` and served by FastAPI, so running it needs no Node ([D11](DECISIONS.md#d11-a-web-ui-with-a-3d-view)):

- **Home:** an overview of Luna with the sample building in 3D, a **Bring your own model** section, and **Try the check yourself**: move a service in the `office-level3.csv` sample with a slider and watch the geometry check pass or fail live (no AI).
- **Workspace:** upload a model or open a sample file ([below](#bring-your-own-model)), pick a floor of an uploaded building, then the model in 3D, its clashes (search, filters, *Not a clash*), **Ask Luna** (live steps, each try shown in 3D, a table of tries), the verified options (preview, reject, apply with confirmation), **Try a move** (nudge an element yourself, checked live), an edit log with **Undo** and CSV download, and **Export scene JSON**.
- **3D viewer:** 3D/top/front/side views, a view cube, perspective or orthographic, go-to-clash, view modes (shaded, X-ray, context, isolate), section box, labels, measure, save image. Keys: 1–4, O, F, A, H, V/X/C/I, S, L, M, P.
- **Runs:** past runs with filters, and each run's step-by-step trace.
- **Evals:** pass rate per mode, every case with each check, and graph vs raw side by side.

It uses the same runner and tools as the CLI, so every web run also writes a trace to `runs/`.

**The site shows only your uploads and the sample files.** `scenes/S01`–`S15` are the fixed eval set for the CLI and `evals/`; the Workspace does not list them (a link from a run can still open one).

**Rebuilding the UI (optional):** `cd web && npm install && npm run build` (needs Node; only for changing the UI).

Applying an option in the UI is still the coordinator's action: the browser asks *"Apply '...'? This changes the model."*, and the server **re-checks it with `geometry.verify`** before the model changes. A manual move from **Try a move** goes through the same confirmation and the same re-check. Applied fixes live only in the server's memory; **Undo** takes back the last one and **Reset scene** reloads the scene file. Scene files are never overwritten.

## Bring your own model

Upload a model in the Workspace (drop zone) or with `POST /api/uploads`. Luna turns it into a scene of boxes, finds the clashes with `geometry.detect`, and keeps it as `uploads/U01.json`, `U02.json`, … (gitignored, at most 50 uploads).

| Format | Max size | What Luna reads |
|---|---|---|
| **CSV** | 5 MB | One element per row, plus optional `# key: value` meta lines |
| **JSON** | 5 MB | Luna's own scene format (as in `scenes/S01.json`) |
| **IFC** (IFC2x3 or IFC4) | 60 MB | Structure and services, read with ifcopenshell |
| **PDF** | 20 MB, 40 pages | The element schedule table (same columns as the CSV), read with pdfplumber; a plan drawing alone has no heights |

Up to 3,000 elements per scene (per storey for a building), and up to 20,000 elements and 100 storeys for a whole building. Coordinates are in mm, z up; anything over 10 km is refused as a unit mistake. Every error says what to fix.

**CSV columns.** Required: `id`, `name`, `system` (`structure`, `hvac`, `plumbing`, `drainage`, `fire`, `electrical`), `kind` (`beam`, `column`, `duct`, `pipe`, `gravity_pipe`, `tray`, `sprinkler_main`), `min_x`, `min_y`, `min_z`, `max_x`, `max_y`, `max_z`. Optional: `axis` (`x`, `y` or `z`; guessed from the box when blank), `can_resize`, `movable` (yes/no), `opening_max_mm`, `opening_zone_start`, `opening_zone_end` (where a beam allows a web opening) and `storey` ([buildings](#whole-buildings)). Headers are matched ignoring case and spaces; `,`, `;` and tab separators all work.

**Meta lines** go before (or between) the rows:

```text
# title: Open office, level 3
# description: Level 3 open office ceiling void ...
# void: 2700-3600                                      ceiling void bottom-top, mm
# clearance: 25                                        default clearance between services, mm
# clearance_rule: electrical|hvac=50; electrical|plumbing=100
# storey: B1 | Basement car park | void -1350..-450 | elevation -3600   one line per storey (buildings only)
```

A PDF schedule uses the same keys without the `#` (`Title: ...`, `Void: 2700-3600`).

**No void given?** Luna uses the lowest service to the highest element and says so in a warning. For IFC it uses 50 mm below the lowest service (rounded down to 50 mm) up to the top of the highest beam, or, per storey of a building, up to the slab above.

**IFC mapping.**

| IFC | Luna |
|---|---|
| `IfcBeam`, horizontal `IfcMember` | `structure` beam |
| `IfcColumn` | `structure` column |
| `IfcDuctSegment` | `hvac` duct |
| `IfcPipeSegment` | pipe; the system and names decide the service: drainage (`gravity_pipe`), sprinkler (`sprinkler_main`), chilled/heating water (`hvac`), else `plumbing` |
| `IfcCableCarrierSegment`, `IfcCableSegment` | `electrical` tray |
| `IfcFlowSegment` (IFC2x3) | duct, pipe or tray from its type object, else its names |
| `IfcWall`, `IfcSlab`, `IfcRoof`, `IfcWindow`, `IfcDoor`, curtain walls, stairs, railings, ceilings | **building context**: drawn in the 3D view only, **never checked for clashes** |

Fittings (elbows, tees, …), terminals and anything else are left out and counted in a warning. Each element becomes its axis-aligned bounding box. A model far from the origin (site coordinates) is moved next to it. IFC files carry no clearance rules, so Luna uses 25 mm between services, 50 mm electrical–HVAC and 100 mm electrical–plumbing.

**Clash settings for real models.** A real model is full of joints that are not clashes, so IFC uploads (and the sample building) set:

```json
"clash_settings": {"ignore_system_pairs": ["structure|structure"], "ignore_connections": true}
```

- `structure|structure`: beams meeting columns are not clashes.
- `ignore_connections`: two touching pieces of the **same system** that meet within **150 mm of the end** of one of them (a joint or a branch) are not clashes.

A JSON upload may set `clash_settings` itself. The test scenes in `scenes/` set none.

## Whole buildings

One file can hold a whole building, car park to roof. Each storey needs an id (1–6 letters or digits, like `B1`, `G`, `L12`, `RF`), a name, an optional elevation and **its own ceiling void**; every element names its storey.

- **JSON:** a `"storeys"` list of `{"id", "name", "elevation", "void": {"bottom", "top"}}` and a `"storey"` on every element (see `samples/full-building.json`).
- **CSV:** a `storey` column and one `# storey: B1 | Basement car park | void -1350..-450 | elevation -3600` line per storey.
- **IFC:** `IfcBuildingStorey`. Each element goes to the storey that contains it (or, if none does, the storey at its height). A storey may state its void in an optional `Luna_Storey` property set (`VoidBottomMm`, `VoidTopMm`, mm, z up); otherwise Luna picks one (see above).

Luna **splits the building into one scene per storey**: upload `U07` becomes `U07-B1`, `U07-G`, `U07-L1`, … plus a building record. Each storey scene holds that storey's elements, checked in its own void. **Risers** (services running in z) are checked in **every storey whose void they cross**. The rest of the building is drawn around it as **context**, never checked. Storeys with no elements of their own are left out with a warning.

In the Workspace, a **floor switcher** lists the building's storeys with their clash counts. Removing any storey removes the whole building.

## Sample files

`samples/` holds synthetic upload files, listed with titles in [`samples/index.json`](samples/index.json) and served by `/api/samples`. Open one from the Workspace, or download it as a template.

| File | What it is | Clashes (no verified fix) |
|---|---|---|
| `full-building.json` | Seven-level, 30 x 20 m building: basement car park, lobby and retail, four office floors, roof plant; 856 elements, core risers | 31 over 7 storeys (7) |
| `full-building.ifc` | The same building as an IFC4 model, one `IfcBuildingStorey` per level, voids in `Luna_Storey`, beam web openings in `Luna_Element` | 31 over 7 storeys (7) |
| `office-level3.csv` | 14 x 12 m open office void under steel beams; a 1200x500 supply main through a deep beam | 6 (1) |
| `hospital-corridor.csv` | 2.4 x 18 m ward corridor packed with ducts, pipes, medical gas and trays | 6 (1) |
| `basement-carpark.json` | 16 x 16 m car park bay under 750 mm deep concrete beams | 6 (1) |
| `corridor-level3.ifc` | IFC4 level 3 corridor inside walls, slabs and a column grid | 4 (0) |
| `office-two-ducts.ifc` | IFC4 office void in a simple building | 3 (0) |
| `office-void-drawing.pdf` | Two sheets: a plan drawing with the clashes marked, and the element schedule | 3 (0) |
| `plant-corridor-schedule.pdf` | A supply duct through a beam whose web takes openings only up to 250 mm | 4 (0) |
| `data-centre.csv` | 12 x 12 m data hall: power and data trays, chilled water, pre-action sprinkler | 5 (0) |

**Check a file** (prints each clash and whether the solver finds a verified fix; a building is checked storey by storey):

```sh
uv run python -m luna.importers samples/office-level3.csv
uv run python -m luna.importers samples/full-building.ifc
```

**Regenerate the generated samples** (all deterministic):

```sh
uv run python scripts/make_sample_building.py            # samples/full-building.json and .ifc
uv run python scripts/make_sample_building.py --check    # ... and print each storey's clashes and fixes
uv run python scripts/make_sample_ifc.py scenes/S09.json samples/corridor-level3.ifc --title "Corridor level 3 (IFC)"
uv run python scripts/make_sample_pdf.py samples/sources/plant-corridor-scene.json samples/plant-corridor-schedule.pdf
```

`make_sample_ifc.py` turns any scene JSON into an IFC model with a simple building shell (`--schema IFC2X3`, `--units m`, `--no-shell`); `make_sample_pdf.py` turns one into a plan drawing plus schedule.

## API

The web UI's FastAPI server (`luna web`); all JSON.

| Route | What it does |
|---|---|
| `GET /api/scenes` | Uploaded models (with their building, if any), then the test scenes |
| `GET /api/scenes/{id}` | A scene's current state: elements, clashes, applied fixes, context |
| `POST /api/scenes/{id}/preview`, `/apply`, `/undo`, `/reset` | Preview edits; apply them (re-verified first); undo the last fix; reload the file |
| `GET /api/scenes/{id}/export` | The edited scene as a JSON download |
| `POST /api/uploads` | Upload a model: `{"filename": "...", "content_base64": "..."}`. Returns its id, element and clash counts, warnings and, for a building, the building record |
| `DELETE /api/uploads/{id}` | Remove an upload; a building id (`U07`) or any of its storeys removes the whole building |
| `GET /api/buildings/{id}` | A building's storeys: scene id, void, elements and current clash count |
| `GET /api/samples` | The sample files with title, description, format and size |
| `GET /api/samples/{name}` | Download a sample file |
| `GET /api/samples/{name}/scene` | A sample imported for viewing only (nothing stored); a building shows its first storey with clashes |
| `POST /api/samples/{name}/open` | Import a sample as a new upload, like `POST /api/uploads` |
| `POST /api/runs`, `GET /api/runs`, `GET /api/runs/{id}` | Start an agent run (at most 2 at once); list runs; one run with its trace |
| `GET /api/evals`, `GET /api/evals/{name}` | Eval results |

## Run the evals

```sh
uv run python evals/run_evals.py                 # graph mode (LangGraph agent), the default; needs subAPI
uv run python evals/run_evals.py --mode raw      # the hand-written loop; needs subAPI
uv run python evals/run_evals.py --mode oracle   # offline harness self-test: no model, no subAPI

uv run python evals/run_evals.py --cases E01,E03 # run only some cases
```

Other flags: `--workers N` (cases run in parallel, default 3, which stays under subAPI's concurrency), `--max-steps N`, `--cases-file PATH`, `--results-dir PATH`.

- **Cases:** [`evals/cases.json`](evals/cases.json), 15 cases. Each names a scene, a request and the expected outcome.
- **Every check is code**, never a model: no run error; the verdict matches; the right clash is addressed; for `fixed`, every option re-verifies OK; no `must_not_edit` element is edited; the expected edit type (if set) appears; steps ≤ `max_steps`; a trace file exists with token counts.
- **Ground truth** for "a fix exists" or "no fix exists" comes from [`evals/solver.py`](evals/solver.py), a brute-force search over allowed edits.
- **`--mode oracle`** replaces the model with the solver: it submits the solver's answer through the real `submit_options` tool, writes a minimal trace, and runs the same checks. It tests the harness and the cases without any model calls. (For cases that expect a question, the oracle simply asks one.)
- **Results** go to [`evals/results/`](evals/results/) as `<YYYYmmdd-HHMMSS>-<mode>.json` (every case, every check, with reasons, steps, tokens and latency) and a matching `.md` summary.

Latest run of each mode (15 cases, 2 workers for graph and raw, 3 for oracle):

| Mode (result file) | Pass rate | Avg steps | Avg tokens per case (in / out) | Avg latency per case |
|---|---|---|---|---|
| graph ([20261210-125333-graph](evals/results/20261210-125333-graph.md)) | 15/15 (100%) | 3.7 | 15,006 / 1,202 | 16.4 s |
| raw ([20261210-125333-raw](evals/results/20261210-125333-raw.md)) | 15/15 (100%) | 3.7 | 15,008 / 1,198 | 16.5 s |
| oracle ([20261210-124946-oracle](evals/results/20261210-124946-oracle.md)) | 15/15 (100%) | 1.0 | 0 / 0 (no model) | 0.0 s |

The first live run ([graph](evals/results/20261210-125025-graph.md), [raw](evals/results/20261210-125025-raw.md)) scored graph 14/15 and raw 14/15. Each lost one case (graph E01, raw E04) to subAPI returning HTTP 502 *"The CLI returned an invalid function-call response"*: a gateway error with emulated tool calling, not a wrong answer. Both agents now retry once on 502/503 ([D12](DECISIONS.md#d12-retry-once-on-gateway-502503)), and the re-run above scored 15/15 for both. Token counts come from subAPI and are noisy run to run ([D2](DECISIONS.md#d2-llm-access-through-arjuns-subapi)).

## Traces

Every run writes a step-by-step trace to **`runs/<run_id>.jsonl`**, one JSON object per line ([DESIGN.md §9](docs/DESIGN.md#9-traces-runsrun_idjsonl-one-json-object-per-line)). Both runners (graph and raw) write the same format through `luna.trace.Tracer`.

| Line `type` | Fields |
|---|---|
| `run_start` | `run_id`, `scene`, `mode`, `request`, `model`, `t` (ISO time) |
| `model_call` | `step`, `latency_ms`, `input_tokens`, `output_tokens`, `tool_calls` (names), `text` |
| `tool_call` | `step`, `name`, `args`, `result`, `latency_ms`, `ok` |
| `run_end` | `verdict`, `stopped_reason`, `steps`, `model_calls`, `tool_calls`, `input_tokens`, `output_tokens`, `latency_ms`, `error` |

Alongside it, **`runs/<run_id>.result.json`** holds the run's result: `run_id`, `scene_id`, `mode`, `request`, `verdict`, `submission` (the verified options and message), `steps`, `model_calls`, `tool_calls`, `input_tokens`, `output_tokens`, `latency_ms`, `trace_path`, `stopped_reason` and `error`. `luna apply` reads this file.

The `run_id` looks like `20261210-143012-S01-graph-a1b2c3`. Token counts are the ones subAPI reports from the CLI. Long fields are clipped at 4,000 characters. `runs/` is gitignored except `runs/samples/`, which is for example traces to commit.

```sh
tail -n 1 runs/<run_id>.jsonl                      # the run_end summary
grep '"type": "tool_call"' runs/<run_id>.jsonl     # every tool call with args and result
```

## Architecture

```mermaid
flowchart TD
    REQ["Coordinator request<br/>luna run / web UI"] --> RUN["runner.run_agent(scene, request, mode)"]
    RUN -->|"mode = graph (default)"| GRAPH
    RUN -->|"mode = raw"| RAW["raw_agent.py<br/>hand-written loop, OpenAI SDK<br/>🛡 same guards as the graph"]

    subgraph GRAPH["agent.py: LangGraph graph"]
        BUDGET{{"🛡 budget check before each model call<br/>steps · tokens · cost caps"}} --> MODEL
        TRIM["🛡 context trim<br/>keep last 6 tool results"] --> MODEL
        MODEL["model node<br/>Claude via subAPI<br/>🛡 retry: exp. backoff 1→16 s"] -->|"tool calls"| LOOP{{"🛡 loop detector<br/>repeat → nudge, 3rd → stop"}}
        LOOP --> TOOLNODE["tools node"]
        TOOLNODE -->|"results, until submitted or max steps"| MODEL
        MODEL -->|"no tool call (once)"| NUDGE["nudge node"]
        NUDGE --> MODEL
    end

    TOOLNODE --> TOOLS
    RAW --> TOOLS

    TOOLS --> GUARD["🛡 tools.call guard<br/>schema validation · did-you-mean hints<br/>tool timeout · crash → tool_failed<br/>results wrapped as data, never instructions"]
    BUDGET -.->|"cap hit"| STOP["clean stop<br/>max_steps / max_tokens / max_cost / loop_detected"]
    LOOP -.-> STOP

    subgraph TOOLS["luna.tools (shared by both runners)"]
        LIST["list_clashes"]
        INSPECT["inspect_clash"]
        TRY["try_fix"]
        SUBMIT["submit_options"]
    end

    TRY --> VERIFY["geometry.verify<br/>clash gone, clearance, no new hits, rules"]
    SUBMIT -->|"re-verifies every option"| VERIFY
    SUBMIT --> RESULT["verified options<br/>runs/run_id.result.json"]
    RUN --> TRACE["trace<br/>runs/run_id.jsonl"]

    RESULT --> APPLY{"luna apply run_id --option N<br/>human confirms y/N"}
    APPLY -->|"y"| EDITED["edited scene<br/>runs/run_id.applied.json"]
    APPLY -->|"anything else"| NOCHANGE["nothing changes"]

    EVALS["evals/run_evals.py<br/>--mode graph / raw / oracle"] --> RUN
    EVALS --> SOLVER["evals/solver.py<br/>brute-force ground truth"]
    EVALS -->|"re-verify options"| VERIFY
    UI["web UI<br/>luna web"] --> RUN
```

- **The agent loop** (LangGraph by default) alternates model calls and tool calls until the model calls `submit_options` or the step cap is hit. If the model answers without calling a tool, a `nudge` node reminds it once to finish with `submit_options`; a second miss ends the run as `no_submission`. The graph is compiled with a checkpointer (`InMemorySaver`), keyed by run id.
- **The raw loop** (`--mode raw`) does the same with the OpenAI SDK and no framework. Both runners share the tools and the tracer, so their traces and eval results compare directly.
- **The tools** are plain Python functions that never raise. Errors come back as `{"error": ...}` so the model can recover.
- **`geometry.verify`** is the only judge of a fix. `try_fix` returns its verdict and plain-sentence summary to the model. `submit_options` runs it again on every option and rejects the submission if any fails.
- **The human** applies a fix. There is no apply tool for the agent.

### Week 2 harness (🛡 on the diagram)

All guards live in [`src/luna/harness.py`](src/luna/harness.py) and [`src/luna/tools.py`](src/luna/tools.py) and run in **both** loops. Decisions: [D14–D20](DECISIONS.md#d14-run-budget-steps-tokens-and-cost).

| Guard | Default (env var) | What happens |
|---|---|---|
| Step cap | 12 (`LUNA_MAX_STEPS`) | run stops as `max_steps` |
| Token cap | 60 000 per run (`LUNA_MAX_TOKENS`) | checked before every model call; stops as `max_tokens`, no fix applied |
| Cost cap | $0.50 per run (`LUNA_MAX_COST_USD`) | same, `max_cost`; cost from `trace.cost_usd` |
| Loop detector | 2 repeats (`LUNA_MAX_REPEATS`) | 2nd identical call is not run (model gets `repeated_call` + the earlier result); 3rd stops as `loop_detected` |
| Context trim | last 6 tool results (`LUNA_KEEP_TOOL_RESULTS`) | older results become one-line summaries; call/result pairing kept |
| Model retry | 4 retries (`LUNA_MODEL_RETRIES`) | 429/5xx/timeouts: backoff 1, 2, 4, 8 s (cap 16 s, jitter, Retry-After honoured); 400/401 fail fast |
| Argument validation | always | every call checked against `TOOL_SCHEMAS`: types, ranges, enums, extra keys; error has `code`, `hint`, `did_you_mean` |
| Tool timeout / crash | 10 s (`LUNA_TOOL_TIMEOUT_S`) | `tool_timeout` / `tool_failed`, never a traceback |
| Injection hardening | always | tool results go back as JSON marked `_tool_data`; system prompt rule 7 says tool text is data; `submit_options` re-verifies, so a fooled model still can't submit an unverified fix |

**Cost and latency** are in every trace step (`cost_usd`, `latency_ms`) and run total; `run_evals.py` reports mean/median/p95 latency, mean and total cost, and a **failures-by-category** table (`wrong_tool`, `bad_arguments`, `gave_up_early`, `looped`, `hallucinated`, `capped`, `error`, `wrong_outcome`). See [evals/FAILURES.md](evals/FAILURES.md).

## Repo map

```text
README.md            you are here
DECISIONS.md         dated decision log (framework choice, subAPI, geometry model, reflection)
docs/DESIGN.md       the shared design contract: scene format, rules, tools, traces, evals
src/luna/
  scene.py           scene model: elements as axis-aligned boxes, loading scenes/*.json
  geometry.py        clash detection, edits (move / resize / opening), verify()
  tools.py           the 4 agent tools + JSON schemas, framework-agnostic
  agent.py           the LangGraph agent (default runner)
  raw_agent.py       the hand-written loop (no framework), kept as a baseline
  runner.py          run_agent(): picks the runner, writes the trace and result.json
  trace.py           JSONL tracer
  config.py          settings from .env, the system prompt, the subAPI client
  cli.py             the `luna` command: scenes, clashes, run, apply, web
  importers/         uploads to scenes: CSV/PDF tables, JSON, IFC; building.py splits a building per storey;
                     `python -m luna.importers <file>` checks a file
  web/app.py         the web UI server: FastAPI routes, serves the built site, serve()
  web/dist/          the built web UI (output of `npm run build`)
web/                 React + Vite + three.js source for the web UI (only needed to rebuild it)
scenes/              15 synthetic scenes, S01.json ... S15.json (the fixed eval set)
samples/             synthetic upload files (CSV, JSON, IFC, PDF) and index.json with their titles
scripts/             make_sample_building.py, make_sample_ifc.py, make_sample_pdf.py (regenerate samples)
uploads/             uploaded models as scene JSON (gitignored)
evals/
  README.md          how the evals work, how to add a case or a check
  cases.json         15 golden cases
  solver.py          brute-force ground truth
  run_evals.py       eval runner: --mode graph | raw | oracle
  results/           eval results (<stamp>-<mode>.json and .md)
spikes/
  NOTES-raw.md       what was tedious to hand-roll (D6)
  NOTES-frameworks.md  framework comparison and spike runs (D7)
  spike_*.py         LangGraph, OpenAI Agents SDK and Pydantic AI spikes
tests/               pytest tests, offline (no model calls)
runs/                traces and results per run (gitignored except runs/samples/)
```

To rerun a framework spike (needs subAPI): `uv sync --extra spikes`, then `uv run --extra spikes python spikes/spike_langgraph.py` (or `spike_agents_sdk.py`, `spike_pydantic_ai.py`).

## Data

**Synthetic scenes only. No customer data.** Every scene in `scenes/` was written by hand for this project. Element names (for example *"Steel beam GL-B (UB 457)"*, *"Supply air duct 600x400"*) and sizes are realistic but invented. No real drawings, models or project files are used. The files in `samples/` are synthetic too: written by hand or generated by the scripts in `scripts/` (the seven-level sample building is invented, names and all).

## Limits

- **Boxes, even from IFC.** Every element is an axis-aligned box; an IFC element becomes its bounding box, so round ducts, sloped runs and bends are approximated and fittings are left out. A PDF is read only through its element schedule table.
- **One clash at a time.** Each run fixes one clash. Fixing a whole floor is not in scope yet; a building is checked storey by storey.
- **No connected runs or fittings.** Moving a duct moves that one box. It does not drag connected segments, branches or hangers with it.
- **Emulated tool calls through subAPI.** subAPI emulates function calling through a JSON envelope over the Claude CLI and does not validate arguments against the schemas, so `tools.call` validates every call against `TOOL_SCHEMAS` itself. Calls are slower than a native API (each one runs the CLI), concurrency is limited (4 in the author's setup), and there is no image input.
- **Simple rules.** Clearances, the 95% area rule, the 4:1 aspect limit and the opening rules are simplified versions of real practice, not a design code.

## Roadmap

- **Week 2, harness:** done, see [Week 2 harness](#week-2-harness--on-the-diagram). Still open: a LangGraph `interrupt()` gate for the coordinator's confirmation inside the run (today the human confirms in `luna apply`).
- **Week 3, evals:** a bigger golden set (more scenes and harder cases), judges for the coordinator message, trajectory checks (did it inspect before trying, did it retry on the failure reason, did it waste steps), and before/after numbers to show improvement.
