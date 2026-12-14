// M10-T07: the production dashboard against the REAL Telltale server with the fixtures loaded
// (started by scripts/e2e.mjs). Expected values come from the same server's REST API, so the
// tests check the UI shows what the server says, not hand-copied numbers.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

test.describe.configure({ mode: "serial" });

const SCREENS = process.env.TELLTALE_E2E_SCREENS;
const FIXTURES = fileURLToPath(new URL("../../../fixtures/otlp", import.meta.url));
const RENAMED = "coder › bash runner";

let errors: string[] = [];

test.beforeEach(async ({ page }) => {
  errors = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(`console: ${msg.text()}`);
  });
  page.on("pageerror", (err) => errors.push(`pageerror: ${err.message}`));
});

test.afterEach(() => {
  expect(errors, "no console errors").toEqual([]);
});

async function shot(page: Page, name: string) {
  if (!SCREENS) return;
  await page.waitForTimeout(150); // let lazy charts paint
  await page.screenshot({ path: join(SCREENS, `M10-${name}.png`), fullPage: true });
}

async function api<T>(request: APIRequestContext, path: string): Promise<T> {
  const res = await request.get(path);
  expect(res.ok(), `GET ${path}`).toBeTruthy();
  return (await res.json()) as T;
}

interface Finding {
  finding_id: string;
  label: string;
  session_id: string;
  severity: string;
  verdict?: string | null;
  title?: string | null;
}
interface SpanNode {
  span_id: string;
  payload_hash?: string | null;
  event_type: string;
  children: SpanNode[];
}

const fmt = (n: number) => n.toLocaleString("en-US");

function flatten(nodes: SpanNode[], out: SpanNode[] = []): SpanNode[] {
  for (const n of nodes) {
    out.push(n);
    flatten(n.children, out);
  }
  return out;
}

/** The secret-leak fixture as a brand-new session (fresh trace/span ids), for a live alert. */
function freshSecretLeak(): string {
  let text = readFileSync(join(FIXTURES, "secret_leak.json"), "utf8");
  text = text.replace(/"(traceId|spanId|parentSpanId)": "([0-9a-f]+)"/g, (_m, key, id: string) => {
    const flipped = id.replace(/^./, (c) => ((parseInt(c, 16) + 7) % 16).toString(16));
    return `"${key}": "${flipped}"`;
  });
  return text.replaceAll('"t-demo"', '"t-live-e2e"');
}

test("M10-T07-G1a overview shows the server's real numbers and a live stream", async ({
  page,
  request,
}) => {
  const ov = await api<{ events_captured: number; needs_review: number }>(request, "/api/overview");
  await page.goto("/");
  await expect(page.getByTestId("attention-line")).toContainText(
    `${fmt(ov.events_captured)} events`,
  );
  await expect(page.getByTestId("attention-line")).toContainText(
    `${fmt(ov.needs_review)} need review`,
  );
  await expect(page.getByRole("table", { name: "Findings by sensor" })).toBeAttached();
  await expect(page.getByRole("status", { name: "Live updates: Live" })).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
  // The chart is a lazily loaded chunk (M10-Q5): it must still arrive and draw its bars.
  await expect(page.locator(".recharts-bar-rectangle").first()).toBeVisible();
  await shot(page, "overview");
});

test("M10-T07-G1b findings are ranked like the API, and a new finding arrives live", async ({
  page,
  request,
}) => {
  const list = await api<{ items: Finding[] }>(request, "/api/findings?limit=50");
  await page.goto("/findings");
  const rows = page.getByRole("table", { name: "Findings, ranked" }).locator("tbody tr");
  await expect(rows).toHaveCount(list.items.length);
  expect(
    await rows.evaluateAll((trs) => trs.map((tr) => tr.getAttribute("data-finding-id"))),
  ).toEqual(list.items.map((f) => f.finding_id));
  await expect(page.getByRole("status", { name: "Live updates: Live" })).toBeVisible();

  // D-14: an agent call lands → the finding shows up without a reload, highlighted.
  const res = await request.post("/ingest/otlp", {
    data: freshSecretLeak(),
    headers: { "content-type": "application/json" },
  });
  expect(res.ok()).toBeTruthy();
  const fresh = page.locator('tbody tr[data-fresh="true"]');
  await expect(fresh).toHaveCount(1, { timeout: 10_000 });
  await expect(fresh).toContainText("t-live-e2e");
  await expect(fresh.getByText("new", { exact: true })).toBeVisible();
  await shot(page, "findings");
});

test("M10-T07-G1c finding detail explains what, why, where, what to do with the evidence highlighted", async ({
  page,
  request,
}) => {
  const list = await api<{ items: Finding[] }>(request, "/api/findings?limit=100");
  const f = list.items.find(
    (x) => x.label === "secret.aws_access_key" && x.session_id === "t-demo",
  )!;
  expect(f).toBeTruthy();
  await page.goto(`/findings/${f.finding_id}`);
  const explanation = page.getByRole("region", { name: "Explanation" });
  for (const label of ["What happened", "Why it's risky", "Where", "What to do"]) {
    const dd = explanation.locator("dt", { hasText: label }).locator("xpath=following-sibling::dd");
    await expect(dd).not.toBeEmpty();
  }
  const mark = page
    .getByTestId(/^payload-/)
    .locator("mark")
    .first();
  await expect(mark).toContainText("[SECRET:aws_access_key:");
  await shot(page, "finding-detail");
});

