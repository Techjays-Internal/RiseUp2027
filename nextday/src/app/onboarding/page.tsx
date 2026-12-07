import { requireUser } from "@server/services/auth.service";
import { isOnboarded } from "@server/services/profile.service";
import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { Suspense } from "react";
import { SplashScreen } from "@/components/app/splash-screen";
import { UserMenu } from "@/components/app/user-menu";
import { OnboardingChat } from "@/components/onboarding/onboarding-chat";
import { Logo } from "@/components/ui/logo";
import { ROUTES } from "@/lib/routes";

export const metadata: Metadata = { title: "Set up your business" };

async function Account() {
    const user = await requireUser();
    if (await isOnboarded(user.id)) redirect(ROUTES.dashboard);
    return <UserMenu email={user.email} />;
}

export default function OnboardingPage() {
    return (
        <>
            <SplashScreen />
            <div className="flex min-h-dvh flex-col gap-4 p-4 lg:h-dvh">
                <header className="glass flex h-16 shrink-0 items-center justify-between rounded-2xl pr-2.5 pl-4">
                    <Logo href={ROUTES.onboarding} />
                    <Suspense
                        fallback={
                            <span className="h-10 w-32 animate-pulse rounded-xl bg-white/50" />
                        }
                    >
                        <Account />
                    </Suspense>
                </header>
                <main className="mx-auto flex min-h-0 w-full max-w-6xl flex-1 flex-col">
                    <OnboardingChat />
                </main>
            </div>
        </>
    );
}
