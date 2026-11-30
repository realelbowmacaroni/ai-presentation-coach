"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import styles from "./nav.module.css";

const LINKS = [
  { href: "/", label: "Home" },
  { href: "/consent/", label: "Upload a talk" },
  { href: "/settings/", label: "Settings" },
] as const;

function norm(path: string | null): string {
  if (!path) return "/";
  return path.length > 1 ? path.replace(/\/+$/, "") : path;
}

export default function SiteNav() {
  const current = norm(usePathname());
  return (
    <header className={styles.header}>
      <nav aria-label="Site" className={styles.nav}>
        <Link href="/" className={styles.brand}>
          Presentation Coach
        </Link>
        <ul className={styles.links}>
          {LINKS.map((l) => (
            <li key={l.href}>
              <Link
                href={l.href}
                className={styles.link}
                aria-current={norm(l.href) === current ? "page" : undefined}
              >
                {l.label}
              </Link>
            </li>
          ))}
        </ul>
      </nav>
    </header>
  );
}
