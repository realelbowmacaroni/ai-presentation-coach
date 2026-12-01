/** Whether the consent step was completed for the next upload.
 *  Lives only in memory for this page session; nothing is stored or sent. Consent covers one
 *  recording, so a successful upload uses it up and the next upload goes through consent again. */
let consented = false;

export function markConsented(): void {
  consented = true;
}

export function hasConsented(): boolean {
  return consented;
}

export function clearConsent(): void {
  consented = false;
}
