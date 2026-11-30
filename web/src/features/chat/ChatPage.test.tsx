import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { chatResponse, jsonResponse, mockFetch, renderWithQuery } from "../../test/utils";
import { ChatPage } from "./ChatPage";

const input = () => screen.getByRole("textbox", { name: "Message" });
const sentBodies = (fetchMock: ReturnType<typeof mockFetch>) =>
  fetchMock.mock.calls
    .filter(([, init]) => (init as RequestInit | undefined)?.method === "POST")
    .map(([, init]) => JSON.parse(String((init as RequestInit).body)));

describe("ChatPage", () => {
  it("shows scenario cards that fill the composer", async () => {
    mockFetch({});
    renderWithQuery(<ChatPage />);
    expect(screen.getByRole("heading", { name: /How can we help/ })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Defective item/ }));
    expect(input()).toHaveValue(
      "My headphones from order A1001 stopped working. priya.nair@example.com, phone 4471.",
    );
  });

  it("sends a message, shows the reply with turn stats, and advances the stepper", async () => {
    const fetchMock = mockFetch({ "POST /api/chat": () => jsonResponse(chatResponse()) });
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
    expect(sentBodies(fetchMock)).toEqual([{ session_id: null, message: "Hi, my order A1001 broke" }]);
    expect(input()).toHaveValue("");
  });

  it("keeps the same session for the next turn", async () => {
    const fetchMock = mockFetch({ "POST /api/chat": () => jsonResponse(chatResponse()) });
    renderWithQuery(<ChatPage />);
    await userEvent.type(input(), "first{Enter}");
    await screen.findByText("Thanks, you're verified.");
    await userEvent.type(input(), "yes{Enter}");
    await waitFor(() => expect(sentBodies(fetchMock)).toHaveLength(2));
    expect(sentBodies(fetchMock)[1]).toEqual({ session_id: "sess-1", message: "yes" });
  });

  it("Shift+Enter adds a new line instead of sending", async () => {
    const fetchMock = mockFetch({});
    renderWithQuery(<ChatPage />);
    await userEvent.type(input(), "line one{Shift>}{Enter}{/Shift}line two");
    expect(input()).toHaveValue("line one\nline two");
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("does not send blank messages", async () => {
    const fetchMock = mockFetch({});
    renderWithQuery(<ChatPage />);
    await userEvent.type(input(), "   {Enter}");
    expect(fetchMock).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
  });

  it("shows an error bubble when the API fails", async () => {
    mockFetch({ "POST /api/chat": () => jsonResponse({ detail: "boom" }, 500) });
    renderWithQuery(<ChatPage />);
    await userEvent.type(input(), "hello{Enter}");
    expect(await screen.findByText("500: boom")).toBeInTheDocument();
  });

  it("New chat clears the conversation and the stage", async () => {
    mockFetch({ "POST /api/chat": () => jsonResponse(chatResponse()) });
    renderWithQuery(<ChatPage />);
    await userEvent.type(input(), "hello{Enter}");
    await screen.findByText("Thanks, you're verified.");
    await userEvent.click(screen.getByRole("button", { name: /New chat/ }));
    expect(screen.queryByText("Thanks, you're verified.")).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /How can we help/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Trace/ })).toBeDisabled();
  });

  it("opens the trace for the current conversation", async () => {
    mockFetch({
      "POST /api/chat": () => jsonResponse(chatResponse()),
      "GET /api/traces/run-1": () => jsonResponse({ run_id: "run-1", events: [] }),
    });
    renderWithQuery(<ChatPage />);
    expect(screen.getByRole("button", { name: /Trace/ })).toBeDisabled();
    await userEvent.type(input(), "hello{Enter}");
    await screen.findByText("Thanks, you're verified.");
    await userEvent.click(screen.getByRole("button", { name: /Trace/ }));
    expect(await screen.findByRole("dialog", { name: "Conversation trace" })).toBeInTheDocument();
  });
});
