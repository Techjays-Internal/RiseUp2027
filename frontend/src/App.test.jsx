import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App.jsx";

const ANSWER = {
  run: 7,
  answer: {
    status: "ok",
    location: "Chennai",
    date: "2026-11-20",
    lead_days: 2,
    raw: { tmax_c: 31.7, tmin_c: 22.0, precip_mm: 0.0 },
    corrected: { tmax_c: 31.8, tmin_c: 22.9, precip_mm: 0.0 },
    confidence: "medium",
    reasons: ["tmin: recent and similar-day forecasts ran 0.9 C too cool"],
    evidence: { recent_days: 30, similar_days: ["2024-11-20"] },
    sky: { kind: "dry", label: "Dry" },
    rain_chance: { wet: 2, of: 10, level: "low" },
  },
  guardrail_notes: [],
  totals: { model_calls: 3, tool_calls: 3, input_tokens: 0, output_tokens: 0, wall_ms: 141.6 },
};

const TRACE = [
  { event: "model_call", turn: 1, latency_ms: 2, tool_calls: [{ name: "get_forecast" }] },
  { event: "tool_call", name: "get_forecast", input: { date: "2026-11-20" }, latency_ms: 0.2, is_error: false },
];

function mockApi(routes) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (url, options = {}) => {
    const key = `${options.method || "GET"} ${url}`;
    const [status, body] = routes[key] || [404, { error: `no route ${key}` }];
    return new Response(JSON.stringify(body), { status });
  });
}

const BASE = {
  "GET /api/status": [200, { actuals: { days: 1, latest: new Date().toISOString().slice(0, 10) }, forecasts: { rows: 1, latest_issued: "2026-12-04" }, real_models: false }], // observed up to today, so "fresh" stays fresh
  "GET /api/runs?limit=20": [200, { runs: [] }],
  "GET /api/legend": [
    200,
    {
      legend: [
        { kind: "dry", label: "Dry", rule: "Under 2.5 mm of rain" },
        { kind: "storm", label: "Storm: rain and strong wind", rule: "15.6 mm or more with wind of 40 km/h or more" },
      ],
      source: "Rain bands: India Meteorological Department",
    },
  ],
};

afterEach(() => {
  cleanup();
  window.history.replaceState(null, "", "/");
  vi.restoreAllMocks();
});

