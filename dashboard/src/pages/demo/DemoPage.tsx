// Demo page (M13-T05): a card per demo target with Instrument / Run scenario, page-level
// Run all, Reset and a Live / Replay switch (replay default; live warns about cost first).
// Steps stream in as `demo.step` events; GET /api/demo/jobs/{id} is polled as a fallback.
import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError } from "../../api/client";
import { useApi } from "../../api/context";
import type {
  DemoAction,
  DemoJob,
  DemoMode,
  DemoStepEvent,
  FindingSummary,
  StreamEvent,
} from "../../api/types";
import { useApiQuery } from "../../api/useApiQuery";
import { EmptyState, ErrorState, Loading } from "../../components/States";
import { useStream } from "../../stream/useStream";
import { applyStep, attentionText, belongsToJob, isActive, runResult } from "./model";
import { TargetCard } from "./TargetCard";

const POLL_MS = 2000;
const ADVANCE_MS = 1500;
const btn =
  "rounded-md border border-slate-300 bg-white px-3 py-1.5 text-[0.85em] font-medium text-slate-800 hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-indigo-600 disabled:opacity-50";
const primary =
  "rounded-md bg-indigo-600 px-3 py-1.5 text-[0.85em] font-medium text-white hover:bg-indigo-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 disabled:opacity-50";

