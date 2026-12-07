import { useEffect, useRef } from "react";
import { useHealth, useTrace } from "../../api/queries";
import type { TraceEvent } from "../../api/types";
import { TraceIcon } from "../../components/icons";
import { RunTimeline, RunTotals, TraceFile } from "./RunView";
import styles from "./RunPanel.module.css";

type Props = { runId: string | null; live: boolean };

/** Run id, model and agent mode of the run on screen. */
export function RunMeta({ runId }: { runId: string | null }) {
  const { data: health } = useHealth();
  return (
    <dl className={styles.meta}>
      <div>
        <dt>Run</dt>
        <dd>{runId ? <code>{runId}</code> : "not started"}</dd>
      </div>
      <div>
        <dt>Model</dt>
        <dd>{health ? <code>{health.model}</code> : "unknown"}</dd>
      </div>
      <div>
        <dt>Mode</dt>
        <dd>{health ? <code>{health.agent_mode}</code> : "unknown"}</dd>
      </div>
    </dl>
  );
}

/** Always-on view of the real agent run next to the chat: every model call and tool call, live. */
export function RunPanel({ runId, live }: Props) {
  const { data, error } = useTrace(runId, true, live);
  const events = (data?.events as TraceEvent[] | undefined) ?? [];
  const started = !!runId || live;
  const endRef = useRef<HTMLDivElement>(null);

  // Keep the newest step in view while the agent works.
  useEffect(() => {
    if (events.length) endRef.current?.scrollIntoView?.({ behavior: "smooth", block: "end" });
  }, [events.length, live]);

  return (
    <aside className={styles.panel} aria-label="Agent run">
      <header className={styles.head}>
        <div className={styles.titleRow}>
          <h2 className={styles.title}>Agent run</h2>
          <span className={styles.state} data-live={live}>
            <span className={styles.dot} />
            {live ? "Running" : "Idle"}
          </span>
        </div>
        <RunMeta runId={runId} />
        {started && <RunTotals events={events} />}
      </header>

      <div className={styles.body} tabIndex={0} role="region" aria-label="Run steps">
        {started ? (
          <>
            {error && <p className={styles.error}>{error.message}</p>}
            <RunTimeline events={events} live={live} />
            {runId && <TraceFile runId={runId} />}
            <div ref={endRef} />
          </>
        ) : (
          <div className={styles.empty}>
            <span className={styles.emptyIcon} aria-hidden="true">
              <TraceIcon size={22} />
            </span>
            <h3 className={styles.emptyTitle}>Nothing has run yet</h3>
            <p className={styles.emptyText}>
              Send a message and every model call and tool call the agent makes will appear here as it happens, with
              its tokens, time, cost and result.
            </p>
          </div>
        )}
      </div>
    </aside>
  );
}
