import { GENERIC_JOB_ERROR, jobErrorMessage } from "./errors";

describe("jobErrorMessage", () => {
  it("explains a missing model without the class name", () => {
    const m = jobErrorMessage("ModelNotInstalledError");
    expect(m).toMatch(/models are not installed/i);
    expect(m).not.toMatch(/Error/);
  });

  it("falls back to a generic sentence for unknown or missing names", () => {
    expect(jobErrorMessage("SomethingOdd")).toBe(GENERIC_JOB_ERROR);
    expect(jobErrorMessage(null)).toBe(GENERIC_JOB_ERROR);
    expect(GENERIC_JOB_ERROR).not.toMatch(/SomethingOdd/);
  });
});
