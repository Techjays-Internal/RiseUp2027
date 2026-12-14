import { useCallback, useEffect, useRef, useState } from "react";
import { ask, getLegend, getRun, getStatus, listRuns } from "./api.js";
import AskForm from "./components/AskForm.jsx";
import Chat from "./components/Chat.jsx";
import History from "./components/History.jsx";
import HowItWorks from "./components/HowItWorks.jsx";
import { AGENT } from "./components/Progress.jsx";
import Usage from "./components/Usage.jsx";
import { shortDate, todayIso } from "./format.js";

// Observed weather arrives about 5 days late; older than this means daily_sync has not run.
const STALE_AFTER_DAYS = 7;
const PAGES = { "#how-it-works": "how", "#usage": "usage" }; // pages other than the chat, by link
// Below this width the history panel covers the chat, so it closes once a chat is picked.
const NARROW = "(max-width: 52rem)";

const pageFromHash = () => PAGES[window.location.hash] || "chat";

export default function App() {
  const [page, setPage] = useState(pageFromHash);
  const [status, setStatus] = useState(null);
  const [statusError, setStatusError] = useState("");
  const [legend, setLegend] = useState(null);
  const [thread, setThread] = useState([]);
  const [busy, setBusy] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [history, setHistory] = useState({ runs: [], more: false, loading: false, error: "" });
  const loadingMore = useRef(false);
  const form = useRef(null);
  const threadEnd = useRef(null);
  const nextKey = useRef(0);

  useEffect(() => {
    const follow = () => setPage(pageFromHash());
    window.addEventListener("hashchange", follow);
    return () => window.removeEventListener("hashchange", follow);
  }, []);

  // The newest page of earlier chats, replacing what is listed.
  const refreshHistory = useCallback(() => {
    setHistory((h) => ({ ...h, loading: true, error: "" }));
    return listRuns()
      .then(({ runs, more }) => setHistory({ runs, more, loading: false, error: "" }))
      .catch((e) => setHistory((h) => ({ ...h, loading: false, error: e.message })));
  }, []);

  // The next page of older chats, added under what is listed.
  const loadOlder = useCallback(() => {
    if (loadingMore.current) return;
    const oldest = history.runs[history.runs.length - 1]?.run;
    if (!oldest || !history.more) return;
    loadingMore.current = true;
    setHistory((h) => ({ ...h, loading: true, error: "" }));
    listRuns(oldest)
      .then(({ runs, more }) => setHistory((h) => ({ runs: [...h.runs, ...runs], more, loading: false, error: "" })))
      .catch((e) => setHistory((h) => ({ ...h, loading: false, error: e.message })))
      .finally(() => {
        loadingMore.current = false;
      });
  }, [history.runs, history.more]);

  useEffect(() => {
    getStatus().then(setStatus).catch((e) => setStatusError(e.message));
    getLegend().then(setLegend).catch(() => {});
    refreshHistory();
  }, [refreshHistory]);

  useEffect(() => {
    threadEnd.current?.scrollIntoView?.({ block: "end" });
  }, [thread.length]);

  const updateTurn = (key, change) =>
    setThread((t) => t.map((turn) => (turn.key === key ? { ...turn, ...change(turn) } : turn)));

  async function handleAsk(question) {
    const key = nextKey.current++;
    setBusy(true);
    setThread((t) => [...t, { key, question: question.question, progress: { model: question.model, steps: [] } }]);
    try {
      const answered = await ask(question, (step) =>
        updateTurn(key, (turn) => ({
          progress: turn.progress && { ...turn.progress, steps: [...turn.progress.steps, step] },
        })),
      );
      updateTurn(key, () => ({ progress: null, result: answered, trace: [] }));
      getRun(answered.run)
        .then((run) => updateTurn(key, () => ({ trace: run.trace || [] })))
        .catch(() => {});
      refreshHistory();
    } catch (e) {
      updateTurn(key, () => ({ progress: null, error: e.message }));
    } finally {
      setBusy(false);
    }
  }

  async function handleOpen(id) {
    const key = nextKey.current++;
    if (window.matchMedia?.(NARROW).matches) setHistoryOpen(false);
    goTo("chat");
    try {
      const run = await getRun(id);
      const turn = { key, question: run.question, trace: run.trace || [] };
      setThread([run.error ? { ...turn, error: `This run failed: ${run.error}` } : { ...turn, result: run }]);
    } catch (e) {
      setThread([{ key, question: "Earlier chat", error: e.message }]);
    }
  }

  function goTo(next) {
    const hash = Object.keys(PAGES).find((h) => PAGES[h] === next) || "";
    if (window.location.hash !== hash) window.history.pushState(null, "", hash || window.location.pathname);
    setPage(next);
  }

  const dataStatus = <DataStatus status={status} error={statusError} />;
  // A problem with the stored data stays in sight under the box; otherwise it waits in Settings.
  const dataTrouble = Boolean(statusError) || isStale(status);
  const selected = thread.length === 1 ? thread[0].result?.run : undefined;

  return (
    <div className={`app${historyOpen ? " with-history" : ""}`}>
      <nav className="rail" aria-label="Main">
        <span className="brand" aria-hidden="true">
          {AGENT.slice(0, 1)}
        </span>
        <RailButton label="Chat" icon="chat" current={page === "chat"} onClick={() => goTo("chat")} />
        <RailButton label="History" icon="history" pressed={historyOpen} onClick={() => setHistoryOpen(!historyOpen)} />
        <RailButton label="How it works" icon="info" current={page === "how"} onClick={() => goTo("how")} />
        <RailButton label="Usage" icon="usage" current={page === "usage"} onClick={() => goTo("usage")} />
      </nav>

      {historyOpen && (
        <aside className="history-panel" aria-labelledby="history-title">
          <header>
            <h2 id="history-title">Earlier chats</h2>
            <button type="button" className="close" aria-label="Close earlier chats" onClick={() => setHistoryOpen(false)}>
              ×
            </button>
          </header>
          <div className="history-scroll">
            <History
              runs={history.runs}
              more={history.more}
              loading={history.loading}
              error={history.error}
              selected={selected}
              onOpen={handleOpen}
              onMore={loadOlder}
            />
          </div>
        </aside>
      )}

      {page === "usage" ? <main className="page-how"><Usage /></main> : page === "how" ? (
        <main className="page-how">
          <HowItWorks legend={legend} status={dataStatus} />
          <Credit />
        </main>
      ) : (
        <main className="chat">
          <header className="chat-top">
            <div>
              <h1>{AGENT}</h1>
              <p>Chennai weather, corrected</p>
            </div>
            {thread.length > 0 && (
              <button type="button" className="new-chat" disabled={busy} onClick={() => setThread([])}>
                New chat
              </button>
            )}
          </header>
          <div className="chat-scroll">
            <Chat thread={thread} onExample={(example) => form.current?.use(example)} />
            <div ref={threadEnd} />
          </div>
          <div className="chat-bottom">
            <AskForm
              ref={form}
              initialAsOf={todayIso()}
              forecastsUntil={status?.forecasts?.latest_issued}
              realModels={Boolean(status?.real_models)}
              busy={busy}
              onAsk={handleAsk}
              status={dataTrouble ? null : dataStatus}
              aside={<Credit />}
            />
            {dataTrouble && dataStatus}
          </div>
        </main>
      )}
    </div>
  );
}

