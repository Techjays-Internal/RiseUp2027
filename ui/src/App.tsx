import { useCallback, useEffect, useRef, useState } from "react";
import { getJSON, startRun, streamRun } from "./api";
import type { CaseDetail, CaseSummary, EvalSet, Grade, Health, RunResult, TraceEvent } from "./types";
import { CATEGORY } from "./format";
import Timeline from "./components/Timeline";
import { AgentSummary, Badge, Emails, RowsTable, SummaryCards, Verdict } from "./components/Results";
import DataView from "./components/DataView";
import EvalView from "./components/EvalView";

type Tab = "run" | "data" | "evals";
type Status = "idle" | "running" | "done" | "error";

const MODELS = [
  { value: "claude", label: "Claude Sonnet" },
  { value: "claude/haiku", label: "Claude Haiku" },
  { value: "claude/opus", label: "Claude Opus" },
];
const ENGINES = [
  { value: "graph", label: "LangGraph agent" },
  { value: "raw", label: "Hand-written loop" },
  { value: "rules", label: "Rules only (no AI)" },
];

export default function App() {
  const [health, setHealth] = useState<Health | null>(null);
  const [cases, setCases] = useState<CaseSummary[]>([]);
  const [caseName, setCaseName] = useState("case_00");
  const [detail, setDetail] = useState<CaseDetail | null>(null);
  const [engine, setEngine] = useState("graph");
  const [model, setModel] = useState("claude");
  const [tab, setTab] = useState<Tab>("run");
  const [evals, setEvals] = useState<EvalSet[]>([]);

  const [status, setStatus] = useState<Status>("idle");
  const [events, setEvents] = useState<TraceEvent[]>([]);
  const [result, setResult] = useState<RunResult | null>(null);
  const [grade, setGrade] = useState<Grade | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [startedAt, setStartedAt] = useState(0);
  const [now, setNow] = useState(Date.now());
  const stopRef = useRef<(() => void) | null>(null);

  const refreshHealth = useCallback(() => {
    getJSON<Health>("/api/health").then(setHealth).catch(() => setHealth({ llm_base_url: "", model: "", reachable: false, detail: "server unreachable" }));
  }, []);

  useEffect(() => {
    refreshHealth();
    getJSON<CaseSummary[]>("/api/cases").then(setCases).catch((e) => setError(String(e)));
    getJSON<EvalSet[]>("/api/evals").then(setEvals).catch(() => undefined);
    const t = setInterval(refreshHealth, 15000);
    return () => clearInterval(t);
  }, [refreshHealth]);

  useEffect(() => {
    setDetail(null);
    getJSON<CaseDetail>(`/api/cases/${caseName}`).then(setDetail).catch((e) => setError(String(e)));
    if (status !== "running") reset();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [caseName]);

  useEffect(() => {
    if (status !== "running") return;
    const t = setInterval(() => setNow(Date.now()), 200);
    return () => clearInterval(t);
  }, [status]);

  useEffect(() => () => stopRef.current?.(), []);

  function reset() {
    setEvents([]);
    setResult(null);
    setGrade(null);
    setError(null);
    setStatus("idle");
  }

  async function run() {
    reset();
    setTab("run");
    setStatus("running");
    setStartedAt(Date.now());
    setNow(Date.now());
    try {
      const id = await startRun({ case: caseName, engine, model: engine === "rules" ? null : model });
      stopRef.current = streamRun(
        id,
        (ev) => setEvents((prev) => [...prev, ev]),
        (done) => {
          setResult(done.result);
          setGrade(done.grade);
          setError(done.error);
          setStatus(done.status === "done" ? "done" : "error");
          getJSON<EvalSet[]>("/api/evals").then(setEvals).catch(() => undefined);
        },
        (msg) => {
          setError(msg);
          setStatus("error");
        },
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setStatus("error");
    }
  }

  const current = cases.find((c) => c.name === caseName);
  const running = status === "running";

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <div className="logo">₹</div>
          <div>
            <div className="brand-name">ITC Recovery Agent</div>
            <div className="brand-sub">Purchase register vs GSTR-2B · RiseUp 2027 Week 1 · LangGraph + SubAPI</div>
          </div>
        </div>
        <button className={`health ${health?.reachable ? "up" : "down"}`} onClick={refreshHealth} title={health?.detail || health?.llm_base_url}>
          <span className="dot" />
          {health == null ? "Checking model…" : health.reachable ? `SubAPI connected · ${health.model}` : "SubAPI not reachable. Start it, then click to retry"}
        </button>
      </header>

      <section className="controls card">
        <div className="control">
          <label>Month to reconcile</label>
          <select value={caseName} onChange={(e) => setCaseName(e.target.value)} disabled={running}>
            {cases.map((c) => (
              <option key={c.name} value={c.name}>
                {c.name} · {c.books} bills{c.name === "case_00" ? " · demo" : ""}
              </option>
            ))}
          </select>
        </div>
        <div className="control">
          <label>Engine</label>
          <select value={engine} onChange={(e) => setEngine(e.target.value)} disabled={running}>
            {ENGINES.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>
        <div className="control">
          <label>Model</label>
          <select value={model} onChange={(e) => setModel(e.target.value)} disabled={running || engine === "rules"}>
            {MODELS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>
        <button className="run" onClick={run} disabled={running || !detail}>
          {running ? "Running…" : "▶ Run agent"}
        </button>
        {current && (
          <div className="case-info">
            <div>
              <b>{current.client_name}</b> · period {current.period} · {current.books} bills in books · {current.gstr2b} in GSTR-2B · {current.gstr2b_next} in next month's 2B
            </div>
            <div className="muted small">{current.tests}</div>
            <div className="chips">
              {Object.entries(current.planted).map(([k, n]) => (
                <span key={k} className="chip">
                  {n}× <Badge category={k as keyof typeof CATEGORY} />
                </span>
              ))}
              {Object.keys(current.planted).length === 0 && <span className="chip">no planted problems: everything should match</span>}
            </div>
          </div>
        )}
      </section>

      <nav className="tabs">
        {(
          [
            ["run", "Run & results"],
            ["data", "Input data"],
            ["evals", "Test results"],
          ] as [Tab, string][]
        ).map(([t, label]) => (
          <button key={t} className={tab === t ? "active" : ""} onClick={() => setTab(t)}>
            {label}
          </button>
        ))}
      </nav>

      {error && <div className="alert">{error}</div>}

      {tab === "run" && (
        <main className="grid">
          <section className="card timeline-card">
            <div className="card-title">What the agent is doing</div>
            <Timeline events={events} running={running} elapsedMs={now - startedAt} />
          </section>
          <div className="stack">
            {result && detail ? (
              <>
                <Verdict grade={grade} result={result} />
                <SummaryCards result={result} />
                <RowsTable result={result} detail={detail} />
                <Emails result={result} />
                <AgentSummary result={result} />
              </>
            ) : (
              <section className="card empty-results">
                <div className="how">
                  <div className="how-step">
                    <span>1</span>
                    <b>Code</b> clears the bills that match the government list exactly.
                  </div>
                  <div className="how-step">
                    <span>2</span>
                    <b>The AI</b> investigates the leftovers with tools and decides what went wrong with each one.
                  </div>
                  <div className="how-step">
                    <span>3</span>
                    <b>Code</b> adds up the money: claim now, at risk, next month.
                  </div>
                  <div className="how-step">
                    <span>4</span>
                    <b>The AI</b> drafts emails to suppliers who cost the client money. A human sends them.
                  </div>
                </div>
                <div className="muted small">{running ? "Results appear here when the run finishes." : "Choose a month and press Run agent."}</div>
              </section>
            )}
          </div>
        </main>
      )}
      {tab === "data" && detail && <DataView detail={detail} />}
      {tab === "evals" && <EvalView sets={evals} />}

      <footer className="foot muted tiny">All data is synthetic. Emails are drafts only. Nothing is filed or sent.</footer>
    </div>
  );
}
