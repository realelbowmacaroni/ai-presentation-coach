"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import Icon from "../icons/Icon";

/** Top navigation. The current page is marked with aria-current so it is highlighted and announced. */
export default function MainNav() {
  const path = usePathname() ?? "/";
  const at = (p: string) => (p === "/" ? path === "/" : path.startsWith(p)) || undefined;
  return (
    <nav aria-label="Main">
      <Link href="/" className="brand" aria-label="Speak Up Berny, home">
        <span className="berny-logo" aria-hidden="true" />
        <span className="wordmark">
          Speak Up <em>Berny</em>
        </span>
      </Link>
      <Link href="/" className="navlink" aria-label="Home" aria-current={at("/") && "page"}>
        <Icon name="house" size={16} />
        <span className="lbl">Home</span>
      </Link>
      <Link href="/settings/" className="navlink" aria-label="Settings" aria-current={at("/settings") && "page"}>
        <Icon name="settings" size={16} />
        <span className="lbl">Settings</span>
      </Link>
      <Link href="/consent/" className="pill">
        <Icon name="upload" size={16} />
        <span>Upload a talk</span>
      </Link>
    </nav>
  );
}
