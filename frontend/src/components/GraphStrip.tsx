import { Bot, Braces, Check, CirclePause, Code2, LoaderCircle, Repeat, UserRound } from "lucide-react";
import type { TraceEvent } from "../api";
import { cx } from "./ui";

const STEPS = [
  { id: "load_order", label: "Load order", kind: "code", icon: Code2 },
  { id: "check_auth", label: "Check auth", kind: "code", icon: Code2 },
  { id: "get_policy", label: "Get policy", kind: "code", icon: Code2 },
  { id: "gather_evidence", label: "Gather evidence", kind: "agent", icon: Bot },
  { id: "evaluate", label: "Evaluate", kind: "LLM · structured", icon: Braces },
  { id: "set_status", label: "Set status", kind: "code rules", icon: Code2 },
  { id: "clinician_review", label: "Clinician review", kind: "human · interrupt", icon: UserRound },
] as const;

type NodeState = "pending" | "active" | "done" | "skipped" | "paused";

export function deriveNodeStates(trace: TraceEvent[], running: boolean) {
  const started = new Set<string>();
  const ended = new Set<string>();
  let last: string | undefined;
  for (const e of trace) {
    if (e.type === "node_start" && e.node) {
      const n = e.node === "evidence_tools" ? "gather_evidence" : e.node;
      started.add(n);
      last = n;
    }
    if (e.type === "node_end" && e.node) ended.add(e.node === "evidence_tools" ? "gather_evidence" : e.node);
  }
  const finished = trace.some((e) => e.type === "result");
  const paused = trace.some((e) => e.type === "interrupt");
  const decided = trace.some((e) => e.type === "clinician_decision");
  const states: Record<string, NodeState> = {};
  for (const s of STEPS) {
    if (s.id === "clinician_review") {
      states[s.id] = decided ? "done" : paused ? "paused" : finished && running ? "active" : "pending";
    } else if (running && last === s.id && !finished) states[s.id] = "active";
    else if (ended.has(s.id) || (started.has(s.id) && finished)) states[s.id] = "done";
    else if (finished) states[s.id] = "skipped";
    else states[s.id] = "pending";
  }
  const turns = trace.filter((e) => e.type === "node_start" && e.node === "gather_evidence").length;
  const tools = trace.filter((e) => e.type === "tool_call").length;
  return { states, turns, tools };
}

export function GraphStrip({ trace, running }: { trace: TraceEvent[]; running: boolean }) {
  const { states, turns, tools } = deriveNodeStates(trace, running);
  return (
    <div className="flex items-center px-4 py-3.5">
      {STEPS.map((s, i) => {
        const st = states[s.id];
        const Icon = s.icon;
        const agent = s.id === "gather_evidence";
        return (
          <div key={s.id} data-testid={`node-${s.id}`} data-state={st} title={`${s.label} · ${s.kind}`} className="flex min-w-0 flex-1 items-center">
            {i > 0 && (
              <div className={cx("mx-1 h-px w-3 shrink-0",
                st === "skipped" ? "border-t border-dashed border-slate-300 bg-transparent" :
                st === "pending" ? "bg-slate-200" : "bg-teal-500")} />
            )}
            <div className={cx(
              "relative flex min-w-0 flex-1 items-center gap-2 rounded-lg border px-2 py-2 transition",
              st === "done" && "border-teal-200 bg-teal-50/60",
              st === "active" && "border-teal-500 bg-white shadow-[0_0_0_3px_rgba(20,184,166,0.15)]",
              st === "paused" && "border-amber-300 bg-amber-50",
              st === "pending" && "border-slate-200 bg-white",
              st === "skipped" && "border-dashed border-slate-200 bg-slate-50 opacity-60",
              agent && st !== "skipped" && "ring-1 ring-inset ring-teal-100",
            )}>
              <div className={cx("flex h-7 w-7 shrink-0 items-center justify-center rounded-md",
                st === "done" ? "bg-teal-600 text-white" :
                st === "active" ? "bg-teal-100 text-teal-700" :
                st === "paused" ? "bg-amber-400 text-white" : "bg-slate-100 text-slate-400")}>
                {st === "done" ? <Check className="h-4 w-4" /> :
                 st === "active" ? <LoaderCircle className="h-4 w-4 animate-spin" /> :
                 st === "paused" ? <CirclePause className="h-4 w-4" /> : <Icon className="h-4 w-4" />}
              </div>
              <div className="min-w-0">
                <div className={cx("text-[12px] font-semibold leading-tight",
                  st === "pending" || st === "skipped" ? "text-slate-500" : "text-slate-900")}>{s.label}</div>
                <div className="flex items-center gap-1 truncate text-[10.5px] leading-tight text-slate-500">
                  {agent && turns > 0 ? (<><Repeat className="h-2.5 w-2.5" /> {turns} turns · {tools} tools</>) :
                   st === "skipped" ? "skipped" : st === "paused" ? "paused for sign-off" : s.kind}
                </div>
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}
