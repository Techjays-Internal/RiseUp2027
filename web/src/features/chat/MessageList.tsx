import { useEffect, useRef } from "react";
import type { TurnStats } from "../../api/types";
import { Avatar } from "../../components/Avatar";
import styles from "./MessageList.module.css";

export type Message =
  | { id: number; role: "customer"; text: string }
  | { id: number; role: "agent"; text: string; turn: TurnStats }
  | { id: number; role: "error"; text: string };

function TurnMeta({ turn }: { turn: TurnStats }) {
  return (
    <div className={styles.meta}>
      <span>{turn.model_calls} model calls</span>
      <span>{turn.tool_calls} tool calls</span>
      <span>{turn.total_tokens.toLocaleString()} tokens</span>
      <span>{(turn.wall_ms / 1000).toFixed(1)}s</span>
    </div>
  );
}

export function MessageList({ messages, pending }: { messages: Message[]; pending: boolean }) {
  const endRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    endRef.current?.scrollIntoView?.({ behavior: "smooth", block: "end" });
  }, [messages.length, pending]);

  return (
    <div className={styles.list} role="log" aria-live="polite" aria-label="Conversation">
      {messages.map((m) => (
        <div key={m.id} className={`${styles.row} ${styles[m.role]}`}>
          {m.role !== "customer" && <Avatar label="C" />}
          <div className={styles.content}>
            <div className={styles.bubble}>{m.text}</div>
            {m.role === "agent" && <TurnMeta turn={m.turn} />}
          </div>
          {m.role === "customer" && <Avatar label="You" tone="user" />}
        </div>
      ))}
      {pending && (
        <div className={`${styles.row} ${styles.agent}`} aria-label="Assistant is working">
          <Avatar label="C" />
          <div className={styles.content}>
            <div className={`${styles.bubble} ${styles.typing}`}>
              <span className={styles.dots}>
                <i />
                <i />
                <i />
              </span>
              Checking your order and the policy
            </div>
          </div>
        </div>
      )}
      <div ref={endRef} />
    </div>
  );
}
