import { useCallback, useEffect, useState } from "react";
import { BookOpen, FlaskConical, Inbox, ShieldCheck } from "lucide-react";
import { api, type AppConfig } from "./api";
import { Worklist } from "./views/Worklist";
import { Evals } from "./views/Evals";
import { PolicyView } from "./views/PolicyView";
import { cx, Mono } from "./components/ui";

type View = "worklist" | "evals" | "policy";
interface Route { view: View; caseId: string | null; runId: string | null }

function parseHash(): Route {
  const [view, caseId, runId] = window.location.hash.replace(/^#\/?/, "").split("/");
  return {
    view: (["worklist", "evals", "policy"].includes(view) ? view : "worklist") as View,
    caseId: caseId || null,
    runId: runId || null,
  };
}

export default function App() {
  const [route, setRoute] = useState<Route>(parseHash);
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [apiDown, setApiDown] = useState(false);

  useEffect(() => {
    const onHash = () => setRoute(parseHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);
  useEffect(() => { api.config().then(setConfig).catch(() => setApiDown(true)); }, []);

  const go = useCallback((view: View, caseId?: string | null, runId?: string | null) => {
    window.location.hash = `/${[view, caseId, runId].filter(Boolean).join("/")}`;
  }, []);

  const tabs: [View, string, typeof Inbox][] = [["worklist", "Worklist", Inbox], ["evals", "Evaluations", FlaskConical], ["policy", "Policy", BookOpen]];

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-40 flex h-14 shrink-0 items-center justify-between border-b border-slate-200 bg-white px-5">
        <div className="flex items-center gap-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-teal-700 text-white shadow-sm"><ShieldCheck className="h-4.5 w-4.5" /></div>
            <div className="leading-tight">
              <div className="text-[14px] font-semibold text-slate-900">Prior Auth Agent</div>
              <div className="text-[11px] text-slate-500">Lumbar spine MRI · coordinator workspace</div>
            </div>
          </div>
          <nav className="flex gap-1">
            {tabs.map(([v, label, Icon]) => (
              <button key={v} data-testid={`nav-${v}`} onClick={() => go(v)}
                className={cx("flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[13px] font-medium transition",
                  route.view === v ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-100")}>
                <Icon className="h-4 w-4" /> {label}
              </button>
            ))}
          </nav>
        </div>
        <div className="flex items-center gap-3 text-[12px]">
          <span className="hidden text-slate-400 lg:inline">Synthetic data only · the agent never approves or denies</span>
          {apiDown ? (
            <span className="flex items-center gap-1.5 rounded-full bg-rose-50 px-2.5 py-1 font-medium text-rose-700 ring-1 ring-rose-200">
              <span className="h-1.5 w-1.5 rounded-full bg-rose-500" /> API offline: start uvicorn on :8010
            </span>
          ) : config && (
            <span data-testid="model-status" className={cx("flex items-center gap-1.5 rounded-full px-2.5 py-1 font-medium ring-1",
              config.configured ? "bg-emerald-50 text-emerald-700 ring-emerald-200" : "bg-amber-50 text-amber-700 ring-amber-200")}>
              <span className={cx("h-1.5 w-1.5 rounded-full", config.configured ? "bg-emerald-500" : "bg-amber-500")} />
              {config.configured ? <><Mono>{config.model}</Mono> @ {config.endpoint}</> : "Model not configured (.env)"}
            </span>
          )}
        </div>
      </header>
      <div>
        {route.view === "worklist" && (
          <Worklist config={config} route={route} navigate={(c, r) => go("worklist", c, r ?? null)} />
        )}
        {route.view === "evals" && <Evals config={config} openRun={(c, r) => go("worklist", c, r)} />}
        {route.view === "policy" && <PolicyView />}
      </div>
    </div>
  );
}