test("M10-T07-G1d verdict is saved on the server and survives a reload", async ({
  page,
  request,
}) => {
  const list = await api<{ items: Finding[] }>(request, "/api/findings?limit=100");
  const f = list.items.find(
    (x) => x.label === "secret.aws_access_key" && x.session_id === "t-demo",
  )!;
  await page.goto(`/findings/${f.finding_id}`);
  await page.getByRole("button", { name: "Confirm" }).click();
  await expect(page.getByText("Marked Confirmed")).toBeVisible();
  const after = await api<Finding>(request, `/api/findings/${f.finding_id}`);
  expect(after.verdict).toBe("confirmed");
  await page.reload();
  await expect(page.getByText("Marked Confirmed")).toBeVisible();
  await page.goto("/findings");
  await expect(
    page.locator(`tr[data-finding-id="${f.finding_id}"]`).getByTestId("state"),
  ).toHaveText(/Confirmed/);
});

test("M10-T07-G1e rename locks the name and persists after refresh; unfitted endpoint offers a targeted scan", async ({
  page,
  request,
}) => {
  await page.goto("/endpoints");
  const row = page.locator('tr[data-endpoint-id="ep_2b3389"]');
  await expect(row.getByTestId("endpoint-name")).toHaveText("coder › shell");
  await row.getByRole("button", { name: /^Rename/ }).click();
  const input = row.getByRole("textbox", { name: /New name/ });
  await input.fill("");
  await row.getByRole("button", { name: "Save" }).click();
  await expect(row.getByRole("alert")).toHaveText("Name can't be empty.");
  await input.fill(RENAMED);
  await input.press("Enter");
  await expect(row.getByText("Saved, name locked")).toBeVisible();
  await expect(row.getByRole("img", { name: "Name locked" })).toBeVisible();

  await page.reload();
  const again = page.locator('tr[data-endpoint-id="ep_2b3389"]');
  await expect(again.getByTestId("endpoint-name")).toHaveText(RENAMED);
  await expect(again.getByRole("img", { name: "Name locked" })).toBeVisible();
  const eps = await api<{ endpoint_id: string; name: string; name_locked: boolean }[]>(
    request,
    "/api/endpoints",
  );
  expect(eps.find((e) => e.endpoint_id === "ep_2b3389")).toMatchObject({
    name: RENAMED,
    name_locked: true,
  });

  const unfitted = page.locator('tr[data-endpoint-id="ep_8650a4"]');
  await expect(unfitted).toHaveAttribute("data-status", "unfitted");
  await expect(
    page
      .locator('tr[data-scan-row="ep_8650a4"]')
      .getByRole("button", { name: "Scan now (targeted)" }),
  ).toHaveCount(1);
  // M13 R7: unfitted pipes seen at runtime (`uf_…`) are listed too, each with a targeted scan;
  // active endpoints never offer one.
  const runtimeRows = page.locator('tr[data-endpoint-id^="uf_"]');
  const nRuntime = eps.filter((e) => e.endpoint_id.startsWith("uf_")).length;
  expect(nRuntime).toBeGreaterThan(0);
  await expect(runtimeRows).toHaveCount(nRuntime);
  await expect(page.getByRole("button", { name: "Scan now (targeted)" })).toHaveCount(1 + nRuntime);
  await expect(page.locator('tr[data-scan-row="ep_2b3389"]')).toHaveCount(0);
  await expect(page.locator('tr[data-scan-row^="uf_"]')).toHaveCount(nRuntime);
  await shot(page, "endpoints");
});

test("M10-T07-G1f sessions: list → call tree → redacted payload on click", async ({
  page,
  request,
}) => {
  const sessions = await api<{ total: number }>(request, "/api/sessions?limit=500");
  await page.goto("/sessions");
  await expect(page.getByRole("table", { name: "Sessions" }).locator("tbody tr")).toHaveCount(
    sessions.total,
  );
  await shot(page, "sessions");

  const tree = await api<{ roots: SpanNode[] }>(request, "/api/sessions/t-research/spans");
  const spans = flatten(tree.roots);
  await page.getByRole("link", { name: "t-research", exact: true }).click();
  const items = page.getByRole("tree", { name: "Calls in order" }).getByRole("treeitem");
  await expect(items).toHaveCount(spans.length);
  expect(await items.evaluateAll((els) => els.map((e) => e.getAttribute("data-span-id")))).toEqual(
    spans.map((s) => s.span_id),
  );
  const withPayload = spans.find((s) => s.payload_hash && s.event_type === "network")!;
  const payload = await api<{ input_redacted: string | null; output_redacted: string | null }>(
    request,
    `/api/spans/${withPayload.span_id}/payload`,
  );
  await page.locator(`[role="treeitem"][data-span-id="${withPayload.span_id}"]`).click();
  const shown = payload.output_redacted ? "span-payload-output" : "span-payload-input";
  await expect(page.getByTestId(shown)).toHaveText(
    (payload.output_redacted ?? payload.input_redacted)!,
  );
  await shot(page, "session-detail");
});

