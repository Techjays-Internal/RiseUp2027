"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useAuth } from "../lib/auth";

export function NavBar() {
  const { identity, logout } = useAuth();
  const router = useRouter();
  const pathname = usePathname() ?? "/";

  if (!identity) return null;

  const home = identity.role === "manager" ? "/manager" : `/so/${identity.userId}`;
  const homeLabel = identity.role === "manager" ? "Manager workspace" : "My profile";
  // Show the "home" jump-link whenever we're not already at the workspace root
  // — this is the reliable escape hatch from the SO pages, which have no sidebar.
  const showHomeLink = pathname !== home;

  return (
    <nav className="navbar">
      <div className="navbar-left">
        <Link href={home} className="brand">
          Territory Coverage Agent
        </Link>
        {showHomeLink && (
          <Link href={home} className="navbar-home">
            <span aria-hidden="true">←</span> {homeLabel}
          </Link>
        )}
      </div>
      <div className="navbar-right">
        <span className="pill">{identity.role === "manager" ? "Territory Manager" : "Sales Officer"}</span>
        <span className="navbar-name">{identity.name}</span>
        <button
          className="link-button"
          onClick={() => {
            logout();
            router.push("/");
          }}
        >
          Switch user
        </button>
      </div>
    </nav>
  );
}
