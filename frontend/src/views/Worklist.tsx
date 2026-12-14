import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Building2, CalendarDays, ClipboardList, FolderOpen, History, Inbox, LoaderCircle, Play, Search, Signature, Sparkles, UserRound,
} from "lucide-react";
import { api, type AppConfig, type CaseDetail, type CaseListItem, type RunDetail } from "../api";
import { GraphStrip } from "../components/GraphStrip";
import { PacketView } from "../components/PacketView";
import { ChartView } from "../components/ChartView";
import { TraceTimeline } from "../components/TraceTimeline";
import { age, Button, Card, cx, Mono, RunStateBadge, SectionTitle, StatusBadge } from "../components/ui";

function CaseList({ cases, selected, onSelect }: { cases: CaseListItem[]; selected: string | null; onSelect: (id: string) => void }) {
  const [q, setQ] = useState("");
  const [insurer, setInsurer] = useState<string>("all");
  const filtered = useMemo(() => cases.filter((c) =>
    (insurer === "all" || c.insurer === insurer) &&
    `${c.case_id} ${c.title} ${c.patient.name}`.toLowerCase().includes(q.toLowerCase())), [cases, q, insurer]);

  return (
    <aside className="sticky top-14 flex h-[calc(100vh-3.5rem)] flex-col border-r border-slate-200 bg-white">
      <div className="space-y-2 border-b border-slate-100 p-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-[13px] font-semibold text-slate-900"><Inbox className="h-4 w-4 text-slate-400" /> Worklist</div>
          <span className="text-[11px] text-slate-400">{filtered.length} orders</span>
        </div>
        <div className="relative">
          <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
          <input data-testid="case-search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search patient or case"
            className="w-full rounded-lg border border-slate-200 bg-slate-50 py-1.5 pl-8 pr-2 text-[12.5px] outline-none focus:border-teal-400 focus:bg-white focus:ring-2 focus:ring-teal-100" />
        </div>
        <div className="flex gap-1">
          {[["all", "All"], ["insurer_a", "Insurer A"], ["insurer_b", "Insurer B"]].map(([k, l]) => (
            <button key={k} data-testid={`filter-${k}`} onClick={() => setInsurer(k)}
              className={cx("rounded-md px-2 py-1 text-[11.5px] font-medium", insurer === k ? "bg-slate-900 text-white" : "text-slate-500 hover:bg-slate-100")}>{l}</button>
          ))}
        </div>
      </div>
      <ul className="scroll-thin flex-1 overflow-y-auto p-2">
        {filtered.map((c) => (
          <li key={c.case_id}>
            <button data-testid={`case-${c.case_id}`} onClick={() => onSelect(c.case_id)}
              className={cx("mb-1 w-full rounded-lg border px-3 py-2.5 text-left transition",
                selected === c.case_id ? "border-teal-300 bg-teal-50/70 shadow-sm" : "border-transparent hover:bg-slate-50")}>
              <div className="flex items-center justify-between gap-2">
                <span className="truncate text-[13px] font-semibold text-slate-900">{c.patient.name}</span>
                <Mono className="shrink-0 text-slate-400">{c.case_id.replace("case_", "#")}</Mono>
              </div>
              <div className="mt-0.5 line-clamp-2 text-[12px] leading-snug text-slate-500">{c.title}</div>
              <div className="mt-1.5 flex items-center justify-between gap-2">
                <span className={cx("rounded px-1.5 py-px text-[10.5px] font-medium",
                  c.insurer === "insurer_a" ? "bg-indigo-50 text-indigo-700" : "bg-orange-50 text-orange-700")}>
                  {c.insurer === "insurer_a" ? "Insurer A" : "Insurer B"} · {c.order.cpt}
                </span>
                {c.latest_run?.state === "running" ? <RunStateBadge state="running" /> : <StatusBadge status={c.latest_run?.status} />}
              </div>
              {c.latest_run?.state === "awaiting_review" && (
                <div className="mt-1.5 flex items-center gap-1 text-[11px] font-medium text-amber-700">
                  <span className="h-1.5 w-1.5 rounded-full bg-amber-500" /> Awaiting clinician sign-off
                </div>
              )}
            </button>
          </li>
        ))}
      </ul>
    </aside>
  );
}

