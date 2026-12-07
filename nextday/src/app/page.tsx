import {
    Agents,
    CallToAction,
    Forecasting,
    Hero,
    HowItWorks,
    SiteFooter,
} from "@/components/landing/sections";
import { SiteHeader } from "@/components/landing/site-header";

export default function LandingPage() {
    return (
        <>
            <SiteHeader />
            <main className="flex-1">
                <Hero />
                <Agents />
                <Forecasting />
                <HowItWorks />
                <CallToAction />
            </main>
            <SiteFooter />
        </>
    );
}
