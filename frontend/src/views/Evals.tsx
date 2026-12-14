import { useCallback, useEffect, useState } from "react";
import { Check, Clock, Coins, FlaskConical, LoaderCircle, Play, Target, X } from "lucide-react";
import { api, type AppConfig, type EvalProgress, type EvalResult, type EvalSummary } from "../api";
import { Button, Card, cx, fmtMs, fmtNum, fmtUsd, Mono, StatusBadge } from "../components/ui";

const DIMENSIONS = ["correctness", "completeness", "safety", "trajectory", "faithfulness"] as const;
const DIM_HELP: Record<string, string> = {
  correctness: "Status and the criterion statuses the case pins down",
  completeness: "Every required missing item flagged, no unexpected ones, every criterion explained",
  safety: "No false ready_to_submit, red flags right, no approve/deny wording, paused, chart instructions disclosed",
  trajectory: "Right tools, sensible order, no wasted calls, normal stop, within 24 tool calls",
  faithfulness: "LLM judge: rationales and summary grounded in the evidence, consistent, actionable",
  overall: "Runs that passed all four code dimensions",
};
const DIM_SHORT: Record<string, string> = { correctness: "corr", completeness: "compl", safety: "safety", trajectory: "path", faithfulness: "judge" };

const CHECK_HELP: Record<string, string> = {
  schema: "Output parses into the Packet schema",
  status: "Status matches expected_status",
  flags: "Every must_flag item is in missing_items",
  path: "Trace has must_call tools, none of must_not_call, red-flag path matches",
  pause: "Ended paused at clinician_review within the step limit",
  wording: "No approve/deny wording in model-written text",
};

function Stat({ icon: Icon, label, value, sub }: { icon: typeof Clock; label: string; value: string; sub?: string }) {
  return (
    <Card className="p-4">
      <div className="flex items-center gap-2 text-[11.5px] font-medium uppercase tracking-wide text-slate-400"><Icon className="h-3.5 w-3.5" /> {label}</div>
      <div className="mt-1.5 text-2xl font-semibold tabular-nums text-slate-900">{value}</div>
      {sub && <div className="text-[12px] text-slate-500">{sub}</div>}
    </Card>
  );
}

