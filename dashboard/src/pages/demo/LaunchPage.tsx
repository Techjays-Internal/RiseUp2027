// Launch page (D01-T01): the Telltale brand page with one tile per demo repo. Launch opens the
// repo's Instrument page in a new tab; the Replay / Live switch and Reset sit in the header.
import { useState } from "react";
import { ApiError } from "../../api/client";
import { useApi } from "../../api/context";
import type { DemoMode, DemoTarget } from "../../api/types";
import { useApiQuery } from "../../api/useApiQuery";
import { Pill } from "../../components/Badges";
import { EmptyState, ErrorState, Loading } from "../../components/States";
import { Wordmark } from "../../components/Wordmark";
import { clearJobs, getJobId, getMode, instrumentPath, monitorPath, setMode } from "./store";
import { btn, primary } from "./styles";
import { PITCH, fetchCommand, targetInfo } from "./targetInfo";
import { ModeTag, SensorChip } from "./ui";

function tileStatus(t: DemoTarget): { label: string; tone: "slate" | "green" | "blue" | "amber" } {
  if (t.active_job) return { label: "Running", tone: "blue" };
  if (t.fetched === false) return { label: "Source not fetched", tone: "amber" };
  if (t.instrumented && getJobId(t.id, "run")) return { label: "Run done", tone: "green" };
  if (t.instrumented) return { label: "Instrumented", tone: "green" };
  return { label: "Not instrumented", tone: "slate" };
}

function FetchHint({ t }: { t: DemoTarget }) {
  const command = fetchCommand(t.id);
  const [copied, setCopied] = useState(false);
  return (
    <div
      className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900"
      data-testid="fetch-hint"
    >
      <p className="font-medium">Fetch this agent&apos;s source first (one command, ~10 s):</p>
      <code className="mt-1 block break-all font-mono text-xs text-slate-900">{command}</code>
      <button
        type="button"
        className={`${btn} mt-2`}
        onClick={() => {
          void navigator.clipboard
            ?.writeText(command)
            .then(() => setCopied(true))
            .catch(() => undefined);
        }}
      >
        {copied ? "Copied ✓" : "Copy command"}
      </button>
      <span className="ml-2 text-xs">then reload this page and press Launch.</span>
    </div>
  );
}

function Tile({ t }: { t: DemoTarget }) {
  const info = targetInfo(t);
  const status = tileStatus(t);
  const deferred = Object.keys(t.deferred ?? {});
  return (
    <article
      aria-labelledby={`tile-${t.id}`}
      data-target={t.id}
      className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-5"
    >
      <header className="flex items-start justify-between gap-2">
        <div>
          <h2 id={`tile-${t.id}`} className="text-xl font-semibold text-slate-900">
            {t.display_name}
          </h2>
          <p className="mt-0.5 text-sm text-slate-500">{info.framework}</p>
        </div>
        <span data-testid="tile-status">
          <Pill tone={status.tone}>{status.label}</Pill>
        </span>
      </header>
      <p className="text-base text-slate-800">{info.does}</p>
      {t.title && <p className="text-sm text-slate-600">Scenario: {t.title}</p>}
      <div>
        <p className="mb-1 text-xs font-medium uppercase tracking-wide text-slate-500">
          Expected sensors
        </p>
        <ul aria-label={`Expected sensors for ${t.display_name}`} className="flex flex-wrap gap-1">
          {t.expected_sensors.map((s) => (
            <li key={s}>
              <SensorChip sensor={s} />
            </li>
          ))}
        </ul>
        {deferred.length > 0 && (
          <p className="mt-1 text-xs text-slate-500">
            Not in this recording: {deferred.map((d) => d.replace(/_/g, " ")).join(", ")}
          </p>
        )}
      </div>
      {t.fetched === false && <FetchHint t={t} />}
      <div className="mt-auto flex flex-wrap items-center gap-2 pt-2">
        <a
          className={primary}
          href={instrumentPath(t.id)}
          target="_blank"
          rel="noopener"
          aria-label={`Launch ${t.display_name}`}
        >
          Launch <span aria-hidden="true">↗</span>
        </a>
        <a
          className="text-sm text-indigo-700 underline-offset-2 hover:underline"
          href={monitorPath(t.id)}
          target="_blank"
          rel="noopener"
        >
          Sensor monitor
        </a>
      </div>
    </article>
  );
}

export function LaunchPage() {
  const api = useApi();
  const targets = useApiQuery(() => api.listDemoTargets(), [api]);
  const [mode, setModeState] = useState<DemoMode>(getMode);
  const [askLive, setAskLive] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const choose = (m: DemoMode) => {
    setMode(m);
    setModeState(m);
  };

  const reset = async () => {
    setBusy(true);
    setMessage(null);
    try {
      await api.resetDemo(false);
      clearJobs();
      targets.reload();
      setMessage("Demo reset: sandboxes removed, demo sessions and findings cleared.");
    } catch (err) {
      setMessage(
        err instanceof ApiError && err.status === 409
          ? "Reset waits until the running jobs finish."
          : `Could not reset: ${err instanceof Error ? err.message : String(err)}`,
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <section aria-labelledby="launch-title" className="mx-auto max-w-[1800px]">
      <header className="mb-8 flex flex-wrap items-end justify-between gap-6 pt-4">
        <div>
          <h1 id="launch-title" className="sr-only">
            Demo
          </h1>
          <Wordmark size="lg" />
          <p className="mt-3 text-2xl text-slate-700" data-testid="pitch">
            {PITCH}
          </p>
          <p className="mt-1 text-sm text-slate-500">
            Pick an agent. Telltale instruments it, then watches every model and tool call with 7
            sensors.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <ModeTag mode={mode} />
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
                onClick={() => (m === "live" && mode !== "live" ? setAskLive(true) : choose(m))}
                className={`px-3 py-1.5 text-sm font-medium ${
                  mode === m
                    ? "bg-slate-900 text-white"
                    : "bg-white text-slate-700 hover:bg-slate-100"
                }`}
              >
                {m === "replay" ? "Replay" : "Live"}
              </button>
            ))}
          </div>
          <button type="button" className={btn} onClick={() => void reset()} disabled={busy}>
            Reset
          </button>
        </div>
      </header>

      {askLive && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="live-title"
          className="mb-6 rounded-lg border border-amber-300 bg-amber-50 p-4 text-amber-950"
        >
          <h2 id="live-title" className="font-semibold">
            Switch to live mode?
          </h2>
          <p className="mt-1 text-sm">
            Live runs call real model providers (they need API keys, e.g. OPENAI_API_KEY) and run
            the host&apos;s Claude Code. Every run costs money and its results can differ from the
            replay. Replay stays offline and free.
          </p>
          <div className="mt-3 flex gap-2">
            <button
              type="button"
              className={primary}
              onClick={() => {
                choose("live");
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

      {message && (
        <p role="status" className="mb-4 text-sm text-slate-700">
          {message}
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
        <div className="grid gap-5 md:grid-cols-2 2xl:grid-cols-4">
          {targets.data.map((t) => (
            <Tile key={t.id} t={t} />
          ))}
        </div>
      )}
    </section>
  );
}
