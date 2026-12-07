// Typed API client over the generated contract (openapi-fetch + src/api/schema.gen.ts).
import createClient from "openapi-fetch";
import type {
  ApiErrorBody,
  FindingDetail,
  FindingSummary,
  FindingsPage,
  FindingsQuery,
  Health,
  Endpoint,
  EndpointUpdate,
  Overview,
  paths,
  Payload,
  ScanReport,
  ScanRequest,
  ScanSummary,
  SessionDetail,
  SessionSpans,
  DemoJob,
  DemoTelemetry,
  DemoJobRequest,
  DemoTarget,
  ResetResult,
  SessionsPage,
  TokenRollup,
  TokensQuery,
  VerdictRequest,
} from "./types";

/** An API failure. `status` 0 means the server could not be reached at all. */
export class ApiError extends Error {
  readonly status: number;
  readonly body: ApiErrorBody | null;

  constructor(status: number, body: ApiErrorBody | null, message?: string) {
    super(message ?? body?.detail ?? body?.error ?? `request failed (${status})`);
    this.name = "ApiError";
    this.status = status;
    this.body = body;
  }

  get code(): string | null {
    return this.body?.error ?? null;
  }
}

export interface ApiOptions {
  /** API origin; empty = same origin. */
  baseUrl?: string;
  /** Called when a request fails at the network level or with a 5xx status. */
  onServerProblem?: () => void;
  /** Called when any request gets an HTTP response below 500. */
  onServerOk?: () => void;
}

function resolveBase(baseUrl: string | undefined): string {
  if (baseUrl) return baseUrl.replace(/\/$/, "");
  return typeof window !== "undefined" ? window.location.origin : "http://localhost";
}

export function createApi(options: ApiOptions = {}) {
  const client = createClient<paths>({
    baseUrl: resolveBase(options.baseUrl),
    // Look fetch up per call so test interceptors and polyfills apply.
    fetch: (request: Request) => globalThis.fetch(request),
  });

  async function call<T>(
    run: () => Promise<{ data?: unknown; error?: unknown; response: Response }>,
  ): Promise<T> {
    let result: { data?: unknown; error?: unknown; response: Response };
    try {
      result = await run();
    } catch (err) {
      options.onServerProblem?.();
      throw new ApiError(0, null, err instanceof Error ? err.message : "network error");
    }
    const { data, error, response } = result;
    if (response.status >= 500) options.onServerProblem?.();
    else options.onServerOk?.();
    if (!response.ok) {
      const body =
        error && typeof error === "object" && "error" in error ? (error as ApiErrorBody) : null;
      throw new ApiError(response.status, body);
    }
    return data as T;
  }

  return {
    health: () => call<Health>(() => client.GET("/api/health")),
    overview: () => call<Overview>(() => client.GET("/api/overview")),
    listFindings: (query: FindingsQuery = {}) =>
      call<FindingsPage>(() => client.GET("/api/findings", { params: { query } })).then((page) => ({
        ...page,
        items: page.items ?? [],
      })),
    getFinding: (id: string) =>
      call<FindingDetail>(() => client.GET("/api/findings/{id}", { params: { path: { id } } })),
    setVerdict: (id: string, body: VerdictRequest) =>
      call<FindingSummary>(() =>
        client.POST("/api/findings/{id}/verdict", { params: { path: { id } }, body }),
      ),
    listSessions: (query: { limit?: number; offset?: number } = {}) =>
      call<SessionsPage>(() => client.GET("/api/sessions", { params: { query } })).then((page) => ({
        ...page,
        items: page.items ?? [],
      })),
    getSessionSpans: (id: string) =>
      call<SessionSpans>(() =>
        client.GET("/api/sessions/{id}/spans", { params: { path: { id } } }),
      ),
    getSession: (id: string) =>
      call<SessionDetail>(() => client.GET("/api/sessions/{id}", { params: { path: { id } } })),
    getSpanPayload: (id: string) =>
      call<Payload>(() => client.GET("/api/spans/{id}/payload", { params: { path: { id } } })),
    listEndpoints: () => call<Endpoint[]>(() => client.GET("/api/endpoints")),
    renameEndpoint: (id: string, body: EndpointUpdate) =>
      call<Endpoint>(() => client.PATCH("/api/endpoints/{id}", { params: { path: { id } }, body })),
    listScans: () => call<ScanSummary[]>(() => client.GET("/api/scans")),
    getScan: (id: string) =>
      call<ScanReport>(() => client.GET("/api/scans/{id}", { params: { path: { id } } })),
    startScan: (body: ScanRequest) =>
      call<{ scan_id: string }>(() => client.POST("/api/scans", { body })),
    getTokens: (query: TokensQuery) =>
      call<TokenRollup[]>(() => client.GET("/api/tokens", { params: { query } })),
    listDemoTargets: () => call<DemoTarget[]>(() => client.GET("/api/demo/targets")),
    createDemoJob: (body: DemoJobRequest) =>
      call<DemoJob>(() => client.POST("/api/demo/jobs", { body })),
    getDemoJob: (id: string) =>
      call<DemoJob>(() => client.GET("/api/demo/jobs/{id}", { params: { path: { id } } })),
    getDemoTelemetry: (id: string) =>
      call<DemoTelemetry>(() =>
        client.GET("/api/demo/jobs/{id}/telemetry", { params: { path: { id } } }),
      ),
    resetDemo: (keepScans = false) =>
      call<ResetResult>(() => client.POST("/api/demo/reset", { body: { keep_scans: keepScans } })),
    /** URL for the SSE stream (EventSource cannot use the fetch client). */
    streamUrl: () => `${resolveBase(options.baseUrl)}/api/stream`,
  };
}

export type Api = ReturnType<typeof createApi>;

/** Returns a function that checks /api/health, one check in flight at a time. */
export function createHealthChecker(
  api: Api,
  onResult: (reachable: "reachable" | "unreachable") => void,
): () => void {
  let inFlight = false;
  return () => {
    if (inFlight) return;
    inFlight = true;
    api
      .health()
      .then((h) => onResult(h && typeof h.status === "string" ? "reachable" : "unreachable"))
      .catch(() => onResult("unreachable"))
      .finally(() => {
        inFlight = false;
      });
  };
}
