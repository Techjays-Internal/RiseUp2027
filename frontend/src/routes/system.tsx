import { useMutation, useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import {
  getPingOptions,
  startPingMutation,
} from "../api/@tanstack/react-query.gen";

// EXAMPLE page for the example `system` context. It shows the shape every
// long-running call has: start it, get an id back, poll until it is done.
export const Route = createFileRoute("/system")({ component: PingPage });

const POLL_INTERVAL_MS = 500;

function PingPage() {
  const start = useMutation(startPingMutation());
  const pingId = start.data?.id;

  const ping = useQuery({
    ...getPingOptions({ path: { ping_id: pingId ?? "" } }),
    enabled: pingId !== undefined,
    // Keep polling while the ping is running, stop once it is not.
    refetchInterval: (query) =>
      query.state.data?.status === "running" ? POLL_INTERVAL_MS : false,
  });

  const isWaiting =
    start.isPending || ping.isLoading || ping.data?.status === "running";
  const hasFailed =
    start.isError || ping.isError || ping.data?.status === "failed";

  return (
    <section className="system-check">
      <h2>System check</h2>
      <p>
        Sends a ping through the API, Temporal and the worker, then polls for
        the reply.
      </p>

      <button
        type="button"
        className="run"
        disabled={isWaiting}
        onClick={() => start.mutate({ body: { message: "hello" } })}
      >
        {isWaiting ? "Waiting for the reply" : "Send ping"}
      </button>

      {ping.data && (
        <dl className="mail-head">
          <dt>Status</dt>
          <dd>{ping.data.status}</dd>
          <dt>Reply</dt>
          <dd>{ping.data.reply ?? "none yet"}</dd>
          <dt>Ping id</dt>
          <dd>
            <code>{ping.data.id}</code>
          </dd>
        </dl>
      )}

      {hasFailed && (
        <p className="problem" role="alert">
          The ping failed. Check that the API, Temporal and the worker are
          running.
        </p>
      )}
    </section>
  );
}
