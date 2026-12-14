import type { ReactNode } from "react";
import type { TraceEvent } from "../../api/types";
import { AlertIcon, CheckIcon, CloseIcon, PauseIcon } from "../../components/icons";
import styles from "./RunView.module.css";

/** Shared pieces that show one agent run (traces/<run_id>.jsonl): totals, timeline, file path. */

const num = (v: unknown) => (typeof v === "number" ? v : 0);
const str = (v: unknown) => (typeof v === "string" ? v : "");
const list = (v: unknown): unknown[] => (Array.isArray(v) ? v : []);
const record = (v: unknown): Record<string, unknown> =>
  v && typeof v === "object" && !Array.isArray(v) ? (v as Record<string, unknown>) : {};
const pretty = (v: unknown) => JSON.stringify(v, null, 2);
const seconds = (ms: number) => `${(ms / 1000).toFixed(1)}s`;
const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;
const TEXT_START = 220;

export function traceTotals(events: TraceEvent[]) {
  const model = events.filter((e) => e.event === "model_call");
  const inputTokens = model.reduce((s, e) => s + num(e.input_tokens), 0);
  const outputTokens = model.reduce((s, e) => s + num(e.output_tokens), 0);
  return {
    modelCalls: model.length,
    toolCalls: events.filter((e) => e.event === "tool_call").length,
    inputTokens,
    outputTokens,
    tokens: inputTokens + outputTokens,
    cost: model.reduce((s, e) => s + num(e.est_cost_usd), 0),
    modelMs: model.reduce((s, e) => s + num(e.latency_ms), 0),
  };
}

export type ToolStatus = "ok" | "refused" | "waiting";

/** ok, refused by a rule (or failed), or prepared and waiting for the customer's yes (confirm gate). */
export function toolStatus(e: TraceEvent): ToolStatus {
  if (record(e.result).needs_confirmation === true) return "waiting";
  return e.ok === true ? "ok" : "refused";
}

export type Turn = { n: number; events: TraceEvent[] };

const HIDDEN = new Set(["run_start", "turn_summary", "run_end"]); // shown as header and totals instead

/** Splits a run into customer turns; `before` holds what happened before the first message. */
export function groupTurns(events: TraceEvent[]): { before: TraceEvent[]; turns: Turn[] } {
  const before: TraceEvent[] = [];
  const turns: Turn[] = [];
  for (const e of events) {
    if (HIDDEN.has(e.event)) continue;
    if (e.event === "user_message") turns.push({ n: turns.length + 1, events: [e] });
    else if (turns.length) turns[turns.length - 1].events.push(e);
    else before.push(e);
  }
  return { before, turns };
}

/** What the agent is doing right now, worked out from the last steps in the trace. */
export function runningLabel(events: TraceEvent[]): string {
  const lastIndex = (kind: string) => events.map((e) => e.event).lastIndexOf(kind);
  const lastModel = lastIndex("model_call");
  // A model call older than the last customer message or reply belongs to a turn that is over.
  if (lastModel > lastIndex("user_message") && lastModel > lastIndex("agent_reply")) {
    const asked = list(events[lastModel].tool_calls);
    const done = events.slice(lastModel + 1).filter((e) => e.event === "tool_call").length;
    if (done < asked.length) return `Tool call in progress: ${str(record(asked[done]).name)}`;
    if (asked.length === 0) return "Finishing the reply";
  }
  return "Model call in progress";
}

type StatusKind = ToolStatus | "error" | "retried" | "handoff";

const STATUS: Record<StatusKind, { label: string; icon: ReactNode }> = {
  ok: { label: "ok", icon: <CheckIcon size={12} /> },
  refused: { label: "refused", icon: <CloseIcon size={12} /> },
  waiting: { label: "waiting for yes", icon: <PauseIcon size={12} /> },
  error: { label: "error", icon: <AlertIcon size={12} /> },
  retried: { label: "retried", icon: null },
  handoff: { label: "handed to a person", icon: null },
};

function Status({ kind }: { kind: StatusKind }) {
  return (
    <span className={styles.status} data-status={kind}>
      {STATUS[kind].icon}
      {STATUS[kind].label}
    </span>
  );
}