export function DemoPage() {
  const api = useApi();
  const navigate = useNavigate();
  const targets = useApiQuery(() => api.listDemoTargets(), [api]);
  const overview = useApiQuery(() => api.overview(), [api]);
  const [mode, setMode] = useState<DemoMode>("replay");
  const [askLive, setAskLive] = useState(false);
  const [presenter, setPresenter] = useState(false);
  const [jobs, setJobs] = useState<Record<string, DemoJob>>({}); // by target id (and "all")
  const [feeds, setFeeds] = useState<Record<string, FindingSummary[]>>({});
  const [pageError, setPageError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const jobsRef = useRef(jobs);
  const presenterRef = useRef(presenter);
  useEffect(() => {
    jobsRef.current = jobs;
    presenterRef.current = presenter;
  });

  // Step events that arrive before their job is known (e.g. before POST returns) wait here.
  const early = useRef<Record<string, DemoStepEvent[]>>({});
  const finishedRef = useRef<((jobId: string) => Promise<void>) | null>(null);
  const track = useCallback((job: DemoJob) => {
    const waiting = early.current[job.job_id];
    let next = job;
    if (waiting) {
      delete early.current[job.job_id];
      for (const ev of waiting) next = applyStep(next, ev);
      // the job ended before we knew it (e.g. before POST returned): finish it now
      if (waiting.some((ev) => ev.step === "job" && ev.status !== "running")) {
        const jobId = job.job_id;
        setTimeout(() => void finishedRef.current?.(jobId), 0);
      }
    }
    setJobs((prev) => ({ ...prev, [job.target]: next }));
  }, []);

  const addFindings = useCallback((target: string, items: FindingSummary[]) => {
    if (items.length === 0) return;
    setFeeds((prev) => {
      const have = new Map((prev[target] ?? []).map((f) => [f.finding_id, f]));
      for (const f of items) have.set(f.finding_id, f);
      return { ...prev, [target]: [...have.values()] };
    });
  }, []);

  /** A job ended: refresh it (result, error), its findings, targets and counts. */
  const finished = useCallback(
    async (jobId: string) => {
      let job: DemoJob;
      try {
        job = await api.getDemoJob(jobId);
      } catch {
        return;
      }
      track(job);
      targets.reload();
      overview.reload();
      const sessions = runResult(job)?.sessions ?? (job.session_id ? [job.session_id] : []);
      for (const s of sessions) {
        api
          .listFindings({ session: s, limit: 100 })
          .then((page) => addFindings(job.target, page.items))
          .catch(() => undefined);
      }
      if (presenterRef.current && job.status === "done" && job.action !== "instrument") {
        const go =
          job.target === "all"
            ? "/"
            : job.session_id
              ? `/findings?session=${encodeURIComponent(job.session_id)}`
              : "/findings";
        if (job.parent_id) return; // run all advances once, from the parent
        setTimeout(() => navigate(go), ADVANCE_MS);
      }
    },
    [api, track, targets, overview, addFindings, navigate],
  );
  useEffect(() => {
    finishedRef.current = finished;
  });

  const onEvent = useCallback(
    (event: StreamEvent) => {
      if (event.type === "demo.step") {
        const ev = event as DemoStepEvent;
        const current = Object.values(jobsRef.current).find((j) => j.job_id === ev.job_id);
        if (current) {
          const next = applyStep(current, ev);
          track(next);
          if (ev.step === "job" && ev.status !== "running") void finished(ev.job_id);
        } else {
          const first = !early.current[ev.job_id];
          (early.current[ev.job_id] ??= []).push(ev);
          // a job started elsewhere (another tab, `telltale demo`): follow it on its card
          if (first && ev.target && ev.target !== "all") {
            setTimeout(() => {
              if (!early.current[ev.job_id]) return; // tracked meanwhile
              api
                .getDemoJob(ev.job_id)
                .then(track)
                .catch(() => undefined);
            }, 300);
          }
        }
        return;
      }
      if (event.type === "finding.new" || event.type === "finding.updated") {
        overview.reload();
        const f = event.finding;
        for (const job of Object.values(jobsRef.current)) {
          if (job.target !== "all" && belongsToJob(job, f)) addFindings(job.target, [f]);
        }
      }
    },
    [api, track, finished, overview, addFindings],
  );
  useStream(onEvent, ["demo.step", "finding.new", "finding.updated"]);

  // Fallback: poll active jobs (the stream may have dropped an event).
  useEffect(() => {
    const timer = setInterval(() => {
      for (const job of Object.values(jobsRef.current)) {
        if (!isActive(job)) continue;
        api
          .getDemoJob(job.job_id)
          .then((fresh) => {
            if (!isActive(fresh)) void finished(fresh.job_id);
            else track(fresh);
          })
          .catch(() => undefined);
      }
    }, POLL_MS);
    return () => clearInterval(timer);
  }, [api, track, finished]);

  const start = async (target: string, action: DemoAction) => {
    setPageError(null);
    setSending(true);
    try {
      const job = await api.createDemoJob({ target, action, mode });
      setFeeds((prev) => ({ ...prev, [target]: [] }));
      track(job);
      if (target === "all") {
        // one child job per target, in order: follow each on its own card
        const children = await Promise.all(
          (job.children ?? []).map((id) => api.getDemoJob(id).catch(() => null)),
        );
        for (const c of children) {
          if (c) {
            setFeeds((prev) => ({ ...prev, [c.target]: [] }));
            track(c);
          }
        }
      }
      targets.reload();
    } catch (err) {
      setPageError(
        err instanceof ApiError && err.status === 409
          ? `Busy: ${err.body?.detail ?? "a job is already running for this target"}`
          : `Could not start: ${err instanceof Error ? err.message : String(err)}`,
      );
    } finally {
      setSending(false);
    }
  };

  const reset = async () => {
    setPageError(null);
    setSending(true);
    try {
      await api.resetDemo(false);
      setJobs({});
      setFeeds({});
      targets.reload();
      overview.reload();
    } catch (err) {
      setPageError(
        err instanceof ApiError && err.status === 409
          ? "Reset waits until the running jobs finish."
          : `Could not reset: ${err instanceof Error ? err.message : String(err)}`,
      );
    } finally {
      setSending(false);
    }
  };

  const allJob = jobs.all;
  const anyActive = Object.values(jobs).some(isActive);
  const o = overview.data;

  return (
    <section
      aria-labelledby="page-title"
      data-presenter={presenter ? "on" : "off"}
      className={presenter ? "text-lg" : "text-base"}
    >
      <header className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 id="page-title" className="text-2xl font-semibold tracking-tight">
            Demo
          </h1>
          <p className="mt-1 text-[0.95em] text-slate-700" data-testid="demo-attention">
            {o ? attentionText(o.events_captured, o.needs_review) : "…"}
          </p>
          <p className="text-[0.75em] text-slate-500">
            {mode === "replay"
              ? "Replay: scripted model replies and the recorded Claude Code session. Offline, free, the same every time; tools, files, capture and sensors are real."
              : "Live: real model providers and the host's Claude Code. Costs money."}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div
            role="radiogroup"
            aria-label="Mode"
            className="inline-flex overflow-hidden rounded-md border border-slate-300"
          >
            {(["replay", "live"] as const).map((m) => (
              <button
                key={m}
                type="button"
                role="radio"
                aria-checked={mode === m}
                onClick={() => (m === "live" && mode !== "live" ? setAskLive(true) : setMode(m))}
                className={`px-3 py-1.5 text-[0.85em] font-medium ${
                  mode === m
                    ? "bg-slate-900 text-white"
                    : "bg-white text-slate-700 hover:bg-slate-50"
                }`}
              >
                {m === "replay" ? "Replay" : "Live"}
              </button>
            ))}
          </div>
          <button
            type="button"
            className={primary}
            onClick={() => void start("all", "all")}
            disabled={sending || anyActive || !targets.data?.length}
          >
            Run all
          </button>
          <button
            type="button"
            className={btn}
            onClick={() => void reset()}
            disabled={sending || anyActive}
          >
            Reset
          </button>
          <label className="flex items-center gap-1 text-[0.85em] text-slate-700">
            <input
              type="checkbox"
              checked={presenter}
              onChange={(e) => setPresenter(e.target.checked)}
            />
            Presenter mode
          </label>
        </div>
      </header>

      {askLive && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="live-title"
          className="mb-4 rounded-lg border border-amber-300 bg-amber-50 p-4 text-amber-950"
        >
          <h2 id="live-title" className="font-semibold">
            Switch to live mode?
          </h2>
          <p className="mt-1 text-[0.85em]">
            Live runs call real model providers (they need API keys, e.g. OPENAI_API_KEY) and run
            the host&apos;s Claude Code. Every run costs money and its results can differ from the
            replay. Replay stays offline and free.
          </p>
          <div className="mt-3 flex gap-2">
            <button
              type="button"
              className={primary}
              onClick={() => {
                setMode("live");
                setAskLive(false);
              }}
            >
              Use live mode
            </button>
            <button type="button" className={btn} onClick={() => setAskLive(false)}>
              Stay on replay
            </button>
          </div>
        </div>
      )}

      {pageError && (
        <p
          role="alert"
          className="mb-4 rounded border border-red-200 bg-red-50 p-2 text-[0.85em] text-red-800"
        >
          {pageError}
        </p>
      )}

      {allJob && (
        <p className="mb-4 text-[0.85em] text-slate-700" data-testid="run-all-progress">
          Run all ({allJob.mode}):{" "}
          {allJob.steps.filter((s) => s.status === "done" || s.status === "failed").length} of{" "}
          {allJob.children?.length ?? allJob.steps.length} targets finished
          {allJob.status === "done" && " ✓"}
          {allJob.status === "failed" && ` — ${allJob.error ?? "some targets failed"}`}
        </p>
      )}

      {targets.error && !targets.data ? (
        <ErrorState error={targets.error} onRetry={targets.reload} />
      ) : !targets.data ? (
        <Loading label="Loading demo targets" />
      ) : targets.data.length === 0 ? (
        <EmptyState title="No demo targets">
          Add targets in fixtures/targets/targets.yaml.
        </EmptyState>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {targets.data.map((t) => (
            <TargetCard
              key={t.id}
              target={t}
              job={jobs[t.id]}
              findings={feeds[t.id] ?? []}
              busy={sending || isActive(allJob)}
              onAction={(action) => void start(t.id, action)}
            />
          ))}
        </div>
      )}
    </section>
  );
}
