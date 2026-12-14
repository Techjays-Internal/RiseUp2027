import type {
  AgentResult,
  NeedState,
  RunEvent,
  ScoreRow,
} from "../api/types.gen";
import {
  type AgentName,
  clip,
  contextMails,
  contextUsed,
  costWeight,
  count,
  day,
  ledgerOf,
  likelihoodWord,
  needLabel,
  needsOf,
  person,
  readingOf,
  type StepRow,
  stepsOf,
  type TimelineRow,
  timelineOf,
  totalsOf,
} from "./derive";

const HOW_IT_DECIDES: Record<AgentName, string> = {
  baseline:
    "The model runs the whole search. It picks what to look for, keeps everything that comes back, and decides when to stop.",
  utility:
    "The model is asked only twice. In between, ordinary code finds candidate mail, scores each one, and keeps only what is worth reading.",
};

// What each grading check asks, in plain words.
const CHECKS: Record<string, string> = {
  critical_evidence: "Cited the mail that matters",
  noise: "Left out the misleading mail",
  superseded: "Marked outdated facts as outdated",
  gap: "Said what is missing",
  conflict: "Pointed out the conflict",
  no_gathering: "Looked up nothing when nothing was needed",
  bounded: "Stayed inside its limits",
  no_look_ahead: "Used only mail sent before this one",
};

// How many untaken candidates are shown before the rest is folded away.
const REST_SHOWN = 6;

type Props = {
  agent: AgentName;
  title: string;
  events: RunEvent[];
  result: AgentResult | null;
  active: boolean;
  waiting: boolean;
  contextTokens: number;
  onOpen: (messageId: string) => void;
};

