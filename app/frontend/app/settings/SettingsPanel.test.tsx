import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import SettingsPanel from "./SettingsPanel";
import type { SettingsApi, SettingsView } from "./client";

const SECRET = "sk-test-SECRET-1234567890abcd";
const providers = [
  { id: "gemini", label: "Google Gemini", recommended: true, key_set: false },
  { id: "openai", label: "OpenAI (ChatGPT)", recommended: false, key_set: true },
  { id: "anthropic", label: "Anthropic (Claude)", recommended: false, key_set: false },
  { id: "openrouter", label: "OpenRouter", recommended: false, key_set: false },
];
const empty: SettingsView = {
  keep_media_default: false,
  metrics_only: false,
  api_key_set: false,
  api_key_masked: null,
  llm_provider: "gemini",
  llm_providers: providers,
};
const withKey: SettingsView = {
  keep_media_default: false,
  metrics_only: false,
  api_key_set: true,
  api_key_masked: "...abcd",
  llm_provider: "gemini",
  llm_providers: providers.map((p) => (p.id === "gemini" ? { ...p, key_set: true } : p)),
};

function makeApi(initial: SettingsView, afterSave?: SettingsView) {
  const api = {
    load: vi.fn().mockResolvedValue(initial),
    save: vi.fn().mockResolvedValue(afterSave ?? initial),
  };
  return api satisfies SettingsApi;
}

