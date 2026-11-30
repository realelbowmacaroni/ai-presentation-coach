import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import SettingsPanel from "./SettingsPanel";
import type { SettingsApi, SettingsView } from "./client";

const SECRET = "sk-test-SECRET-1234567890abcd";
const empty: SettingsView = { keep_media_default: false, metrics_only: false, api_key_set: false, api_key_masked: null };
const chosen: SettingsView = { ...empty, llm_provider: "openai" };
const withKey: SettingsView = {
  llm_provider: "openai",
  keep_media_default: false,
  metrics_only: false,
  api_key_set: true,
  api_key_masked: "...abcd",
};

function makeApi(initial: SettingsView, afterSave?: SettingsView) {
  const api = {
    load: vi.fn().mockResolvedValue(initial),
    save: vi.fn().mockResolvedValue(afterSave ?? initial),
  };
  return api satisfies SettingsApi;
}

describe("SettingsPanel", () => {
  it("shows the Metrics-Only banner when no key is set", async () => {
    render(<SettingsPanel api={makeApi(empty)} />);
    expect(await screen.findByTestId("metrics-only-banner")).toHaveTextContent(/nothing is sent/i);
  });

  it("shows a masked hint, not the key, and no banner when a key is stored", async () => {
    render(<SettingsPanel api={makeApi(withKey)} />);
    const stored = await screen.findByTestId("stored-key");
    expect(stored).toHaveTextContent("••••abcd");
    expect(stored).not.toHaveTextContent("...abcd");
    expect(screen.queryByTestId("metrics-only-banner")).toBeNull();
  });

  it("never renders the key after save and clears the input", async () => {
    const api = makeApi(chosen, withKey);
    render(<SettingsPanel api={api} />);
    const input = (await screen.findByLabelText(/API key/)) as HTMLInputElement;
    expect(input.type).toBe("password");
    fireEvent.change(input, { target: { value: SECRET } });
    fireEvent.click(screen.getByRole("button", { name: "Save key" }));
    await screen.findByText("Key saved.");
    expect(api.save).toHaveBeenCalledWith(expect.objectContaining({ api_key: SECRET, llm_provider: "openai" }));
    expect(document.body.innerHTML).not.toContain(SECRET);
    expect(document.body.innerHTML).not.toContain("1234567890");
    expect((screen.getByLabelText(/Replace key/) as HTMLInputElement).value).toBe("");
  });

  it("clears a stored key and returns to the Metrics-Only banner", async () => {
    const api = makeApi(withKey, empty);
    render(<SettingsPanel api={api} />);
    fireEvent.click(await screen.findByRole("button", { name: "Clear key" }));
    await waitFor(() => expect(screen.getByTestId("metrics-only-banner")).toBeInTheDocument());
    expect(api.save).toHaveBeenCalledWith(expect.objectContaining({ api_key: "" }));
  });

  it("saves the provider choice, including the keyless Codex CLI option", async () => {
    const api = makeApi(empty, { ...empty, llm_provider: "codex_cli" });
    render(<SettingsPanel api={api} />);
    expect(await screen.findByRole("button", { name: "Save key" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText(/AI provider/), { target: { value: "codex_cli" } });
    await screen.findByText("Provider saved.");
    expect(api.save).toHaveBeenCalledWith(expect.objectContaining({ llm_provider: "codex_cli" }));
    expect(screen.getByTestId("codex-note")).toBeInTheDocument();
    expect(screen.queryByTestId("metrics-only-banner")).toBeNull();
  });

  it("saves the Metrics-Only toggle", async () => {
    const api = makeApi(withKey, { ...withKey, metrics_only: true });
    render(<SettingsPanel api={api} />);
    fireEvent.click(await screen.findByLabelText(/Metrics-Only \(never send/));
    await waitFor(() => expect(api.save).toHaveBeenCalledWith(expect.objectContaining({ metrics_only: true })));
    expect(await screen.findByTestId("metrics-only-banner")).toBeInTheDocument();
  });

  it("does not echo the typed key in an error state either", async () => {
    const api = makeApi(chosen);
    api.save.mockRejectedValue(new Error(`bad ${SECRET}`));
    render(<SettingsPanel api={api} />);
    fireEvent.change(await screen.findByLabelText(/API key/), { target: { value: SECRET } });
    fireEvent.click(screen.getByRole("button", { name: "Save key" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/could not be saved/);
    expect(document.body.innerHTML).not.toContain(SECRET);
  });
});
