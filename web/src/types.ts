// Types for the Luna API JSON (src/luna/web/app.py). Shapes follow docs/DESIGN.md §3–§9 and
// were checked against the live server. Units are integer millimetres; z is up.

// ---------------------------------------------------------------- scene

export type System = 'structure' | 'hvac' | 'plumbing' | 'drainage' | 'fire' | 'electrical'
export type Kind = 'beam' | 'column' | 'duct' | 'pipe' | 'gravity_pipe' | 'tray' | 'sprinkler_main'
export type Axis = 'x' | 'y' | 'z'
export type Vec3 = [number, number, number]

export interface Box {
  min: Vec3
  max: Vec3
}

/** Beams only: where a web opening may be cut. `zone` is [start, end] along the beam's axis. */
export interface Openings {
  max_size_mm: number
  zone: [number, number]
}

export interface Element {
  id: string
  name: string
  system: System
  kind: Kind
  axis: Axis
  box: Box
  movable: boolean
  fixed_z: boolean
  can_resize: boolean
  cross_section_mm: { width: number; height: number }
  openings?: Openings
}

export type ClashKind = 'hard' | 'clearance'

export interface Clash {
  id: string
  a: string
  b: string
  kind: ClashKind
  gap_mm: number
  /** [dx, dy, dz] overlap for hard clashes, null for clearance clashes. */
  overlap_mm: Vec3 | null
  required_mm: number
  a_name: string
  b_name: string
}

/** A fix the coordinator applied in this server process (cleared by Reset). */
export interface AppliedFix {
  clash_id: string
  title: string
  edits: Edit[]
}

/** GET /api/scenes/{id}: the current in-memory state of a scene plus its clashes. */
export interface Scene {
  id: string
  title: string
  description: string
  void: { bottom: number; top: number }
  default_clearance_mm: number
  /** Key: the two systems sorted and joined with "|", e.g. "electrical|hvac". */
  clearance_rules: Record<string, number>
  elements: Element[]
  /** [host, through] pairs with an applied web opening. */
  openings_applied: [string, string][]
  clashes: Clash[]
  applied: AppliedFix[]
  /** Building parts around the services (from IFC uploads), drawn for context only; never checked for clashes. */
  context?: ContextItem[]
}

export type ContextKind =
  | 'wall'
  | 'slab'
  | 'roof'
  | 'window'
  | 'door'
  | 'curtain_wall'
  | 'stair'
  | 'railing'
  | 'ceiling'
  /** Another storey's services (building uploads): drawn like real elements, never picked or checked. */
  | 'service'
  /** Another storey's beams and columns (building uploads). */
  | 'structure'

/** One building part around the services: an axis-aligned box in mm, z up. */
export interface ContextItem {
  kind: ContextKind
  name: string
  box: Box
  /** Building uploads: the storey this part belongs to (architecture may carry it too). */
  storey?: string
  /** 'service' and 'structure' items: the element's system, kind and run axis. */
  system?: System
  element_kind?: Kind
  axis?: Axis
}

/** GET /api/scenes: one entry per scene file. */
export interface SceneSummary {
  id: string
  title: string
  description: string
}

// ---------------------------------------------------------------- edits and verification

export interface MoveEdit {
  op: 'move'
  element: string
  dx: number
  dy: number
  dz: number
}

export interface ResizeEdit {
  op: 'resize'
  element: string
  width: number
  height: number
}

export interface OpeningEdit {
  op: 'opening'
  host: string
  through: string
}

export type Edit = MoveEdit | ResizeEdit | OpeningEdit

export interface Violation {
  code: string
  element: string
  detail: string
}

export interface NewClash {
  a: string
  b: string
  kind: ClashKind
  gap_mm: number
  required_mm: number
  a_name: string
  b_name: string
}

export interface VerifyResult {
  ok: boolean
  target_resolved: boolean
  violations: Violation[]
  new_clashes: NewClash[]
  summary: string
}

export interface ApplyRequest {
  clash_id: string
  edits: Edit[]
  title?: string
}

/** POST /api/scenes/{id}/apply: the new scene state plus the verify result. */
export interface ApplyResponse extends Scene {
  verify: VerifyResult
}

/** POST /api/scenes/{id}/preview: what the scene would look like with the edits. Nothing is stored. */
export interface PreviewResponse {
  scene: Scene
  verify: VerifyResult
  changed: string[]
}

// ---------------------------------------------------------------- agent runs

export type Mode = 'graph' | 'raw'
export type Verdict = 'fixed' | 'no_verified_fix' | 'needs_clarification'
export type StoppedReason = 'submitted' | 'max_steps' | 'error' | 'no_submission'

