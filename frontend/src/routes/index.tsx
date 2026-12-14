import { useMutation } from "@tanstack/react-query";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useCallback, useState } from "react";
import { startComparisonMutation } from "../api/@tanstack/react-query.gen";
import type { Phase, RunRequest } from "../api/types.gen";
import { AgentColumn } from "../comparison/AgentColumn";
import { clip, eventsOf } from "../comparison/derive";
import { MessageDrawer } from "../comparison/MessageDrawer";
import { ProofTable } from "../comparison/ProofTable";
import { TriggerBar } from "../comparison/TriggerBar";
import { useComparison } from "../comparison/useComparison";

// One trigger, both agents, live: their steps, their working memory, their
// briefs, and where plain search would have put what they found.
export const Route = createFileRoute("/")({ component: ComparisonPage });

const PHASES: [Phase, string][] = [
  ["preparing", "Load the mail"],
  ["baseline", "Baseline runs"],
  ["utility", "Utility runs"],
  ["comparing", "Compare with plain search"],
];

function ComparisonPage() {
  const start = useMutation(startComparisonMutation());
  const comparison = useComparison(start.data?.id);
  const [openId, setOpenId] = useState<string | null>(null);
  const close = useCallback(() => setOpenId(null), []);

  const progress = comparison.progress;
  const phase = progress?.phase ?? "waiting";
  const started = start.data !== undefined;
  const busy =
    start.isPending ||
    (started &&
      (comparison.status === "running" || comparison.status === "starting"));
  const problem =
    comparison.failure ??
    progress?.error ??
    (start.isError ? "The comparison could not be started." : "");

  return (
    <div className={openId ? "workbench with-drawer" : "workbench"}>
      <div className="main-column">
        <p className="lede">
          Two agents get the same mail and the same job: find the earlier mail
          someone must know before acting on it. Watch how each one goes about
          it.
        </p>
        <p className="lede-more">
          New here? <Link to="/guide">Read how the two agents work</Link>, what
          a step means and how a mail is scored.
        </p>
        <TriggerBar busy={busy} onRun={(body) => start.mutate({ body })} />

        {problem && (
          <p className="problem" role="alert">
            {problem}
          </p>
        )}

        {started && (
          <>
            <ol className="phases" aria-label="Progress">
              {PHASES.map(([name, label], index) => (
                <li
                  key={name}
                  className={phaseClass(index, phase, comparison.status)}
                >
                  {label}
                </li>
              ))}
            </ol>

            {progress?.request && (
              <Trigger
                request={progress.request}
                model={progress.model ?? ""}
                onOpen={setOpenId}
              />
            )}

            <div className="columns">
              <AgentColumn
                agent="baseline"
                title="Baseline"
                events={eventsOf(comparison.events, "baseline")}
                result={progress?.baseline ?? null}
                active={phase === "baseline"}
                waiting={phase === "waiting" || phase === "preparing"}
                contextTokens={progress?.context_tokens ?? 0}
                onOpen={setOpenId}
              />
              <AgentColumn
                agent="utility"
                title="Utility"
                events={eventsOf(comparison.events, "utility")}
                result={progress?.utility ?? null}
                active={phase === "utility"}
                waiting={phase !== "utility" && !progress?.utility}
                contextTokens={0}
                onOpen={setOpenId}
              />
            </div>

            {progress?.proof && (
              <ProofTable proof={progress.proof} onOpen={setOpenId} />
            )}
          </>
        )}
      </div>
      {openId && <MessageDrawer messageId={openId} onClose={close} />}
    </div>
  );
}

function phaseClass(index: number, phase: Phase, status: string): string {
  const at = PHASES.findIndex(([name]) => name === phase);
  if (phase === "done" || index < at) {
    return "phase phase-done";
  }
  if (index === at) {
    return status === "failed" ? "phase phase-failed" : "phase phase-now";
  }
  return "phase";
}

function Trigger(props: {
  request: RunRequest;
  model: string;
  onOpen: (messageId: string) => void;
}) {
  const { request } = props;
  const mail = request.trigger_message;
  return (
    <section className="trigger" aria-label="The trigger">
      {mail ? (
        <>
          <h2>
            <button
              type="button"
              className="mail-link"
              onClick={() => props.onOpen(mail.id)}
            >
              {mail.subject || mail.id}
            </button>
          </h2>
          <p className="mail-meta">
            {mail.sender}, {mail.sent_at.slice(0, 10)}
          </p>
          <p className="trigger-text">{clip(mail.body || mail.quoted, 420)}</p>
        </>
      ) : (
        <p className="trigger-text">{request.trigger}</p>
      )}
      <dl className="trigger-facts">
        {request.goal && (
          <>
            <dt>Goal</dt>
            <dd>{request.goal}</dd>
          </>
        )}
        <dt>Mail both agents may see</dt>
        <dd>
          {request.as_of
            ? `sent before ${request.as_of.replace("T", " ").replace("Z", " UTC")}`
            : "the whole mailbox"}
        </dd>
        <dt>Model</dt>
        <dd>
          {props.model}, at most {request.max_steps} model calls and{" "}
          {request.time_limit_seconds} s per run
        </dd>
      </dl>
    </section>
  );
}
