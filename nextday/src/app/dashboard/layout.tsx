import { requireUser } from "@server/services/auth.service";
import { isOnboarded } from "@server/services/profile.service";
import { redirect } from "next/navigation";
import { Suspense } from "react";
import { AppShell } from "@/components/app/app-shell";
import { SplashScreen } from "@/components/app/splash-screen";
import { UserMenu } from "@/components/app/user-menu";
import { ROUTES } from "@/lib/routes";

async function Account() {
    const user = await requireUser();
    if (!(await isOnboarded(user.id))) redirect(ROUTES.onboarding);
    return <UserMenu email={user.email} />;
}

export default function DashboardLayout({
    children,
}: LayoutProps<"/dashboard">) {
    return (
        <>
            <SplashScreen />
            <AppShell
                account={
                    <Suspense
                        fallback={
                            <span className="h-10 w-32 animate-pulse rounded-xl bg-white/50" />
                        }
                    >
                        <Account />
                    </Suspense>
                }
            >
                {children}
            </AppShell>
        </>
    );
}
