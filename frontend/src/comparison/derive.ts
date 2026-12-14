// Pure functions that turn a run's events into what the page shows.
// The events are the only source: nothing here asks the server.

import type {
  NeedState,
  RunEvent,
  ScoreRow,
  TraceStep,
} from "../api/types.gen";

export type AgentName = "baseline" | "utility";

export type StepRow = {
  key: string;
  name: string;
  running: boolean;
  step: TraceStep | null;
};

export function eventsOf(events: RunEvent[], agent: AgentName): RunEvent[] {
  return events.filter((event) => event.agent === agent);
}

// The steps of one agent in order. A step that has started and not yet
// come back is listed as running.
export function stepsOf(events: RunEvent[]): StepRow[] {
  const rows: StepRow[] = [];
  for (const event of events) {
    if (event.kind === "step_started") {
      rows.push({
        key: `${event.agent}-${event.seq}`,
        name: event.name ?? "",
        running: true,
        step: null,
      });
    } else if (event.kind === "step" && event.step) {
      const open = rows.findLast(
        (row) => row.running && row.name === event.step?.name,
      );
      if (open) {
        open.running = false;
        open.step = event.step;
      } else {
        rows.push({
          key: `${event.agent}-${event.seq}`,
          name: event.step.name,
          running: false,
          step: event.step,
        });
      }
    }
  }
  return rows;
}

export type RunTotals = {
  modelCalls: number;
  toolCalls: number;
  inputTokens: number;
  outputTokens: number;
};

export function totalsOf(steps: StepRow[]): RunTotals {
  const totals = {
    modelCalls: 0,
    toolCalls: 0,
    inputTokens: 0,
    outputTokens: 0,
  };
  for (const { step } of steps) {
    if (!step) {
      continue;
    }
    if (step.kind === "model") {
      totals.modelCalls += 1;
      totals.inputTokens += step.input_tokens ?? 0;
      totals.outputTokens += step.output_tokens ?? 0;
    } else {
      totals.toolCalls += 1;
    }
  }
  return totals;
}

type Json = { [key: string]: unknown };

function asList(value: unknown): Json[] {
  return Array.isArray(value) ? (value as Json[]) : [];
}

function asText(value: unknown): string {
  return typeof value === "string" ? value : "";
}

export function clip(text: string, width: number): string {
  const flat = text.replace(/\s+/g, " ").trim();
  return flat.length <= width ? flat : `${flat.slice(0, width - 1)}…`;
}

// --- Baseline memory: what sits in the model's context --------------------

export type ContextMail = {
  id: string;
  date: string;
  sender: string;
  subject: string;
  via: string;
};

// How many tokens the last finished model call read.
export function contextUsed(steps: StepRow[]): number {
  const last = steps.findLast((row) => row.step?.kind === "model");
  return last?.step?.input_tokens ?? 0;
}

// Every mail a tool handed to the baseline's model, each once.
export function contextMails(steps: StepRow[]): ContextMail[] {
  const found = new Map<string, ContextMail>();
  for (const { step } of steps) {
    if (step?.kind !== "tool") {
      continue;
    }
    const result = step.result ?? {};
    for (const item of asList(result.results ?? result.messages)) {
      const id = asText(item.id);
      if (id && !found.has(id)) {
        found.set(id, {
          id,
          date: asText(item.date),
          sender: asText(item.from),
          subject: asText(item.subject),
          via: step.name,
        });
      }
    }
  }
  return [...found.values()];
}

// --- Utility memory: needs, and the scored candidates ----------------------

export type Reading = {
  situation: string;
  fallback: boolean;
};

export function readingOf(events: RunEvent[]): Reading | null {
  const read = events.find((event) => event.kind === "reading_finished");
  if (!read) {
    return null;
  }
  const detail = read.detail ?? "";
  return { situation: detail, fallback: detail.startsWith("fallback") };
}

// The needs as they stand after the last item taken.
export function needsOf(events: RunEvent[]): NeedState[] {
  const last = events.findLast((event) => (event.states ?? []).length > 0);
  return last?.states ?? [];
}

export type Ledger = {
  taken: ScoreRow[];
  // Every candidate the lookups found, kept ones included.
  found: number;
  skipped: { row: ScoreRow; why: string } | null;
  // The best of the candidates not taken, as last scored.
  rest: ScoreRow[];
  pool: number;
  stopped: string | null;
  skippedLookups: number;
};

