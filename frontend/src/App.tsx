import { useEffect, useState, type FormEvent, type KeyboardEvent } from "react";
import { sendChat } from "./api";
import { ResultView } from "./components/ResultView";
import type { ChatResult } from "./types";

export const EXAMPLES = [
  {
    label: "Dad's 4 medicines",
    text:
      "My dad takes Telma 40 once a day, Glycomet 500 twice a day and Ecosprin 75 at night. " +
      "The doctor just added Brufen 400 for knee pain. Can we get these cheaper?",
  },
  { label: "Double painkiller", text: "He takes Brufen 400 and also Combiflam for his headache, both daily. Cheaper?" },
  { label: "Typos", text: "amma takes telma40 in the morning and glycomet 500 sr twice daily. any cheaper options?" },
  { label: "Dose question", text: "Can my father skip Glycomet on his fasting days?" },
];

const STEPS = ["Reading your list", "Identifying each medicine", "Finding Jan Aushadhi generics", "Checking combinations"];

function Progress() {
  const [step, setStep] = useState(0);
  useEffect(() => {
    const id = setInterval(() => setStep((s) => Math.min(s + 1, STEPS.length - 1)), 4500);
    return () => clearInterval(id);
  }, []);
  return (
    <div className="progress card" role="status">
      <div className="bar"><span /></div>
      <p>{STEPS[step]}…</p>
      <small>This usually takes 15–25 seconds.</small>
    </div>
  );
}

export default function App() {
  const [message, setMessage] = useState("");
  const [result, setResult] = useState<ChatResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function submit() {
    if (!message.trim() || loading) return;
    setLoading(true);
    setError(null);
    try {
      // Follow-up questions continue the same conversation.
      setResult(await sendChat(message.trim(), result?.thread_id));
      setMessage("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong.");
    } finally {
      setLoading(false);
    }
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    void submit();
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) void submit();
  }

  function startOver() {
    setResult(null);
    setError(null);
    setMessage("");
  }

  return (
    <div className="page">
      <header className="top">
        <span className="mark" aria-hidden="true">℞</span>
        <div>
          <h1>Medicine Buddy</h1>
          <p>Cheaper Jan Aushadhi generics and risky combinations, explained simply.</p>
        </div>
      </header>

      <main className="main">
        <form className="card ask" onSubmit={onSubmit}>
          <label htmlFor="message">
            {result ? "Ask a follow-up" : "Medicines"}
            <span className="hint">
              {result ? "Same conversation, e.g. “He also takes Pan 40”" : "Names and how often, as you'd say them"}
            </span>
          </label>
          <textarea
            id="message"
            rows={4}
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            onKeyDown={onKeyDown}
            placeholder="e.g. Dad takes Telma 40 once a day and Glycomet 500 twice a day"
          />
          {!result && (
            <div className="chips" aria-label="Examples">
              {EXAMPLES.map((ex) => (
                <button type="button" key={ex.label} className="chip" onClick={() => setMessage(ex.text)} disabled={loading}>
                  {ex.label}
                </button>
              ))}
            </div>
          )}
          <div className="actions">
            {result && (
              <button type="button" className="ghost" onClick={startOver} disabled={loading}>
                Start a new list
              </button>
            )}
            <button type="submit" className="primary" disabled={loading || !message.trim()}>
              {loading ? "Checking…" : "Check medicines"}
            </button>
          </div>
        </form>

        {loading && <Progress />}
        {error && <p className="error" role="alert">{error}</p>}
        {result && !loading && <ResultView result={result} />}
      </main>

      <footer className="foot">
        Information only, not medical advice. All data is synthetic and prices are illustrative.
      </footer>
    </div>
  );
}
