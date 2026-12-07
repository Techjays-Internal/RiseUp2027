// Friendly aliases over the generated contract types (src/api/schema.gen.ts).
import type { components, paths } from "./schema.gen";

type S = components["schemas"];

export type { paths };
export type Overview = S["Overview"];
export type FindingSummary = S["FindingSummary"];
export type FindingDetail = S["FindingDetail"];
export type FindingState = S["FindingState"];
export type Severity = S["Severity"];
export type Reading = S["Reading"];
export type Evidence = S["Evidence"];
export type Payload = S["Payload"];
export type Span = S["Span"];
export type VerdictRequest = S["VerdictRequest"];
export type Health = S["Health"];
export type ApiErrorBody = S["Error"];
export type StreamEvent = S["StreamEvent"];
export type FindingEvent = S["FindingEvent"];
export type StreamEventType = StreamEvent["type"];
export type ScanProgressEvent = S["ScanProgressEvent"];
export type Session = S["Session"];
export type SpanNode = S["SpanNode"];
export type Endpoint = S["Endpoint"];
export type EndpointStatus = S["EndpointStatus"];
export type EndpointUpdate = S["EndpointUpdate"];
export type ScanSummary = S["ScanSummary"];
export type ScanReport = S["ScanReport"];
export type ScanRequest = S["ScanRequest"];
export type AgentReport = S["AgentReport"];
export type TokenRollup = S["TokenRollup"];
export type TokenGroup = TokenRollup["group_by"];
export type ScanNode = ScanProgressEvent["node"];
export type SessionDetail = S["SessionDetail"];
export type DemoTarget = S["DemoTarget"];
export type DemoJob = S["DemoJob"];
export type DemoJobRequest = S["DemoJobRequest"];
export type DemoTelemetry = S["DemoTelemetry"];
export type DemoStep = S["DemoStep"];
export type DemoStepEvent = S["DemoStepEvent"];
export type DemoMode = DemoJob["mode"];
export type DemoAction = DemoJob["action"];
export interface ResetResult {
  reset: boolean;
  sandboxes_removed?: string[];
  containers_removed?: number;
  removed?: Record<string, number>;
}

export interface SessionsPage {
  items: Session[];
  total: number;
  limit: number;
  offset: number;
}

export interface SessionSpans {
  session_id: string;
  roots: SpanNode[];
}

export type TokensQuery = NonNullable<paths["/api/tokens"]["get"]["parameters"]["query"]>;

/** Scanner nodes in pipeline order (ScanProgressEvent.node). */
export const SCAN_NODES: readonly ScanNode[] = [
  "snapshot",
  "discover",
  "aggregate",
  "name",
  "plan",
  "patch",
  "verify",
  "write",
];
export const ENDPOINT_STATUSES: readonly EndpointStatus[] = [
  "active",
  "provisional",
  "unfitted",
  "removed",
];

export interface FindingsPage {
  items: FindingSummary[];
  total: number;
  limit: number;
  offset: number;
}

export type FindingsQuery = NonNullable<paths["/api/findings"]["get"]["parameters"]["query"]>;

export const SEVERITIES: readonly Severity[] = ["high", "medium", "low", "info"];
export const FINDING_STATES: readonly FindingState[] = [
  "needs_review",
  "suspicious",
  "confirmed",
  "false_positive",
];
export const STREAM_EVENT_TYPES: readonly StreamEventType[] = [
  "finding.new",
  "finding.updated",
  "scan.progress",
  "demo.step",
  "heartbeat",
];
