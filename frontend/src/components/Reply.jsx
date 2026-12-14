import { dayLabel, longDate, seconds, shortDate } from "../format.js";
import { AGENT } from "./Progress.jsx";
import Scale from "./Scale.jsx";
import Trace from "./Trace.jsx";
import WeatherIcon from "./WeatherIcon.jsx";

const CONFIDENCE = { high: "High confidence", medium: "Medium confidence", low: "Low confidence" };
const CHANCE = { low: "Low", medium: "Medium", high: "High" };
// Below this much corrected rain the day reads as dry (IMD's lowest band starts at 2.5 mm).
const SHOW_MM_FROM = 0.5;

// The chance-of-rain line: the level and the count of similar past days behind it.
export function chanceLine(chance) {
  if (!chance) return null;
  return {
    level: CHANCE[chance.level],
    because: `${chance.wet} of the ${chance.of} most similar past days were wet`,
  };
}

// The rain line for one day: how much, when rain is expected; otherwise that none is.
export function rainLine(day) {
  const mm = day.corrected.precip_mm;
  if (mm >= SHOW_MM_FROM) return `About ${mm.toFixed(1)} mm of rain`;
  if (day.rain_chance && day.rain_chance.level !== "low") return "Showers possible, but little rain expected";
  return "No rain expected";
}

// The days an answer covers; an answer saved before answers had days is one day.
export function daysOf(answer) {
  if (answer.days) return answer.days;
  return [answer];
}

const ahead = (lead) => (lead === 1 ? "1 day ahead" : `${lead} days ahead`);

// Mazhai's reply to one question: the short answer first, the working folded underneath.
export default function Reply({ result, trace }) {
  const { answer, guardrail_notes: notes = [], totals = {}, fallback } = result;
  const fellBack = fallback && (
    <p className="reply-fallback">
      Claude could not answer ({fallback.reason}), so the offline script answered instead.
    </p>
  );

  if (answer.status !== "ok") {
    return (
      <article className="reply refused" aria-live="polite">
        {fellBack}
        <p className="reply-lead">I can't answer that one.</p>
        <p>{answer.reason}</p>
        <Trace trace={trace} />
      </article>
    );
  }

  const days = daysOf(answer);
  const several = days.length > 1;
  return (
    <article className="reply" aria-live="polite">
      {fellBack}
      {several ? <DaysTable location={answer.location} days={days} /> : <OneDay location={answer.location} day={days[0]} />}
      <Skipped skipped={answer.skipped || []} />

      <details className="working">
        <summary>How {AGENT} worked it out</summary>
        {days.map((day) => (
          <section key={day.date} className="working-day">
            {several && <h3 className="working-date">{longDate(day.date)}</h3>}
            <div className="scales">
              <Scale label="Highest temperature" raw={day.raw.tmax_c} corrected={day.corrected.tmax_c} unit="°C" kind="temp" />
              <Scale label="Lowest temperature" raw={day.raw.tmin_c} corrected={day.corrected.tmin_c} unit="°C" kind="temp" />
              <Scale label="Rain" raw={day.raw.precip_mm} corrected={day.corrected.precip_mm} unit="mm" kind="rain" />
            </div>
            <h3>Why</h3>
            <ul className="reasons">
              {day.reasons.map((reason) => (
                <li key={reason}>{reason}</li>
              ))}
            </ul>
            {!several && <SimilarDays days={day.evidence?.similar_days} />}
          </section>
        ))}
        {notes.length > 0 && (
          <section className="notes">
            <h3>Changed by the safety checks</h3>
            <ul>
              {notes.map((note) => (
                <li key={note}>{note}</li>
              ))}
            </ul>
          </section>
        )}
        <Totals totals={totals} />
        <Trace trace={trace} />
      </details>
    </article>
  );
}

