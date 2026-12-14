import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { jsonResponse, mockFetch, renderWithQuery } from "../test/utils";
import { HealthIndicator } from "./HealthIndicator";

const health = (ok: boolean) => ({ ok, llm_message: ok ? "SubAPI ok" : "SubAPI is not reachable", model: "claude", store_today: "2026-12-01", agent_mode: "case" });

describe("HealthIndicator", () => {
  it("shows online with the model name", async () => {
    mockFetch({ "GET /api/health": () => jsonResponse(health(true)) });
    renderWithQuery(<HealthIndicator />);
    const pill = await screen.findByText("Online · claude");
    expect(pill).toHaveAttribute("data-state", "ok");
    expect(pill).toHaveAttribute("title", "SubAPI ok");
  });

  it("shows model offline when SubAPI is down", async () => {
    mockFetch({ "GET /api/health": () => jsonResponse(health(false)) });
    renderWithQuery(<HealthIndicator />);
    expect(await screen.findByText("Model offline")).toHaveAttribute("data-state", "down");
  });

  it("shows API offline when the server can't be reached", async () => {
    mockFetch({ "GET /api/health": () => Promise.reject(new TypeError("Failed to fetch")) });
    renderWithQuery(<HealthIndicator />);
    expect(await screen.findByText("API offline")).toHaveAttribute("data-state", "down");
  });
});
