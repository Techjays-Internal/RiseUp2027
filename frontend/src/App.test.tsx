import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "./App";
import { makeResult } from "./test/fixtures";

function mockFetch(...responses: Array<{ ok: boolean; status?: number; body?: unknown }>) {
  const fn = vi.fn();
  for (const r of responses) {
    fn.mockResolvedValueOnce({ ok: r.ok, status: r.status ?? 200, json: async () => r.body });
  }
  vi.stubGlobal("fetch", fn);
  return fn;
}

const box = () => screen.getByRole("textbox");
const checkButton = () => screen.getByRole("button", { name: "Check medicines" });

afterEach(() => vi.unstubAllGlobals());

describe("App", () => {
  it("disables the check button until something is typed", async () => {
    render(<App />);
    expect(checkButton()).toBeDisabled();
    await userEvent.type(box(), "Telma 40");
    expect(checkButton()).toBeEnabled();
  });

  it("sends the message to the backend and shows the result", async () => {
    const fetch = mockFetch({ ok: true, body: makeResult() });
    render(<App />);
    await userEvent.type(box(), "Telma 40, Ecosprin 75, Brufen 400");
    await userEvent.click(checkButton());

    expect(await screen.findByTestId("verdict")).toHaveTextContent("Call the doctor");
    expect(fetch).toHaveBeenCalledWith("/api/chat", expect.objectContaining({ method: "POST" }));
    expect(JSON.parse(fetch.mock.calls[0][1].body)).toEqual({
      message: "Telma 40, Ecosprin 75, Brufen 400", thread_id: null,
    });
    expect(box()).toHaveValue("");
  });

  it("continues the same conversation on a follow-up question", async () => {
    const fetch = mockFetch({ ok: true, body: makeResult() }, { ok: true, body: makeResult() });
    render(<App />);
    await userEvent.type(box(), "Telma 40");
    await userEvent.click(checkButton());
    await screen.findByTestId("verdict");

    expect(screen.getByText("Ask a follow-up")).toBeInTheDocument();
    await userEvent.type(box(), "What about his BP tablet?");
    await userEvent.click(checkButton());
    await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(2));
    expect(JSON.parse(fetch.mock.calls[1][1].body).thread_id).toBe("thread1");
  });

  it("starts a new conversation after 'Start a new list'", async () => {
    const fetch = mockFetch({ ok: true, body: makeResult() }, { ok: true, body: makeResult() });
    render(<App />);
    await userEvent.type(box(), "Telma 40");
    await userEvent.click(checkButton());
    await screen.findByTestId("verdict");

    await userEvent.click(screen.getByRole("button", { name: "Start a new list" }));
    expect(screen.queryByTestId("verdict")).not.toBeInTheDocument();
    await userEvent.type(box(), "Pan 40");
    await userEvent.click(checkButton());
    await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(2));
    expect(JSON.parse(fetch.mock.calls[1][1].body).thread_id).toBeNull();
  });

  it("explains what to start when the backend fails", async () => {
    mockFetch({ ok: false, status: 500 });
    render(<App />);
    await userEvent.type(box(), "Telma 40");
    await userEvent.click(checkButton());
    expect(await screen.findByRole("alert")).toHaveTextContent(/error 500.*backend \(uvicorn\) and the subAPI/);
  });

  it("fills in an example from a chip", async () => {
    render(<App />);
    await userEvent.click(screen.getByRole("button", { name: "Double painkiller" }));
    expect((box() as HTMLTextAreaElement).value).toContain("Combiflam");
  });
});
