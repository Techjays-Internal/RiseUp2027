// Full-width frame for the stage demo pages (D01): wordmark, links back to the dashboard,
// the live-updates dot. No sidebar, so the projector gets the whole width.
import { Link, NavLink, Outlet } from "react-router-dom";
import { NAV_ITEMS } from "../../components/nav";
import { ServerBanner } from "../../components/ServerBanner";
import { StatusDot } from "../../components/StatusDot";
import { Wordmark } from "../../components/Wordmark";

export function DemoShell() {
  return (
    <div className="flex min-h-screen flex-col">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-white focus:px-3 focus:py-2"
      >
        Skip to content
      </a>
      <header className="flex items-center justify-between gap-4 border-b border-slate-200 bg-white px-6 py-3">
        <Link
          to="/demo"
          className="rounded focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
          aria-label="Telltale demo home"
        >
          <Wordmark />
        </Link>
        <div className="flex items-center gap-4">
          <nav aria-label="Main">
            <ul className="flex flex-wrap items-center gap-1 text-sm">
              {NAV_ITEMS.map((item) => (
                <li key={item.to}>
                  <NavLink
                    to={item.to}
                    end={item.to === "/demo" ? true : item.end}
                    className={({ isActive }) =>
                      `rounded-md px-2 py-1 focus-visible:outline-2 focus-visible:outline-indigo-600 ${
                        isActive
                          ? "bg-indigo-50 text-indigo-800"
                          : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                      }`
                    }
                  >
                    {item.label}
                  </NavLink>
                </li>
              ))}
              <li>
                <Link
                  className="rounded-md px-2 py-1 text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                  to="/demo/console"
                >
                  Console
                </Link>
              </li>
            </ul>
          </nav>
          <StatusDot />
        </div>
      </header>
      <ServerBanner />
      <main id="main" className="flex-1 px-6 py-6 lg:px-10">
        <Outlet />
      </main>
    </div>
  );
}
