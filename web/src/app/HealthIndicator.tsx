import { useHealth } from "../api/queries";
import styles from "./HealthIndicator.module.css";

/** Shows whether the agent can answer (API up and SubAPI reachable). */
export function HealthIndicator() {
  const { data, error, isLoading } = useHealth();
  const state = isLoading ? "checking" : error ? "down" : data?.ok ? "ok" : "down";
  const label = isLoading
    ? "Checking…"
    : error
      ? "API offline"
      : data?.ok
        ? `Online · ${data.model}`
        : "Model offline";
  return (
    <span className={styles.health} data-state={state} title={error ? error.message : data?.llm_message}>
      <span className={styles.dot} />
      {label}
    </span>
  );
}
