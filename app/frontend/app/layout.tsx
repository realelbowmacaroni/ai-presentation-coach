import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "Speak Up Berny",
  description: "A local, descriptive practice profile of your talk. No overall score.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header className="topnav" data-print-hide="">
          <nav aria-label="Main">
            <Link href="/" className="brand" aria-label="Speak Up Berny, home">
              <span className="berny-logo" aria-hidden="true" />
              <span className="wordmark">
                Speak Up <em>Berny</em>
              </span>
            </Link>
            <Link href="/" className="navlink">
              Home
            </Link>
            <Link href="/settings/" className="navlink">
              Settings
            </Link>
            <Link href="/consent/" className="pill">
              Upload a talk
            </Link>
          </nav>
        </header>
        {children}
      </body>
    </html>
  );
}
