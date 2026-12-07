import { useEffect, useMemo, useRef, useState } from "react";
import {
  Bot, CircleAlert, CirclePause, CirclePlay, ClipboardCheck, Flag, GitBranch, Minimize2, RotateCcw, ShieldAlert, Signature, Wrench,
} from "lucide-react";
import type { TraceEvent } from "../api";
import { cx, fmtMs, fmtNum, Mono, fmtUsd } from "./ui";

const TYPE_META: Record<string, { icon: typeof Bot; cls: string; label: string }> = {
  run_start: { icon: CirclePlay, cls: "bg-slate-100 text-slate-600", label: "Run started" },
  model_call: { icon: Bot, cls: "bg-indigo-50 text-indigo-600", label: "Model call" },
  tool_call: { icon: Wrench, cls: "bg-teal-50 text-teal-700", label: "Tool call" },
  decision: { icon: GitBranch, cls: "bg-sky-50 text-sky-700", label: "Routing" },
  guardrail: { icon: ShieldAlert, cls: "bg-amber-50 text-amber-700", label: "Guardrail" },
  result: { icon: Flag, cls: "bg-emerald-50 text-emerald-700", label: "Result" },
  interrupt: { icon: CirclePause, cls: "bg-amber-100 text-amber-700", label: "Paused" },
  resume: { icon: CirclePlay, cls: "bg-slate-100 text-slate-600", label: "Resumed" },
  clinician_decision: { icon: Signature, cls: "bg-violet-50 text-violet-700", label: "Clinician decision" },
  run_end: { icon: ClipboardCheck, cls: "bg-slate-100 text-slate-600", label: "Run ended" },
  error: { icon: CircleAlert, cls: "bg-rose-50 text-rose-700", label: "Error" },
  retry: { icon: RotateCcw, cls: "bg-orange-50 text-orange-700", label: "Retry" },
  context_compaction: { icon: Minimize2, cls: "bg-cyan-50 text-cyan-700", label: "Context compacted" },
};

function Detail({ e }: { e: TraceEvent }) {
  switch (e.type) {
    case "model_call":
      return (
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-x-2 text-[11.5px] text-slate-500">
            <Mono className="text-slate-700">{e.node}</Mono>
            {e.tool_calls_requested && e.tool_calls_requested.length > 0 ? (
              <span className="flex flex-wrap items-center gap-1">→ requests {e.tool_calls_requested.map((t, i) => <Mono key={i} className="rounded bg-teal-50 px-1 text-teal-700">{t}</Mono>)}</span>
            ) : <span>→ text reply</span>}
          </div>
          {e.error ? <div className="text-[12px] text-rose-600">{String(e.error)}</div> : null}
          {e.output_preview ? <div className="line-clamp-3 text-[12px] text-slate-600">{e.output_preview}</div> : null}
        </div>
      );
    case "tool_call":
      return (
        <div className="space-y-1">
          <div className="text-[12px]">
            <Mono className="font-medium text-teal-800">{e.tool}</Mono>
            <Mono className="text-slate-500">({Object.entries(e.args ?? {}).map(([k, v]) => `${k}=${JSON.stringify(v)}`).join(", ")})</Mono>
          </div>
          <div className={cx("text-[12px]", e.error ? "text-rose-600" : "text-slate-600")}>→ {e.result_preview}{(e.attempts as number) > 1 ? <span className="ml-1 text-orange-700">({String(e.attempts)} attempts)</span> : null}</div>
        </div>
      );
    case "decision":
      return <div className="text-[12px] text-slate-600">{String(e.reason ?? `criteria: ${(e.criteria as string[] | undefined)?.join(", ")}`)}</div>;
    case "context_compaction":
      return <div className="text-[12px] text-cyan-800">~{fmtNum(e.tokens_before as number)} → ~{fmtNum(e.tokens_after as number)} tokens (budget {fmtNum(e.budget as number)}); {String(e.tool_results_compacted)} older tool result(s) shrunk to ids</div>;
    case "retry":
      return (
        <div className="text-[12px] text-orange-800">
          <Mono>{e.target === "tool" ? String(e.tool) : "model"}</Mono> attempt {String(e.attempt)} failed{e.error_type ? <> (<Mono>{String(e.error_type)}</Mono>)</> : null}; retrying in {fmtMs(e.wait_ms as number)}
          <div className="line-clamp-2 text-slate-500">{String(e.error ?? "")}</div>
        </div>
      );
    case "guardrail":
      return <div className="text-[12px] text-amber-800">{e.criterion ? <b>{String(e.criterion)}: </b> : null}{e.message}</div>;
    case "result":
      return (
        <div className="text-[12px] text-slate-700">
          <Mono className="font-semibold">{String(e.status)}</Mono> — {String(e.status_reason)}
        </div>
      );
    case "clinician_decision":
      return <div className="text-[12px] text-slate-700"><Mono>{String(e.decision)}</Mono>{e.note ? ` — “${String(e.note)}”` : ""}</div>;
    case "run_start":
      return <div className="text-[12px] text-slate-500"><Mono>{String(e.model)}</Mono> @ {String(e.endpoint)} · max {String(e.max_steps)} steps</div>;
    case "error":
      return <div className="whitespace-pre-wrap text-[12px] text-rose-700">{e.message}</div>;
    case "interrupt":
      return <div className="text-[12px] text-amber-800">Waiting for the clinician. Decide in the <b>Clinician review</b> panel at the top of the packet.</div>;
    default:
      return e.message ? <div className="text-[12px] text-slate-600">{e.message}</div> : null;
  }
}