test("M10-T07-G1g drill-down: finding → span → payload", async ({ page, request }) => {
  const list = await api<{ items: Finding[] }>(request, "/api/findings?limit=100");
  const inj = list.items.find((x) => x.label === "injection")!;
  await page.goto(`/findings/${inj.finding_id}`);
  const spanLink = page.getByRole("link", { name: /^span / }).first();
  const spanId = (await spanLink.textContent())!.replace("span ", "").trim();
  await spanLink.click();
  await expect(page).toHaveURL(new RegExp(`/sessions/${inj.session_id}\\?span=${spanId}`));
  await expect(page.locator(`[role="treeitem"][data-span-id="${spanId}"]`)).toHaveAttribute(
    "aria-selected",
    "true",
  );
  const panel = page.getByRole("complementary", { name: "Selected call" });
  await expect(panel.getByRole("region", { name: "Findings on this call" })).toBeVisible();
  await expect(panel.getByTestId(/^span-payload-/).first()).not.toBeEmpty();
});

test("M10-T07-G1h scans: timeline by commit, patch diff, needs_human reason", async ({ page }) => {
  await page.goto("/scans");
  const timeline = page.getByRole("list", { name: "Scan history by commit" });
  await expect(timeline.getByRole("heading", { level: 2 })).toHaveText([/b71e04d/, /a3f9c2e/]);
  await expect(
    timeline.locator('[data-scan-id="sc_e2e_full"]').getByTestId("coverage"),
  ).toContainText("0%");
  await expect(
    timeline.locator('[data-scan-id="sc_e2e_full"]').getByTestId("coverage"),
  ).toContainText("92%");
  await shot(page, "scans");

  await timeline.getByRole("link", { name: /scan sc_e2e_full/ }).click();
  const diff = page.getByRole("table", { name: "Diff of agent/coder.py" });
  await expect(diff.locator('tr[data-kind="add"]')).toHaveCount(4);
  await expect(diff.locator('tr[data-kind="del"]')).toHaveCount(1);
  await expect(diff).toContainText('@telltale.capture(endpoint="ep_2b3389")');
  await expect(page.locator("details[data-agent]")).toHaveCount(8);
  await shot(page, "scan-detail");

  await page.goto("/scans/sc_e2e_diff");
  const alert = page.getByRole("alert", { name: "Needs a human" });
  await expect(alert.getByTestId("failing-check")).toHaveText("Target tests: 11/12 passed");
  await expect(alert.getByTestId("needs-human-reason")).toContainText("test_total failed");
  await expect(
    page.getByRole("navigation", { name: "Scan progress" }).locator('li[data-node="verify"]'),
  ).toHaveAttribute("data-status", "failed");
  await shot(page, "scan-needs-human");
});

test("M10-T07-G1i tokens by session, endpoint and model (renamed endpoint label shows)", async ({
  page,
  request,
}) => {
  const bySession = await api<{ key: string }[]>(request, "/api/tokens?group_by=session");
  await page.goto("/tokens");
  const table = page.getByRole("table", { name: /Tokens and cost by/ });
  await expect(table.locator("tbody tr")).toHaveCount(bySession.length);
  await expect(page.locator(".recharts-bar-rectangle").first()).toBeVisible();
  await shot(page, "tokens");
  await page.getByRole("button", { name: "By endpoint" }).click();
  await expect(table.locator('tr[data-key="ep_2b3389"]')).toContainText(RENAMED);
  const byModel = await api<{ key: string; input_tokens: number }[]>(
    request,
    "/api/tokens?group_by=model",
  );
  await page.getByRole("button", { name: "By model" }).click();
  await expect(table.locator("tbody tr")).toHaveCount(byModel.length);
  const top = byModel[0]!;
  await expect(table.locator(`tr[data-key="${top.key}"]`)).toContainText(fmt(top.input_tokens));
});

test("M10-T07-B1 production build has no console errors on any page", async ({ page, request }) => {
  const list = await api<{ items: Finding[] }>(request, "/api/findings?limit=5");
  await page.goto("/");
  // Served from the production build (hashed assets), not the Vite dev server.
  await expect(page.locator('script[src^="/assets/"]')).toHaveCount(1);
  await expect(page.locator('script[src*="@vite"]')).toHaveCount(0);
  const nav = page.getByRole("navigation", { name: "Main" });
  for (const label of [
    "Overview",
    "Findings",
    "Sessions",
    "Endpoints",
    "Scans",
    "Tokens",
    "Demo",
  ]) {
    await nav.getByRole("link", { name: label }).click();
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  }
  // Deep links load directly (SPA fallback) without errors.
  for (const path of [
    `/findings/${list.items[0]!.finding_id}`,
    "/sessions/t-loop",
    "/scans/sc_e2e_full",
    "/tokens?by=model",
  ]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  }
  await expect(page.getByRole("alert")).toHaveCount(0);
});
