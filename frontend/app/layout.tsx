import type { Metadata } from "next";
import "./globals.css";
import { AuthProvider } from "../lib/auth";
import { NavBar } from "../components/NavBar";

export const metadata: Metadata = {
  title: "Territory Coverage Agent",
  description: "Rise Up bootcamp — AI field-force coverage agent (FastAPI + LangGraph + Next.js)",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>
        <AuthProvider>
          <NavBar />
          {children}
        </AuthProvider>
      </body>
    </html>
  );
}
