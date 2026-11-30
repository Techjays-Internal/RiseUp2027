import { useEffect, useRef } from "react";
import type { TraceEvent } from "../types";
import { num, secs, tryParse } from "../format";

type Kind = "start" | "code" | "ai" | "tool" | "guard" | "error" | "end";

interface Step {
  kind: Kind;
  title: string;
  meta?: string;
  detail?: string;
  blocks?: { label: string; value: unknown }[];
}

const KIND_LABEL: Record<Kind, string> = {
  start: "Start",
  code: "Code",
  ai: "AI",
  tool: "Tool",
  guard: "Guard",
  error: "Error",
  end: "Done",
};

function toolStep(ev: TraceEvent): Step {
  const name = String(ev.name);
  const res = tryParse(ev.result);
  const meta = `${Number(ev.latency_ms).toFixed(1)} ms`;
  const blocks = [
    { label: "Arguments", value: ev.args },
    { label: "Result", value: res },
  ];
  if (ev.error) {
    return { kind: "error", title: `${name} rejected`, meta, detail: res?.error ?? String(ev.error), blocks };
  }
  switch (name) {
    case "reconcile_exact": {
      const step: Step = {
        kind: ev.step === 0 ? "code" : "tool",
        title: "Exact matches cleared by code",
        meta,
        detail: `${res.exact_matches_cleared_by_code} of ${res.books_rows} book rows matched exactly · ${res.open_book_rows?.length ?? 0} book + ${res.open_gstr2b_rows?.length ?? 0} GSTR-2B rows left for the AI`,
        blocks,
      };
      return step;
    }
    case "find_candidates":
      return { kind: "tool", title: "Looked up evidence for the open rows", meta, detail: `${Object.keys(res).length} rows: closest matches in this and next month's GSTR-2B`, blocks };
    case "record_decisions": {
      const results = (res.results ?? []) as { ok: boolean; error?: string; row_id: string }[];
      const bad = results.filter((r) => !r.ok);
      return {
        kind: bad.length ? "guard" : "tool",
        title: "Recorded decisions",
        meta,
        detail: `${results.length - bad.length} accepted${bad.length ? `, ${bad.length} rejected: ${bad.map((b) => `${b.row_id} (${b.error})`).join("; ")}` : ""}`,
        blocks,
      };
    }
    case "compute_itc_summary":
      return { kind: "tool", title: "Calculated the ITC totals (code, not AI)", meta, detail: `Safe to claim now ${res.itc?.claim_now} · at risk ${res.itc?.at_risk}`, blocks };
    case "draft_supplier_email":
      return { kind: "tool", title: "Saved an email draft (not sent)", meta, detail: `To ${res.to} · ${res.invoices} invoice(s)`, blocks };
    case "get_supplier":
      return { kind: "tool", title: "Looked up the supplier master", meta, detail: res.name ?? res.error, blocks };
    default:
      return { kind: "tool", title: name, meta, blocks };
  }
}

function describe(ev: TraceEvent): Step | null {
  switch (ev.type) {
    case "run_start":
      return { kind: "start", title: "Run started", meta: `${ev.engine} engine · model ${ev.model}` };
    case "llm_call": {
      const calls = (ev.tool_calls as { name: string; args: unknown }[]) ?? [];
      const what = calls.length ? `decided to call ${calls.map((c) => c.name).join(" + ")}` : "wrote the summary for the accountant";
      return {
        kind: "ai",
        title: `AI step ${ev.step}: ${what}`,
        meta: `${secs(Number(ev.latency_ms))} · ${num(Number(ev.prompt_tokens ?? 0))} → ${num(Number(ev.completion_tokens ?? 0))} tokens`,
        detail: typeof ev.content === "string" && ev.content ? ev.content : undefined,
        blocks: calls.length ? calls.map((c) => ({ label: `→ ${c.name}`, value: c.args })) : undefined,
      };
    }
    case "tool_call":
      return toolStep(ev);
    case "guard":
    case "tool_error":
      return { kind: "guard", title: String(ev.message), blocks: ev.pending ? [{ label: "Pending", value: ev.pending }] : undefined };
    case "error":
      return { kind: "error", title: String(ev.message) };
    case "run_end": {
      const t = ev.totals as Record<string, number>;
      return {
        kind: "end",
        title: `Finished (${ev.stop_reason})`,
        meta: `${t.llm_calls} AI calls · ${t.tool_calls} tool calls · ${num(t.prompt_tokens + t.completion_tokens)} tokens · ${secs(t.wall_ms)}`,
      };
    }
    default:
      return null;
  }
}

export default function Timeline({ events, running, elapsedMs }: { events: TraceEvent[]; running: boolean; elapsedMs: number }) {
  const endRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // braces matter: newer browsers return a Promise from scrollIntoView, and React would treat it as a cleanup function
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [events.length]);
  const steps = events.map(describe).filter((s): s is Step => s !== null);

  if (!steps.length && !running) {
    return (
      <div className="empty">
        <p>Press <b>Run agent</b> to watch it work.</p>
        <p className="muted">Each step appears here live: what the code cleared, what the AI decided, which tool it used, and how long it took.</p>
      </div>
    );
  }

  return (
    <ol className="timeline">
      {steps.map((s, i) => (
        <li key={i} className={`tl tl-${s.kind}`}>
          <span className="tl-dot" />
          <div className="tl-body">
            <div className="tl-head">
              <span className={`tl-kind k-${s.kind}`}>{KIND_LABEL[s.kind]}</span>
              <span className="tl-title">{s.title}</span>
              {s.meta && <span className="tl-meta">{s.meta}</span>}
            </div>
            {s.detail && <div className="tl-detail">{s.detail}</div>}
            {s.blocks && (
              <details className="tl-more">
                <summary>details</summary>
                {s.blocks.map((b, j) => (
                  <div key={j} className="tl-block">
                    <div className="tl-block-label">{b.label}</div>
                    <pre>{typeof b.value === "string" ? b.value : JSON.stringify(b.value, null, 2)}</pre>
                  </div>
                ))}
              </details>
            )}
          </div>
        </li>
      ))}
      {running && (
        <li className="tl tl-wait">
          <span className="tl-dot pulse" />
          <div className="tl-body">
            <div className="tl-head">
              <span className="tl-title muted">Agent is working… {secs(elapsedMs)}</span>
            </div>
          </div>
        </li>
      )}
      <div ref={endRef} />
    </ol>
  );
}
