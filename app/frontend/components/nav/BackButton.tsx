"use client";

import { useRouter } from "next/navigation";
import styles from "./nav.module.css";

export default function BackButton() {
  const router = useRouter();
  function goBack() {
    if (typeof window !== "undefined" && window.history.length > 1) {
      router.back();
    } else {
      router.push("/");
    }
  }
  return (
    <button type="button" className={styles.back} onClick={goBack}>
      Back
    </button>
  );
}