function RuleChips({ ids }: { ids: unknown }) {
  const rules = list(ids).filter((r): r is string => typeof r === "string");
  if (!rules.length) return null;
  return (
    <ul className={styles.rules} aria-label="Policy rules">
      {rules.map((r) => (
        <li key={r} className={styles.rule}>
          {r}
        </li>
      ))}
    </ul>
  );
}

function Item({ kind, title, aside, children }: { kind: string; title: ReactNode; aside?: string; children?: ReactNode }) {
  return (
    <li className={styles.item} data-kind={kind}>
      <span className={styles.marker} />
      <div className={styles.card}>
        <div className={styles.itemHead}>
          <span className={styles.itemTitle}>{title}</span>
          {aside && <span className={styles.aside}>{aside}</span>}
        </div>
        {children}
      </div>
    </li>
  );
}

function ToolCall({ e }: { e: TraceEvent }) {
  const status = toolStatus(e);
  const args = record(e.args);
  const result = record(e.result);
  const why = str(result.error) || str(result.message);
  const actionId = str(args.action_id);
  return (
    <Item
      kind={status === "ok" ? "tool" : status}
      title={
        <>
          <span className={styles.label}>Tool call</span>
          <code className={styles.name}>{str(e.name)}</code>
          <Status kind={status} />
        </>
      }
      aside={`${num(e.latency_ms)} ms`}
    >
      {actionId && (
        <p className={styles.fact}>
          Action <code>{actionId}</code>
        </p>
      )}
      {str(e.name) === "get_evidence" && str(args.source) && (
        <p className={styles.fact}>
          Evidence source <code>{str(args.source)}</code>
          {list(result.leads).length > 0 && <> · leads to {list(result.leads).join(", ")}</>}
        </p>
      )}
      {Array.isArray(result.options) && (
        <p className={styles.fact}>
          Case file: {plural(result.options.length, "option")}, {list(result.not_available).length} not available
        </p>
      )}
      {status === "waiting" && <p className={styles.fact}>Prepared, not carried out. It runs when the customer says yes.</p>}
      {status === "refused" && why && <p className={styles.fact}>{why}</p>}
      {result.already_resolved === true && <p className={styles.fact}>This order was already resolved.</p>}
      <RuleChips ids={result.rule_ids} />
      <details className={styles.details}>
        <summary>Arguments and result</summary>
        <span className={styles.preLabel}>Arguments</span>
        <pre>{pretty(e.args)}</pre>
        <span className={styles.preLabel}>Result</span>
        <pre>{pretty(e.result)}</pre>
      </details>
    </Item>
  );
}

function ModelCall({ e }: { e: TraceEvent }) {
  const asked = list(e.tool_calls).map((c) => str(record(c).name));
  const text = str(e.text).trim();
  const tokens = `${num(e.input_tokens).toLocaleString()} in / ${num(e.output_tokens).toLocaleString()} out`;
  return (
    <Item
      kind="model"
      title={`Model call ${num(e.step)}`}
      aside={`${seconds(num(e.latency_ms))} · ${tokens} · $${num(e.est_cost_usd).toFixed(4)}`}
    >
      <div className={styles.chips}>
        {asked.length ? (
          <>
            <span className={styles.muted}>Asked for</span>
            {asked.map((name, i) => (
              <code key={i} className={styles.chip}>
                {name}
              </code>
            ))}
          </>
        ) : (
          <span className={styles.muted}>Replied to the customer</span>
        )}
      </div>
      {text && <p className={styles.quote}>{text.length > TEXT_START ? `${text.slice(0, TEXT_START)}…` : text}</p>}
    </Item>
  );
}

