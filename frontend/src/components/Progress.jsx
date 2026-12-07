import { useEffect, useRef, useState } from "react";
import { longDate, scalePositions, shortDate } from "../format.js";

// The agent's name as the page shows it. It runs on Claude (or the offline script).
export const AGENT = "Mazhai";

const TOOL_DOING = {
  get_forecast: "reading the forecast",
  get_past_errors: "checking how far off recent forecasts were",
  find_similar_days: "finding similar past days",
};

const GATHERED = {
  get_forecast: (input) => `Read the forecast for ${longDate(input?.date) || "the day"}`,
  get_past_errors: () => "Checked how far off recent forecasts were",
  find_similar_days: () => "Found similar past days",
};

const FAILED = {
  get_forecast: "Could not read the forecast",
  get_past_errors: "Could not check recent forecasts",
  find_similar_days: "Could not find similar past days",
};

const SCALES = [
  { key: "tmax_c", label: "Highest temperature", unit: "°C", kind: "temp" },
  { key: "tmin_c", label: "Lowest temperature", unit: "°C", kind: "temp" },
  { key: "precip_mm", label: "Rain", unit: "mm", kind: "rain" },
];

// Real models usually answer in 30 to 60 s; the sea is drawn to 60 s and grows past it.
const USUAL = [30, 60];

// What the agent is doing now, worked out from the last step it finished.
export function nowDoing(steps, who) {
  const last = steps[steps.length - 1];
  if (!last) return `${who} is reading the question`;
  if (last.event === "model_call" && last.tool_calls.length > 0) {
    const doing = last.tool_calls.map((c) => TOOL_DOING[c.name] || c.name);
    return `${who} is ${doing.join(" and ")}`;
  }
  if (last.event === "tool_call") return `${who} is weighing what it found`;
  if (last.event === "repair") return `${who} is fixing its answer`;
  if (last.event === "model_error") return `${who} ran into an error`;
  return "Checking the answer and saving it";
}

// The day being forecast, from the forecast lookup: its result once it has run,
// otherwise the date the agent asked for.
export function forecastDay(steps) {
  const lookups = steps.filter((s) => s.event === "tool_call" && s.name === "get_forecast");
  const read = lookups.find((s) => !s.is_error && s.result?.forecast);
  if (read) return read.result;
  const asked = lookups[0]?.input?.date;
  return asked ? { date: asked } : null;
}

// Every day the agent asked a forecast for, earliest first.
export function askedDays(steps) {
  const dates = steps.filter((s) => s.event === "tool_call" && s.name === "get_forecast").map((s) => s.input?.date);
  return [...new Set(dates.filter(Boolean))].sort();
}

// One line per finished lookup, in plain words, with when it finished.
export function gathered(steps) {
  return steps
    .filter((s) => s.event === "tool_call")
    .map((s) => ({
      text: s.is_error
        ? FAILED[s.name] || `Could not run ${s.name}`
        : GATHERED[s.name]?.(s.input) || s.name,
      secs: Math.round(s.t_ms / 1000),
      error: s.is_error,
    }));
}

// Where a second sits on the sea, as a percentage of its width.
const at = (secs, end) => `${Math.min(100, (secs / end) * 100)}%`;

