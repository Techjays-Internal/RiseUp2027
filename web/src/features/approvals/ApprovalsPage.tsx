import { useState } from "react";
import { type ApprovalStatus, useApprovals, useDecideApproval } from "../../api/queries";
import type { ApprovalItem } from "../../api/types";
import { Badge } from "../../components/Badge";
import { Button } from "../../components/Button";
import { resolutionLabel } from "../chat/StageStepper";
import styles from "./ApprovalsPage.module.css";

const TABS: { status: ApprovalStatus; label: string }[] = [
  { status: "pending_approval", label: "Waiting" },
  { status: "approved", label: "Approved" },
  { status: "rejected", label: "Rejected" },
];

/** Claims arrive here as requests for a person, so they are named as requests, not as finished actions. */
const CLAIM_REQUEST: Record<string, string> = {
  claim_refund: "Refund for a parcel that never arrived",
  claim_review: "Disputed delivery claim to review",
};

const rupees =(n: number) => `Rs ${n.toLocaleString("en-IN")}`;

/** Staff inbox: money-out actions over Rs 5,000 that the agent submitted but can't complete (rule P2). */
export function ApprovalsPage() {
  const [status, setStatus] = useState<ApprovalStatus>("pending_approval");
  const { data, isLoading, error } = useApprovals(status);

  return (
    <div className={styles.page}>
      <header className={styles.head}>
        <h1 className={styles.title}>Refund approvals</h1>
        <p className={styles.sub}>
          Refunds over Rs 5,000 wait here for a person. The agent never completes them; customers see the decision
          when they ask about their refund.
        </p>
        <div className={styles.tabs} role="tablist" aria-label="Approval status">
          {TABS.map((t) => (
            <button
              key={t.status}
              type="button"
              role="tab"
              aria-selected={status === t.status}
              className={styles.tab}
              onClick={() => setStatus(t.status)}
            >
              {t.label}
            </button>
          ))}
        </div>
      </header>

      {isLoading && <p className={styles.muted}>Loading…</p>}
      {error && <p className={styles.error}>{error.message}</p>}
      {data && data.length === 0 && (
        <p className={styles.muted}>{status === "pending_approval" ? "Nothing waiting for approval." : "None yet."}</p>
      )}
      <ul className={styles.list}>
        {data?.map((item) => (
          <ApprovalCard key={item.id} item={item} />
        ))}
      </ul>
    </div>
  );
}

function ApprovalCard({ item }: { item: ApprovalItem }) {
  const decide = useDecideApproval();
  const pending = item.status === "pending_approval";
  const what = CLAIM_REQUEST[item.action] ?? resolutionLabel(item.action).label;

  return (
    <li className={styles.card}>
      <div className={styles.row}>
        <span className={styles.amount}>{item.amount > 0 ? rupees(item.amount) : "No money involved yet"}</span>
        <Badge tone={pending ? "warning" : item.status === "approved" ? "success" : "danger"}>
          {pending ? "Waiting" : item.status === "approved" ? "Approved" : "Rejected"}
        </Badge>
      </div>
      <p className={styles.what}>
        {what}
        {item.order_id && <> · Order {item.order_id}</>}
        {item.customer_name && <> · {item.customer_name}</>}
      </p>
      <p className={styles.meta}>
        Requested {item.created_at} · {item.skill || "agent"} · reason: {item.reason}
        {item.note ? ` · “${item.note}”` : ""}
      </p>
      {!pending && (
        <p className={styles.meta}>
          Decided {item.decided_at} by {item.decided_by}
          {item.decision_note ? ` · “${item.decision_note}”` : ""}
        </p>
      )}
      {pending && (
        <div className={styles.actions}>
          <Button size="sm" disabled={decide.isPending} onClick={() => decide.mutate({ id: item.id, decision: "approve", reviewer: "staff", note: "" })}>
            Approve
          </Button>
          <Button
            size="sm"
            variant="secondary"
            disabled={decide.isPending}
            onClick={() => decide.mutate({ id: item.id, decision: "reject", reviewer: "staff", note: "" })}
          >
            Reject
          </Button>
          {decide.error && <span className={styles.error}>{decide.error.message}</span>}
        </div>
      )}
    </li>
  );
}
