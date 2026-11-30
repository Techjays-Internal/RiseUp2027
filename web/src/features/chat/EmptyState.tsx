import { BoxIcon } from "../../components/icons";
import styles from "./EmptyState.module.css";

export const SAMPLES = [
  {
    title: "Where's my order?",
    text: "Where are my running shoes? Order A1011. arjun.iyer@example.com, phone 3344.",
  },
  {
    title: "Defective item",
    text: "My headphones from order A1001 stopped working. priya.nair@example.com, phone 4471.",
  },
  {
    title: "Cancel an order",
    text: "Please cancel my yoga mat order A1010. arjun.iyer@example.com, phone 3344.",
  },
  {
    title: "Charged twice",
    text: "I was charged twice for my power bank, order A1015. sanjay.kumar@example.com, phone 9038.",
  },
  {
    title: "Late parcel",
    text: "My power bank from order A1013 is days late. meera.pillai@example.com, phone 6621.",
  },
  {
    title: "Large refund (needs approval)",
    text: "Refund the air fryer from A1008, it's unopened. ananya.rao@example.com, phone 5582.",
  },
];

export function EmptyState({ onPick }: { onPick: (text: string) => void }) {
  return (
    <div className={styles.empty}>
      <span className={styles.icon}>
        <BoxIcon size={26} />
      </span>
      <h2 className={styles.heading}>How can we help?</h2>
      <p className={styles.sub}>
        Chat as a customer of Cartwheel, a synthetic store. The assistant verifies you, checks your order and follows
        the store's policies for returns, delivery, cancellations and payments. Pick a scenario to start:
      </p>
      <div className={styles.grid}>
        {SAMPLES.map((s) => (
          <button key={s.title} type="button" className={styles.card} onClick={() => onPick(s.text)}>
            <span className={styles.cardTitle}>{s.title}</span>
            <span className={styles.cardText}>{s.text}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
