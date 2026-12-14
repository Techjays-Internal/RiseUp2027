import { useRef, useState } from "react";
import { useCreateSession, useSendMessage } from "../../api/queries";
import type { SessionCreated, Stage } from "../../api/types";
import { Button } from "../../components/Button";
import { PlusIcon, TraceIcon } from "../../components/icons";
import { useMediaQuery } from "../../components/useMediaQuery";
import { RunPanel } from "../trace/RunPanel";
import { TraceDrawer } from "../trace/TraceDrawer";
import { Composer } from "./Composer";
import { EmptyState } from "./EmptyState";
import { MessageList, type Message } from "./MessageList";
import { StageStepper } from "./StageStepper";
import styles from "./ChatPage.module.css";

// Omit that keeps each variant of the Message union intact.
type DistributiveOmit<T, K extends PropertyKey> = T extends unknown ? Omit<T, K> : never;
type NewMessage = DistributiveOmit<Message, "id">;

/** From this width the agent run sits next to the chat; below it, it opens as a drawer. */
export const SPLIT_QUERY = "(min-width: 1100px)";

export function ChatPage() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [session, setSession] = useState<SessionCreated | null>(null);
  const [stage, setStage] = useState<Stage | null>(null);
  const [traceOpen, setTraceOpen] = useState(false);
  const nextId = useRef(1);
  const start = useCreateSession();
  const send = useSendMessage();
  const split = useMediaQuery(SPLIT_QUERY);
  const busy = start.isPending || send.isPending; // a turn is running: the trace is polled meanwhile
  const runId = session?.run_id ?? null;

  const push = (m: NewMessage) => setMessages((list) => [...list, { ...m, id: nextId.current++ } as Message]);

  function sendTurn(to: SessionCreated, message: string) {
    send.mutate(
      { session_id: to.session_id, message },
      {
        onSuccess: (res) => {
          setSession({ session_id: res.session_id, run_id: res.run_id });
          setStage(res.stage);
          push({ role: "agent", text: res.reply, turn: res.turn });
        },
        onError: (err) => push({ role: "error", text: err.message }),
      },
    );
  }

  function handleSend(text: string) {
    const message = text.trim();
    if (!message || busy) return;
    push({ role: "customer", text: message });
    setDraft("");
    if (session) return sendTurn(session, message);
    // First message: create the session first, so the run id is known and the trace can be followed live.
    start.mutate(undefined, {
      onSuccess: (created) => {
        setSession(created);
        sendTurn(created, message);
      },
      onError: (err) => push({ role: "error", text: err.message }),
    });
  }

  function reset() {
    setMessages([]);
    setDraft("");
    setSession(null);
    setStage(null);
    setTraceOpen(false);
  }

  return (
    <div className={styles.page} data-layout={split ? "split" : "single"}>
      <div className={styles.column}>
        <header className={styles.head}>
          <div className={styles.titleRow}>
            <div>
              <h1 className={styles.title}>Order resolution agent</h1>
              <p className={styles.subtitle}>Resolves returns, delivery, cancellation and payment issues in one chat, within store policy</p>
            </div>
            <div className={styles.actions}>
              {!split && (
                <Button variant="secondary" size="sm" onClick={() => setTraceOpen(true)} disabled={!runId}>
                  <TraceIcon size={16} /> Trace
                </Button>
              )}
              <Button
                variant="ghost"
                size="sm"
                onClick={reset}
                disabled={busy || messages.length === 0}
              >
                <PlusIcon size={16} /> New chat
              </Button>
            </div>
          </div>
          <StageStepper stage={stage} />
        </header>

        <div className={styles.scroll}>
          {messages.length === 0 ? (
            <EmptyState onPick={setDraft} />
          ) : (
            <MessageList messages={messages} pending={busy} />
          )}
        </div>

        <Composer value={draft} onChange={setDraft} onSend={handleSend} disabled={busy} />
      </div>

      {split ? (
        <RunPanel runId={runId} live={busy} />
      ) : (
        <TraceDrawer runId={runId} open={traceOpen} live={busy} onClose={() => setTraceOpen(false)} />
      )}
    </div>
  );
}
