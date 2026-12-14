import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import {
  chatResponse,
  ev,
  healthResponse,
  jsonResponse,
  mockFetch,
  renderWithQuery,
  requests,
  sessionCreated,
  stubScreen,
} from "../../test/utils";
import { ChatPage } from "./ChatPage";

type Routes = Parameters<typeof mockFetch>[0];

const input = () => screen.getByRole("textbox", { name: "Message" });
const panel = () => screen.getByRole("complementary", { name: "Agent run" });

/** A working API: health, session creation, one chat reply, an empty trace. Override per test. */
const api = (overrides: Routes = {}) =>
  mockFetch({
    "GET /api/health": () => jsonResponse(healthResponse()),
    "POST /api/sessions": () => jsonResponse(sessionCreated()),
    "POST /api/chat": () => jsonResponse(chatResponse()),
    "GET /api/traces/run-1": () => jsonResponse({ run_id: "run-1", events: [] }),
    ...overrides,
  });

const calledRoutes = (fetchMock: ReturnType<typeof mockFetch>) =>
  fetchMock.mock.calls.map(([url, init]) => `${init?.method ?? "GET"} ${String(url)}`);

describe("ChatPage", () => {
  it("shows scenario cards that fill the composer", async () => {
    api();
    renderWithQuery(<ChatPage />);
    expect(screen.getByRole("heading", { name: /Get your order problem resolved/ })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Defective item/ }));
    expect(input()).toHaveValue(
      "My headphones from order A1001 stopped working. emily.carter@example.com, phone 4471.",
    );
  });

  it("offers the disputed delivery scenario", async () => {
    api();
    renderWithQuery(<ChatPage />);
    const card = screen.getByRole("button", { name: /Parcel never arrived \(disputed\)/ });
    expect(card).toHaveTextContent("Evidence checked, then reshipped, refunded or reviewed");
    await userEvent.click(card);
    expect(input()).toHaveValue(
      "My desk lamp from order A1020 is marked delivered but it never arrived. david.reynolds@example.com, phone 8816.",
    );
  });

  it("sends a message, shows the reply with turn stats, and advances the stepper", async () => {
    const fetchMock = api();
    renderWithQuery(<ChatPage />);

    await userEvent.type(input(), "Hi, my order A1001 broke{Enter}");

    expect(await screen.findByText("Thanks, you're verified.")).toBeInTheDocument();
    expect(screen.getByText("Hi, my order A1001 broke")).toBeInTheDocument();
    expect(screen.getByText("3 model calls")).toBeInTheDocument();
    expect(screen.getByText("11,000 tokens")).toBeInTheDocument();
    expect(screen.getAllByRole("listitem").map((li) => li.getAttribute("data-state"))).toEqual([
      "done",
      "current",
      "todo",
    ]);
    expect(requests(fetchMock, "POST /api/chat")).toEqual([{ session_id: "sess-1", message: "Hi, my order A1001 broke" }]);
    expect(input()).toHaveValue("");
  });

  it("creates the session before the first chat call and uses its id", async () => {
    const fetchMock = api();
    renderWithQuery(<ChatPage />);
    await userEvent.type(input(), "hello{Enter}");
    await screen.findByText("Thanks, you're verified.");

    const order = calledRoutes(fetchMock);
    expect(order.indexOf("POST /api/sessions")).toBeGreaterThanOrEqual(0);
    expect(order.indexOf("POST /api/sessions")).toBeLessThan(order.indexOf("POST /api/chat"));
    expect(requests(fetchMock, "POST /api/chat")[0].session_id).toBe("sess-1");
    expect(requests(fetchMock, "GET /api/traces/run-1").length).toBeGreaterThan(0);
  });

  it("keeps the same session for the next turn", async () => {
    const fetchMock = api();
    renderWithQuery(<ChatPage />);
    await userEvent.type(input(), "first{Enter}");
    await screen.findByText("Thanks, you're verified.");
    await userEvent.type(input(), "yes{Enter}");
    await waitFor(() => expect(requests(fetchMock, "POST /api/chat")).toHaveLength(2));
    expect(requests(fetchMock, "POST /api/chat")[1]).toEqual({ session_id: "sess-1", message: "yes" });
    expect(requests(fetchMock, "POST /api/sessions")).toHaveLength(1);
  });

  it("Shift+Enter adds a new line instead of sending", async () => {
    const fetchMock = api();
    renderWithQuery(<ChatPage />);
    await userEvent.type(input(), "line one{Shift>}{Enter}{/Shift}line two");
    expect(input()).toHaveValue("line one\nline two");
    expect(calledRoutes(fetchMock).filter((r) => r.startsWith("POST"))).toEqual([]);
  });

  it("does not send blank messages", async () => {
    const fetchMock = api();
    renderWithQuery(<ChatPage />);
    await userEvent.type(input(), "   {Enter}");
    expect(calledRoutes(fetchMock).filter((r) => r.startsWith("POST"))).toEqual([]);
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
  });

  it("shows an error bubble when the API fails", async () => {
    api({ "POST /api/chat": () => jsonResponse({ detail: "boom" }, 500) });
    renderWithQuery(<ChatPage />);
    await userEvent.type(input(), "hello{Enter}");
    expect(await screen.findByText("500: boom")).toBeInTheDocument();
  });

  it("shows an error bubble when the session can't be created", async () => {
    const fetchMock = api({ "POST /api/sessions": () => jsonResponse({ detail: "no sessions" }, 500) });
    renderWithQuery(<ChatPage />);
    await userEvent.type(input(), "hello{Enter}");
    expect(await screen.findByText("500: no sessions")).toBeInTheDocument();
    expect(requests(fetchMock, "POST /api/chat")).toEqual([]);
  });

  it("New chat clears the conversation, the stage and the run, and the next message starts a new session", async () => {
    let n = 0;
    const fetchMock = api({
      "POST /api/sessions": () => jsonResponse(sessionCreated(++n === 1 ? {} : { session_id: "sess-2", run_id: "run-2" })),
      "POST /api/chat": (_url, init) => {
        const id = JSON.parse(String(init?.body)).session_id;
        return jsonResponse(chatResponse({ session_id: id, run_id: id.replace("sess", "run") }));
      },
      "GET /api/traces/run-2": () => jsonResponse({ run_id: "run-2", events: [] }),
    });
    renderWithQuery(<ChatPage />);
    await userEvent.type(input(), "hello{Enter}");
    await screen.findByText("Thanks, you're verified.");
    expect(within(panel()).getByText("traces/run-1.jsonl")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /New chat/ }));
    expect(screen.queryByText("Thanks, you're verified.")).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /Get your order problem resolved/ })).toBeInTheDocument();
    expect(within(panel()).getByText("Nothing has run yet")).toBeInTheDocument();

    await userEvent.type(input(), "again{Enter}");
    await screen.findByText("Thanks, you're verified.");
    expect(requests(fetchMock, "POST /api/chat")[1]).toEqual({ session_id: "sess-2", message: "again" });
    expect(within(panel()).getByText("traces/run-2.jsonl")).toBeInTheDocument();
  });

  describe("agent run panel (wide screen)", () => {
    it("is on the page before the first message, explains itself and does not fetch a trace", async () => {
      const fetchMock = api();
      renderWithQuery(<ChatPage />);
      expect(within(panel()).getByText("Nothing has run yet")).toBeInTheDocument();
      expect(within(panel()).getByText(/every model call and tool call the agent makes will appear here/)).toBeInTheDocument();
      expect(within(panel()).getByText("Idle")).toBeInTheDocument();
      expect(await within(panel()).findByText("case")).toBeInTheDocument(); // agent mode, from health
      expect(within(panel()).getByText("claude")).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: /Trace/ })).not.toBeInTheDocument();
      expect(calledRoutes(fetchMock).filter((r) => r.includes("/api/traces"))).toEqual([]);
    });

    it(
      "polls the trace while a turn is running, shows the step in progress, then stops",
      async () => {
        let finishChat: (r: Response) => void = () => {};
        let polls = 0;
        const fetchMock = api({
          "POST /api/chat": () => new Promise<Response>((resolve) => (finishChat = resolve)),
          "GET /api/traces/run-1": () => {
            const events = [ev(1, "run_start"), ev(2, "user_message", { text: "hello" })];
            if (++polls > 1) {
              events.push(ev(3, "model_call", { step: 1, latency_ms: 4000, input_tokens: 3000, output_tokens: 100, tool_calls: [] }));
            }
            return jsonResponse({ run_id: "run-1", events });
          },
        });
        const traceCalls = () => requests(fetchMock, "GET /api/traces/run-1").length;
        renderWithQuery(<ChatPage />);
        await userEvent.type(input(), "hello{Enter}");

        // The reply has not arrived, yet the run is already on screen and keeps updating.
        expect(await within(panel()).findByText("Running")).toBeInTheDocument();
        expect(await within(panel()).findByText("Model call in progress")).toBeInTheDocument();
        expect(await within(panel()).findByText("Model call 1", {}, { timeout: 3000 })).toBeInTheDocument();
        expect(within(panel()).getByText("Finishing the reply")).toBeInTheDocument();
        const during = traceCalls();
        expect(during).toBeGreaterThanOrEqual(2);
        expect(screen.queryByText("Thanks, you're verified.")).not.toBeInTheDocument();

        finishChat(jsonResponse(chatResponse()));
        await screen.findByText("Thanks, you're verified.");
        await waitFor(() => expect(traceCalls()).toBeGreaterThan(during)); // one more fetch after the turn
        expect(within(panel()).getByText("Idle")).toBeInTheDocument();
        expect(within(panel()).queryByText("running")).not.toBeInTheDocument();

        const after = traceCalls();
        await new Promise((r) => setTimeout(r, 1500));
        expect(traceCalls()).toBe(after); // idle: no more polling
      },
      15_000,
    );
  });

  describe("narrow screen", () => {
    it("keeps the run behind the Trace button, in a drawer", async () => {
      stubScreen(false);
      const fetchMock = api({
        "GET /api/traces/run-1": () =>
          jsonResponse({ run_id: "run-1", events: [ev(1, "run_start"), ev(2, "user_message", { text: "hello" })] }),
      });
      renderWithQuery(<ChatPage />);
      expect(screen.queryByRole("complementary", { name: "Agent run" })).not.toBeInTheDocument();
      expect(screen.getByRole("button", { name: /Trace/ })).toBeDisabled();

      await userEvent.type(input(), "hello{Enter}");
      await screen.findByText("Thanks, you're verified.");
      expect(requests(fetchMock, "GET /api/traces/run-1")).toEqual([]); // drawer closed: nothing fetched

      await userEvent.click(screen.getByRole("button", { name: /Trace/ }));
      const drawer = await screen.findByRole("dialog", { name: "Conversation trace" });
      expect(await within(drawer).findByText("Customer message")).toBeInTheDocument();
      expect(within(drawer).getByText("traces/run-1.jsonl")).toBeInTheDocument();

      await userEvent.click(within(drawer).getByRole("button", { name: "Close trace" }));
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    it("New chat disables the Trace button again", async () => {
      stubScreen(false);
      api();
      renderWithQuery(<ChatPage />);
      await userEvent.type(input(), "hello{Enter}");
      await screen.findByText("Thanks, you're verified.");
      expect(screen.getByRole("button", { name: /Trace/ })).toBeEnabled();
      await userEvent.click(screen.getByRole("button", { name: /New chat/ }));
      expect(screen.getByRole("button", { name: /Trace/ })).toBeDisabled();
    });
  });
});
