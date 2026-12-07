import { useVirtualizer } from "@tanstack/react-virtual";
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactNode,
} from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { useApi } from "../api/context";
import type { FindingSummary, SpanNode } from "../api/types";
import { useApiQuery } from "../api/useApiQuery";
import { EstimatedTokens } from "../components/EstimatedTokens";
import { ReplayBadge, SeverityBadge } from "../components/Badges";
import { EmptyState, ErrorState, Loading } from "../components/States";
import { formatDuration, formatInt, formatTime, formatUsd, humanize } from "../format";
import { ancestorsOf, flattenTree, treeStats, type TreeRow } from "../tree";

const ROW_HEIGHT = 36;
const TREE_HEIGHT = 560;
const INDENT_PX = 18;

const KIND_STYLE: Record<string, string> = {
  llm_call: "bg-violet-50 text-violet-800",
  tool_call: "bg-sky-50 text-sky-800",
  tool_result: "bg-sky-50 text-sky-800",
  shell: "bg-amber-50 text-amber-900",
  file_write: "bg-emerald-50 text-emerald-800",
  file_read: "bg-emerald-50 text-emerald-800",
  network: "bg-rose-50 text-rose-800",
  handoff: "bg-slate-100 text-slate-700",
  user_input: "bg-slate-100 text-slate-700",
};

function spanLabel(n: SpanNode): string {
  return n.endpoint_name ?? n.name ?? n.tool_name ?? n.span_id;
}

function spanTokens(n: SpanNode): string | null {
  if (n.input_tokens == null && n.output_tokens == null) return null;
  return `${formatInt(n.input_tokens ?? 0)} in · ${formatInt(n.output_tokens ?? 0)} out`;
}

export function SessionDetail() {
  const { id = "" } = useParams();
  const api = useApi();
  const [params, setParams] = useSearchParams();
  const selectedId = params.get("span");

  const spansQ = useApiQuery(() => api.getSessionSpans(id), [api, id]);
  const findingsQ = useApiQuery(() => api.listFindings({ session: id, limit: 500 }), [api, id]);
  // R5: one session's summary (a missing session falls back to the span tree's own numbers).
  const sessionQ = useApiQuery(() => api.getSession(id).catch(() => undefined), [api, id]);
  const session = sessionQ.data;

  const findings = useMemo(() => {
    const map = new Map<string, FindingSummary>();
    for (const f of findingsQ.data?.items ?? []) map.set(f.finding_id, f);
    return map;
  }, [findingsQ.data]);

  const roots = useMemo(() => spansQ.data?.roots ?? [], [spansQ.data]);
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  const rows = useMemo(() => flattenTree(roots, collapsed), [roots, collapsed]);
  const stats = useMemo(() => treeStats(roots), [roots]);

  const select = useCallback(
    (spanId: string) =>
      setParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          next.set("span", spanId);
          return next;
        },
        { replace: true },
      ),
    [setParams],
  );

  const toggle = useCallback((spanId: string) => {
    setCollapsed((prev) => {
      const next = new Set(prev);
      if (next.has(spanId)) next.delete(spanId);
      else next.add(spanId);
      return next;
    });
  }, []);

  // A span picked from a link (finding → span) must be visible: expand its ancestors once
  // per selection (state adjusted during render, not in an effect).
  const [revealed, setRevealed] = useState<string | null>(null);
  if (selectedId && roots.length > 0 && revealed !== selectedId) {
    setRevealed(selectedId);
    const chain = ancestorsOf(roots, selectedId) ?? [];
    if (chain.some((a) => collapsed.has(a))) {
      const next = new Set(collapsed);
      chain.forEach((a) => next.delete(a));
      setCollapsed(next);
    }
  }

  if (spansQ.error && !spansQ.data) {
    return (
      <section aria-labelledby="page-title">
        <BackLink />
        <h1 id="page-title" className="mb-4 text-2xl font-semibold tracking-tight">
          Session {id}
        </h1>
        {spansQ.error.status === 404 ? (
          <EmptyState title="Session not found">
            No session with id <code>{id}</code>. It may have expired under the retention policy.
          </EmptyState>
        ) : (
          <ErrorState error={spansQ.error} onRetry={spansQ.reload} />
        )}
      </section>
    );
  }
  if (!spansQ.data) return <Loading label="Loading session" />;

  const replay = session?.replay || stats.replay;
  const selectedRow = rows.find((r) => r.node.span_id === selectedId) ?? null;
  return (
    <section aria-labelledby="page-title">
      <BackLink />
      <header className="mb-4">
        <h1
          id="page-title"
          className="flex flex-wrap items-center gap-2 text-2xl font-semibold tracking-tight"
        >
          Session <span className="font-mono text-xl">{id}</span>
          {replay && <ReplayBadge />}
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          {session?.agent ?? roots[0]?.name ?? "agent unknown"} · started{" "}
          {formatTime(session?.started_at ?? roots[0]?.started_at)} ·{" "}
          {formatInt(session?.calls ?? stats.calls)} calls ·{" "}
          {formatInt(
            session
              ? session.input_tokens + session.output_tokens + session.cache_tokens
              : stats.inputTokens + stats.outputTokens,
          )}{" "}
          tokens
          <EstimatedTokens n={session?.estimated_tokens} prefix=" + " /> ·{" "}
          {formatUsd(session?.reported_cost_usd ?? session?.cost_usd)} ·{" "}
          <Link
            to={`/findings?session=${encodeURIComponent(id)}`}
            className="text-indigo-700 underline"
          >
            {formatInt(findings.size)} {findings.size === 1 ? "finding" : "findings"}
          </Link>
        </p>
      </header>

      {roots.length === 0 ? (
        <EmptyState title="No calls recorded for this session" />
      ) : (
        <div className="grid gap-6 xl:grid-cols-5">
          <div className="xl:col-span-3">
            <SpanTree
              rows={rows}
              total={stats.spans}
              selectedId={selectedId}
              findings={findings}
              onSelect={select}
              onToggle={toggle}
            />
          </div>
          <div className="xl:col-span-2">
            <SpanPanel row={selectedRow} findings={findings} />
          </div>
        </div>
      )}
    </section>
  );
}

