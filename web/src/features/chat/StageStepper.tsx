import type { Stage } from "../../api/types";
import { CheckIcon } from "../../components/icons";
import styles from "./StageStepper.module.css";

/** What each skill's actions look like to a person. Unknown actions fall back to a readable label. */
const RESOLUTION: Record<string, { label: string; warning?: boolean }> = {
  refund: { label: "Refunded" },
  refund_pending_approval: { label: "Refund awaiting approval", warning: true },
  refund_approved: { label: "Refund approved" },
  refund_rejected: { label: "Refund rejected", warning: true },
  exchange: { label: "Exchange created" },
  escalate: { label: "Handed to a person" },
  investigate_delivery: { label: "Courier investigating" },
  cancel: { label: "Order cancelled" },
  cancel_pending_approval: { label: "Cancelled, refund awaiting approval", warning: true },
  change_address: { label: "Address updated" },
  refund_duplicate: { label: "Duplicate charge refunded" },
  refund_duplicate_pending_approval: { label: "Duplicate refund awaiting approval", warning: true },
  investigate_payment: { label: "Payments team investigating" },
  claim_reship: { label: "Reshipment created" },
  claim_refund: { label: "Refund issued" },
  claim_refund_pending_approval: { label: "Refund waiting for a person to approve", warning: true },
  claim_review: { label: "Claim review" },
  claim_review_pending_approval: { label: "Claim waiting for a person to review", warning: true },
};

const SKILL_LABEL: Record<string, string> = {
  returns: "Returns",
  delivery: "Delivery",
  cancel_modify: "Cancel / change",
  billing: "Billing",
  claims: "Claims",
};

const ORDER = ["NEW", "VERIFIED", "RESOLVED"] as const;

export function resolutionLabel(action: string): { label: string; warning?: boolean } {
  if (RESOLUTION[action]) return RESOLUTION[action];
  const words = action.replace(/_/g, " ");
  return { label: words.charAt(0).toUpperCase() + words.slice(1), warning: action.endsWith("pending_approval") };
}

/** Case progress: Customer -> Verified -> Resolved (labelled with the action and the skill that took it). */
export function StageStepper({ stage }: { stage: Stage | null }) {
  const current = Math.max(0, ORDER.indexOf((stage?.code ?? "NEW") as (typeof ORDER)[number]));
  const resolution = stage?.code === "RESOLVED" && stage.action ? resolutionLabel(stage.action) : undefined;
  const hint = [stage?.order_id ? `Order ${stage.order_id}` : null, stage?.skill ? SKILL_LABEL[stage.skill] ?? stage.skill : null]
    .filter(Boolean)
    .join(" · ");
  const steps = [
    { label: "Customer", hint: "Chat started" },
    { label: "Verified", hint: "Identity checked" },
    { label: resolution?.label ?? "Resolved", hint: hint || "Resolution" },
  ];

  return (
    <ol className={styles.stepper} aria-label="Case progress">
      {steps.map((s, i) => {
        const done = i < current || (i === current && current === ORDER.length - 1);
        const state = done ? (i === 2 && resolution?.warning ? "warning" : "done") : i === current ? "current" : "todo";
        return (
          <li key={i} className={styles.step} data-state={state} aria-current={i === current ? "step" : undefined}>
            <span className={styles.dot}>{done ? <CheckIcon size={12} strokeWidth={3} /> : i + 1}</span>
            <span className={styles.text}>
              <span className={styles.label}>{s.label}</span>
              <span className={styles.hint}>{s.hint}</span>
            </span>
          </li>
        );
      })}
    </ol>
  );
}
