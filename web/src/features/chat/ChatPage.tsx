import { useRef, useState } from "react";
import { useSendMessage } from "../../api/queries";
import type { Stage } from "../../api/types";
import { Button } from "../../components/Button";
import { PlusIcon, TraceIcon } from "../../components/icons";
import { TraceDrawer } from "../trace/TraceDrawer";
import { Composer } from "./Composer";
import { EmptyState } from "./EmptyState";
import { MessageList, type Message } from "./MessageList";
import { StageStepper } from "./StageStepper";
import styles from "./ChatPage.module.css";

// Omit that keeps each variant of the Message union intact.
type DistributiveOmit<T, K extends PropertyKey> = T extends unknown ? Omit<T, K> : never;
type NewMessage = DistributiveOmit<Message, "id">;

export function ChatPage() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [runId, setRunId] = useState<string | null>(null);
  const [stage, setStage] = useState<Stage | null>(null);
  const [traceOpen, setTraceOpen] = useState(false);
  const nextId = useRef(1);
  const send = useSendMessage();

  const push = (m: NewMessage) => setMessages((list) => [...list, { ...m, id: nextId.current++ } as Message]);

  function handleSend(text: string) {
    const message = text.trim();
    if (!message || send.isPending) return;
    push({ role: "customer", text: message });
    setDraft("");
    send.mutate(
      { session_id: sessionId, message },
      {
        onSuccess: (res) => {
          setSessionId(res.session_id);
          setRunId(res.run_id);
          setStage(res.stage);
          push({ role: "agent", text: res.reply, turn: res.turn });
        },
        onError: (err) => push({ role: "error", text: err.message }),
      },
    );
  }

  function reset() {
    setMessages([]);
    setDraft("");
    setSessionId(null);
    setRunId(null);
    setStage(null);
    setTraceOpen(false);
  }

  return (
    <div className={styles.page}>
      <div className={styles.column}>
        <header className={styles.head}>
          <div className={styles.titleRow}>
            <div>
              <h1 className={styles.title}>Returns assistant</h1>
              <p className={styles.subtitle}>Refunds, exchanges and order issues</p>
            </div>
            <div className={styles.actions}>
              <Button variant="secondary" size="sm" onClick={() => setTraceOpen(true)} disabled={!runId}>
                <TraceIcon size={16} /> Trace
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={reset}
                disabled={send.isPending || messages.length === 0}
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
            <MessageList messages={messages} pending={send.isPending} />
          )}
        </div>

        <Composer value={draft} onChange={setDraft} onSend={handleSend} disabled={send.isPending} />
      </div>

      <TraceDrawer runId={runId} open={traceOpen} onClose={() => setTraceOpen(false)} />
    </div>
  );
}
