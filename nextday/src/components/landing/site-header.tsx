import { LinkButton } from "@/components/ui/button";
import { Logo } from "@/components/ui/logo";
import { ROUTES } from "@/lib/routes";

export function SiteHeader() {
    return (
        <header className="sticky top-0 z-30 px-4 pt-4 pb-4 sm:px-6">
            <div
                aria-hidden
                className="pointer-events-none absolute inset-0 bg-canvas/35 backdrop-blur-2xl mask-b-from-55%"
            />
            <div className="glass relative mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 rounded-2xl pr-2.5 pl-4">
                <Logo />

                <div className="flex items-center gap-1.5">
                    <LinkButton
                        href={ROUTES.login}
                        variant="ghost"
                        size="sm"
                        className="hidden sm:inline-flex"
                    >
                        Sign in
                    </LinkButton>
                    <LinkButton href={ROUTES.signup} size="sm">
                        Get started
                    </LinkButton>
                </div>
            </div>
        </header>
    );
}
