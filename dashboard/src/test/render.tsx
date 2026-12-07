import { render } from "@testing-library/react";
import { setupServer } from "msw/node";
import { MemoryRouter } from "react-router-dom";
import { AppProviders, AppRoutes } from "../App";
import { createMockDb, type MockDb, type Seed } from "../mocks/data";
import { createHandlers } from "../mocks/handlers";
import { fakeFactory } from "./FakeEventSource";

export const server = setupServer();

/** Use a fresh mock DB per test; returns it so tests can inspect persisted state. */
export function useDb(seed: Seed = "examples", mutate?: (db: MockDb) => void): MockDb {
  const db = createMockDb(seed);
  mutate?.(db);
  server.resetHandlers(...createHandlers(db));
  return db;
}

export function renderApp(path = "/", opts: { healthRetryMs?: number } = {}) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AppProviders createEventSource={fakeFactory} healthRetryMs={opts.healthRetryMs ?? 60000}>
        <AppRoutes />
      </AppProviders>
    </MemoryRouter>,
  );
}
