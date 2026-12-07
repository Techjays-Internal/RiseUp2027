import { createRootRoute, createRoute, createRouter } from "@tanstack/react-router";
import { ApprovalsPage } from "../features/approvals/ApprovalsPage";
import { ChatPage } from "../features/chat/ChatPage";
import { Layout } from "./Layout";

// Chat for customers; Approvals for staff (refunds over Rs 5,000, platform rule P2).
const rootRoute = createRootRoute({ component: Layout });
const chatRoute = createRoute({ getParentRoute: () => rootRoute, path: "/", component: ChatPage });

const approvalsRoute = createRoute({ getParentRoute: () => rootRoute, path: "/approvals", component: ApprovalsPage });

export const router = createRouter({ routeTree: rootRoute.addChildren([chatRoute, approvalsRoute]) });

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router;
  }
}
