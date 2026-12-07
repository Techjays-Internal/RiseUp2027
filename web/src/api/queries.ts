import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "./client";
import type { ApprovalDecision, ApprovalItem, ChatRequest, ChatResponse, Health, SessionCreated, TraceResponse } from "./types";

export type ApprovalStatus = "pending_approval" | "approved" | "rejected";

/** All query keys in one place. */
export const qk = {
  health: () => ["health"] as const,
  trace: (runId: string) => ["trace", runId] as const,
  approvals: (status: ApprovalStatus) => ["approvals", status] as const,
};

export function useApprovals(status: ApprovalStatus) {
  return useQuery({
    queryKey: qk.approvals(status),
    queryFn: () => apiFetch<ApprovalItem[]>(`/api/approvals?status=${status}`),
    refetchInterval: 10_000, // new requests arrive from chats
  });
}

export function useDecideApproval() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...body }: ApprovalDecision & { id: number }) =>
      apiFetch<ApprovalItem>(`/api/approvals/${id}`, { method: "POST", body: JSON.stringify(body) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["approvals"] }),
  });
}

export function useHealth() {
  return useQuery({
    queryKey: qk.health(),
    queryFn: () => apiFetch<Health>("/api/health"),
    refetchInterval: 15_000,
    retry: false,
  });
}

export const TRACE_POLL_MS = 1000;

/**
 * The trace of one run. The API appends to the trace file as each step happens, so while a turn is
 * running (`live`) the trace is polled and steps show up as they happen. No polling when idle.
 */
export function useTrace(runId: string | null, enabled: boolean, live = false) {
  return useQuery({
    queryKey: qk.trace(runId ?? "none"),
    queryFn: () => apiFetch<TraceResponse>(`/api/traces/${runId}`),
    enabled: enabled && !!runId,
    refetchInterval: live ? TRACE_POLL_MS : false,
  });
}

/** Starts a chat session, so the run id is known before the first reply. */
export function useCreateSession() {
  return useMutation({
    mutationFn: () => apiFetch<SessionCreated>("/api/sessions", { method: "POST" }),
  });
}

export function useSendMessage() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: ChatRequest) =>
      apiFetch<ChatResponse>("/api/chat", { method: "POST", body: JSON.stringify(body) }),
    // The turn is over (reply or failure): fetch the trace once more for its last steps.
    // The session id is also the run id (support_agent/api/sessions.py).
    onSettled: (data, _error, body) => {
      const runId = data?.run_id ?? body.session_id;
      if (runId) return qc.invalidateQueries({ queryKey: qk.trace(runId) });
    },
  });
}