const ICONS = {
  chat: <path d="M4 5h16v11H9l-5 4z" />,
  history: (
    <>
      <path d="M4 12a8 8 0 1 0 2.4-5.7" />
      <path d="M4 4v4h4M12 8v4l3 2" />
    </>
  ),
  info: (
    <>
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 11v5M12 8h.01" />
    </>
  ),
  usage: <path d="M5 19v-7M12 19V5M19 19v-10" />,
};

function RailButton({ label, icon, current, pressed, onClick }) {
  return (
    <button
      type="button"
      className="rail-button"
      aria-current={current ? "page" : undefined}
      aria-pressed={pressed === undefined ? undefined : pressed}
      onClick={onClick}
    >
      <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
        {ICONS[icon]}
      </svg>
      <span>{label}</span>
    </button>
  );
}

function Credit() {
  return (
    <p className="credit">
      Weather data from <a href="https://open-meteo.com/">Open-Meteo</a> (CC BY 4.0).
    </p>
  );
}

// Observed weather older than STALE_AFTER_DAYS means daily_sync has not run lately.
function isStale(status) {
  if (!status) return false;
  const latest = status.actuals.latest;
  const ageDays = latest ? (Date.parse(todayIso()) - Date.parse(latest)) / 86400000 : Infinity;
  return ageDays > STALE_AFTER_DAYS;
}

function DataStatus({ status, error }) {
  if (error) return <p className="status warn">{error}</p>;
  if (!status) return <p className="status">Checking the stored data…</p>;
  const latest = status.actuals.latest;
  const stale = isStale(status);
  return (
    <p className={`status${stale ? " warn" : ""}`}>
      Observed weather up to {latest ? shortDate(latest) : "none yet"}; forecasts issued up to{" "}
      {status.forecasts.latest_issued ? shortDate(status.forecasts.latest_issued) : "none yet"}.
      {stale && " Run python manage.py daily_sync to add the newest days."}
    </p>
  );
}
