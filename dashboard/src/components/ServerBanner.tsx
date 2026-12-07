import { useApiContext } from "../api/context";

/** Global banner while /api/health fails; pages stay rendered underneath. */
export function ServerBanner() {
  const { reachability, recheck } = useApiContext();
  if (reachability !== "unreachable") return null;
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-3 border-b border-red-200 bg-red-50 px-6 py-3 text-sm text-red-900"
    >
      <p>
        <strong className="font-semibold">Telltale server not reachable.</strong> Start it with{" "}
        <code className="rounded bg-red-100 px-1">telltale serve</code> (or{" "}
        <code className="rounded bg-red-100 px-1">make up</code>); this page retries on its own.
      </p>
      <button
        type="button"
        onClick={recheck}
        className="rounded-md border border-red-300 bg-white px-3 py-1 font-medium text-red-900 hover:bg-red-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-red-700"
      >
        Retry now
      </button>
    </div>
  );
}