export function AgentColumn(props: Props) {
  const { agent, title, events, result, active, waiting, onOpen } = props;
  const steps = stepsOf(events);
  const totals = totalsOf(steps);
  const timeline = timelineOf(events, agent);
  const cited = new Set(
    (result?.brief.evidence ?? []).flatMap((item) => item.message_ids),
  );

  return (
    <article className={`agent agent-${agent}`} aria-label={title}>
      <header className="agent-head">
        <h2>{title}</h2>
        <p className="how">{HOW_IT_DECIDES[agent]}</p>
        <p className="tally" aria-live="polite">
          {waiting && steps.length === 0 ? (
            "Waits for its turn."
          ) : (
            <>
              <b>{totals.modelCalls}</b> model calls, <b>{totals.toolCalls}</b>{" "}
              lookups, <b>{count(totals.inputTokens + totals.outputTokens)}</b>{" "}
              tokens
              {result && (
                <>
                  , <b>{result.run.seconds.toFixed(1)} s</b>
                </>
              )}
              {active && <span className="live"> running</span>}
            </>
          )}
        </p>
      </header>

      <section>
        <h3>Steps</h3>
        <p className="legend">
          <span className="actor actor-model">Model</span> a call to the
          language model, which costs tokens.{" "}
          <span className="actor actor-code">Code</span> an ordinary program
          step, which costs none.
        </p>
        {timeline.length === 0 ? (
          <p className="muted">No step yet.</p>
        ) : (
          <ol className="timeline">
            {timeline.map((row) => (
              <TimelineStep key={row.key} row={row} />
            ))}
          </ol>
        )}
      </section>

      <section>
        <h3>Working memory</h3>
        {agent === "baseline" ? (
          <BaselineMemory
            steps={steps}
            limit={props.contextTokens}
            cited={cited}
            onOpen={onOpen}
          />
        ) : (
          <UtilityMemory events={events} cited={cited} onOpen={onOpen} />
        )}
      </section>

      <section>
        <h3>Evidence brief</h3>
        {result ? (
          <Brief result={result} onOpen={onOpen} />
        ) : (
          <p className="muted">Written at the end of the run.</p>
        )}
      </section>

      {result?.grade && (
        <section>
          <h3>
            Checked against the case:{" "}
            <span className={result.grade.passed ? "pass" : "fail"}>
              {result.grade.passed ? "passed" : "failed"}
            </span>
          </h3>
          <ul className="checks">
            {result.grade.checks.map((check) => (
              <li key={check.name} className={check.passed ? "pass" : "fail"}>
                <span className="check-name">
                  {CHECKS[check.name] ?? check.name.replaceAll("_", " ")}
                </span>
                <span className="check-detail">{check.detail}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </article>
  );
}

function TimelineStep({ row }: { row: TimelineRow }) {
  const state = row.running ? " is-running" : row.failed ? " is-failed" : "";
  return (
    <li className={`timeline-step${state}`} title={row.name || undefined}>
      <span className={`actor actor-${row.actor}`}>
        {row.actor === "model" ? "Model" : "Code"}
      </span>
      <span className="timeline-text">{row.text}</span>
      <span className="timeline-cost">
        {row.running ? (
          "running"
        ) : row.tokens ? (
          <>
            <b>{count(row.tokens.read)}</b> tokens in,{" "}
            <b>{count(row.tokens.wrote)}</b> out
          </>
        ) : (
          "no tokens"
        )}
        {row.seconds !== null && <>, {row.seconds.toFixed(2)} s</>}
      </span>
    </li>
  );
}

// --- Baseline: what sits in the model's context ----------------------------

function BaselineMemory(props: {
  steps: StepRow[];
  limit: number;
  cited: Set<string>;
  onOpen: (messageId: string) => void;
}) {
  const used = contextUsed(props.steps);
  const held = contextMails(props.steps);
  const share = props.limit > 0 ? Math.min(used / props.limit, 1) : 0;
  return (
    <>
      <p className="memory-line">
        Every mail a search returned goes to the model. Nothing is scored or
        dropped.
      </p>
      <div
        className="meter"
        role="img"
        aria-label={`${used} tokens in context`}
      >
        <span className="meter-fill" style={{ width: `${share * 100}%` }} />
      </div>
      <p className="meter-text">
        <b>{count(used)}</b> tokens read by the last model call
        {props.limit > 0 && (
          <> of {count(props.limit)} the model can read at once</>
        )}
      </p>
      {held.length === 0 ? (
        <p className="muted">No mail yet.</p>
      ) : (
        <ul className="mail-list">
          {held.map((mail) => (
            <li key={mail.id}>
              <button
                type="button"
                className="mail-link"
                onClick={() => props.onOpen(mail.id)}
              >
                {clip(mail.subject || mail.id, 60)}
              </button>
              <span className="mail-meta">
                {person(mail.sender)}, {mail.date.slice(0, 10)}, from{" "}
                {mail.via.replace("_", " ")}
              </span>
              {props.cited.has(mail.id) && <span className="tag">cited</span>}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

// --- Utility: needs and the scored candidates -------------------------------

function UtilityMemory(props: {
  events: RunEvent[];
  cited: Set<string>;
  onOpen: (messageId: string) => void;
}) {
  const reading = readingOf(props.events);
  const needs = needsOf(props.events);
  const ledger = ledgerOf(props.events);
  if (!reading) {
    return <p className="muted">Nothing read yet.</p>;
  }
  const weight = costWeight([...ledger.taken, ...ledger.rest]);
  const mostAtStake = Math.max(
    ...needs.map((need) => need.likelihood * need.miss_cost),
    1,
  );
  return (
    <>
      <p className="memory-line">
        {reading.fallback
          ? "The model could not judge the mail, so every kind of information is assumed to matter."
          : said(reading.situation)}
      </p>
      <table className="needs">
        <caption>
          What it is looking for. A longer bar means missing it would cost more.
          The filled part is covered by the mail kept so far.
        </caption>
        <tbody>
          {needs.map((need) => (
            <Need key={need.kind} need={need} most={mostAtStake} />
          ))}
        </tbody>
      </table>

      {ledger.pool > 0 && (
        <>
          <p className="kept-title">
            Mail it kept: {ledger.taken.length} of {count(ledger.found)}{" "}
            candidates
          </p>
          {ledger.taken.length === 0 ? (
            <p className="muted">No candidate was worth reading.</p>
          ) : (
            <ul className="mail-list">
              {ledger.taken.map((row) => (
                <li key={row.id}>
                  <button
                    type="button"
                    className="mail-link"
                    onClick={() => props.onOpen(row.id)}
                  >
                    {clip(row.subject || row.id, 60)}
                  </button>
                  <span className="mail-meta">
                    {person(row.sender)}, {day(row.sent_at)}
                    {row.need && (
                      <>, kept for {needLabel(row.need).toLowerCase()}</>
                    )}
                  </span>
                  {props.cited.has(row.id) && (
                    <span className="tag">cited</span>
                  )}
                </li>
              ))}
            </ul>
          )}
          <details className="more">
            <summary className="more-toggle">
              Show how the candidates were scored
            </summary>
            <table className="ledger">
              <caption>
                The best of the candidates not kept. score = value - risk
                {weight !== null && <> - {weight.toFixed(1)} x cost</>}
              </caption>
              <thead className="ledger-head">
                <tr>
                  <th scope="col">Candidate</th>
                  <th scope="col">Reached by</th>
                  <th scope="col" className="num">
                    Value
                  </th>
                  <th scope="col" className="num">
                    Risk
                  </th>
                  <th scope="col" className="num">
                    Cost
                  </th>
                  <th scope="col" className="num">
                    Score
                  </th>
                  <th scope="col">Decision</th>
                </tr>
              </thead>
              <tbody>
                {ledger.taken.map((row, index) => (
                  <Candidate
                    key={row.id}
                    row={row}
                    decision={`taken ${index + 1}`}
                    kind="taken"
                    onOpen={props.onOpen}
                  />
                ))}
                {ledger.skipped && (
                  <Candidate
                    row={ledger.skipped.row}
                    decision="best left, not worth its cost"
                    kind="skipped"
                    onOpen={props.onOpen}
                  />
                )}
                {ledger.rest.slice(0, REST_SHOWN).map((row) => (
                  <Candidate
                    key={row.id}
                    row={row}
                    decision="left"
                    kind="left"
                    onOpen={props.onOpen}
                  />
                ))}
              </tbody>
            </table>
          </details>
        </>
      )}
      {ledger.stopped && (
        <p className="stopped">Stopped gathering: {ledger.stopped}.</p>
      )}
    </>
  );
}

// The model's one sentence about the mail. It sometimes gives none.
function said(situation: string): string {
  const empty = situation.trim() === "" || situation.trim() === "none";
  return empty
    ? "The model gave no summary of the mail."
    : `How the model read the mail: ${situation}`;
}

function Need({ need, most }: { need: NeedState; most: number }) {
  const stake = need.likelihood * need.miss_cost;
  return (
    <tr className={stake === 0 ? "need need-off" : "need"}>
      <th scope="row">{needLabel(need.kind)}</th>
      <td className="need-bar">
        <span className="stake" style={{ width: `${(stake / most) * 100}%` }}>
          <span
            className="covered"
            style={{ width: `${need.coverage * 100}%` }}
          />
        </span>
      </td>
      <td className="need-numbers">
        {stake === 0 ? (
          "not needed"
        ) : (
          <>
            {likelihoodWord(need.likelihood)}, {Math.round(need.coverage * 100)}
            % covered
          </>
        )}
      </td>
    </tr>
  );
}

function Candidate(props: {
  row: ScoreRow;
  decision: string;
  kind: "taken" | "skipped" | "left";
  onOpen: (messageId: string) => void;
}) {
  const { row } = props;
  return (
    <tr className={`candidate candidate-${props.kind}`}>
      <td className="cell-mail">
        <button
          type="button"
          className="mail-link"
          onClick={() => props.onOpen(row.id)}
        >
          {clip(row.subject || row.id, 44)}
        </button>
        <span className="mail-meta">
          {person(row.sender)}, {day(row.sent_at)}
          {row.need && <>, for {needLabel(row.need).toLowerCase()}</>}
        </span>
      </td>
      <td className="routes">{row.routes.join(", ")}</td>
      <td className="num">{row.value.toFixed(2)}</td>
      <td className="num">{row.risk.toFixed(2)}</td>
      <td className="num">{row.cost.toFixed(2)}</td>
      <td className="num score">{row.score.toFixed(2)}</td>
      <td className="cell-decision">{props.decision}</td>
    </tr>
  );
}

// --- The brief ---------------------------------------------------------------

function Brief(props: {
  result: AgentResult;
  onOpen: (messageId: string) => void;
}) {
  const { brief, run } = props.result;
  return (
    <div className="brief">
      <p className="situation">{brief.situation}</p>
      {brief.evidence.length === 0 ? (
        <p className="muted">No evidence items.</p>
      ) : (
        <ol className="evidence">
          {brief.evidence.map((item) => (
            <li key={`${item.claim}-${item.message_ids.join("-")}`}>
              <p className="claim">{item.claim}</p>
              <p className="why">{item.why_it_matters}</p>
              <p className="sources">
                <span className={`tag status-${item.status}`}>
                  {item.status}
                </span>
                <span className="tag">{item.label}</span>
                {item.message_ids.map((id) => (
                  <button
                    key={id}
                    type="button"
                    className="source"
                    onClick={() => props.onOpen(id)}
                  >
                    {id}
                  </button>
                ))}
              </p>
            </li>
          ))}
        </ol>
      )}
      <Listed title="Conflicts" entries={brief.conflicts} />
      <Listed title="Gaps" entries={brief.gaps} />
      <Listed title="Still uncertain" entries={brief.uncertain} />
      <p className="run-end">
        Stopped: {run.stop_reason.replace("_", " ")}
        {run.stop_detail && <> ({clip(run.stop_detail, 160)})</>}.
        {run.dropped_items > 0 && (
          <>
            {" "}
            {run.dropped_items} evidence items were removed because they cited
            mail no lookup returned.
          </>
        )}
      </p>
    </div>
  );
}

function Listed({ title, entries }: { title: string; entries: string[] }) {
  if (entries.length === 0) {
    return null;
  }
  return (
    <div className="listed">
      <h4>{title}</h4>
      <ul>
        {entries.map((entry) => (
          <li key={entry}>{entry}</li>
        ))}
      </ul>
    </div>
  );
}