function EventItem({ e }: { e: TraceEvent }) {
  switch (e.event) {
    case "user_message":
      return (
        <Item kind="user" title="Customer message">
          <p className={styles.text}>{str(e.text)}</p>
        </Item>
      );
    case "model_call":
      return <ModelCall e={e} />;
    case "tool_call":
      return <ToolCall e={e} />;
    case "skill_loaded": {
      const unloaded = list(e.unloaded);
      return (
        <Item
          kind="note"
          title={
            <>
              <span className={styles.label}>Skill loaded</span>
              <code className={styles.name}>{str(e.skill)}</code>
            </>
          }
        >
          <p className={styles.fact}>
            Active skills: {list(e.active).join(", ") || "none"}
            {unloaded.length > 0 && `. Unloaded: ${unloaded.join(", ")}`}
          </p>
        </Item>
      );
    }
    case "empty_reply":
      return (
        <Item
          kind="note"
          title={
            <>
              Empty reply <Status kind="retried" />
            </>
          }
        >
          <p className={styles.fact}>The model returned nothing, so the call was made once more.</p>
        </Item>
      );
    case "budget_handoff":
      return (
        <Item
          kind="waiting"
          title={
            <>
              Budget handoff <Status kind="handoff" />
            </>
          }
        >
          <p className={styles.fact}>{str(e.reason) || "The agent ran out of steps before it finished."}</p>
          <RuleChips ids={e.rule_ids} />
        </Item>
      );
    case "error":
      return (
        <Item
          kind="error"
          title={
            <>
              <Status kind="error" />
              {str(e.where) && <code className={styles.name}>{str(e.where)}</code>}
            </>
          }
        >
          <p className={styles.text}>{str(e.message)}</p>
        </Item>
      );
    case "agent_reply":
      return (
        <Item kind="reply" title="Agent reply">
          <p className={styles.text}>{str(e.text)}</p>
        </Item>
      );
    case "resumed":
      return (
        <Item kind="note" title="Conversation resumed">
          <p className={styles.fact}>{plural(num(e.messages), "saved message")} loaded after a restart.</p>
        </Item>
      );
    default:
      return null;
  }
}

function Running({ label }: { label: string }) {
  return (
    <li className={styles.item} data-kind="running">
      <span className={styles.marker} />
      <div className={styles.card} role="status">
        <span className={styles.itemTitle}>
          <span className={styles.status} data-status="running">
            running
          </span>
          {label}
        </span>
      </div>
    </li>
  );
}

function Steps({ events, running }: { events: TraceEvent[]; running?: string }) {
  return (
    <ol className={styles.timeline}>
      {events.map((e) => (
        <EventItem key={e.seq} e={e} />
      ))}
      {running && <Running label={running} />}
    </ol>
  );
}

export function RunTotals({ events }: { events: TraceEvent[] }) {
  const t = traceTotals(events);
  const tiles: [string, string][] = [
    ["Model calls", String(t.modelCalls)],
    ["Tool calls", String(t.toolCalls)],
    ["Model time", seconds(t.modelMs)],
    ["Input tokens", t.inputTokens.toLocaleString()],
    ["Output tokens", t.outputTokens.toLocaleString()],
    ["API-equivalent cost", `$${t.cost.toFixed(4)}`],
  ];
  return (
    <dl className={styles.stats} aria-label="Run totals">
      {tiles.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Every step of the run, grouped by customer turn. `live` adds a row for the step running now. */
export function RunTimeline({ events, live = false }: { events: TraceEvent[]; live?: boolean }) {
  const { before, turns } = groupTurns(events);
  const running = live ? runningLabel(events) : undefined;
  return (
    <div className={styles.turns} aria-busy={live}>
      {before.length > 0 && <Steps events={before} />}
      {turns.map((turn, i) => {
        const t = traceTotals(turn.events);
        const last = i === turns.length - 1;
        return (
          <section key={turn.n} className={styles.turn} aria-label={`Turn ${turn.n}`}>
            <h3 className={styles.turnHead}>
              <span>Turn {turn.n}</span>
              <span className={styles.turnMeta}>
                {plural(t.modelCalls, "model call")}, {plural(t.toolCalls, "tool call")}, {seconds(t.modelMs)}
              </span>
            </h3>
            <Steps events={turn.events} running={last ? running : undefined} />
          </section>
        );
      })}
      {turns.length === 0 && running && <Steps events={[]} running="Starting the turn" />}
    </div>
  );
}

/** Where the raw trace is on disk, so a reviewer can open it. */
export function TraceFile({ runId }: { runId: string }) {
  return (
    <p className={styles.file}>
      Raw trace file <code>traces/{runId}.jsonl</code>
    </p>
  );
}