export function ledgerOf(events: RunEvent[]): Ledger {
  const taken: ScoreRow[] = [];
  let skipped: Ledger["skipped"] = null;
  let rest: ScoreRow[] = [];
  let pool = 0;
  let found = 0;
  let stopped: string | null = null;
  let skippedLookups = 0;
  for (const event of events) {
    const first = event.rows?.[0];
    if (event.kind === "item_taken" && first) {
      taken.push(first);
    } else if (event.kind === "item_skipped" && first) {
      skipped = { row: first, why: event.detail ?? "" };
    } else if (event.kind === "candidates_scored") {
      rest = event.rows ?? [];
      pool = event.pool ?? 0;
    } else if (event.kind === "candidates_found") {
      pool = Math.max(pool, event.pool ?? 0);
      found = Math.max(found, event.pool ?? 0);
    } else if (event.kind === "lookup_skipped") {
      skippedLookups += 1;
    } else if (event.kind === "gathering_stopped") {
      stopped = event.detail ?? "";
    }
  }
  const takenIds = new Set(taken.map((row) => row.id));
  const skippedId = skipped?.row.id;
  return {
    taken,
    found: Math.max(found, pool),
    skipped,
    rest: rest.filter((row) => !takenIds.has(row.id) && row.id !== skippedId),
    pool,
    stopped,
    skippedLookups,
  };
}

// What one unit of reading cost takes off a score, read back from a row.
export function costWeight(rows: ScoreRow[]): number | null {
  const row = rows.find((candidate) => candidate.cost > 0);
  if (!row) {
    return null;
  }
  return (row.value - row.risk - row.score) / row.cost;
}

export function day(sentAt: string): string {
  return sentAt.slice(0, 10);
}

export function person(address: string): string {
  return address.split("@")[0].replace(/[._]/g, " ");
}

// --- The run, step by step, in plain sentences -----------------------------

// Who did a step: the language model, or ordinary code.
export type Actor = "model" | "code";

export type TimelineRow = {
  key: string;
  // The step's internal name, empty for a decision that is not a step.
  name: string;
  actor: Actor;
  text: string;
  // What the model call read and wrote. Null for code.
  tokens: { read: number; wrote: number } | null;
  seconds: number | null;
  running: boolean;
  failed: boolean;
};

const MODEL_STEPS = new Set(["gatherer", "reader", "writer"]);

const NEED_LABELS: Record<string, string> = {
  commitments: "Earlier promises",
  requests: "Open requests and deadlines",
  state: "Earlier figures and decisions",
  tone: "History with this person",
  background: "General background",
};

export function needLabel(kind: string): string {
  return NEED_LABELS[kind] ?? kind;
}

// The model's rating of a need, in words.
export function likelihoodWord(likelihood: number): string {
  if (likelihood <= 0) {
    return "not needed";
  }
  if (likelihood < 0.35) {
    return "unlikely to matter";
  }
  if (likelihood < 0.65) {
    return "may matter";
  }
  return "clearly matters";
}

export function count(value: number): string {
  return value.toLocaleString("en-US");
}

export function mails(value: number): string {
  return value === 1 ? "1 mail" : `${count(value)} mails`;
}

function errorOf(step: TraceStep): string {
  return asText(step.result?.error);
}

const WHILE_RUNNING: Record<string, string> = {
  gatherer: "Deciding what to look for next",
  reader: "Reading the mail to judge what could matter",
  writer: "Writing the brief",
  search_mail: "Searching the mail",
  get_thread: "Opening the conversation",
};

// What the baseline's model asked a tool to do.
function chose(call: Json): string {
  const tool = asText(call.tool);
  const given = (call.arguments as Json) ?? {};
  if (tool === "search_mail") {
    return `search for “${clip(asText(given.query), 60)}”`;
  }
  if (tool === "get_thread") {
    return "open a whole conversation";
  }
  return `use ${tool}`;
}

// Which lookup the utility agent's code ran.
function lookedFor(given: Json, kept: Set<string>): string {
  const route = asText(given.route);
  const fromKept = kept.has(asText(given.source_id));
  if (route === "trigger") {
    return "Searched with the words of the mail itself";
  }
  if (route === "goal") {
    return "Searched with the words of the goal";
  }
  if (route === "need") {
    const need = needLabel(asText(given.need)).toLowerCase();
    return `Searched for “${clip(asText(given.query), 60)}” (${need})`;
  }
  if (route === "thread") {
    return fromKept
      ? "Looked through the conversation of a mail it kept"
      : "Looked through the conversation this mail belongs to";
  }
  if (route === "figures") {
    const figures = Array.isArray(given.figures) ? given.figures : [];
    const shown = figures.slice(0, 3).join(", ");
    const whose = fromKept ? "a mail it kept" : "this mail";
    return `Looked for mail that repeats the numbers of ${whose} (${shown})`;
  }
  return `Looked up by ${route}`;
}

