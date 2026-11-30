import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "./client";
import type { ApprovalDecision, ApprovalItem, ChatRequest, ChatResponse, Health, TraceResponse } from "./types";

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

export function useTrace(runId: string | null, enabled: boolean) {
  return useQuery({
    queryKey: qk.trace(runId ?? "none"),
    queryFn: () => apiFetch<TraceResponse>(`/api/traces/${runId}`),
    enabled: enabled && !!runId,
  });
}

export function useSendMessage() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: ChatRequest) =>
      apiFetch<ChatResponse>("/api/chat", { method: "POST", body: JSON.stringify(body) }),
    // A new turn adds trace events: refresh the open trace drawer.
    onSuccess: (data) => qc.invalidateQueries({ queryKey: qk.trace(data.run_id) }),
  });
}
