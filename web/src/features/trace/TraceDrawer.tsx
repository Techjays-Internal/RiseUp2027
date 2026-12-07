import { useEffect } from "react";
import { useTrace } from "../../api/queries";
import type { TraceEvent } from "../../api/types";
import { Button } from "../../components/Button";
import { CloseIcon } from "../../components/icons";
import { RunMeta } from "./RunPanel";
import { RunTimeline, RunTotals, TraceFile } from "./RunView";
import styles from "./TraceDrawer.module.css";

export { traceTotals } from "./RunView";

type Props = { runId: string | null; open: boolean; onClose: () => void; live?: boolean };

/** The agent run on narrow screens: the same totals and timeline as the side panel, in a drawer. */
export function TraceDrawer({ runId, open, onClose, live = false }: Props) {
  const { data, isLoading, error } = useTrace(runId, open, live);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;
  const events = data?.events as TraceEvent[] | undefined;

  return (
    <>
      <div className={styles.scrim} onClick={onClose} data-testid="scrim" />
      <aside className={styles.drawer} role="dialog" aria-modal="true" aria-label="Conversation trace">
        <header className={styles.head}>
          <div className={styles.headText}>
            <h2 className={styles.title}>Agent run</h2>
            <RunMeta runId={runId} />
          </div>
          <Button variant="ghost" size="icon" aria-label="Close trace" onClick={onClose}>
            <CloseIcon />
          </Button>
        </header>

        {events && <RunTotals events={events} />}
        {isLoading && <p className={styles.muted}>Loading trace…</p>}
        {error && <p className={styles.error}>{error.message}</p>}
        {(events || live) && <RunTimeline events={events ?? []} live={live} />}
        {runId && <TraceFile runId={runId} />}
      </aside>
    </>
  );
}
