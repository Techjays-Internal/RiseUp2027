import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { getMessageOptions } from "../api/@tanstack/react-query.gen";

type Props = {
  messageId: string;
  onClose: () => void;
};

// One mail of the mailbox, read beside the briefs.
export function MessageDrawer({ messageId, onClose }: Props) {
  const message = useQuery(
    getMessageOptions({ path: { message_id: messageId } }),
  );

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const mail = message.data;
  return (
    <aside className="drawer" aria-label={`Mail ${messageId}`}>
      <header className="drawer-head">
        <code>{messageId}</code>
        <button type="button" className="quiet" onClick={onClose}>
          Close
        </button>
      </header>
      {message.isLoading && <p className="muted">Loading the mail.</p>}
      {message.isError && (
        <p className="problem" role="alert">
          No mail has this id in the mailbox.
        </p>
      )}
      {mail && (
        <>
          <h3>{mail.subject || "(no subject)"}</h3>
          <dl className="mail-head">
            <dt>From</dt>
            <dd>{mail.sender}</dd>
            <dt>To</dt>
            <dd>{mail.to.join(", ") || "nobody"}</dd>
            {mail.cc.length > 0 && (
              <>
                <dt>Cc</dt>
                <dd>{mail.cc.join(", ")}</dd>
              </>
            )}
            <dt>Sent</dt>
            <dd>{mail.sent_at.replace("T", " ").replace("Z", " UTC")}</dd>
            <dt>Thread</dt>
            <dd>
              <code>{mail.thread_id}</code>
            </dd>
          </dl>
          <pre className="mail-body">{mail.body || "(no new text)"}</pre>
          {mail.quoted && (
            <details className="mail-quoted">
              <summary>Quoted text, {mail.quoted.length} characters</summary>
              <pre className="mail-body">{mail.quoted}</pre>
            </details>
          )}
        </>
      )}
    </aside>
  );
}
