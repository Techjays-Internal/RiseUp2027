import { useEffect, useRef } from "react";
import { shortDate } from "../format.js";
import WeatherIcon from "./WeatherIcon.jsx";

// The same question with the same outcome and model is listed once, with how many times it was asked;
// the row opens the newest of them. Runs arrive newest first.
export function groupRuns(runs) {
  const groups = new Map();
  for (const run of runs) {
    const key = [run.question.trim().toLowerCase(), run.status, run.date, run.model].join("|");
    const group = groups.get(key);
    if (group) group.count += 1;
    else groups.set(key, { ...run, count: 1 });
  }
  return [...groups.values()];
}

// One line saying what came back: the day and the corrected values (or the span of days), or
// why there was none.
export function outcome(run) {
  if (run.status === "ok" && run.days > 1) {
    return `${shortDate(run.date)} to ${shortDate(run.date_to)}: ${run.days} days`;
  }
  if (run.status === "ok") {
    const c = run.corrected || {};
    const temps =
      typeof c.tmax_c === "number" && typeof c.tmin_c === "number"
        ? `${Math.round(c.tmax_c)}° to ${Math.round(c.tmin_c)}°`
        : "";
    const rain = typeof c.precip_mm === "number" ? `${c.precip_mm.toFixed(1)} mm rain` : "";
    const values = [temps, rain].filter(Boolean).join(", ");
    return `${shortDate(run.date)}${values ? `: ${values}` : ""}`;
  }
  const why = run.reason ? `: ${run.reason}` : "";
  return run.status === "error" ? `Failed${why}` : `Not answered${why}`;
}

// The earlier chats, newest first. Older ones load as the list is scrolled to its end (or
// with the button, where the browser cannot watch the scroll).
export default function History({ runs, more, loading, error, selected, onOpen, onMore }) {
  const end = useRef(null);
  useEffect(() => {
    const mark = end.current;
    if (!mark || !more || typeof IntersectionObserver === "undefined") return undefined;
    const watch = new IntersectionObserver((seen) => {
      if (seen.some((s) => s.isIntersecting)) onMore();
    });
    watch.observe(mark);
    return () => watch.disconnect();
  }, [more, onMore]);

  if (runs.length === 0 && !loading) {
    return <p className="hint">{error || "Questions you ask are saved here."}</p>;
  }
  const groups = groupRuns(runs);
  return (
    <>
      <ul className="history">
        {groups.map((run) => (
          <li key={run.run}>
            <button
              type="button"
              className={run.status}
              aria-current={run.run === selected ? "true" : undefined}
              onClick={() => onOpen(run.run)}
            >
              <span className="history-icon" aria-hidden="true">
                {run.status === "ok" ? <WeatherIcon kind={run.sky} /> : <span className="history-none">?</span>}
              </span>
              <span className="history-q">
                {run.question}
                {run.count > 1 && <span className="history-count"> (asked {run.count} times)</span>}
              </span>
              <span className="history-meta">
                <span className="history-out">{outcome(run)}</span>
                {run.model !== "scripted" && <span className="history-ai">Claude</span>}
              </span>
            </button>
          </li>
        ))}
      </ul>
      <div ref={end} className="history-end">
        {loading ? (
          <p className="hint" role="status">
            Loading older chats…
          </p>
        ) : error ? (
          <p className="hint warn">{error}</p>
        ) : more ? (
          <button type="button" className="history-more" onClick={onMore}>
            Load older chats
          </button>
        ) : (
          <p className="hint">That is every saved chat.</p>
        )}
      </div>
    </>
  );
}
