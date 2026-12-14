import { createRootRoute, Link, Outlet } from "@tanstack/react-router";

// The layout every page is rendered inside.
export const Route = createRootRoute({ component: RootLayout });

function RootLayout() {
  return (
    <div className="page">
      <header className="masthead">
        <h1>Utility-driven RAG agent</h1>
        <nav aria-label="Pages">
          <Link to="/">Compare the agents</Link>
          <Link to="/guide">How it works</Link>
          <Link to="/system">System check</Link>
        </nav>
      </header>
      <main>
        <Outlet />
      </main>
    </div>
  );
}