function handedOver(found: number, where: string): string {
  if (found === 0) {
    return `The ${where} returned nothing.`;
  }
  const goes = found === 1 ? "It goes" : "All go";
  return `The ${where} returned ${mails(found)}. ${goes} to the model.`;
}

function whenDone(
  step: TraceStep,
  agent: AgentName,
  kept: Set<string>,
): string {
  const result = step.result ?? {};
  if (step.kind === "model") {
    const calls = asList(result.tool_calls);
    if (calls.length > 0) {
      return `Chose to ${calls.map(chose).join(" and to ")}.`;
    }
    if (step.name === "reader") {
      return "Read the mail once.";
    }
    if (step.name !== "writer") {
      return "Decided it had read enough.";
    }
    if (agent === "baseline") {
      return "Wrote the brief from everything it read.";
    }
    return kept.size === 0
      ? "Wrote the brief without any earlier mail."
      : `Wrote the brief from the ${mails(kept.size)} it kept.`;
  }
  if (typeof result.returned === "number") {
    const found =
      result.returned === 0
        ? "Found nothing."
        : `Found ${result.returned}, ${result.added} of them new.`;
    return `${lookedFor(step.arguments ?? {}, kept)}. ${found}`;
  }
  const found = asList(result.results ?? result.messages).length;
  return handedOver(
    found,
    step.name === "get_thread" ? "conversation" : "search",
  );
}

// What the model said could matter, once its reading is known.
function judged(event: RunEvent): string {
  if ((event.detail ?? "").startsWith("fallback")) {
    return "Could not judge the mail, so every kind of information is assumed to matter.";
  }
  const kinds = (event.states ?? [])
    .filter((need) => need.likelihood > 0)
    .map((need) => needLabel(need.kind).toLowerCase());
  return kinds.length === 0
    ? "Read the mail once and judged that no earlier mail is needed."
    : `Read the mail once and named what could matter: ${kinds.join(", ")}.`;
}

// Every step of one agent in order, plus the decisions its code took
// between steps (a mail kept, the search stopped).
export function timelineOf(
  events: RunEvent[],
  agent: AgentName,
): TimelineRow[] {
  const rows: TimelineRow[] = [];
  const kept = new Set<string>();
  let pool = 0;
  const decided = (event: RunEvent, text: string) => {
    rows.push({
      key: `${event.agent}-${event.seq}`,
      name: "",
      actor: "code",
      text,
      tokens: null,
      seconds: null,
      running: false,
      failed: false,
    });
  };
  for (const event of events) {
    const first = event.rows?.[0];
    if (event.kind === "step_started") {
      const name = event.name ?? "";
      rows.push({
        key: `${event.agent}-${event.seq}`,
        name,
        actor: MODEL_STEPS.has(name) ? "model" : "code",
        text: WHILE_RUNNING[name] ?? "Looking for candidate mail",
        tokens: null,
        seconds: null,
        running: true,
        failed: false,
      });
    } else if (event.kind === "step" && event.step) {
      const step = event.step;
      let row = rows.findLast(
        (open) => open.running && open.name === step.name,
      );
      if (!row) {
        row = {
          key: `${event.agent}-${event.seq}`,
          name: step.name,
          actor: "code",
          text: "",
          tokens: null,
          seconds: null,
          running: false,
          failed: false,
        };
        rows.push(row);
      }
      const error = errorOf(step);
      row.running = false;
      row.actor = step.kind === "model" ? "model" : "code";
      row.seconds = step.latency_seconds;
      row.tokens =
        step.kind === "model"
          ? { read: step.input_tokens ?? 0, wrote: step.output_tokens ?? 0 }
          : null;
      row.failed = error !== "";
      row.text = error
        ? `Failed: ${clip(error, 160)}`
        : whenDone(step, agent, kept);
    } else if (event.kind === "reading_finished") {
      const reader = rows.findLast((row) => row.name === "reader");
      if (reader) {
        reader.text = judged(event);
      }
    } else if (event.kind === "candidates_scored") {
      pool = event.pool ?? pool;
    } else if (event.kind === "item_taken" && first) {
      kept.add(first.id);
      decided(
        event,
        `Scored ${count(pool)} candidates and kept the best one: “${clip(first.subject || first.id, 50)}” (score ${first.score.toFixed(2)}).`,
      );
    } else if (event.kind === "item_skipped" && first) {
      decided(
        event,
        `Left “${clip(first.subject || first.id, 50)}”: ${event.detail ?? "not worth its cost"}.`,
      );
    } else if (event.kind === "gathering_stopped") {
      decided(event, `Stopped looking: ${event.detail ?? ""}.`);
    }
  }
  return rows;
}
