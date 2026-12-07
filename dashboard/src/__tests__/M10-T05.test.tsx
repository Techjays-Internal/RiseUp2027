import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";
import { validateName } from "../names";
import { FakeEventSource } from "../test/FakeEventSource";
import { renderApp, server, useDb } from "../test/render";

beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());
beforeEach(() => {
  FakeEventSource.reset();
  localStorage.clear();
});

async function endpointRow(id: string): Promise<HTMLElement> {
  await screen.findByRole("table", { name: "Endpoints" });
  const el = document.querySelector<HTMLElement>(`tr[data-endpoint-id="${id}"]`);
  if (!el) throw new Error(`no row for ${id}`);
  return el;
}

/** Records the method + path of every API request. */
function recordRequests(): string[] {
  const seen: string[] = [];
  server.events.on("request:start", ({ request }) => {
    seen.push(`${request.method} ${new URL(request.url).pathname}`);
  });
  return seen;
}

describe("M10-T05 endpoints table", () => {
  afterEach(() => server.events.removeAllListeners());

  it("M10-T05-G0 table shows name, description, kind, position, layer, sensors, calls, status, name source", async () => {
    useDb("examples");
    renderApp("/endpoints");
    const row = await endpointRow("ep_7f3a91");
    const cells = within(row).getAllByRole("cell");
    expect(within(cells[0]!).getByTestId("endpoint-name")).toHaveTextContent(
      "support-agent › search_orders",
    );
    expect(cells[0]).toHaveTextContent("Looks up a customer's past orders");
    expect(cells[0]).toHaveTextContent("src/tools.py:search_orders");
    expect(cells[1]).toHaveTextContent("Tool");
    expect(cells[2]).toHaveTextContent("Outlet");
    expect(cells[3]).toHaveTextContent("L3");
    const sensors = within(cells[4]!).getByRole("list", { name: "Sensors" });
    expect(
      within(sensors)
        .getAllByRole("listitem")
        .map((li) => li.textContent),
    ).toEqual(["Secret leak", "Prompt injection", "Loop detector"]);
    expect(cells[5]).toHaveTextContent("12");
    expect(cells[6]).toHaveTextContent("Active");
    expect(cells[7]).toHaveTextContent("model");
    expect(within(cells[7]!).queryByRole("img", { name: "Name locked" })).toBeNull();
  });

  it("M10-T05-G1 rename shows lock icon and persists after refresh", async () => {
    const db = useDb("examples");
    const user = userEvent.setup();
    const view = renderApp("/endpoints");
    const row = await endpointRow("ep_7f3a91");
    await user.click(within(row).getByRole("button", { name: /^Rename/ }));
    const input = within(row).getByRole("textbox", { name: /New name/ });
    await user.clear(input);
    await user.type(input, "  orders › lookup  ");
    await user.click(within(row).getByRole("button", { name: "Save" }));

    expect(await within(row).findByText("Saved, name locked")).toBeInTheDocument();
    expect(within(row).getByTestId("endpoint-name")).toHaveTextContent("orders › lookup");
    expect(within(row).getByRole("img", { name: "Name locked" })).toBeInTheDocument();
    expect(within(row).getAllByRole("cell")[7]).toHaveTextContent("you");
    // Persisted on the server (trimmed, locked, human)…
    expect(db.endpoints[0]).toMatchObject({
      name: "orders › lookup",
      name_locked: true,
      name_source: "human",
    });
    // …and still there after a refresh.
    view.unmount();
    renderApp("/endpoints");
    const again = await endpointRow("ep_7f3a91");
    expect(within(again).getByTestId("endpoint-name")).toHaveTextContent("orders › lookup");
    expect(within(again).getByRole("img", { name: "Name locked" })).toBeInTheDocument();
  });

  it("M10-T05-B1 invalid name (empty) → inline validation error, no request sent", async () => {
    useDb("examples");
    const user = userEvent.setup();
    renderApp("/endpoints");
    const row = await endpointRow("ep_7f3a91");
    const requests = recordRequests();
    await user.click(within(row).getByRole("button", { name: /^Rename/ }));
    const input = within(row).getByRole("textbox", { name: /New name/ });
    await user.clear(input);
    await user.type(input, "   ");
    await user.click(within(row).getByRole("button", { name: "Save" }));
    expect(within(row).getByRole("alert")).toHaveTextContent("Name can't be empty.");
    expect(input).toHaveAttribute("aria-invalid", "true");
    // Enter on the empty field doesn't send either.
    await user.type(input, "{Enter}");
    expect(requests.filter((r) => r.startsWith("PATCH"))).toEqual([]);
    // Too long is caught the same way.
    await user.type(input, "x".repeat(41));
    await user.click(within(row).getByRole("button", { name: "Save" }));
    expect(within(row).getByRole("alert")).toHaveTextContent("40 characters or fewer");
    expect(requests.filter((r) => r.startsWith("PATCH"))).toEqual([]);
    // Escape cancels and keeps the old name.
    await user.type(input, "{Escape}");
    expect(within(row).getByTestId("endpoint-name")).toHaveTextContent(
      "support-agent › search_orders",
    );
  });

  it("M10-T05-B2 server rejects the name (422) → its message inline, name unchanged", async () => {
    useDb("examples");
    server.use(
      http.patch("*/api/endpoints/:id", () =>
        HttpResponse.json(
          { error: "invalid", detail: "name: already used by another endpoint" },
          { status: 422 },
        ),
      ),
    );
    const user = userEvent.setup();
    renderApp("/endpoints");
    const row = await endpointRow("ep_7f3a91");
    await user.click(within(row).getByRole("button", { name: /^Rename/ }));
    const input = within(row).getByRole("textbox", { name: /New name/ });
    await user.clear(input);
    await user.type(input, "dupe{Enter}");
    expect(await within(row).findByRole("alert")).toHaveTextContent(
      "name: already used by another endpoint",
    );
    expect(within(row).queryByRole("img", { name: "Name locked" })).toBeNull();
  });

  it("M10-T05-G2 unfitted endpoints are highlighted with “Scan now (targeted)” → POST /api/scans", async () => {
    const db = useDb("demo");
    const user = userEvent.setup();
    renderApp("/endpoints");
    const row = await endpointRow("ep_8650a4");
    expect(row).toHaveAttribute("data-status", "unfitted");
    expect(row.className).toContain("bg-amber");
    expect(screen.getByRole("note")).toHaveTextContent(
      "1 endpoint was seen at runtime without instrumentation",
    );
    // Only unfitted rows get the action.
    expect(screen.getAllByRole("button", { name: "Scan now (targeted)" })).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: "Scan now (targeted)" }));
    const form = screen.getByRole("form", { name: /Scan for custom-agent › llm/ });
    await user.click(within(form).getByRole("button", { name: "Start scan" }));
    expect(within(form).getByRole("alert")).toHaveTextContent("Enter the local path");
    expect(db.scanRequests).toEqual([]);
    await user.type(within(form).getByRole("textbox"), "/work/custom-agent");
    await user.click(within(form).getByRole("button", { name: "Start scan" }));
    const started = await screen.findByText(/started\./);
    // R6 (M13): the targeted scan names the unfitted endpoint and its repo.
    expect(db.scanRequests).toEqual([
      {
        type: "targeted",
        endpoint_id: "ep_8650a4",
        repo_id: "custom-agent",
        repo_path: "/work/custom-agent",
      },
    ]);
    const link = within(started).getByRole("link", { name: "Watch its progress" });
    expect(link.getAttribute("href")).toMatch(/^\/scans\/sc_\d+$/);
    expect(localStorage.getItem("telltale.repoPath.custom-agent")).toBe("/work/custom-agent");
  });

  it("M10-T05-B3 scanner not installed (501) → clear message", async () => {
    useDb("demo");
    localStorage.setItem("telltale.repoPath.custom-agent", "/work/custom-agent");
    server.use(
      http.post("*/api/scans", () =>
        HttpResponse.json({ error: "scanner_unavailable", detail: "install" }, { status: 501 }),
      ),
    );
    const user = userEvent.setup();
    renderApp("/endpoints");
    await endpointRow("ep_8650a4");
    await user.click(screen.getByRole("button", { name: "Scan now (targeted)" }));
    const form = screen.getByRole("form", { name: /Scan for/ });
    expect(within(form).getByRole("textbox")).toHaveValue("/work/custom-agent");
    await user.click(within(form).getByRole("button", { name: "Start scan" }));
    expect(await within(form).findByRole("alert")).toHaveTextContent(
      "Scanning isn't available: install telltale-scanner in the server.",
    );
  });

  it("M10-T05-G3 status and repo filters", async () => {
    useDb("demo");
    const user = userEvent.setup();
    renderApp("/endpoints");
    await endpointRow("ep_8650a4");
    await user.click(screen.getByRole("button", { name: "Show unfitted only" }));
    await waitFor(() => expect(document.querySelectorAll("tr[data-endpoint-id]")).toHaveLength(1));
    await user.selectOptions(screen.getByRole("combobox", { name: "Status" }), "");
    await user.selectOptions(screen.getByRole("combobox", { name: "Repo" }), "telltale-fixtures");
    await waitFor(() => expect(document.querySelectorAll("tr[data-endpoint-id]")).toHaveLength(11));
  });

  it("M10-T05-B4 no endpoints → empty state pointing at scan / demo", async () => {
    useDb("empty");
    renderApp("/endpoints");
    expect(await screen.findByRole("heading", { name: "No endpoints yet" })).toBeInTheDocument();
  });

  it("M10-T05-U1 validateName matches the API rule", () => {
    expect(validateName("")).toMatch(/empty/);
    expect(validateName("   ")).toMatch(/empty/);
    expect(validateName("a".repeat(40))).toBeNull();
    expect(validateName(` ${"a".repeat(40)} `)).toBeNull();
    expect(validateName("a".repeat(41))).toMatch(/40/);
  });
});