// Shown while a question is being answered. It is laid out like the answer card, so the
// card appears in its place when the run finishes: the date, the three scales with the
// raw forecast once it is read, and blanks for what is not decided yet. Above it, the
// Chennai sky; below the sky, the sea is the clock.
export default function Progress({ model, steps }) {
  const [started] = useState(() => Date.now());
  const [now, setNow] = useState(started);
  const panel = useRef(null);
  // On a phone the panel sits below the form and the earlier questions, so bring it
  // into view when it opens; on a wide screen it is already beside the button.
  useEffect(() => {
    const box = panel.current;
    if (!box || box.getBoundingClientRect().top < window.innerHeight) return;
    const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    box.scrollIntoView?.({ block: "start", behavior: still ? "auto" : "smooth" });
  }, []);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  const real = model !== "scripted";
  const who = real ? AGENT : "The offline script";
  const elapsed = Math.floor((now - started) / 1000);
  const end = Math.max(real ? USUAL[1] : 10, Math.ceil((elapsed + 5) / 10) * 10);
  const asked = askedDays(steps);
  const several = asked.length > 1;
  // With several days the scales stay blank: they would show only one of them.
  const day = several ? null : forecastDay(steps);
  const values = day?.forecast;
  const title = several
    ? `${shortDate(asked[0])} to ${shortDate(asked[asked.length - 1])}`
    : day
      ? longDate(day.date)
      : "Your forecast";
  const items = gathered(steps);
  const lead = day?.lead_days;
  const ahead = lead === 1 ? "1 day ahead" : lead ? `${lead} days ahead` : null;

  return (
    <article ref={panel} className="progress" aria-labelledby="progress-title">
      <div className="pc-band">
        <span className="pc-haze one" aria-hidden="true" />
        <span className="pc-haze two" aria-hidden="true" />
        <header className="pc-head">
          <figure className="pc-sky">
            <span className="pc-blank round" aria-hidden="true">
              not yet
            </span>
            <figcaption>Sky: chosen last</figcaption>
          </figure>
          <div>
            <h2 id="progress-title">{title}</h2>
            <p className="meta">
              Chennai{several ? `, ${asked.length} days.` : ahead ? `, ${ahead}.` : "."}{" "}
              <span className="pc-blank">Confidence: not decided yet</span>
            </p>
            <p className="pc-now">
              <span className="pc-pulse" aria-hidden="true" />
              <span role="status" aria-live="polite">
                {nowDoing(steps, who)}
              </span>
            </p>
          </div>
        </header>
        <svg className="pc-lighthouse" viewBox="0 0 20 72" aria-hidden="true" focusable="false">
          <path d="M10 1 13.5 6h-7z" />
          <rect x="7.5" y="6" width="5" height="7" />
          <rect className="pc-lantern" x="8.6" y="7.6" width="2.8" height="3.8" />
          <rect x="5" y="13" width="10" height="2.6" />
          <path d="M7.4 15.6h5.2L14.6 72H5.4z" />
        </svg>
        <span className="pc-beam" aria-hidden="true" />
        <p className="pc-time">
          {elapsed} s so far{real ? `. ${AGENT} usually answers in 30 to 60 s.` : "."}
        </p>
        <div className="pc-sea" aria-hidden="true">
          <svg className="pc-waves" viewBox="0 0 700 56" preserveAspectRatio="none" focusable="false">
            <path d="M0 14q17.5-5 35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0" />
            <path d="M-17.5 44q17.5-4 35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0t35 0" />
          </svg>
          <div className="pc-axis">
            {real && (
              <span className="pc-usual" style={{ left: at(USUAL[0], end), width: at(USUAL[1] - USUAL[0], end) }}>
                Usually answers here
              </span>
            )}
            {items.map((item, i) => (
              <span key={i} className={`pc-dot${item.error ? " error" : ""}`} style={{ left: at(item.secs, end) }} />
            ))}
            <span className="pc-mark" style={{ left: at(elapsed, end) }} />
            <span className="pc-label start">0 s</span>
            {real && (
              <span className="pc-label" style={{ left: at(USUAL[0], end) }}>
                {USUAL[0]} s
              </span>
            )}
            <span className="pc-label end">{end} s</span>
          </div>
        </div>
      </div>

      <div className="pc-body">
        <div className="scales">
          {SCALES.map((s) => {
            const raw = values?.[s.key];
            const known = typeof raw === "number";
            return (
              <div
                key={s.key}
                className="scale"
                role="group"
                aria-label={`${s.label}: ${known ? `forecast ${raw} ${s.unit}, ` : ""}corrected value not decided yet`}
              >
                <div className="scale-head">
                  <span className="scale-label">{s.label}</span>
                  <span className="scale-value">
                    <span className="pc-blank" aria-hidden="true">
                      not yet
                    </span>
                    <small>{s.unit}</small>
                  </span>
                </div>
                <div className="track" aria-hidden="true">
                  {known && (
                    <span className="tick raw pc-drop" style={{ left: `${scalePositions(raw, raw, s.kind).raw}%` }} />
                  )}
                </div>
                <p className="scale-foot">
                  {known ? (
                    <>
                      Forecast said{" "}
                      <strong>
                        {raw.toFixed(1)} {s.unit}
                      </strong>
                    </>
                  ) : (
                    "Forecast not read yet"
                  )}
                </p>
              </div>
            );
          })}
        </div>

        {items.length > 0 && (
          <>
            <h3>Gathered so far</h3>
            <ol className="pc-steps">
              {items.map((item, i) => (
                <li key={i} className={item.error ? "error" : undefined}>
                  <span className="pc-check" aria-hidden="true">
                    {item.error ? "×" : "✓"}
                  </span>
                  <span>{item.text}</span>
                  <span className="pc-secs">{item.secs} s</span>
                </li>
              ))}
            </ol>
          </>
        )}
        {real && <p className="pc-note">{AGENT} runs on Claude.</p>}
      </div>
    </article>
  );
}
