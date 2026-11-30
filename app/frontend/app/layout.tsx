import type { Metadata } from "next";
import "./globals.css";
import SiteNav from "../components/nav/SiteNav";

export const metadata: Metadata = {
  title: "Presentation Coach",
  description: "A local, descriptive profile of your talk. No overall score.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <SiteNav />
        {children}
      </body>
    </html>
  );
}
