import { describe, expect, it, vi } from "vitest";
import { jsonResponse } from "../test/utils";
import { ApiError, apiFetch } from "./client";

async function failure(p: Promise<unknown>): Promise<ApiError> {
  try {
    await p;
  } catch (e) {
    return e as ApiError;
  }
  throw new Error("expected the request to fail");
}

describe("apiFetch", () => {
  it("returns parsed JSON and sends JSON headers", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({ ok: true }));
    vi.stubGlobal("fetch", fetchMock);
    await expect(apiFetch("/api/health")).resolves.toEqual({ ok: true });
    const init = (fetchMock.mock.calls[0] as unknown[])[1] as RequestInit;
    expect(init.headers).toMatchObject({ "Content-Type": "application/json" });
  });

  it("throws ApiError with the server's detail message", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => jsonResponse({ detail: "Trace not found" }, 404)));
    const err = await failure(apiFetch("/api/traces/x"));
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(404);
    expect(err.message).toBe("404: Trace not found");
  });

  it("serialises validation errors that aren't plain strings", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => jsonResponse({ detail: [{ msg: "too short" }] }, 422)));
    await expect(apiFetch("/api/chat")).rejects.toThrow(/422: .*too short/);
  });

  it("explains a network failure in plain words", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new TypeError("Failed to fetch"))));
    const err = await failure(apiFetch("/api/health"));
    expect(err.status).toBe(0);
    expect(err.message).toMatch(/Can't reach the API/);
  });
});
