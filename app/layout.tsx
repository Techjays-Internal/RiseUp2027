import type { ReactNode } from "react";
import "./globals.css";

export const metadata = { title: "Handoff Gap Finder", description: "Pre-sales promises against delivery reality" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <main className="wrap">{children}</main>
      </body>
    </html>
  );
}