describe("SettingsPanel", () => {
  it("says AI notes are off, not Metrics-Only, when no key is set and the setting is off", async () => {
    render(<SettingsPanel api={makeApi({ ...empty, metrics_only: false })} />);
    const banner = await screen.findByTestId("metrics-only-banner");
    expect(banner).toHaveTextContent(/AI notes are off/i);
    expect(banner).toHaveTextContent(/AI service is not used/i);
    expect(banner).not.toHaveTextContent(/Metrics-Only/);
  });

  it("says Metrics-Only when the setting is actually on", async () => {
    render(<SettingsPanel api={makeApi({ ...empty, metrics_only: true })} />);
    const banner = await screen.findByTestId("metrics-only-banner");
    expect(banner).toHaveTextContent(/Metrics-Only\./);
    expect(banner).toHaveTextContent(/AI service is not used/i);
  });

  it("shows a masked hint, not the key, and no banner when a key is stored", async () => {
    render(<SettingsPanel api={makeApi(withKey)} />);
    const stored = await screen.findByTestId("stored-key");
    expect(stored).toHaveTextContent("••••abcd");
    expect(stored).not.toHaveTextContent("...abcd");
    expect(screen.queryByTestId("metrics-only-banner")).toBeNull();
  });

  it("never renders the key after save and clears the input", async () => {
    const api = makeApi(empty, withKey);
    render(<SettingsPanel api={api} />);
    const input = (await screen.findByLabelText(/API key/)) as HTMLInputElement;
    expect(input.type).toBe("password");
    fireEvent.change(input, { target: { value: SECRET } });
    fireEvent.click(screen.getByRole("button", { name: "Save key" }));
    await screen.findByText("Key saved.");
    expect(api.save).toHaveBeenCalledWith(expect.objectContaining({ api_key: SECRET }));
    expect(document.body.innerHTML).not.toContain(SECRET);
    expect(document.body.innerHTML).not.toContain("1234567890");
    expect((screen.getByLabelText(/API key/) as HTMLInputElement).value).toBe("");
  });

  it("clears a stored key and returns to the Metrics-Only banner", async () => {
    const api = makeApi(withKey, empty);
    render(<SettingsPanel api={api} />);
    fireEvent.click(await screen.findByRole("button", { name: "Clear key" }));
    await waitFor(() => expect(screen.getByTestId("metrics-only-banner")).toBeInTheDocument());
    expect(api.save).toHaveBeenCalledWith(expect.objectContaining({ api_key: "" }));
  });

  it("saves the Metrics-Only toggle", async () => {
    const api = makeApi(withKey, { ...withKey, metrics_only: true });
    render(<SettingsPanel api={api} />);
    fireEvent.click(await screen.findByLabelText(/Metrics-Only \(no AI or filler services/));
    await waitFor(() => expect(api.save).toHaveBeenCalledWith(expect.objectContaining({ metrics_only: true })));
    expect(await screen.findByTestId("metrics-only-banner")).toBeInTheDocument();
  });

  it("lists providers in server order with Gemini first, recommended and preselected", async () => {
    render(<SettingsPanel api={makeApi(empty)} />);
    const select = (await screen.findByLabelText("AI provider")) as HTMLSelectElement;
    const options = Array.from(select.options).map((o) => o.textContent);
    expect(options).toEqual([
      "Google Gemini (recommended)",
      "OpenAI (ChatGPT)",
      "Anthropic (Claude)",
      "OpenRouter",
    ]);
    expect(select.value).toBe("gemini");
  });

  it("preselects Gemini when the server reports no selection", async () => {
    render(<SettingsPanel api={makeApi({ ...empty, llm_provider: undefined })} />);
    expect(((await screen.findByLabelText("AI provider")) as HTMLSelectElement).value).toBe("gemini");
  });

  it("names the selected provider in the key label and status", async () => {
    render(<SettingsPanel api={makeApi(empty)} />);
    expect(await screen.findByLabelText("Google Gemini API key")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("AI provider"), { target: { value: "openai" } });
    expect(screen.getByLabelText("OpenAI (ChatGPT) API key")).toBeInTheDocument();
    expect(screen.getByTestId("stored-key")).toHaveTextContent("Stored key for OpenAI (ChatGPT)");
    expect(screen.getByTestId("stored-key")).not.toHaveTextContent("••••");
  });

  it("sends llm_provider with the key on save", async () => {
    const api = makeApi(empty, withKey);
    render(<SettingsPanel api={api} />);
    fireEvent.change(await screen.findByLabelText("AI provider"), { target: { value: "anthropic" } });
    fireEvent.change(screen.getByLabelText("Anthropic (Claude) API key"), { target: { value: SECRET } });
    fireEvent.click(screen.getByRole("button", { name: "Save key" }));
    await screen.findByText("Key saved.");
    expect(api.save).toHaveBeenCalledWith(
      expect.objectContaining({ llm_provider: "anthropic", api_key: SECRET }),
    );
  });

  it("explains what the AI does using the API copy", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            title: "What the AI does",
            lines: ["Line one.", "Line two."],
            provider: "gemini",
            provider_label: "Google Gemini",
            provider_line: "Your key is used only for Google Gemini.",
            key_set: true,
          }),
          { status: 200 },
        ),
      ),
    );
    render(<SettingsPanel api={makeApi(withKey)} />);
    expect(await screen.findByText("Line one.")).toBeInTheDocument();
    expect(screen.getByText("Your key is used only for Google Gemini.")).toBeInTheDocument();
    vi.unstubAllGlobals();
  });

  it("does not echo the typed key in an error state either", async () => {
    const api = makeApi(empty);
    api.save.mockRejectedValue(new Error(`bad ${SECRET}`));
    render(<SettingsPanel api={api} />);
    fireEvent.change(await screen.findByLabelText(/API key/), { target: { value: SECRET } });
    fireEvent.click(screen.getByRole("button", { name: "Save key" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/could not be saved/);
    expect(document.body.innerHTML).not.toContain(SECRET);
  });

  describe("Test key", () => {
    const okResult = { ok: true, reason: "ok", message: "Key works. Google Gemini accepted a tiny test request." };

    function apiWithTest(initial: SettingsView, result = okResult) {
      return { ...makeApi(initial), testKey: vi.fn().mockResolvedValue(result) };
    }

    it("is hidden until a key is stored", async () => {
      render(<SettingsPanel api={apiWithTest(empty)} />);
      await screen.findByTestId("stored-key");
      expect(screen.queryByRole("button", { name: "Test key" })).toBeNull();
    });

    it("runs the test and shows the plain result without the key", async () => {
      const api = apiWithTest(withKey);
      render(<SettingsPanel api={api} />);
      const btn = await screen.findByRole("button", { name: "Test key" });
      expect(btn).toBeEnabled();
      fireEvent.click(btn);
      expect(await screen.findByTestId("test-key-result")).toHaveTextContent(/Key works/);
      expect(api.testKey).toHaveBeenCalledTimes(1);
      expect(document.body.innerHTML).not.toContain(SECRET);
    });

    it("shows the reason when the test fails", async () => {
      const api = apiWithTest(withKey, {
        ok: false,
        reason: "bad_key",
        message: "Google Gemini did not accept this key.",
      });
      render(<SettingsPanel api={api} />);
      fireEvent.click(await screen.findByRole("button", { name: "Test key" }));
      expect(await screen.findByTestId("test-key-result")).toHaveTextContent(/did not accept/);
    });

    it("says it could not test when the request itself fails", async () => {
      const api = { ...makeApi(withKey), testKey: vi.fn().mockRejectedValue(new Error("x")) };
      render(<SettingsPanel api={api} />);
      fireEvent.click(await screen.findByRole("button", { name: "Test key" }));
      expect(await screen.findByTestId("test-key-result")).toHaveTextContent(/could not be tested/);
    });

    it("is disabled with a reason in Metrics-Only and makes no call", async () => {
      const api = apiWithTest({ ...withKey, metrics_only: true });
      render(<SettingsPanel api={api} />);
      const btn = await screen.findByRole("button", { name: "Test key" });
      expect(btn).toBeDisabled();
      expect(screen.getByTestId("test-key-off")).toHaveTextContent(/Metrics-Only is on/);
      fireEvent.click(btn);
      expect(api.testKey).not.toHaveBeenCalled();
    });
  });

  describe("opt-in Codex CLI provider", () => {
    const cli = {
      id: "codex_cli",
      label: "Codex CLI (testing)",
      recommended: false,
      key_set: false,
      needs_key: false,
    };
    const note = "Uses the codex command already signed in on this computer, so no key is needed.";
    const cliView: SettingsView = {
      ...empty,
      llm_provider: "codex_cli",
      llm_providers: [...providers, cli],
      cli_note: note,
    };

    it("lists the provider when the backend offers it", async () => {
      render(<SettingsPanel api={makeApi({ ...empty, llm_providers: [...providers, cli] })} />);
      expect(await screen.findByRole("option", { name: "Codex CLI (testing)" })).toBeInTheDocument();
    });

    it("does not list it when the backend does not", async () => {
      render(<SettingsPanel api={makeApi(empty)} />);
      await screen.findByLabelText("AI provider");
      expect(screen.queryByRole("option", { name: /Codex CLI/ })).toBeNull();
    });

    it("hides the key field, explains the CLI and offers a connection test", async () => {
      const api = { ...makeApi(cliView), testKey: vi.fn() };
      render(<SettingsPanel api={api} />);
      expect(await screen.findByTestId("cli-note")).toHaveTextContent(note);
      expect(screen.queryByLabelText(/API key/)).toBeNull();
      expect(screen.queryByTestId("stored-key")).toBeNull();
      expect(screen.queryByRole("button", { name: /Save key|Replace key|Clear key/ })).toBeNull();
      expect(screen.queryByTestId("metrics-only-banner")).toBeNull();
      expect(screen.getByRole("button", { name: "Test connection" })).toBeEnabled();
    });
  });
});