// One day: the picture, the date and the three facts.
function OneDay({ location, day }) {
  const sky = day.sky;
  const chance = chanceLine(day.rain_chance);
  return (
    <>
      <header className="reply-head">
        {sky && (
          <figure className={`sky ${sky.kind}`}>
            <WeatherIcon kind={sky.kind} />
            <figcaption>{sky.label}</figcaption>
          </figure>
        )}
        <div>
          <h2>{longDate(day.date)}</h2>
          <p className="meta">
            {location}, {ahead(day.lead_days)}.{" "}
            <span className={`confidence ${day.confidence}`}>{CONFIDENCE[day.confidence]}</span>
          </p>
        </div>
      </header>

      <dl className="facts">
        <div>
          <dt>Max</dt>
          <dd>
            {day.corrected.tmax_c.toFixed(1)}
            <small>°C</small>
          </dd>
        </div>
        <div>
          <dt>Min</dt>
          <dd>
            {day.corrected.tmin_c.toFixed(1)}
            <small>°C</small>
          </dd>
        </div>
        <div>
          <dt>Chance of rain</dt>
          <dd className={`chance ${day.rain_chance?.level || "unknown"}`}>{chance ? chance.level : "Not known"}</dd>
        </div>
      </dl>
      <p className="rain-line">
        {rainLine(day)}
        {chance && <span className="because">. {chance.because}.</span>}
      </p>
    </>
  );
}

// Several days: one row each, earliest first.
function DaysTable({ location, days }) {
  const first = days[0].date;
  const last = days[days.length - 1].date;
  return (
    <>
      <header className="days-head">
        <h2>
          {shortDate(first)} to {shortDate(last)}
        </h2>
        <p className="meta">
          {location}, {days.length} days.
        </p>
      </header>
      <table className="days-table">
        <thead>
          <tr>
            <th scope="col">Day</th>
            <th scope="col">Max</th>
            <th scope="col">Min</th>
            <th scope="col">Chance of rain</th>
            <th scope="col">Rain</th>
          </tr>
        </thead>
        <tbody>
          {days.map((day) => {
            const mm = day.corrected.precip_mm;
            const level = day.rain_chance?.level;
            return (
              <tr key={day.date}>
                <th scope="row">
                  <span className="day-cell">
                    {day.sky && <WeatherIcon kind={day.sky.kind} />}
                    <span>
                      {dayLabel(day.date)}
                      {day.sky && <span className="day-sky">{day.sky.label}</span>}
                    </span>
                  </span>
                </th>
                <td>{day.corrected.tmax_c.toFixed(1)}°</td>
                <td>{day.corrected.tmin_c.toFixed(1)}°</td>
                <td className={`chance ${level || "unknown"}`}>{level ? CHANCE[level] : "Not known"}</td>
                <td>{mm >= SHOW_MM_FROM ? `${mm.toFixed(1)} mm` : "None"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </>
  );
}

// Why a day has no answer, in plain words where the tool's message is a known one.
export function skipReason(reason) {
  if (/days ahead/.test(reason)) return "more than 5 days ahead";
  if (/no forecast .* is stored|not issued/.test(reason)) return "not forecast yet";
  if (/not in the future/.test(reason)) return "today or earlier";
  return reason;
}

// Days the question covered that have no answer, with why.
function Skipped({ skipped }) {
  if (skipped.length === 0) return null;
  return (
    <section className="skipped">
      <h3>Not forecast</h3>
      <ul>
        {skipped.map((s) => (
          <li key={s.date}>
            <strong>{dayLabel(s.date) || s.date}</strong>: <span title={s.reason}>{skipReason(s.reason)}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function SimilarDays({ days }) {
  if (!days?.length) return null;
  return (
    <>
      <h3>Most similar past days</h3>
      <p className="days">
        {days.map((day) => (
          <span key={day} title={day}>
            {shortDate(day)} {day.slice(0, 4)}
          </span>
        ))}
      </p>
    </>
  );
}

function Totals({ totals }) {
  if (!totals.model_calls && !totals.tool_calls) return null;
  const tokens = (totals.input_tokens || 0) + (totals.output_tokens || 0);
  return (
    <p className="totals">
      {totals.model_calls} model calls and {totals.tool_calls} tool calls in {seconds(totals.wall_ms || 0)}
      {tokens > 0 && `, ${tokens.toLocaleString("en-IN")} tokens`}.
    </p>
  );
}
