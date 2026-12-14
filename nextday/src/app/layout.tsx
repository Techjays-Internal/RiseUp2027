import type { Metadata, Viewport } from "next";
import { Inter } from "next/font/google";
import { Backdrop } from "@/components/ui/backdrop";
import { Toaster } from "@/components/ui/toaster";
import "./globals.css";

const inter = Inter({
    variable: "--font-inter",
    subsets: ["latin"],
    display: "swap",
});

export const metadata: Metadata = {
    title: {
        default: "Nextday: know what your business needs tomorrow",
        template: "%s · Nextday",
    },
    description:
        "AI agents that forecast tomorrow's demand from your sales history, clean messy files, answer questions about your business and buy supplies at the lowest price.",
};

export const viewport: Viewport = {
    themeColor: "#efebe4",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
    return (
        <html lang="en" className={`${inter.variable} h-full antialiased`}>
            <body className="flex min-h-full flex-col">
                <Backdrop />
                {children}
                <Toaster />
            </body>
        </html>
    );
}
