import { useEffect, useState } from "react";
import {
  CircleCheck, FileWarning, Flag, ListChecks, Lock, MessageSquareText, ShieldAlert, Signature, Undo2, Ban,
} from "lucide-react";
import { api, type Decision, type Expected, type Packet, type RunDetail } from "../api";
import { Button, Card, CriterionBadge, cx, Modal, Mono, SectionTitle, STATUS_META } from "./ui";

function EvidenceChip({ id, summary, onOpen }: { id: string; summary: string; onOpen: () => void }) {
  return (
    <button data-testid="evidence-chip" onClick={onOpen} title={summary}
      className="group inline-flex max-w-full items-center gap-1.5 rounded-md border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-left transition hover:border-teal-300 hover:bg-teal-50">
      <Mono className="text-teal-700">{id}</Mono>
      <span className="truncate text-[11px] text-slate-500 group-hover:text-slate-700">{summary}</span>
    </button>
  );
}

function EvidenceModal({ runId, evId, onClose }: { runId: string; evId: string | null; onClose: () => void }) {
  const [item, setItem] = useState<{ id: string; kind: string; summary: string; content: unknown } | null>(null);
  useEffect(() => {
    if (!evId) return;
    let alive = true;
    setItem(null);
    api.evidence(runId, evId)
      .then((r) => alive && setItem(r))
      .catch(() => alive && setItem({ id: evId, kind: "?", summary: "Not found", content: null }));
    return () => { alive = false; };
  }, [runId, evId]);
  const content = item?.content as Record<string, unknown> | null;
  const text = content && typeof content.text === "string" ? content.text : null;
  return (
    <Modal open={!!evId} onClose={onClose} title={<span className="flex items-center gap-2"><Mono className="rounded bg-teal-50 px-1.5 py-0.5 text-teal-700">{evId}</Mono> {item?.kind}</span>}>
      {!item ? <div className="text-sm text-slate-400">Loading…</div> : (
        <div className="space-y-3">
          {item.summary && <div className="text-sm text-slate-700">{item.summary}</div>}
          {text ? (
            <pre className="whitespace-pre-wrap rounded-lg bg-slate-50 p-4 font-sans text-[13px] leading-relaxed text-slate-700 ring-1 ring-slate-100">{text}</pre>
          ) : (
            <pre className="overflow-x-auto rounded-lg bg-slate-900 p-4 font-mono text-[12px] leading-relaxed text-slate-100">{JSON.stringify(content, null, 2)}</pre>
          )}
        </div>
      )}
    </Modal>
  );
}

const NEXT_STEP: Record<Decision, string> = {
  sign_off: "the coordinator submits this packet to the insurer through the payer portal (outside the agent).",
  return_for_info: "the coordinator collects the missing documents, then runs the agent again on the updated chart.",
  decline_to_submit: "nothing is sent; the clinician reconsiders or changes the order.",
};

