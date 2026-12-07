// Types come from FastAPI's OpenAPI schema (npm run gen:types), so Pydantic is the single source of truth.
import type { components } from "./schema";

type Schemas = components["schemas"];

export type Health = Schemas["Health"];
export type SessionCreated = Schemas["SessionCreated"];
export type ChatRequest = Schemas["ChatRequest"];
export type ChatResponse = Schemas["ChatResponse"];
export type Stage = Schemas["Stage"];
export type TurnStats = Schemas["TurnStats"];
export type TraceResponse = Schemas["TraceResponse"];
export type ApprovalItem = Schemas["ApprovalItem"];
export type ApprovalDecision = Schemas["ApprovalDecision"];

/** One line of traces/<run_id>.jsonl. Shape varies by `event`. */
export type TraceEvent = {
  run_id: string;
  seq: number;
  event: string;
  ts: string;
  [key: string]: unknown;
};
