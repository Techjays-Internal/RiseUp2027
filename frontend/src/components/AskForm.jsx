import { forwardRef, useImperativeHandle, useLayoutEffect, useRef, useState } from "react";
import { longDate, shortDate } from "../format.js";
import { AGENT } from "./Progress.jsx";

// Questions a visitor would ask. Each is asked "as of" a day the stored forecasts cover; the
// form says so beside the box whenever the date is not today.
export const EXAMPLES = [
  { label: "Weather on 20 Nov", question: "What will the weather be in Chennai on 2026-11-20?", asOf: "2026-11-18" },
  { label: "Rain this weekend?", question: "Will it rain in Chennai this weekend?", asOf: "2026-11-18" },
  { label: "How cool tomorrow night?", question: "How low will the temperature go in Chennai tomorrow?", asOf: "2026-11-18" },
];

// Questions the agent should turn down, to show the guardrails.
export const REFUSALS = [
  { label: "another city", question: "Will it rain in Mumbai tomorrow?", asOf: "2026-11-18" },
  { label: "too far ahead", question: "Will it rain in Chennai on 2026-11-28?", asOf: "2026-11-18" },
];

const MODELS = [
  {
    value: "scripted",
    label: "Offline script, no AI (free, instant)",
    short: "offline script",
    real: false,
    note: "A fixed script that takes the same steps as the AI. Good for trying the page; the answers are not the AI's.",
  },
  {
    value: "subapi/claude-sonnet-5-5",
    label: "Claude Sonnet through subAPI (subscription)",
    short: "Claude Sonnet",
    real: true,
    note: "Real Claude Sonnet on your subscription. About 30 to 60 seconds a question.",
  },
];

const ENGINES = { graph: "LangGraph", raw: "plain loop" };

// The chat's message box, with the asking day, loop and model folded under Settings. The
// chat's example buttons fill it through the `use` handle. `status` shows inside Settings and
// `aside` beside it.
const AskForm = forwardRef(function AskForm(
  { initialAsOf, forecastsUntil, realModels, busy, onAsk, status, aside },
  handle,
) {
  const [question, setQuestion] = useState("");
  const [asOf, setAsOf] = useState(initialAsOf);
  const [engine, setEngine] = useState("graph");
  const [model, setModel] = useState("scripted");
  const [missing, setMissing] = useState(false);
  const questionBox = useRef(null);
  const chosen = MODELS.find((m) => m.value === model);

  // The box grows with the text; its CSS max-height caps it, then it scrolls.
  useLayoutEffect(() => {
    const box = questionBox.current;
    if (!box) return;
    box.style.height = "auto";
    box.style.height = `${box.scrollHeight}px`;
  }, [question]);

  function submit(event) {
    event.preventDefault();
    if (busy) return;
    if (!question.trim()) {
      setMissing(true);
      questionBox.current.focus();
      return;
    }
    onAsk({ question: question.trim(), asOf, engine, model });
  }

  function changeQuestion(text) {
    setQuestion(text);
    if (text.trim()) setMissing(false);
  }

  function useExample(example) {
    changeQuestion(example.question);
    setAsOf(example.asOf);
    questionBox.current.focus();
  }

  useImperativeHandle(handle, () => ({ use: useExample }));

  function send(event) {
    submit(event);
    if (!busy && question.trim()) setQuestion("");
  }

  return (
    <form className="ask" onSubmit={send}>
      <label htmlFor="question" className="visually-hidden">
        Ask {AGENT} about Chennai weather
      </label>
      <div className={`composer${missing ? " invalid" : ""}`}>
        <textarea
          id="question"
          ref={questionBox}
          rows={2}
          maxLength={500}
          value={question}
          placeholder={`Ask ${AGENT} about Chennai, 1 to 5 days ahead`}
          aria-invalid={missing}
          aria-describedby={missing ? "question-missing" : undefined}
          onChange={(e) => changeQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) send(e);
          }}
        />
        <button className="send" type="submit" disabled={busy}>
          {busy ? "Asking…" : "Ask"}
        </button>
      </div>
      {asOf !== initialAsOf && (
        <p className="as-of-note" aria-live="polite">
          Asking as if today were {longDate(asOf) || "no date"}
          {forecastsUntil ? `; the stored forecasts end on ${shortDate(forecastsUntil)}` : ""}.{" "}
          <button type="button" onClick={() => setAsOf(initialAsOf)}>
            Ask as of today
          </button>
        </p>
      )}
      {missing && (
        <p id="question-missing" className="field-error" role="alert">
          Type a question first.
        </p>
      )}
      <div className="ask-foot">
        <details className="settings">
          <summary>
            <span className="settings-name">Settings</span>
            <span className="settings-now">
              {chosen.short}, {ENGINES[engine]}, asked on {shortDate(asOf) || "no date"}
            </span>
          </summary>
          <div className="settings-body">
            <label>
              Asked on
              <input type="date" value={asOf} required onChange={(e) => setAsOf(e.target.value)} />
            </label>
            <label>
              Loop
              <select value={engine} onChange={(e) => setEngine(e.target.value)}>
                <option value="graph">LangGraph</option>
                <option value="raw">Plain loop</option>
              </select>
            </label>
            <label className="wide">
              Model
              <select value={model} aria-describedby="model-note" onChange={(e) => setModel(e.target.value)}>
                {MODELS.map((m) => (
                  <option key={m.value} value={m.value} disabled={m.real && !realModels}>
                    {m.real && !realModels ? `${m.label}: off` : m.label}
                  </option>
                ))}
              </select>
            </label>
            <div id="model-note" className="model-note wide">
              <p>{chosen.note}</p>
              {!realModels && (
                <p className="model-off">
                  Claude is off on this server, so it can't be picked. To turn it on, set{" "}
                  <code>API_ALLOW_CLAUDE=true</code> in <code>.env</code> and restart the server.
                </p>
              )}
            </div>
            {status && <div className="wide">{status}</div>}
          </div>
        </details>
        {aside}
      </div>
    </form>
  );
});

export default AskForm;