function BackLink() {
  return (
    <Link to="/sessions" className="mb-3 inline-block text-sm text-indigo-700 underline">
      ← All sessions
    </Link>
  );
}

interface TreeProps {
  rows: TreeRow[];
  total: number;
  selectedId: string | null;
  findings: Map<string, FindingSummary>;
  onSelect: (spanId: string) => void;
  onToggle: (spanId: string) => void;
}

/** The call tree, virtualised (TanStack Virtual): only the visible rows are in the DOM. */
function SpanTree({ rows, total, selectedId, findings, onSelect, onToggle }: TreeProps) {
  const scrollRef = useRef<HTMLDivElement>(null);
  // eslint-disable-next-line react-hooks/incompatible-library -- virtualizer API is not memoizable
  const virtualizer = useVirtualizer({
    count: rows.length,
    getScrollElement: () => scrollRef.current,
    estimateSize: () => ROW_HEIGHT,
    overscan: 12,
    initialRect: { width: 800, height: TREE_HEIGHT },
  });
  const selectedIndex = rows.findIndex((r) => r.node.span_id === selectedId);

  // Bring a span selected from outside (URL) into view once.
  const scrolledFor = useRef<string | null>(null);
  useEffect(() => {
    if (selectedId && selectedIndex >= 0 && scrolledFor.current !== selectedId) {
      scrolledFor.current = selectedId;
      virtualizer.scrollToIndex(selectedIndex, { align: "auto" });
    }
  }, [selectedId, selectedIndex, virtualizer]);

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (rows.length === 0) return;
    const cur = selectedIndex >= 0 ? rows[selectedIndex]! : null;
    let next = -1;
    if (e.key === "ArrowDown") next = Math.min(rows.length - 1, selectedIndex + 1);
    else if (e.key === "ArrowUp") next = Math.max(0, selectedIndex - 1);
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = rows.length - 1;
    else if (e.key === "ArrowRight" && cur?.hasChildren && !cur.expanded) {
      onToggle(cur.node.span_id);
    } else if (e.key === "ArrowLeft" && cur?.expanded) {
      onToggle(cur.node.span_id);
    } else return;
    e.preventDefault();
    if (next >= 0) {
      onSelect(rows[next]!.node.span_id);
      virtualizer.scrollToIndex(next, { align: "auto" });
      scrolledFor.current = rows[next]!.node.span_id;
    }
  };

  return (
    <div className="rounded-lg border border-slate-200 bg-white">
      <div className="flex items-center justify-between border-b border-slate-100 px-3 py-2 text-xs text-slate-500">
        <span>Calls in order (workflow → agent → model, tool and shell calls)</span>
        <span data-testid="span-count">{formatInt(total)} spans</span>
      </div>
      <div
        ref={scrollRef}
        className="overflow-auto"
        style={{ height: Math.min(TREE_HEIGHT, rows.length * ROW_HEIGHT + 2) }}
      >
        <div
          role="tree"
          aria-label="Calls in order"
          tabIndex={0}
          onKeyDown={onKeyDown}
          aria-activedescendant={selectedId ? `span-${selectedId}` : undefined}
          className="relative focus-visible:outline-2 focus-visible:outline-indigo-600"
          style={{ height: virtualizer.getTotalSize() }}
        >
          {virtualizer.getVirtualItems().map((item) => {
            const row = rows[item.index]!;
            const n = row.node;
            const selected = n.span_id === selectedId;
            const pinned = (n.findings ?? []).map((fid) => findings.get(fid)).filter(Boolean);
            const tokens = spanTokens(n);
            return (
              <div
                key={n.span_id}
                id={`span-${n.span_id}`}
                role="treeitem"
                aria-level={row.level}
                aria-posinset={row.posinset}
                aria-setsize={row.setsize}
                aria-expanded={row.hasChildren ? row.expanded : undefined}
                aria-selected={selected}
                data-span-id={n.span_id}
                onClick={() => onSelect(n.span_id)}
                className={`absolute left-0 top-0 flex w-full cursor-pointer items-center gap-2 border-b border-slate-50 pr-3 text-sm ${
                  selected ? "bg-indigo-50" : "hover:bg-slate-50"
                }`}
                style={{
                  height: ROW_HEIGHT,
                  transform: `translateY(${item.start}px)`,
                  paddingLeft: 8 + (row.level - 1) * INDENT_PX,
                }}
              >
                {row.hasChildren ? (
                  <button
                    type="button"
                    tabIndex={-1}
                    aria-label={row.expanded ? "Collapse" : "Expand"}
                    onClick={(e) => {
                      e.stopPropagation();
                      onToggle(n.span_id);
                    }}
                    className="w-4 text-slate-500 hover:text-slate-900"
                  >
                    {row.expanded ? "▾" : "▸"}
                  </button>
                ) : (
                  <span className="w-4" aria-hidden="true" />
                )}
                <span
                  className={`shrink-0 rounded px-1.5 py-0.5 text-[11px] font-medium ${KIND_STYLE[n.event_type] ?? KIND_STYLE.handoff}`}
                >
                  {humanize(n.event_type)}
                </span>
                <span className="truncate font-medium text-slate-900">{spanLabel(n)}</span>
                {n.model && <span className="truncate text-xs text-slate-500">{n.model}</span>}
                {n.status === "error" && (
                  <span className="text-xs font-medium text-red-700">error</span>
                )}
                <span className="ml-auto flex shrink-0 items-center gap-3 text-xs tabular-nums text-slate-500">
                  {pinned.map((f) => (
                    <SeverityBadge key={f!.finding_id} severity={f!.severity} />
                  ))}
                  {tokens && <span>{tokens}</span>}
                  <span className="w-14 text-right">{formatDuration(n.latency_ms)}</span>
                </span>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

/** Details for the selected span; its redacted payload is fetched only now (on click). */
function SpanPanel({
  row,
  findings,
}: {
  row: TreeRow | null;
  findings: Map<string, FindingSummary>;
}) {
  if (!row) {
    return (
      <aside className="rounded-lg border border-dashed border-slate-300 bg-white p-4 text-sm text-slate-600">
        Select a call to see its details and redacted payload.
      </aside>
    );
  }
  return <SpanDetails key={row.node.span_id} node={row.node} findings={findings} />;
}

function SpanDetails({
  node: n,
  findings,
}: {
  node: SpanNode;
  findings: Map<string, FindingSummary>;
}) {
  const api = useApi();
  const payloadQ = useApiQuery(
    () => (n.payload_hash ? api.getSpanPayload(n.span_id) : Promise.resolve(null)),
    [api, n.span_id, n.payload_hash],
  );
  const pinned = (n.findings ?? []).map((fid) => findings.get(fid) ?? fid);
  const p = payloadQ.data;
  return (
    <aside
      aria-label="Selected call"
      className="space-y-4 rounded-lg border border-slate-200 bg-white p-4 text-sm xl:sticky xl:top-4"
    >
      <div>
        <h2 className="font-semibold text-slate-900">{spanLabel(n)}</h2>
        <p className="text-xs text-slate-500">
          {humanize(n.event_type)} · span <code>{n.span_id}</code>
        </p>
      </div>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-xs">
        <Meta label="Started">{formatTime(n.started_at)}</Meta>
        <Meta label="Duration">{formatDuration(n.latency_ms)}</Meta>
        {n.model && <Meta label="Model">{n.model}</Meta>}
        {n.tool_name && <Meta label="Tool">{n.tool_name}</Meta>}
        {n.loop_step != null && <Meta label="Step">{n.loop_step}</Meta>}
        {spanTokens(n) && <Meta label="Tokens">{spanTokens(n)}</Meta>}
        {n.capture_layer && <Meta label="Layer">{n.capture_layer}</Meta>}
        <Meta label="Status">{n.status ?? "ok"}</Meta>
      </dl>
      {pinned.length > 0 && (
        <section aria-label="Findings on this call">
          <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
            Findings on this call
          </h3>
          <ul className="space-y-1">
            {pinned.map((f) =>
              typeof f === "string" ? (
                <li key={f}>
                  <Link
                    to={`/findings/${encodeURIComponent(f)}`}
                    className="text-indigo-700 underline"
                  >
                    {f}
                  </Link>
                </li>
              ) : (
                <li key={f.finding_id} className="flex items-center gap-2">
                  <SeverityBadge severity={f.severity} />
                  <Link
                    to={`/findings/${encodeURIComponent(f.finding_id)}`}
                    className="font-medium text-indigo-700 underline"
                  >
                    {f.title ?? humanize(f.label)}
                  </Link>
                </li>
              ),
            )}
          </ul>
        </section>
      )}
      <section aria-label="Payload">
        <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
          Payload (redacted)
        </h3>
        {!n.payload_hash ? (
          <p className="text-slate-500">No payload was captured for this call.</p>
        ) : payloadQ.error ? (
          payloadQ.error.status === 404 ? (
            <p className="text-slate-500">The payload has expired or was not stored.</p>
          ) : (
            <ErrorState error={payloadQ.error} onRetry={payloadQ.reload} />
          )
        ) : !p ? (
          <Loading label="Loading payload" />
        ) : (
          <div className="space-y-2">
            <PayloadBlock label="Input" testId="span-payload-input" text={p.input_redacted} />
            <PayloadBlock label="Output" testId="span-payload-output" text={p.output_redacted} />
            {p.truncated && (
              <p className="text-xs text-amber-800">Truncated ({formatInt(p.size_bytes)} bytes).</p>
            )}
          </div>
        )}
      </section>
    </aside>
  );
}

function Meta({ label, children }: { label: string; children: ReactNode }) {
  return (
    <>
      <dt className="text-slate-500">{label}</dt>
      <dd className="text-slate-900">{children}</dd>
    </>
  );
}

function PayloadBlock({
  label,
  text,
  testId,
}: {
  label: string;
  text: string | null | undefined;
  testId: string;
}) {
  return (
    <div>
      <div className="text-xs font-medium text-slate-600">{label}</div>
      {text ? (
        <pre
          data-testid={testId}
          className="max-h-64 overflow-auto whitespace-pre-wrap break-words rounded-md bg-slate-50 p-2 font-mono text-xs text-slate-800"
        >
          {text}
        </pre>
      ) : (
        <p className="text-xs text-slate-500">—</p>
      )}
    </div>
  );
}
