export const ROUTES = {
    home: "/",
    login: "/login",
    signup: "/signup",
    dashboard: "/dashboard",
    onboarding: "/onboarding",
    chat: "/dashboard/chat",
    marketing: "/dashboard/marketing",
    procurement: "/dashboard/procurement",
    procurementRun: (id: string) => `/dashboard/procurement/runs/${id}`,
    seller: "/dashboard/seller",
    thread: (id: string) => `/dashboard/threads/${id}`,
} as const;

export const APP_NAME = "Nextday";