export function TraceTimeline({ trace, live }: { trace: TraceEvent[]; live: boolean }) {
  const [showNodes, setShowNodes] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  const events = useMemo(
    () => trace.filter((e) => showNodes || (e.type !== "node_start" && e.type !== "node_end")),
    [trace, showNodes],
  );
  const totals = useMemo(() => {
    const m = trace.filter((e) => e.type === "model_call");
    const start = trace[0] ? new Date(trace[0].ts).getTime() : 0;
    const resEv = trace.find((e) => e.type === "result" || e.type === "error");
    const end = resEv ? new Date(resEv.ts).getTime() : trace.length ? new Date(trace[trace.length - 1].ts).getTime() : 0;
    return {
      models: m.length,
      tools: trace.filter((e) => e.type === "tool_call").length,
      tin: m.reduce((a, e) => a + (e.tokens_in ?? 0), 0),
      tout: m.reduce((a, e) => a + (e.tokens_out ?? 0), 0),
      cost: m.filter((e) => !e.error).some((e) => e.cost_usd == null) ? null
        : m.reduce((a, e) => a + (e.cost_usd ?? 0), 0),
      ms: end - start,
    };
  }, [trace]);

  useEffect(() => {
    if (live) endRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [events.length, live]);

  return (
    <div className="flex h-full flex-col">
      <div className="grid grid-cols-5 gap-px border-b border-slate-100 bg-slate-100">
        {[
          ["Model calls", fmtNum(totals.models)],
          ["Tool calls", fmtNum(totals.tools)],
          ["Tokens", `${fmtNum(totals.tin)} → ${fmtNum(totals.tout)}`],
          ["Cost", fmtUsd(totals.cost)],
          ["Time to packet", fmtMs(totals.ms)],
        ].map(([k, v]) => (
          <div key={k} className="bg-white px-3 py-2">
            <div className="text-[10.5px] uppercase tracking-wide text-slate-400">{k}</div>
            <div className="text-[13px] font-semibold tabular-nums text-slate-800">{v}</div>
          </div>
        ))}
      </div>
      <div className="flex items-center justify-between px-4 py-2">
        <span className="text-[11px] text-slate-400">{trace.length} steps · JSONL in <Mono>traces/</Mono></span>
        <label className="flex cursor-pointer items-center gap-1.5 text-[11px] text-slate-500">
          <input type="checkbox" checked={showNodes} onChange={(e) => setShowNodes(e.target.checked)} className="accent-teal-600" />
          node events
        </label>
      </div>
      <ol className="scroll-thin flex-1 space-y-0 overflow-y-auto px-4 pb-4">
        {events.map((e) => {
          const meta = TYPE_META[e.type] ?? { icon: GitBranch, cls: "bg-slate-50 text-slate-400", label: e.type.replace("_", " ") };
          const Icon = meta.icon;
          const compact = e.type === "node_start" || e.type === "node_end";
          return (
            <li key={e.step} data-testid="trace-event" data-type={e.type} data-tool={e.tool ?? ""} className="animate-fade-in relative flex gap-3 pb-3 before:absolute before:left-[13px] before:top-7 before:h-[calc(100%-24px)] before:w-px before:bg-slate-100 last:before:hidden">
              <div className={cx("z-10 flex h-[27px] w-[27px] shrink-0 items-center justify-center rounded-full", meta.cls, compact && "scale-75")}>
                <Icon className="h-3.5 w-3.5" />
              </div>
              <div className="min-w-0 flex-1 pt-0.5">
                <div className="flex items-baseline justify-between gap-2">
                  <div className={cx("text-[12.5px] font-medium", compact ? "text-slate-400" : "text-slate-800")}>
                    {compact ? <><Mono>{e.node}</Mono> {e.type === "node_start" ? "start" : "end"}</> : meta.label}
                  </div>
                  <div className="flex shrink-0 items-center gap-2 text-[10.5px] tabular-nums text-slate-400">
                    {e.type === "model_call" && <span>{fmtNum(e.tokens_in)}→{fmtNum(e.tokens_out)} tok · {fmtUsd(e.cost_usd)}</span>}
                    {e.latency_ms != null && <span>{fmtMs(e.latency_ms)}</span>}
                    <span className="text-slate-300">#{e.step}</span>
                  </div>
                </div>
                {!compact && <div className="mt-0.5"><Detail e={e} /></div>}
              </div>
            </li>
          );
        })}
        {live && (
          <li className="flex items-center gap-2 pl-1 text-[12px] text-teal-700">
            <span className="relative flex h-2 w-2"><span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-teal-400 opacity-75" /><span className="relative inline-flex h-2 w-2 rounded-full bg-teal-500" /></span>
            agent working…
          </li>
        )}
        <div ref={endRef} />
      </ol>
    </div>
  );
}
