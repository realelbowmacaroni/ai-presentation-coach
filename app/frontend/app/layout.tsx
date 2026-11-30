import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "Presentation Coach",
  description: "A local, descriptive profile of your talk. No overall score.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header className="topnav" data-print-hide="">
          <nav aria-label="Main">
            <Link href="/" className="brand">
              Presentation Coach
            </Link>
            <Link href="/consent/">New talk</Link>
            <Link href="/settings/">Settings</Link>
          </nav>
        </header>
        {children}
      </body>
    </html>
  );
}
