"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const NAV_ITEMS = [
  {
    href: "/manager",
    label: "Events",
    // Active on the Events list and an event-detail page, but NOT on the other
    // top-level sections (which each own a /manager/<section> path).
    match: (path: string) => {
      if (path === "/manager") return true;
      const sections = ["directory", "reports", "product-fit", "training", "roster", "settings", "territory", "outlet", "future"];
      return (
        /^\/manager\/[^/]+$/.test(path) &&
        !sections.some((s) => path === `/manager/${s}` || path.startsWith(`/manager/${s}/`))
      );
    },
    icon: (
      <path d="M8 2v3M16 2v3M3.5 9h17M5 4.5h14A1.5 1.5 0 0 1 20.5 6v13a1.5 1.5 0 0 1-1.5 1.5H5A1.5 1.5 0 0 1 3.5 19V6A1.5 1.5 0 0 1 5 4.5Z" />
    ),
  },
  {
    href: "/manager/directory",
    label: "SO Directory",
    match: (path: string) => path.startsWith("/manager/directory"),
    icon: (
      <>
        <circle cx="9" cy="8" r="3" />
        <path d="M3.5 19c0-3 2.5-5 5.5-5s5.5 2 5.5 5M16 8.5a2.5 2.5 0 1 0 0-5M20.5 19c0-2.5-1.8-4.4-4-4.9" />
      </>
    ),
  },
  {
    href: "/manager/territory",
    label: "Territories",
    // Active on the territories index, any territory map, and outlet detail
    // pages (outlets are reached by drilling into a territory).
    match: (path: string) =>
      path === "/manager/territory" ||
      path.startsWith("/manager/territory/") ||
      path.startsWith("/manager/outlet"),
    icon: (
      <>
        <path d="M12 21s-6-5.3-6-10a6 6 0 1 1 12 0c0 4.7-6 10-6 10Z" />
        <circle cx="12" cy="11" r="2.2" />
      </>
    ),
  },
  {
    href: "/manager/reports",
    label: "Reports",
    match: (path: string) => path.startsWith("/manager/reports"),
    icon: (
      <path d="M7 3.5h7l4 4V20a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4.5a1 1 0 0 1 1-1ZM14 3.5V8h4.5M8.5 12.5h7M8.5 16h7M8.5 9h3" />
    ),
  },
  {
    href: "/manager/product-fit",
    label: "Product Performance",
    match: (path: string) => path.startsWith("/manager/product-fit"),
    icon: (
      <path d="M4 20V10M10 20V4M16 20v-7M22 20H2" />
    ),
  },
  {
    href: "/manager/training",
    label: "Training Programs",
    match: (path: string) => path.startsWith("/manager/training"),
    icon: (
      <path d="M12 3 2 8l10 5 8-4v6M6 10.5V16c0 1.5 2.5 3 6 3s6-1.5 6-3v-5.5" />
    ),
  },
  {
    href: "/manager/roster",
    label: "Roster",
    match: (path: string) => path.startsWith("/manager/roster"),
    icon: (
      <path d="M4 5h16M4 10h16M4 15h16M4 20h10" />
    ),
  },
  {
    href: "/manager/future",
    label: "Future Scopes",
    match: (path: string) => path.startsWith("/manager/future"),
    icon: (
      <path d="M12 2v4M12 18v4M4.9 4.9l2.8 2.8M16.3 16.3l2.8 2.8M2 12h4M18 12h4M4.9 19.1l2.8-2.8M16.3 7.7l2.8-2.8" />
    ),
  },
  {
    href: "/manager/settings",
    label: "Settings",
    match: (path: string) => path.startsWith("/manager/settings"),
    icon: (
      <>
        <circle cx="12" cy="12" r="3" />
        <path d="M19.4 13.5a1.7 1.7 0 0 0 .34 1.87l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.7 1.7 0 0 0-1.87-.34 1.7 1.7 0 0 0-1.04 1.56V20a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.56 1.7 1.7 0 0 0-1.87.34l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.7 1.7 0 0 0 .34-1.87A1.7 1.7 0 0 0 3 12.44H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.56-1.1 1.7 1.7 0 0 0-.34-1.87l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.7 1.7 0 0 0 1.87.34H9a1.7 1.7 0 0 0 1-1.56V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.51h.07a1.7 1.7 0 0 0 1.87-.34l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.7 1.7 0 0 0-.34 1.87V9a1.7 1.7 0 0 0 1.56 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1.5Z" />
      </>
    ),
  },
];

export default function ManagerLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname() ?? "/manager";

  return (
    <div className="portal-shell">
      <aside className="portal-sidebar">
        <p className="portal-nav-label">Manager workspace</p>
        <nav className="portal-nav" aria-label="Manager sections">
          {NAV_ITEMS.map((item) => {
            const active = item.match(pathname);
            return (
              <Link
                key={item.href}
                href={item.href}
                className="portal-nav-link"
                aria-current={active ? "page" : undefined}
              >
                <svg className="portal-nav-icon" viewBox="0 0 24 24" aria-hidden="true">
                  {item.icon}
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
