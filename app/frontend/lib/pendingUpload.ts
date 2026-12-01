/** A recording dropped on the home page, carried to the upload form after consent.
 *  Lives only in memory for this page session; nothing is stored or sent. */
let pending: File | null = null;

export function setPendingUpload(file: File | null): void {
  pending = file;
}

/** The dropped file, if any (does not clear it, so a re-render reads the same file). */
export function peekPendingUpload(): File | null {
  return pending;
}

export function clearPendingUpload(): void {
  pending = null;
}
