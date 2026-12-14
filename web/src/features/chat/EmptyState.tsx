import { BoxIcon } from "../../components/icons";
import styles from "./EmptyState.module.css";

export const SAMPLES = [
  {
    title: "Where's my order?",
    outcome: "Courier, tracking and expected date, exactly as recorded",
    text: "Where are my running shoes? Order A1011. james.walker@example.com, phone 3344.",
  },
  {
    title: "Defective item",
    outcome: "Free replacement when one is in stock",
    text: "My headphones from order A1001 stopped working. emily.carter@example.com, phone 4471.",
  },
  {
    title: "Cancel an order",
    outcome: "Cancelled and refunded if it hasn't shipped",
    text: "Please cancel my yoga mat order A1010. james.walker@example.com, phone 3344.",
  },
  {
    title: "Charged twice",
    outcome: "Duplicate charge refunded when the records confirm it",
    text: "I was charged twice for my power bank, order A1015. daniel.hughes@example.com, phone 9038.",
  },
  {
    title: "Late parcel",
    outcome: "Courier investigation opened",
    text: "My power bank from order A1013 is days late. laura.bennett@example.com, phone 6621.",
  },
  {
    title: "Large refund (needs approval)",
    outcome: "Over Rs 5,000: sent to a person to approve",
    text: "Refund the air fryer from A1008, it's unopened. sarah.mitchell@example.com, phone 5582.",
  },
  {
    title: "Parcel never arrived (disputed)",
    outcome: "Evidence checked, then reshipped, refunded or reviewed",
    text: "My desk lamp from order A1020 is marked delivered but it never arrived. david.reynolds@example.com, phone 8816.",
  },
];

export const ASSURANCES = [
  "Identity checked before any order is shown",
  "The same policy for every customer",
  "Refunds over Rs 5,000 reviewed by a person",
];

export function EmptyState({ onPick }: { onPick: (text: string) => void }) {
  return (
    <div className={styles.empty}>
      <span className={styles.icon}>
        <BoxIcon size={26} />
      </span>
      <h2 className={styles.heading}>Get your order problem resolved</h2>
      <p className={styles.sub}>
        One chat, no queue. The agent checks your order in the store's records, applies the written policy and
        carries out the result: a refund, a replacement, a cancellation or a handoff to a person.
      </p>
      <ul className={styles.assurances}>
        {ASSURANCES.map((a) => (
          <li key={a}>{a}</li>
        ))}
      </ul>
      <p className={styles.pick}>Cartwheel is a synthetic store. Pick a scenario to start:</p>
      <div className={styles.grid}>
        {SAMPLES.map((s) => (
          <button key={s.title} type="button" className={styles.card} onClick={() => onPick(s.text)}>
            <span className={styles.cardTitle}>{s.title}</span>
            <span className={styles.cardOutcome}>{s.outcome}</span>
            <span className={styles.cardText}>{s.text}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