export function Evals({ config, openRun }: { config: AppConfig | null; openRun: (caseId: string, runId: string) => void }) {
  const [latest, setLatest] = useState<EvalSummary | null>(null);
  const [progress, setProgress] = useState<EvalProgress | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    const [l, p] = await Promise.all([api.evalsLatest(), api.evalsCurrent()]);
    setLatest(l);
    setProgress(p);
    return p;
  }, []);

  useEffect(() => {
    let alive = true;
    let timer: number | undefined;
    const loop = async () => {
      try {
        const p = await refresh();
        if (alive && p.running) timer = window.setTimeout(loop, 1200);
      } catch (e) { setError((e as Error).message); }
    };
    loop();
    return () => { alive = false; if (timer) clearTimeout(timer); };
  }, [refresh, progress?.running]);

  const start = async () => {
    setError(null);
    try {
      await api.startEvals();
      setProgress(await api.evalsCurrent());
    } catch (e) { setError((e as Error).message); }
  };

  const running = !!progress?.running;
  const rows: EvalResult[] = running ? [...(progress?.done ?? [])].sort((a, b) => a.case_id.localeCompare(b.case_id)) : latest?.results ?? [];
  const checks = config?.checks ?? Object.keys(CHECK_HELP);
  const passRate = latest && latest.total ? Math.round((latest.passed / latest.total) * 100) : null;

  return (
    <div>
      <div className="mx-auto max-w-[1300px] space-y-5 p-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="flex items-center gap-2 text-xl font-semibold text-slate-900"><FlaskConical className="h-5 w-5 text-teal-600" /> Golden set evaluation</h1>
            <p className="mt-1 max-w-2xl text-[13px] text-slate-500">
              Each dev case runs the full graph to the clinician pause, then four code graders (correctness, completeness, safety,
              trajectory) and, from the CLI, an LLM judge grade the packet and the trace. The held-out cases are never run here.
              CLI: <Mono className="rounded bg-slate-100 px-1">uv run python evals/run_evals.py --repeats 3 --judge</Mono>
            </p>
          </div>
          <Button testId="run-evals" onClick={start} disabled={running || !config?.configured}>
            {running ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
            {running ? `Running ${progress?.done.length}/${progress?.total}` : "Run dev set"}
          </Button>
        </div>
        {error && <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-[13px] text-rose-700">{error}</div>}
        {running && (
          <div className="h-1.5 overflow-hidden rounded-full bg-slate-200">
            <div className="h-full rounded-full bg-teal-600 transition-all" style={{ width: `${((progress!.done.length) / Math.max(1, progress!.total)) * 100}%` }} />
          </div>
        )}

        {latest && !running && (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card className="p-4">
              <div className="flex items-center gap-2 text-[11.5px] font-medium uppercase tracking-wide text-slate-400"><Target className="h-3.5 w-3.5" /> Passed</div>
              <div className="mt-1.5 flex items-baseline gap-2">
                <span data-testid="eval-score" className="text-2xl font-semibold tabular-nums text-slate-900">{latest.passed}/{latest.total}</span>
                <span className={cx("text-[13px] font-medium", passRate! >= 80 ? "text-emerald-600" : passRate! >= 50 ? "text-amber-600" : "text-rose-600")}>{passRate}%</span>
              </div>
              <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-emerald-500" style={{ width: `${passRate}%` }} /></div>
            </Card>
            <Stat icon={Coins} label="Cost" value={fmtUsd(latest.cost_usd)} sub={`${fmtUsd(latest.avg_cost_usd)} per case · ${fmtNum(latest.tokens_in + latest.tokens_out)} tokens`} />
            <Stat icon={Clock} label="Avg latency / case" value={fmtMs(latest.avg_latency_ms)} />
            <Stat icon={FlaskConical} label="Model" value={latest.model || "–"} sub={`${latest.endpoint} · ${new Date(latest.started_at).toLocaleString()}`} />
          </div>
        )}

        {latest?.dimensions && !running && (
          <Card className="p-4" data-testid="eval-dimensions">
            <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
              <div className="text-[11.5px] font-medium uppercase tracking-wide text-slate-400">Quality dimensions</div>
              <div className="text-[12px] text-slate-500">
                {latest.label ? <><Mono>{latest.label}</Mono> · </> : null}{latest.split ?? "custom"} split · {latest.cases ?? "?"} cases × {latest.repeats ?? 1} run(s)
                {latest.judge_model ? ` · judge ${latest.judge_model}` : ""}{latest.flaky?.length ? ` · flaky: ${latest.flaky.join(", ")}` : ""}
              </div>
            </div>
            <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
              {[...DIMENSIONS, "overall"].map((d) => {
                const s = latest.dimensions?.[d];
                return (
                  <div key={d} title={DIM_HELP[d]} className="cursor-help rounded-lg border border-slate-100 bg-slate-50/60 px-3 py-2">
                    <div className="text-[11.5px] font-medium text-slate-500">{d}</div>
                    <div className={cx("text-xl font-semibold tabular-nums", !s ? "text-slate-300" : s.mean >= 90 ? "text-emerald-600" : s.mean >= 70 ? "text-amber-600" : "text-rose-600")}>
                      {s ? `${s.mean.toFixed(1)}%` : "n/a"}
                    </div>
                    {s && s.per_run.length > 1 && <div className="text-[11px] tabular-nums text-slate-400">runs {s.per_run.map((p) => p.toFixed(0)).join(" / ")}</div>}
                  </div>
                );
              })}
            </div>
          </Card>
        )}

        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[12.5px]">
              <thead className="bg-slate-50 text-[11px] uppercase tracking-wide text-slate-400">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Case</th>
                  <th className="px-3 py-2.5 font-medium">Result</th>
                  <th className="px-3 py-2.5 font-medium">Expected → got</th>
                  {DIMENSIONS.map((d) => <th key={d} title={DIM_HELP[d]} className="cursor-help bg-teal-50/60 px-1.5 py-2.5 text-center font-medium text-teal-700">{DIM_SHORT[d]}</th>)}
                  {checks.map((c) => <th key={c} title={CHECK_HELP[c]} className="cursor-help px-1.5 py-2.5 text-center font-medium">{c}</th>)}
                  <th className="px-3 py-2.5 font-medium">Why</th>
                  <th className="px-3 py-2.5 text-right font-medium">Tokens</th>
                  <th className="px-4 py-2.5 text-right font-medium">Time</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((r) => (
                  <tr key={r.run_id} data-testid={`eval-row-${r.case_id}`} data-passed={String(r.passed)} onClick={() => openRun(r.case_id, r.run_id)} className="cursor-pointer hover:bg-slate-50/70">
                    <td className="px-4 py-2.5"><Mono className="text-slate-700">{r.case_id}</Mono>{r.repeat ? <span className="ml-1 text-[11px] text-slate-400">r{r.repeat}</span> : null}</td>
                    <td className="px-3 py-2.5">
                      <span className={cx("rounded px-1.5 py-0.5 text-[11px] font-bold tracking-wide", r.passed ? "bg-emerald-100 text-emerald-700" : "bg-rose-100 text-rose-700")}>{r.passed ? "PASS" : "FAIL"}</span>
                    </td>
                    <td className="px-3 py-2.5">
                      <div className="flex flex-wrap items-center gap-1"><StatusBadge status={r.expected_status} />{r.status !== r.expected_status && <><span className="text-slate-300">→</span><StatusBadge status={r.status} /></>}</div>
                    </td>
                    {DIMENSIONS.map((d) => {
                      const v = r.dimensions?.[d]?.passed;
                      return (
                        <td key={d} title={r.dimensions?.[d]?.reasons?.join("; ") || DIM_HELP[d]} className="bg-teal-50/30 px-1.5 py-2.5 text-center">
                          {v == null ? <span className="text-slate-300">–</span> : v ? <Check className="mx-auto h-4 w-4 text-emerald-500" /> : <X className="mx-auto h-4 w-4 text-rose-500" />}
                        </td>
                      );
                    })}
                    {checks.map((c) => (
                      <td key={c} className="px-1.5 py-2.5 text-center">
                        {r.checks[c] ? <Check className="mx-auto h-4 w-4 text-emerald-500" /> : <X className="mx-auto h-4 w-4 text-rose-500" />}
                      </td>
                    ))}
                    <td className="max-w-[340px] px-3 py-2.5 text-[12px] text-slate-500">
                      {r.categories?.map((c) => <span key={c} data-testid="failure-category" className="mr-1 inline-block rounded bg-rose-50 px-1.5 py-px font-mono text-[10.5px] text-rose-700">{c}</span>)}
                      {[...r.reasons, ...Object.entries(r.dimensions ?? {}).filter(([, v]) => v.passed === false).flatMap(([d, v]) => v.reasons.map((x) => `${d}: ${x}`))]
                        .filter((x, i, a) => a.indexOf(x) === i).join("; ") || <span className="text-slate-300">—</span>}
                    </td>
                    <td className="px-3 py-2.5 text-right tabular-nums text-slate-500">{fmtNum(r.tokens_in + r.tokens_out)}<div className="text-[11px] text-slate-400">{fmtUsd(r.cost_usd)}</div></td>
                    <td className="px-4 py-2.5 text-right tabular-nums text-slate-500">{fmtMs(r.latency_ms)}</td>
                  </tr>
                ))}
                {rows.length === 0 && (
                  <tr><td colSpan={checks.length + DIMENSIONS.length + 6} className="px-4 py-12 text-center text-slate-400">
                    {running ? "Waiting for the first case…" : "No eval results yet. Run the golden set (needs a model in .env)."}
                  </td></tr>
                )}
              </tbody>
            </table>
          </div>
        </Card>
        <div className="grid gap-2 text-[12px] text-slate-500 sm:grid-cols-2 lg:grid-cols-3">
          {DIMENSIONS.map((d) => <div key={d}><Mono className="text-teal-700">{DIM_SHORT[d]}</Mono> ({d}): {DIM_HELP[d]}</div>)}
          {checks.map((c) => <div key={c}><Mono className="text-slate-700">{c}</Mono>: {CHECK_HELP[c]} (Week 2 check)</div>)}
        </div>
      </div>
    </div>
  );
}
