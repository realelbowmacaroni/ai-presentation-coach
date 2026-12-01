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

  it("shows an unticked Keep the video checkbox with the served copy and saves it (#326)", async () => {
    const view = {
      ...empty,
      keep_media_copy: { label: "Keep the video after measuring", detail: "Served detail text." },
    } as SettingsView;
    const api = makeApi(view, { ...view, keep_media_default: true });
    render(<SettingsPanel api={api} />);
    const box = await screen.findByRole("checkbox", { name: "Keep the video after measuring" });
    expect(box).not.toBeChecked();
    expect(screen.getByText("Served detail text.")).toBeInTheDocument();
    fireEvent.click(box);
    await waitFor(() => expect(api.save).toHaveBeenCalledTimes(1));
    expect(api.save.mock.calls[0][0]).toEqual({ keep_media_default: true, metrics_only: false });
    await waitFor(() =>
      expect(screen.getByRole("checkbox", { name: "Keep the video after measuring" })).toBeChecked(),
    );
  });

  it("saves the Metrics-Only toggle", async () => {
    const api = makeApi(withKey, { ...withKey, metrics_only: true });
    render(<SettingsPanel api={api} />);
    fireEvent.click(await screen.findByLabelText(/Metrics-Only \(no AI or filler services/));
    await waitFor(() => expect(api.save).toHaveBeenCalledWith(expect.objectContaining({ metrics_only: true })));
    expect(await screen.findByTestId("metrics-only-banner")).toBeInTheDocument();
  });

  it("does not save a provider picked but not confirmed when Metrics-Only is toggled (#316)", async () => {
    const api = makeApi(withKey, { ...withKey, metrics_only: true });
    render(<SettingsPanel api={api} />);
    fireEvent.change(await screen.findByLabelText("AI provider"), { target: { value: "openai" } });
    fireEvent.click(screen.getByLabelText(/Metrics-Only \(no AI or filler services/));
    await waitFor(() => expect(api.save).toHaveBeenCalled());
    expect(api.save.mock.calls[0][0]).toEqual({ keep_media_default: false, metrics_only: true });
  });

  it("still saves the picked provider with Use this provider", async () => {
    const api = makeApi(withKey);
    render(<SettingsPanel api={api} />);
    fireEvent.change(await screen.findByLabelText("AI provider"), { target: { value: "openai" } });
    fireEvent.click(screen.getByRole("button", { name: "Use this provider" }));
    await waitFor(() => expect(api.save).toHaveBeenCalledWith(expect.objectContaining({ llm_provider: "openai" })));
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
});

const testCopy = {
  button: "Test key",
  button_busy: "Testing...",
  failed_to_run: "The key could not be tested. Try again.",
  unsaved_provider: "Choose Use this provider first, then test its key.",
  reasons: {
    ok: "Key works. {provider} accepted a tiny test request.",
    metrics_only: "Test key is off because Metrics-Only is on.",
    no_key: "No key is saved for {provider}.",
    busy: "{provider} is busy or could not be reached.",
    no_credit: "Your {provider} account has no API credit left.",
    bad_key: "{provider} did not accept this key.",
    provider_error: "{provider} declined the request or returned an error.",
  },
};

describe("SettingsPanel Test key", () => {
  function withTest(view: SettingsView, reason: string) {
    return {
      load: vi.fn().mockResolvedValue({ ...view, test_key_copy: testCopy }),
      save: vi.fn().mockResolvedValue(view),
      testKey: vi.fn().mockResolvedValue({ ok: reason === "ok", reason }),
    } satisfies SettingsApi;
  }

  it.each([
    ["ok", /Key works\. Google Gemini accepted/],
    ["bad_key", /Google Gemini did not accept this key/],
    ["no_credit", /Google Gemini account has no API credit/],
    ["busy", /Google Gemini is busy/],
    ["provider_error", /Google Gemini declined/],
  ])("calls the endpoint and shows the served copy for %s", async (reason, text) => {
    const api = withTest(withKey, reason);
    render(<SettingsPanel api={api} />);
    fireEvent.click(await screen.findByRole("button", { name: "Test key" }));
    expect(await screen.findByTestId("test-key-result")).toHaveTextContent(text);
    expect(api.testKey).toHaveBeenCalledTimes(1);
    expect(document.body.textContent).not.toContain(SECRET);
  });

  it("clears an old result when another provider is picked (#316)", async () => {
    const api = withTest(withKey, "ok");
    render(<SettingsPanel api={api} />);
    fireEvent.click(await screen.findByRole("button", { name: "Test key" }));
    await screen.findByTestId("test-key-result");
    fireEvent.change(screen.getByLabelText("AI provider"), { target: { value: "openai" } });
    expect(screen.queryByTestId("test-key-result")).toBeNull();
  });

  it("is disabled in Metrics-Only with the served reason and makes no call", async () => {
    const api = withTest({ ...withKey, metrics_only: true }, "ok");
    render(<SettingsPanel api={api} />);
    const button = await screen.findByRole("button", { name: "Test key" });
    expect(button).toBeDisabled();
    expect(screen.getByTestId("test-key-off")).toHaveTextContent(/Metrics-Only is on/);
    fireEvent.click(button);
    expect(api.testKey).not.toHaveBeenCalled();
  });

  it("shows the served failure line when the request itself fails", async () => {
    const api = withTest(withKey, "ok");
    api.testKey.mockRejectedValue(new Error("network"));
    render(<SettingsPanel api={api} />);
    fireEvent.click(await screen.findByRole("button", { name: "Test key" }));
    expect(await screen.findByTestId("test-key-result")).toHaveTextContent(testCopy.failed_to_run);
  });

  it("has no Test key button when no key is saved", async () => {
    render(<SettingsPanel api={withTest(empty, "ok")} />);
    await screen.findByTestId("stored-key");
    expect(screen.queryByRole("button", { name: "Test key" })).toBeNull();
  });
});

