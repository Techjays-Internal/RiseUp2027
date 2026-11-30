import { useEffect } from "react";
import { useTrace } from "../../api/queries";
import type { TraceEvent } from "../../api/types";
import { Badge } from "../../components/Badge";
import { Button } from "../../components/Button";
import { CloseIcon } from "../../components/icons";
import styles from "./TraceDrawer.module.css";

type Props = { runId: string | null; open: boolean; onClose: () => void };

const num = (v: unknown) => (typeof v === "number" ? v : 0);
const pretty = (v: unknown) => JSON.stringify(v, null, 2);

export function traceTotals(events: TraceEvent[]) {
  const model = events.filter((e) => e.event === "model_call");
  return {
    modelCalls: model.length,
    toolCalls: events.filter((e) => e.event === "tool_call").length,
    tokens: model.reduce((s, e) => s + num(e.input_tokens) + num(e.output_tokens), 0),
    cost: model.reduce((s, e) => s + num(e.est_cost_usd), 0),
    modelMs: model.reduce((s, e) => s + num(e.latency_ms), 0),
  };
}

function Item({ kind, title, aside, children }: { kind: string; title: React.ReactNode; aside?: string; children?: React.ReactNode }) {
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

function EventItem({ e }: { e: TraceEvent }) {
  switch (e.event) {
    case "user_message":
      return (
        <Item kind="user" title="Customer">
          <p className={styles.text}>{String(e.text)}</p>
        </Item>
      );
    case "model_call": {
      const calls = (e.tool_calls as { name: string }[] | undefined) ?? [];
      return (
        <Item
          kind="model"
          title={`Model call ${num(e.step)}`}
          aside={`${(num(e.latency_ms) / 1000).toFixed(1)}s · ${num(e.input_tokens).toLocaleString()} in / ${num(e.output_tokens).toLocaleString()} out`}
        >
          <div className={styles.chips}>
            {calls.length ? (
              calls.map((c, i) => (
                <code key={i} className={styles.chip}>
                  {c.name}
                </code>
              ))
            ) : (
              <span className={styles.muted}>Replied to the customer</span>
            )}
          </div>
        </Item>
      );
    }
    case "tool_call": {
      const ok = e.ok === true;
      return (
        <Item
          kind={ok ? "tool" : "fail"}
          title={
            <>
              <code>{String(e.name)}</code> <Badge tone={ok ? "success" : "danger"}>{ok ? "ok" : "refused"}</Badge>
            </>
          }
          aside={`${num(e.latency_ms)} ms`}
        >
          <details className={styles.details}>
            <summary>Arguments and result</summary>
            <pre>{pretty(e.args)}</pre>
            <pre>{pretty(e.result)}</pre>
          </details>
        </Item>
      );
    }
    case "agent_reply":
      return (
        <Item kind="reply" title="Assistant reply">
          <p className={styles.text}>{String(e.text)}</p>
        </Item>
      );
    case "error":
      return (
        <Item kind="fail" title={`Error · ${String(e.where)}`}>
          <p className={styles.text}>{String(e.message)}</p>
        </Item>
      );
    default:
      return null; // run_start, turn_summary, run_end are summarised in the header
  }
}

/** The step-by-step trace of the current conversation (traces/<run_id>.jsonl). */
export function TraceDrawer({ runId, open, onClose }: Props) {
  const { data, isLoading, error } = useTrace(runId, open);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;
  const events = data?.events as TraceEvent[] | undefined;
  const t = events ? traceTotals(events) : null;

  return (
    <>
      <div className={styles.scrim} onClick={onClose} data-testid="scrim" />
      <aside className={styles.drawer} role="dialog" aria-modal="true" aria-label="Conversation trace">
        <header className={styles.head}>
          <div>
            <h2 className={styles.title}>Trace</h2>
            <code className={styles.runId}>{runId}</code>
          </div>
          <Button variant="ghost" size="icon" aria-label="Close trace" onClick={onClose}>
            <CloseIcon />
          </Button>
        </header>

        {t && (
          <dl className={styles.stats}>
            <div>
              <dt>Model calls</dt>
              <dd>{t.modelCalls}</dd>
            </div>
            <div>
              <dt>Tool calls</dt>
              <dd>{t.toolCalls}</dd>
            </div>
            <div>
              <dt>Tokens</dt>
              <dd>{t.tokens.toLocaleString()}</dd>
            </div>
            <div>
              <dt>Model time</dt>
              <dd>{(t.modelMs / 1000).toFixed(1)}s</dd>
            </div>
            <div>
              <dt>API-equivalent</dt>
              <dd>${t.cost.toFixed(4)}</dd>
            </div>
          </dl>
        )}

        {isLoading && <p className={styles.muted}>Loading trace…</p>}
        {error && <p className={styles.error}>{error.message}</p>}
        {events && (
          <ol className={styles.timeline}>
            {events.map((e) => (
              <EventItem key={e.seq} e={e} />
            ))}
          </ol>
        )}
      </aside>
    </>
  );
}