export interface Option {
  title: string
  edits: Edit[]
  why: string
  /** Set by submit_options after the option re-verifies in code. */
  verified?: boolean
}

export interface Submission {
  verdict: Verdict
  clash_id: string | null
  options: Option[]
  message: string
}

/** The agent's RunResult (runner.py), as stored in runs/<run_id>.result.json. */
export interface RunResult {
  run_id: string
  scene_id: string
  mode: Mode
  request: string
  verdict: Verdict | null
  submission: Submission | null
  steps: number
  model_calls: number
  tool_calls: number
  input_tokens: number
  output_tokens: number
  latency_ms: number
  trace_path: string
  stopped_reason: StoppedReason
  error: string | null
}

// Trace lines (runs/<run_id>.jsonl, DESIGN.md §9).

export interface RunStartStep {
  type: 'run_start'
  run_id: string
  scene: string
  mode: Mode
  request: string
  model: string
  /** ISO timestamp. */
  t: string
}

export interface ModelCallStep {
  type: 'model_call'
  step: number
  latency_ms: number
  input_tokens: number | null
  output_tokens: number | null
  /** Names of the tools the model asked for. */
  tool_calls: string[]
  text: string
}

export interface ToolCallStep {
  type: 'tool_call'
  step: number
  name: string
  args: Record<string, unknown>
  /** The tool's JSON result; `{ error: string }` when the tool failed (then ok is false). */
  result: Record<string, unknown>
  latency_ms: number
  ok: boolean
}

export interface RunEndStep {
  type: 'run_end'
  verdict: Verdict | null
  stopped_reason: StoppedReason
  steps: number
  model_calls: number
  tool_calls: number
  input_tokens: number
  output_tokens: number
  latency_ms: number
  error: string | null
}

export type TraceStep = RunStartStep | ModelCallStep | ToolCallStep | RunEndStep

/** GET /api/runs/{run_id}. `result` is null until the run finishes. */
export interface RunStatus {
  run_id: string
  status: 'running' | 'done' | 'error'
  error: string | null
  steps: TraceStep[]
  result: RunResult | null
}

export interface StartRunRequest {
  scene: string
  request: string
  mode?: Mode
}

export interface StartRunResponse {
  run_id: string
}

/** GET /api/runs: newest first. Rows come from result files, plus runs this server started that are still going
 * (their steps and tokens are counted from the trace so far; latency_ms is null until they finish). */
export interface RunSummary {
  run_id: string
  scene: string | null
  mode: Mode | null
  request: string | null
  verdict: Verdict | null
  status: RunStatus['status'] | null
  steps: number | null
  input_tokens: number | null
  output_tokens: number | null
  latency_ms: number | null
  /** ISO timestamp (local time, no zone). */
  started: string | null
}

// ---------------------------------------------------------------- evals

export type EvalMode = Mode | 'oracle'

/** GET /api/evals: one row per evals/results/<name>.json, newest first. `name` is the file stem. */
export interface EvalSummary {
  name: string
  mode: EvalMode | null
  pass: number | null
  total: number | null
  pass_rate: number | null
  total_input_tokens: number | null
  total_output_tokens: number | null
  mean_latency_s: number | null
  mean_steps: number | null
  /** ISO timestamp the eval run started. */
  created: string | null
}

export interface EvalCheck {
  name: string
  ok: boolean
  reason: string
}

export interface EvalExpect {
  verdict: Verdict
  clash_id?: string | null
  must_not_edit?: string[]
  expect_op?: string | null
  max_steps?: number
}

export interface EvalCaseResult {
  id: string
  scene: string
  request: string
  expect: EvalExpect
  why?: string
  passed: boolean
  verdict: Verdict | null
  failed: string[]
  checks: EvalCheck[]
  steps: number | null
  model_calls: number | null
  tool_calls: number | null
  input_tokens: number | null
  output_tokens: number | null
  latency_ms: number
  run_id: string | null
  trace_path: string | null
  stopped_reason: StoppedReason | null
  error: string | null
  traceback: string | null
  submission: Submission | null
}

export interface EvalReportSummary {
  cases: number
  passed: number
  failed: number
  pass_rate: number
  input_tokens: number
  output_tokens: number
  total_latency_ms: number
  mean_latency_ms: number
  mean_steps: number | null
  wall_ms: number
}

/** GET /api/evals/{name}: an evals/results/<stamp>-<mode>.json file. */
export interface EvalReport {
  mode: EvalMode
  started: string
  stamp: string
  cases_file: string
  model: string
  workers: number
  max_steps: number | null
  summary: EvalReportSummary
  cases: EvalCaseResult[]
}
