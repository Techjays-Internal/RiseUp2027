import { createRootRoute, Outlet } from "@tanstack/react-router";

// The layout every page is rendered inside.
export const Route = createRootRoute({ component: RootLayout });

function RootLayout() {
  return (
    <div className="page">
      <header>
        <h1>Utility-Driven RAG Agent</h1>
      </header>
      <main>
        <Outlet />
      </main>
    </div>
  );
}
