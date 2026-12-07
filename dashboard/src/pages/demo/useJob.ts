// Follow one demo job (D01): `demo.step` events update its steps live; GET /api/demo/jobs/{id}
// is polled while it is active (the stream may drop an event) and once more when it ends.
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "../../api/client";
import { useApi } from "../../api/context";
import type { DemoAction, DemoJob, DemoMode, DemoStepEvent, StreamEvent } from "../../api/types";
import { useStream } from "../../stream/useStream";
import { applyStep, isActive } from "./model";

const POLL_MS = 1500;

export interface FollowedJob {
  job: DemoJob | null;
  error: string | null;
  starting: boolean;
  start: (action: DemoAction, mode: DemoMode) => Promise<DemoJob | null>;
  follow: (id: string) => Promise<DemoJob | null>;
}

export function useJob(target: string, onDone?: (job: DemoJob) => void): FollowedJob {
  const api = useApi();
  const [job, setJob] = useState<DemoJob | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const jobRef = useRef<DemoJob | null>(null);
  const finished = useRef(new Set<string>()); // jobs whose end was already reported
  const doneRef = useRef(onDone);
  useEffect(() => {
    jobRef.current = job;
    doneRef.current = onDone;
  });

  const refresh = useCallback(
    async (id: string): Promise<DemoJob | null> => {
      try {
        const fresh = await api.getDemoJob(id);
        if (jobRef.current && jobRef.current.job_id !== id) return fresh;
        jobRef.current = fresh;
        setJob(fresh);
        if (!isActive(fresh) && !finished.current.has(id)) {
          finished.current.add(id);
          doneRef.current?.(fresh);
        }
        return fresh;
      } catch (err) {
        if (err instanceof ApiError && err.status === 404) return null;
        return jobRef.current;
      }
    },
    [api],
  );

  const follow = useCallback(
    async (id: string) => {
      jobRef.current = null;
      return refresh(id);
    },
    [refresh],
  );

  const start = useCallback(
    async (action: DemoAction, mode: DemoMode) => {
      setError(null);
      setStarting(true);
      try {
        const created = await api.createDemoJob({ target, action, mode });
        jobRef.current = created;
        setJob(created);
        return created;
      } catch (err) {
        if (err instanceof ApiError && err.status === 409) {
          // already running for this target: follow that job instead
          const m = /dj_[A-Za-z0-9]+/.exec(err.body?.detail ?? "");
          if (m) return follow(m[0]);
          setError(`Busy: ${err.body?.detail ?? "a job is already running for this target"}`);
        } else {
          setError(`Could not start: ${err instanceof Error ? err.message : String(err)}`);
        }
        return null;
      } finally {
        setStarting(false);
      }
    },
    [api, target, follow],
  );

  const onEvent = useCallback(
    (event: StreamEvent) => {
      const ev = event as DemoStepEvent;
      const current = jobRef.current;
      if (!current || ev.job_id !== current.job_id) return;
      const next = applyStep(current, ev);
      jobRef.current = next;
      setJob(next);
      if (ev.step === "job" && ev.status !== "running") void refresh(ev.job_id);
    },
    [refresh],
  );
  useStream(onEvent, ["demo.step"]);

  useEffect(() => {
    const timer = setInterval(() => {
      const current = jobRef.current;
      if (current && isActive(current)) void refresh(current.job_id);
    }, POLL_MS);
    return () => clearInterval(timer);
  }, [refresh]);

  return { job, error, starting, start, follow };
}