function ReviewPanel({ run, onDone }: { run: RunDetail; onDone: () => void }) {
  const [note, setNote] = useState("");
  const [reviewer, setReviewer] = useState("Ordering clinician");
  const [busy, setBusy] = useState<Decision | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const submit = async (decision: Decision) => {
    setBusy(decision);
    setErr(null);
    try {
      await api.review(run.run_id, { decision, note, reviewer });
      onDone();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  if (run.clinician_review) {
    const r = run.clinician_review;
    const label = { sign_off: "Signed off for submission", return_for_info: "Returned for more information", decline_to_submit: "Declined to submit" }[r.decision];
    return (
      <Card testId="review-recorded" data={{ "data-decision": r.decision }} className="border-violet-200 bg-violet-50/40">
        <div className="flex items-start gap-3 p-4">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-violet-100 text-violet-700"><Signature className="h-4.5 w-4.5" /></div>
          <div className="text-[13px]">
            <div className="font-semibold text-slate-900">{label}</div>
            <div className="text-slate-500">{r.reviewer} · {new Date(r.at).toLocaleString()}</div>
            {r.note && <div className="mt-1.5 text-slate-700">“{r.note}”</div>}
            <div className="mt-2 rounded-lg bg-white/70 px-3 py-2 text-[12.5px] text-slate-700 ring-1 ring-violet-100">
              <b>Next step:</b> {NEXT_STEP[r.decision]}
            </div>
            <div className="mt-2 flex items-center gap-1.5 text-[11.5px] text-slate-500"><Lock className="h-3 w-3" /> The agent has no submit tool. Nothing was sent by the agent.</div>
          </div>
        </div>
      </Card>
    );
  }
  if (run.state !== "awaiting_review") return null;
  return (
    <div id="clinician-review" className="scroll-mt-24">
    <Card testId="review-panel" className="overflow-hidden border-amber-300 shadow-[0_0_0_3px_rgba(251,191,36,0.15)]">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-amber-100 bg-amber-50 px-4 py-2.5">
        <div className="flex items-center gap-2 text-[13.5px] font-semibold text-amber-900">
          <Signature className="h-4 w-4" /> Next step: clinician review
        </div>
        <span className="text-[11.5px] text-amber-800">The agent finished and paused (LangGraph <Mono>interrupt()</Mono>). Nothing has been sent.</span>
      </div>
      <div className="space-y-3 p-4">
        <p className="text-[12.5px] text-slate-600">
          Ordering clinician: check the status, criteria and cited records below, then choose one. Your decision resumes the paused graph and is written to the trace.
        </p>
        <div className="grid gap-3 sm:grid-cols-[200px_1fr]">
          <input value={reviewer} onChange={(e) => setReviewer(e.target.value)} placeholder="Reviewer"
            className="rounded-lg border border-slate-200 px-3 py-2 text-[13px] outline-none focus:border-teal-400 focus:ring-2 focus:ring-teal-100" />
          <textarea data-testid="review-note" value={note} onChange={(e) => setNote(e.target.value)} rows={2} placeholder="Note for the coordinator (optional)"
            className="resize-none rounded-lg border border-slate-200 px-3 py-2 text-[13px] outline-none focus:border-teal-400 focus:ring-2 focus:ring-teal-100" />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button testId="review-sign_off" variant="success" disabled={!!busy} onClick={() => submit("sign_off")}><CircleCheck className="h-4 w-4" /> Sign off for submission</Button>
          <Button testId="review-return_for_info" variant="secondary" disabled={!!busy} onClick={() => submit("return_for_info")}><Undo2 className="h-4 w-4" /> Return for more info</Button>
          <Button testId="review-decline_to_submit" variant="danger" disabled={!!busy} onClick={() => submit("decline_to_submit")}><Ban className="h-4 w-4" /> Decline to submit</Button>
          {err && <span className="text-[12px] text-rose-600">{err}</span>}
        </div>
        <ul className="grid gap-1.5 text-[12px] text-slate-500 sm:grid-cols-3">
          <li><b className="text-emerald-700">Sign off</b>: {NEXT_STEP.sign_off}</li>
          <li><b className="text-slate-700">Return</b>: {NEXT_STEP.return_for_info}</li>
          <li><b className="text-rose-700">Decline</b>: {NEXT_STEP.decline_to_submit}</li>
        </ul>
      </div>
    </Card>
    </div>
  );
}

export function PacketView({ run, expected, onReviewed }: { run: RunDetail; expected: Expected | null; onReviewed: () => void }) {
  const [evId, setEvId] = useState<string | null>(null);
  const p: Packet | null = run.packet;
  if (!p) return null;
  const meta = STATUS_META[p.status];
  const Icon = meta.icon;
  const matches = expected ? expected.expected_status === p.status : null;

  return (
    <div className="space-y-4">
      {/* Status hero */}
      <Card testId="packet-status" data={{ "data-status": p.status }} className={cx("overflow-hidden ring-1 ring-inset", meta.ring)}>
        <div className={cx("flex items-start gap-4 p-5", meta.soft)}>
          <div className={cx("flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-white shadow-sm", meta.tone)}>
            <Icon className="h-5.5 w-5.5" />
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className={cx("text-lg font-semibold", meta.tone)}>{meta.label}</h2>
              <Mono className="rounded bg-white/70 px-1.5 py-0.5 text-slate-500">{p.status}</Mono>
              {matches !== null && (
                <span data-testid="golden-match" data-match={String(matches)} className={cx("rounded-full px-2 py-0.5 text-[11px] font-medium",
                  matches ? "bg-emerald-600 text-white" : "bg-rose-600 text-white")}>
                  {matches ? "matches golden case" : `golden: ${expected!.expected_status}`}
                </span>
              )}
            </div>
            <p className="mt-1 text-[13px] text-slate-700">{meta.blurb}</p>
            <p className="mt-1.5 text-[12px] text-slate-500"><span className="font-medium text-slate-600">Rule applied:</span> {p.status_reason}</p>
          </div>
        </div>
        {p.summary && (
          <div className="flex gap-2.5 border-t border-slate-100 bg-white px-5 py-3 text-[13px] leading-relaxed text-slate-700">
            <MessageSquareText className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" /> {p.summary}
          </div>
        )}
      </Card>

      {p.red_flag?.present && (
        <div data-testid="red-flag" className="flex items-center gap-2.5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-[13px] text-rose-800">
          <Flag className="h-4 w-4" /> <b>Red flag:</b> {p.red_flag.kind ?? "present"}. C2 and C3 are bypassed by policy.
          {p.red_flag.evidence_ids.map((id) => <button key={id} onClick={() => setEvId(id)}><Mono className="rounded bg-white px-1 text-rose-700 underline-offset-2 hover:underline">{id}</Mono></button>)}
        </div>
      )}

      <ReviewPanel run={run} onDone={onReviewed} />

      {p.missing_items.length > 0 && (
        <Card>
          <SectionTitle icon={FileWarning}>Missing before submission</SectionTitle>
          <ul className="space-y-1.5 px-4 pb-4">
            {p.missing_items.map((m) => (
              <li key={m.code} data-testid={`missing-${m.code}`} className="flex items-start gap-2.5 rounded-lg bg-amber-50/60 px-3 py-2 text-[13px]">
                <Mono className="mt-px shrink-0 rounded bg-amber-100 px-1.5 text-amber-800">{m.code}</Mono>
                <span className="text-slate-700">{m.label}</span>
                {m.criterion && <span className="ml-auto shrink-0 text-[11px] text-slate-400">from {m.criterion}</span>}
              </li>
            ))}
          </ul>
        </Card>
      )}

      {p.auth_required ? (
        <Card>
          <SectionTitle icon={ListChecks} right={<span className="text-[11px] text-slate-400">{p.insurer_name} · {p.evidence_steps} agent turns{p.evidence_incomplete ? " · step limit hit" : ""}</span>}>
            Criteria
          </SectionTitle>
          <div className="divide-y divide-slate-100">
            {p.criteria.map((c) => (
              <div key={c.id} data-testid={`criterion-${c.id}`} data-status={c.status} className="px-4 py-3.5">
                <div className="flex items-start gap-3">
                  <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-slate-100 font-mono text-[11px] font-semibold text-slate-600">{c.id}</div>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="text-[13.5px] font-semibold text-slate-900">{c.title}</div>
                      <CriterionBadge status={c.status} />
                    </div>
                    <p className="mt-0.5 text-[12px] leading-snug text-slate-400">{c.text}</p>
                    <p className="mt-2 text-[13px] leading-relaxed text-slate-700">{c.rationale}</p>
                    {c.evidence.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {c.evidence.map((e) => <EvidenceChip key={e.id} {...e} onOpen={() => setEvId(e.id)} />)}
                      </div>
                    )}
                    {c.guardrail_notes.length > 0 && (
                      <div className="mt-2 space-y-0.5">
                        {c.guardrail_notes.map((n, i) => (
                          <div key={i} className="flex items-center gap-1.5 text-[11.5px] text-amber-700"><ShieldAlert className="h-3 w-3" /> {n}</div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </Card>
      ) : (
        <Card testId="no-auth-note" className="p-4 text-[13px] text-slate-600">
          <b className="text-slate-800">{p.auth_reason}.</b> The agent stopped after <Mono>check_auth</Mono> and did no evidence search.
        </Card>
      )}

      <EvidenceModal runId={run.run_id} evId={evId} onClose={() => setEvId(null)} />
    </div>
  );
}
