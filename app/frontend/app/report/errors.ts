/** Plain-language text for a failed job. The server reports the exception class name only. */
const KNOWN: Record<string, string> = {
  ModelNotInstalledError:
    "The speech models are not installed on this computer. Run the model installer, then try again.",
};

export const GENERIC_JOB_ERROR =
  "This talk could not be analysed. Check that the file plays on this computer, then try again.";

export function jobErrorMessage(name: string | null | undefined): string {
  return (name && KNOWN[name]) || GENERIC_JOB_ERROR;
}

export const REPORT_GONE = "This report is no longer available. Reports last until the app closes.";