describe("App", () => {
  it("asks a question and shows the corrected forecast and its trace", async () => {
    const fetchMock = mockApi({
      ...BASE,
      "POST /api/ask": [200, ANSWER],
      "GET /api/runs/7": [200, { ...ANSWER, error: "", trace: TRACE }],
    });
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Weather on 20 Nov" }));
    fireEvent.click(screen.getByRole("button", { name: "Ask" }));

    expect(await screen.findByRole("heading", { name: /Friday.*20.*November/ })).toBeTruthy();
    expect(screen.getByText("What will the weather be in Chennai on 2026-11-20?", { selector: ".bubble" })).toBeTruthy();
    const facts = screen.getByText("Max").closest("dl");
    expect(facts.textContent).toBe("Max31.8°CMin22.9°CChance of rainLow");
    expect(screen.getByText("Dry", { selector: "figcaption" })).toBeTruthy();
    expect(screen.getByText(/No rain expected/).textContent).toBe(
      "No rain expected. 2 of the 10 most similar past days were wet.",
    );
    expect(screen.getByText(/Forecast said 22.0 °C, \+0.9 °C/)).toBeTruthy();
    expect(await screen.findByText("How it got there (2 steps)")).toBeTruthy();

    const post = fetchMock.mock.calls.find(([, o]) => o?.method === "POST");
    expect(JSON.parse(post[1].body)).toMatchObject({
      question: "What will the weather be in Chennai on 2026-11-20?",
      as_of: "2026-11-18",
      engine: "graph",
      model: "scripted",
    });
  });

  it("says 1 step, not 1 steps", async () => {
    mockApi({
      ...BASE,
      "POST /api/ask": [200, ANSWER],
      "GET /api/runs/7": [200, { ...ANSWER, error: "", trace: TRACE.slice(1) }],
    });
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Weather on 20 Nov" }));
    fireEvent.click(screen.getByRole("button", { name: "Ask" }));
    expect(await screen.findByText("How it got there (1 step)")).toBeTruthy();
  });

  it("explains why Claude can't be picked when it is off", async () => {
    mockApi(BASE);
    render(<App />);
    expect(await screen.findByText(/Claude is off on this server/)).toBeTruthy();
    const sonnet = screen.getByRole("option", { name: /Claude Sonnet through subAPI \(subscription\): off/ });
    expect(sonnet.disabled).toBe(true);
    expect(screen.getByText(/A fixed script that takes the same steps as the AI/)).toBeTruthy();
  });

  it("lets you pick Claude when it is on, and offers no billed model", async () => {
    mockApi({ ...BASE, "GET /api/status": [200, { ...BASE["GET /api/status"][1], real_models: true }] });
    render(<App />);
    const sonnet = await screen.findByRole("option", { name: "Claude Sonnet through subAPI (subscription)" });
    await waitFor(() => expect(sonnet.disabled).toBe(false));
    expect(screen.queryByText(/Claude is off/)).toBeNull();
    expect(screen.queryByRole("option", { name: /billed/i })).toBeNull();
    fireEvent.change(screen.getByLabelText(/Model/), { target: { value: "subapi/claude-sonnet-5-5" } });
    expect(screen.getByText(/Real Claude Sonnet on your subscription/)).toBeTruthy();
  });

  it("shows the legend and the method on the How it works page", async () => {
    mockApi(BASE);
    render(<App />);
    expect(screen.queryByRole("heading", { name: "What the pictures mean" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "How it works" }));
    expect(screen.getByRole("heading", { name: "How Mazhai works" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "How it works" }).getAttribute("aria-current")).toBe("page");
    expect(await screen.findByRole("heading", { name: "What the pictures mean" })).toBeTruthy();
    expect(screen.getByText("Storm: rain and strong wind")).toBeTruthy();
    expect(screen.getByText(/Rain bands: India Meteorological Department/)).toBeTruthy();
  });

  it("opens the Usage page from the rail and by its link", async () => {
    mockApi({ ...BASE, "GET /api/usage/summary?period=month": [200, { period: "month", rows: [] }] });
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Usage" }));
    expect(await screen.findByText(/No model calls/)).toBeTruthy();
    cleanup();
    render(<App />); // the link, #usage, opens it too
    expect(screen.getByRole("heading", { name: "Model usage" })).toBeTruthy();
  });

  it("shows a refusal with its reason", async () => {
    mockApi({
      ...BASE,
      "POST /api/ask": [200, { run: 8, answer: { status: "unsupported", reason: "only Chennai is covered" }, guardrail_notes: [], totals: {} }],
      "GET /api/runs/8": [200, { run: 8, error: "", answer: { status: "unsupported", reason: "only Chennai is covered" }, trace: [] }],
    });
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "another city" }));
    fireEvent.click(screen.getByRole("button", { name: "Ask" }));
    expect(await screen.findByText("only Chennai is covered")).toBeTruthy();
  });

  it("keeps the data status in Settings, and under the box when the observed weather is old", async () => {
    mockApi(BASE);
    render(<App />);
    const fresh = await screen.findByText(/Observed weather up to/);
    expect(fresh.closest("details.settings")).toBeTruthy();
    cleanup();
    const old = { ...BASE["GET /api/status"][1], actuals: { days: 1, latest: "2026-01-01" } };
    mockApi({ ...BASE, "GET /api/status": [200, old] });
    render(<App />);
    const stale = await screen.findByText(/Run python manage.py daily_sync/);
    expect(stale.closest("details.settings")).toBeNull();
    expect(screen.getByText(/Weather data from/)).toBeTruthy();
  });

  it("shows the server's error text and keeps real models off when switched off", async () => {
    mockApi({ ...BASE, "POST /api/ask": [503, { error: "the database is not available" }] });
    render(<App />);
    await waitFor(() => expect(screen.getByText(/Observed weather up to/)).toBeTruthy());
    expect(screen.getByRole("option", { name: /Claude Sonnet/ }).disabled).toBe(true);
    fireEvent.change(screen.getByLabelText(/Ask Mazhai about Chennai/), { target: { value: "Rain tomorrow?" } });
    fireEvent.click(screen.getByRole("button", { name: "Ask" }));
    expect((await screen.findByRole("alert")).textContent).toBe("the database is not available");
  });

  it("shows the answer taking shape while Mazhai works, then the answer", async () => {
    let push;
    const stream = new ReadableStream({ start: (c) => { push = c; } });
    const line = (o) => push.enqueue(new TextEncoder().encode(`${JSON.stringify(o)}
`));
    const routes = { ...BASE, "GET /api/status": [200, { ...BASE["GET /api/status"][1], real_models: true }], "GET /api/runs/7": [200, { ...ANSWER, error: "", trace: TRACE }] };
    vi.spyOn(globalThis, "fetch").mockImplementation(async (url, options = {}) => {
      const key = `${options.method || "GET"} ${url}`;
      if (key === "POST /api/ask") {
        expect(JSON.parse(options.body).stream).toBe(true);
        return new Response(stream, { status: 200, headers: { "Content-Type": "application/x-ndjson" } });
      }
      const [status, body] = routes[key] || [404, { error: `no route ${key}` }];
      return new Response(JSON.stringify(body), { status });
    });
    render(<App />);
    const sonnet = await screen.findByRole("option", { name: "Claude Sonnet through subAPI (subscription)" });
    await waitFor(() => expect(sonnet.disabled).toBe(false));
    fireEvent.change(screen.getByLabelText(/Model/), { target: { value: "subapi/claude-sonnet-5-5" } });
    fireEvent.click(screen.getByRole("button", { name: "Weather on 20 Nov" }));
    fireEvent.click(screen.getByRole("button", { name: "Ask" }));

    expect(await screen.findByRole("heading", { name: "Your forecast" })).toBeTruthy();
    expect(screen.getByRole("status").textContent).toBe("Mazhai is reading the question");
    expect(screen.getByText(/s so far\. Mazhai usually answers in 30 to 60 s\./)).toBeTruthy();
    expect(screen.getAllByText("Forecast not read yet")).toHaveLength(3);

    line({ type: "start" });
    line({ type: "step", event: "model_call", turn: 1, latency_ms: 12000, tool_calls: [{ name: "get_forecast" }] });
    await waitFor(() => expect(screen.getByRole("status").textContent).toBe("Mazhai is reading the forecast"));

    line({
      type: "step",
      event: "tool_call",
      t_ms: 12300,
      name: "get_forecast",
      input: { date: "2026-11-20" },
      latency_ms: 0.2,
      is_error: false,
      result: { date: "2026-11-20", lead_days: 2, forecast: { tmax_c: 30.1, tmin_c: 24, precip_mm: 3.2 } },
    });
    await waitFor(() => expect(screen.getByRole("status").textContent).toBe("Mazhai is weighing what it found"));
    expect(screen.getByRole("heading", { name: /20 November/ })).toBeTruthy();
    expect(screen.getByText(/Chennai, 2 days ahead\./)).toBeTruthy();
    expect(screen.getByRole("group", { name: "Highest temperature: forecast 30.1 °C, corrected value not decided yet" })).toBeTruthy();
    expect(screen.getByText("30.1 °C")).toBeTruthy();
    expect(screen.getByText("Read the forecast for Friday, 20 November")).toBeTruthy();
    expect(screen.getByText("12 s")).toBeTruthy();

    line({ type: "step", event: "tool_call", t_ms: 22000, name: "get_past_errors", input: {}, latency_ms: 1, is_error: true, result: { error: "no rows" } });
    expect(await screen.findByText("Could not check recent forecasts")).toBeTruthy();

    line({ type: "done", status: 200, body: ANSWER });
    push.close();
    expect(await screen.findByText(/medium confidence/i)).toBeTruthy();
    expect(screen.queryByText("Gathered so far")).toBeNull();
  });

  it("shows a streamed failure as an error", async () => {
    const body = `${JSON.stringify({ type: "start" })}
${JSON.stringify({ type: "done", status: 502, body: { error: "subAPI did not answer" } })}
`;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (url, options = {}) => {
      const key = `${options.method || "GET"} ${url}`;
      if (key === "POST /api/ask") return new Response(body, { status: 200, headers: { "Content-Type": "application/x-ndjson" } });
      const [status, b] = BASE[key] || [404, { error: `no route ${key}` }];
      return new Response(JSON.stringify(b), { status });
    });
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Weather on 20 Nov" }));
    fireEvent.click(screen.getByRole("button", { name: "Ask" }));
    expect((await screen.findByRole("alert")).textContent).toBe("subAPI did not answer");
  });

  it("explains what is missing when asked with no question, and sends nothing", async () => {
    const fetchMock = mockApi(BASE);
    render(<App />);
    const box = screen.getByLabelText(/Ask Mazhai about Chennai/);
    fireEvent.click(screen.getByRole("button", { name: "Ask" }));

    expect(screen.getByRole("alert").textContent).toBe("Type a question first.");
    expect(box.getAttribute("aria-invalid")).toBe("true");
    expect(document.activeElement).toBe(box);
    expect(fetchMock.mock.calls.some(([, o]) => o?.method === "POST")).toBe(false);

    fireEvent.click(screen.getByRole("button", { name: "Rain this weekend?" }));
    expect(screen.queryByRole("alert")).toBeNull();
    expect(box.getAttribute("aria-invalid")).toBe("false");
  });

  it("says when an example asks as of another day, and goes back to today", async () => {
    mockApi(BASE);
    render(<App />);
    expect(screen.queryByText(/Asking as if today were/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Rain this weekend?" }));
    expect(screen.getByText(/Asking as if today were Wednesday, 18 November/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Ask as of today" }));
    expect(screen.queryByText(/Asking as if today were/)).toBeNull();
  });

  it("shows the rain amount and chance when rain is likely", async () => {
    const wet = {
      ...ANSWER,
      answer: { ...ANSWER.answer, corrected: { tmax_c: 29, tmin_c: 24, precip_mm: 12.4 }, rain_chance: { wet: 7, of: 10, level: "high" } },
    };
    mockApi({ ...BASE, "POST /api/ask": [200, wet], "GET /api/runs/7": [200, { ...wet, error: "", trace: [] }] });
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Weather on 20 Nov" }));
    fireEvent.click(screen.getByRole("button", { name: "Ask" }));
    expect((await screen.findByText(/About 12.4 mm of rain/)).textContent).toBe(
      "About 12.4 mm of rain. 7 of the 10 most similar past days were wet.",
    );
    expect(screen.getByText("High", { selector: "dd" })).toBeTruthy();
  });

  it("shows one row per day for a question about several days, and the days not forecast", async () => {
    const day = (date, lead, tmax, mm, sky, level) => ({
      date,
      lead_days: lead,
      raw: { tmax_c: tmax, tmin_c: 24, precip_mm: mm },
      corrected: { tmax_c: tmax, tmin_c: 24.2, precip_mm: mm },
      confidence: "medium",
      reasons: [`reason for ${date}`],
      sky,
      rain_chance: { wet: 1, of: 10, level },
    });
    const week = {
      ...ANSWER,
      answer: {
        status: "ok",
        location: "Chennai",
        days: [
          day("2026-12-06", 1, 29.4, 0, { kind: "dry", label: "Dry" }, "low"),
          day("2026-12-07", 2, 29.1, 11.2, { kind: "light", label: "Light rain" }, "high"),
        ],
        skipped: [{ date: "2026-12-08", reason: "no forecast for 2026-12-08 issued on 2026-12-05 is stored" }],
      },
    };
    mockApi({ ...BASE, "POST /api/ask": [200, week], "GET /api/runs/7": [200, { ...week, error: "", trace: [] }] });
    render(<App />);
    fireEvent.change(screen.getByLabelText(/Ask Mazhai about Chennai/), { target: { value: "this week" } });
    fireEvent.click(screen.getByRole("button", { name: "Ask" }));
    const table = await screen.findByRole("table");
    const rows = table.querySelectorAll("tbody tr");
    expect(rows).toHaveLength(2);
    expect(rows[0].textContent).toBe("Sun 6 DecDry29.4°24.2°LowNone");
    expect(rows[1].textContent).toBe("Mon 7 DecLight rain29.1°24.2°High11.2 mm");
    expect(screen.getByRole("heading", { name: "6 Dec to 7 Dec" })).toBeTruthy();
    expect(screen.getByText("Tue 8 Dec").parentElement.textContent).toBe("Tue 8 Dec: not forecast yet");
    expect(screen.getByText("reason for 2026-12-07")).toBeTruthy();
  });

  it("says when the offline script answered because Claude failed", async () => {
    const backup = { ...ANSWER, fallback: { from: "subapi/claude-sonnet-5-5", reason: "subAPI did not answer", failed_run: 6 } };
    mockApi({ ...BASE, "POST /api/ask": [200, backup], "GET /api/runs/7": [200, { ...backup, error: "", trace: [] }] });
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Weather on 20 Nov" }));
    fireEvent.click(screen.getByRole("button", { name: "Ask" }));
    expect(await screen.findByText("Claude could not answer (subAPI did not answer), so the offline script answered instead.")).toBeTruthy();
  });

  it("keeps each question and reply in the chat, and starts over with New chat", async () => {
    mockApi({ ...BASE, "POST /api/ask": [200, ANSWER], "GET /api/runs/7": [200, { ...ANSWER, error: "", trace: [] }] });
    render(<App />);
    const box = screen.getByLabelText(/Ask Mazhai about Chennai/);
    fireEvent.change(box, { target: { value: "Rain tomorrow?" } });
    fireEvent.click(screen.getByRole("button", { name: "Ask" }));
    expect(box.value).toBe("");
    await screen.findByText("Max");
    fireEvent.change(box, { target: { value: "And the day after?" } });
    fireEvent.click(screen.getByRole("button", { name: "Ask" }));
    await waitFor(() => expect(screen.getAllByText("Max")).toHaveLength(2));
    expect(screen.getByText("Rain tomorrow?", { selector: ".bubble" })).toBeTruthy();
    expect(screen.getByText("And the day after?", { selector: ".bubble" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "New chat" }));
    expect(screen.queryByText("Max")).toBeNull();
    expect(screen.getByRole("button", { name: "Weather on 20 Nov" })).toBeTruthy();
  });

  it("opens earlier chats from the history icon and loads older ones", async () => {
    const row = (id) => ({ run: id, question: `Question ${id}`, status: "ok", date: "2026-11-20", model: "scripted", sky: "dry", corrected: {} });
    const fetchMock = mockApi({
      ...BASE,
      "GET /api/runs?limit=20": [200, { runs: [row(30), row(29)], more: true }],
      "GET /api/runs?limit=20&before=29": [200, { runs: [row(28)], more: false }],
      "GET /api/runs/30": [200, { ...ANSWER, run: 30, question: "Question 30", error: "", trace: [] }],
    });
    render(<App />);
    const icon = screen.getByRole("button", { name: "History" });
    expect(icon.getAttribute("aria-pressed")).toBe("false");
    fireEvent.click(icon);
    expect(icon.getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByRole("heading", { name: "Earlier chats" })).toBeTruthy();
    expect(await screen.findByText("Question 29")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Load older chats" }));
    expect(await screen.findByText("Question 28")).toBeTruthy();
    expect(screen.getByText("That is every saved chat.")).toBeTruthy();
    expect(fetchMock.mock.calls.some(([url]) => url === "/api/runs?limit=20&before=29")).toBe(true);

    fireEvent.click(screen.getByText("Question 30"));
    expect(await screen.findByText("Question 30", { selector: ".bubble" })).toBeTruthy();
    expect(screen.getByText("Max")).toBeTruthy();
  });
});
