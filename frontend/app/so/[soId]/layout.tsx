"use client";

import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import { useAuth } from "../../../lib/auth";

export default function SoLayout({ children }: { children: React.ReactNode }) {
  const { soId } = useParams<{ soId: string }>();
  const pathname = usePathname() ?? "";
  const { identity } = useAuth();

  // Only show the SO portal chrome to the SO viewing their own space. A manager
  // drilling into an SO keeps the top "← Manager workspace" link (NavBar) and
  // sees the plain pages without this sidebar.
  const isOwnSpace = identity?.role === "so" && identity.userId === soId;

  if (!isOwnSpace) {
    return (
      <main className="container container-wide">
        <div className="portal-main-inner">{children}</div>
      </main>
    );
  }

  const base = `/so/${soId}`;
  const NAV = [
    { href: base, label: "Overview", exact: true },
    { href: `${base}/my-training`, label: "My Training" },
    { href: `${base}/classroom`, label: "Practice (Roleplay)" },
    { href: `${base}/evaluations`, label: "Evaluations" },
    { href: `${base}/improve`, label: "Areas to Improve" },
    { href: `${base}/territory`, label: "My Territory" },
  ];

  return (
    <div className="portal-shell">
      <aside className="portal-sidebar">
        <p className="portal-nav-label">Sales Officer</p>
        <nav className="portal-nav" aria-label="SO sections">
          {NAV.map((item) => {
            const active = item.exact ? pathname === item.href : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className="portal-nav-link"
                aria-current={active ? "page" : undefined}
              >
                <svg className="portal-nav-icon" viewBox="0 0 24 24" aria-hidden="true">
                  <circle cx="12" cy="12" r="9" />
                </svg>
                {item.label}
              </Link>
            );
          })}
        </nav>
      </aside>
      <main className="portal-main">
        <div className="portal-main-inner">{children}</div>
      </main>
    </div>
  );
}