function CaseHeader({ detail, item, onRun, running, configured, runs, runId, onPickRun }: {
  detail: CaseDetail; item?: CaseListItem; onRun: () => void; running: boolean; configured: boolean;
  runs: CaseDetail["runs"]; runId: string | null; onPickRun: (id: string) => void;
}) {
  const b = detail.bundle;
  return (
    <Card className="p-4">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex items-start gap-3.5">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-teal-500 to-teal-700 text-[15px] font-semibold text-white">
            {b.patient.name.split(" ").map((p) => p[0]).join("")}
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-[17px] font-semibold text-slate-900">{b.patient.name}</h1>
              <span className="text-[12.5px] text-slate-500">{age(b.patient.dob)}{b.patient.sex} · DOB {b.patient.dob}</span>
              <span className="rounded bg-slate-100 px-1.5 py-px text-[10.5px] font-medium uppercase tracking-wide text-slate-500">synthetic</span>
            </div>
            <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-[12.5px] text-slate-600">
              <span className="flex items-center gap-1.5"><ClipboardList className="h-3.5 w-3.5 text-slate-400" /><b className="font-medium text-slate-800">{b.order.description}</b> <Mono className="text-slate-400">CPT {b.order.cpt}</Mono></span>
              <span className="flex items-center gap-1.5"><Building2 className="h-3.5 w-3.5 text-slate-400" />{item?.insurer_name}</span>
              <span className="flex items-center gap-1.5"><UserRound className="h-3.5 w-3.5 text-slate-400" />{b.order.ordering_clinician}</span>
              <span className="flex items-center gap-1.5"><CalendarDays className="h-3.5 w-3.5 text-slate-400" />{b.order.date}</span>
            </div>
            <div className="mt-1 text-[12.5px] text-slate-500">Reason: {b.order.reason}</div>
          </div>
        </div>
        <div className="flex items-center gap-2">
          {runs.length > 0 && (
            <label className="flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2 py-1 text-[12px] text-slate-500">
              <History className="h-3.5 w-3.5" />
              <select data-testid="run-history" value={runId ?? ""} onChange={(e) => onPickRun(e.target.value)} className="bg-transparent text-slate-700 outline-none">
                {runs.map((r, i) => (
                  <option key={r.run_id} value={r.run_id}>
                    {i === 0 ? "Latest" : `Run ${runs.length - i}`} · {new Date(r.started_ms).toLocaleTimeString()} · {r.status ?? r.state}
                  </option>
                ))}
              </select>
            </label>
          )}
          <Button testId="run-agent" onClick={onRun} disabled={running || !configured} title={configured ? "" : "Set OPENAI_API_KEY and MODEL_NAME in .env"}>
            {running ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
            {running ? "Agent running…" : runs.length ? "Run again" : "Run agent"}
          </Button>
        </div>
      </div>
      {detail.expected && (
        <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3 text-[11.5px] text-slate-500">
          <Sparkles className="h-3.5 w-3.5 text-slate-400" /> Golden expectation:
          <StatusBadge status={detail.expected.expected_status} />
          {detail.expected.must_flag.map((f) => <Mono key={f} className="rounded bg-amber-50 px-1 text-amber-700">flag {f}</Mono>)}
          {detail.expected.must_call.map((f) => <Mono key={f} className="rounded bg-teal-50 px-1 text-teal-700">calls {f}</Mono>)}
          {detail.expected.must_not_call.length > 0 && <Mono className="rounded bg-slate-100 px-1">no evidence tools</Mono>}
          {detail.expected.red_flag_path && <Mono className="rounded bg-rose-50 px-1 text-rose-700">red-flag path</Mono>}
        </div>
      )}
    </Card>
  );
}

export function Worklist({ config, route, navigate }: {
  config: AppConfig | null; route: { caseId: string | null; runId: string | null };
  navigate: (caseId: string | null, runId?: string | null) => void;
}) {
  const [cases, setCases] = useState<CaseListItem[]>([]);
  const [detail, setDetail] = useState<CaseDetail | null>(null);
  const [run, setRun] = useState<RunDetail | null>(null);
  const [pane, setPane] = useState<"packet" | "chart">("packet");
  const [error, setError] = useState<string | null>(null);
  const caseId = route.caseId ?? cases[0]?.case_id ?? null;
  const runId = route.runId ?? detail?.runs[0]?.run_id ?? null;

  const loadCases = useCallback(() => api.cases().then(setCases).catch((e) => setError(e.message)), []);
  useEffect(() => { loadCases(); }, [loadCases]);

  const loadDetail = useCallback(() => {
    if (!caseId) return;
    return api.caseDetail(caseId).then(setDetail).catch((e) => setError(e.message));
  }, [caseId]);
  useEffect(() => { setDetail(null); setRun(null); loadDetail(); }, [loadDetail]);

  // Poll the selected run while the agent works.
  useEffect(() => {
    if (!runId || (detail && detail.bundle.case_id !== caseId)) return;
    let alive = true;
    let timer: number | undefined;
    const tick = async () => {
      try {
        const r = await api.run(runId);
        if (!alive) return;
        setRun(r);
        if (r.state === "running") timer = window.setTimeout(tick, 700);
        else { loadCases(); }
      } catch (e) {
        if (alive) setError((e as Error).message);
      }
    };
    tick();
    return () => { alive = false; if (timer) clearTimeout(timer); };
  }, [runId, caseId, detail, loadCases]);

  const startRun = async () => {
    if (!caseId) return;
    setError(null);
    try {
      const { run_id } = await api.startRun(caseId);
      setRun(null);
      setPane("packet");
      await loadDetail();
      navigate(caseId, run_id);
      loadCases();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const running = run?.state === "running";
  const item = cases.find((c) => c.case_id === caseId);

  return (
    <div className="grid grid-cols-[300px_minmax(0,1fr)]">
      <CaseList cases={cases} selected={caseId} onSelect={(id) => navigate(id, null)} />
      <main className="min-w-0">
        {!detail ? (
          <div className="flex h-[60vh] items-center justify-center text-slate-400"><LoaderCircle className="h-5 w-5 animate-spin" /></div>
        ) : (
          <div className="mx-auto max-w-[1500px] space-y-4 p-5">
            <CaseHeader detail={detail} item={item} onRun={startRun} running={running} configured={!!config?.configured}
              runs={detail.runs} runId={runId} onPickRun={(id) => navigate(caseId, id)} />
            {error && <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-[13px] text-rose-700">{error}</div>}

            {run && (
              <Card testId="run-card" data={{ "data-run-id": run.run_id, "data-state": run.state }}>
                <div className="flex items-center justify-between px-4 pt-3">
                  <div className="flex items-center gap-2 text-[12px] text-slate-500">
                    <span className="font-semibold text-slate-900">LangGraph run</span> <Mono>{run.run_id}</Mono> <RunStateBadge state={run.state} />
                  </div>
                  {run.state === "awaiting_review" ? (
                    <Button testId="goto-review" variant="primary" className="bg-amber-500 hover:bg-amber-600"
                      onClick={() => { setPane("packet"); setTimeout(() => document.getElementById("clinician-review")?.scrollIntoView({ behavior: "smooth", block: "center" }), 50); }}>
                      <Signature className="h-4 w-4" /> Review now
                    </Button>
                  ) : <span className="text-[11px] text-slate-400">fixed route · one agentic step · always ends at the clinician</span>}
                </div>
                <GraphStrip trace={run.trace} running={running} />
              </Card>
            )}

            <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_420px]">
              <div className="min-w-0 space-y-3">
                <div className="flex gap-1 rounded-lg bg-slate-100 p-1 text-[12.5px] font-medium w-fit">
                  {[["packet", "Authorization packet"], ["chart", "Patient chart"]].map(([k, l]) => (
                    <button key={k} data-testid={`pane-${k}`} onClick={() => setPane(k as "packet" | "chart")}
                      className={cx("rounded-md px-3 py-1", pane === k ? "bg-white text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-700")}>{l}</button>
                  ))}
                </div>
                {pane === "chart" ? <ChartView bundle={detail.bundle} /> :
                  run?.packet ? (
                    <PacketView run={run} expected={detail.expected} onReviewed={() => { api.run(run.run_id).then(setRun); loadCases(); loadDetail(); }} />
                  ) : run?.state === "error" ? (
                    <Card testId="run-error" className="border-rose-200 p-5 text-[13px] text-rose-700"><b>Run failed.</b> {run.error}</Card>
                  ) : running ? (
                    <Card className="p-8">
                      <div className="flex flex-col items-center gap-3 text-center">
                        <LoaderCircle className="h-7 w-7 animate-spin text-teal-600" />
                        <div className="text-[14px] font-medium text-slate-800">The agent is reading the chart</div>
                        <div className="max-w-sm text-[12.5px] text-slate-500">It picks its own searches inside <Mono>gather_evidence</Mono>. Watch the trace on the right. The packet appears when <Mono>set_status</Mono> finishes.</div>
                      </div>
                    </Card>
                  ) : (
                    <Card className="p-10">
                      <div className="flex flex-col items-center gap-3 text-center">
                        <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-teal-50 text-teal-600"><FolderOpen className="h-6 w-6" /></div>
                        <div className="text-[14px] font-medium text-slate-800">No run yet for this order</div>
                        <div className="max-w-sm text-[12.5px] text-slate-500">Run the agent to check the insurer's criteria, gather cited evidence and assemble the packet for clinician review.</div>
                        <Button onClick={startRun} disabled={!config?.configured}><Play className="h-4 w-4" /> Run agent</Button>
                        {!config?.configured && <div className="text-[11.5px] text-amber-700">Set <Mono>OPENAI_API_KEY</Mono> and <Mono>MODEL_NAME</Mono> in <Mono>.env</Mono> and restart the API.</div>}
                      </div>
                    </Card>
                  )}
              </div>
              <Card className="flex max-h-[calc(100vh-5.5rem)] min-h-[420px] flex-col overflow-hidden xl:sticky xl:top-[4.5rem]">
                <SectionTitle icon={History}>Trace</SectionTitle>
                {run ? <TraceTimeline trace={run.trace} live={running} /> :
                  <div className="flex flex-1 items-center justify-center p-6 text-center text-[12.5px] text-slate-400">Every model call, tool call and result is logged here and to <Mono>traces/&lt;run_id&gt;.jsonl</Mono>.</div>}
              </Card>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
