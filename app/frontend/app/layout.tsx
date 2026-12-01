import type { Metadata } from "next";
import { IBM_Plex_Mono, IBM_Plex_Sans, Nunito } from "next/font/google";
import MainNav from "../components/nav/MainNav";
import "./globals.css";
import "./home.css";

// Fonts are downloaded at build time and served from this app, so pages make no font requests.
const plex = IBM_Plex_Sans({ subsets: ["latin"], weight: ["400", "500", "600"], variable: "--font-plex" });
const plexMono = IBM_Plex_Mono({ subsets: ["latin"], weight: ["400", "500", "600"], variable: "--font-plex-mono" });
const nunito = Nunito({ subsets: ["latin"], weight: ["800", "900"], variable: "--font-nunito" });

export const metadata: Metadata = {
  title: "Speak Up Berny",
  description: "A local, descriptive practice profile of your talk. No overall score.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${plex.variable} ${plexMono.variable} ${nunito.variable}`}>
      <body>
        <header className="topnav" data-print-hide="">
          <MainNav />
        </header>
        {children}
      </body>
    </html>
  );
}
