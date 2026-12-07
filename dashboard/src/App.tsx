import type { ReactNode } from "react";
import { Route, Routes } from "react-router-dom";
import { ApiProvider } from "./api/ApiProvider";
import { useApi } from "./api/context";
import { Layout } from "./components/Layout";
import { Endpoints } from "./pages/Endpoints";
import { FindingDetail } from "./pages/FindingDetail";
import { FindingsList } from "./pages/FindingsList";
import { Overview } from "./pages/Overview";
import { DemoPage } from "./pages/demo/DemoPage";
import { DemoShell } from "./pages/demo/DemoShell";
import { InstrumentPage } from "./pages/demo/InstrumentPage";
import { LaunchPage } from "./pages/demo/LaunchPage";
import { MonitorPage } from "./pages/demo/MonitorPage";
import { Placeholder } from "./pages/Placeholder";
import { ScanDetail } from "./pages/ScanDetail";
import { Scans } from "./pages/Scans";
import { SessionDetail } from "./pages/SessionDetail";
import { SessionsList } from "./pages/SessionsList";
import type { EventSourceFactory } from "./stream/context";
import { ScanProgressProvider } from "./stream/ScanProgressProvider";
import { StreamProvider } from "./stream/StreamProvider";
import { Tokens } from "./pages/Tokens";

export function AppRoutes() {
  return (
    <Routes>
      <Route path="demo" element={<DemoShell />}>
        <Route index element={<LaunchPage />} />
        <Route path=":target/instrument" element={<InstrumentPage />} />
        <Route path=":target/monitor" element={<MonitorPage />} />
      </Route>
      <Route element={<Layout />}>
        <Route index element={<Overview />} />
        <Route path="findings" element={<FindingsList />} />
        <Route path="findings/:id" element={<FindingDetail />} />
        <Route path="sessions" element={<SessionsList />} />
        <Route path="sessions/:id" element={<SessionDetail />} />
        <Route path="endpoints" element={<Endpoints />} />
        <Route path="scans" element={<Scans />} />
        <Route path="scans/:id" element={<ScanDetail />} />
        <Route path="tokens" element={<Tokens />} />
        <Route path="demo/console" element={<DemoPage />} />
        <Route
          path="*"
          element={<Placeholder title="Page not found" what="Use the navigation to pick a page." />}
        />
      </Route>
    </Routes>
  );
}

function Stream({
  children,
  createEventSource,
}: {
  children: ReactNode;
  createEventSource?: EventSourceFactory;
}) {
  const api = useApi();
  return (
    <StreamProvider url={api.streamUrl()} createEventSource={createEventSource}>
      <ScanProgressProvider>{children}</ScanProgressProvider>
    </StreamProvider>
  );
}

export interface AppProvidersProps {
  children: ReactNode;
  baseUrl?: string;
  healthRetryMs?: number;
  createEventSource?: EventSourceFactory;
}

/** API client + reachability + SSE stream. The router is supplied by the caller. */
export function AppProviders({
  children,
  baseUrl,
  healthRetryMs,
  createEventSource,
}: AppProvidersProps) {
  return (
    <ApiProvider baseUrl={baseUrl} healthRetryMs={healthRetryMs}>
      <Stream createEventSource={createEventSource}>{children}</Stream>
    </ApiProvider>
  );
}
