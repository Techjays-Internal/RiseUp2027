import styles from "./Avatar.module.css";

export function Avatar({ label, tone = "brand" }: { label: string; tone?: "brand" | "user" }) {
  return (
    <span className={`${styles.avatar} ${styles[tone]}`} aria-hidden="true">
      {label}
    </span>
  );
}
