import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, draftCriteria, extractRubric, getAiInfo, getReport, getSettings, mediaUrl, parseReport, submitIntake, updateSettings } from "./api";

const base = {
  session_id: "s1",
  pipeline_version: "0.1.0",
  config_hash: "sha256:x",
  talk_type: "deck",
  context: "class",
  duration_s: 10,
  metrics: {},
  observations: [],
  not_assessed: [],
  errors: [],
};

afterEach(() => vi.unstubAllGlobals());

describe("parseReport", () => {
  it("accepts overall_score null", () => {
    expect(parseReport({ ...base, overall_score: null, events: [] }).overall_score).toBeNull();
  });

  it.each([0, 87, "A", undefined])("rejects overall_score %s", (score) => {
    expect(() => parseReport({ ...base, overall_score: score, events: [] })).toThrow(ApiError);
  });

  it("strips shadow ratings and M3 events", () => {
    const r = parseReport({
      ...base,
      overall_score: null,
      shadow_ratings: [{ area: "introduction", score: 3 }],
      events: [
        { id: "a", measurement_status: "M2" },
        { id: "b", measurement_status: "M3" },
      ],
    });
    expect(r.events.map((e) => e.id)).toEqual(["a"]);
    expect("shadow_ratings" in r).toBe(false);
  });
});

describe("getReport", () => {
  it("rejects a fetched payload with a non-null overall_score", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: true, json: async () => ({ ...base, overall_score: 80, events: [] }) }),
    );
    await expect(getReport("s1")).rejects.toThrow(/overall_score/);
  });
});

describe("submitIntake", () => {
  function stubFetch() {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ session_id: "s" }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    return fetchMock;
  }
  const sentForm = (fetchMock: ReturnType<typeof vi.fn>) => fetchMock.mock.calls[0][1].body as FormData;
  const req = {
    video: new File(["v"], "talk.mp4", { type: "video/mp4" }),
    consent: true,
    talkType: "voice_only" as const,
    setting: "class" as const,
  };

  it("sends delivery_override when set", async () => {
    const fetchMock = stubFetch();
    await submitIntake({ ...req, deliveryOverride: "props" });
    const form = sentForm(fetchMock);
    expect(form.get("delivery_override")).toBe("props");
    expect(form.has("slide_times")).toBe(false);
  });

  it.each([null, undefined])("omits delivery_override when %s", async (value) => {
    const fetchMock = stubFetch();
    await submitIntake({ ...req, deliveryOverride: value });
    const form = sentForm(fetchMock);
    expect(form.has("delivery_override")).toBe(false);
    expect(form.has("slide_times")).toBe(false);
  });

  it("sends a trimmed goal only when it has text", async () => {
    const fetchMock = stubFetch();
    await submitIntake({ ...req, goal: "  Explain it simply  " });
    expect(sentForm(fetchMock).get("goal")).toBe("Explain it simply");
  });

  it.each([null, undefined, "", "   "])("omits goal when %j", async (value) => {
    const fetchMock = stubFetch();
    await submitIntake({ ...req, goal: value });
    expect(sentForm(fetchMock).has("goal")).toBe(false);
  });

  it("sends approved_criteria as a JSON array only when non-empty", async () => {
    const fetchMock = stubFetch();
    await submitIntake({ ...req, approvedCriteria: ["Did I state the aim?", "Did I name the method?"] });
    expect(JSON.parse(sentForm(fetchMock).get("approved_criteria") as string)).toEqual([
      "Did I state the aim?",
      "Did I name the method?",
    ]);
  });

  it.each([null, undefined, []])("omits approved_criteria when %j", async (value) => {
    const fetchMock = stubFetch();
    await submitIntake({ ...req, approvedCriteria: value });
    expect(sentForm(fetchMock).has("approved_criteria")).toBe(false);
  });
});

describe("settings and AI info", () => {
  it("reads the extended settings and sends llm_provider on update", async () => {
    const body = {
      keep_media_default: false,
      metrics_only: false,
      llm_provider: "gemini",
      llm_providers: [{ id: "gemini", label: "Google Gemini", recommended: true, key_set: false }],
    };
    const fetchMock = vi.fn().mockImplementation(async () => new Response(JSON.stringify(body), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await expect(getSettings()).resolves.toEqual(body);
    await updateSettings({ keep_media_default: false, metrics_only: false, llm_provider: "openai" });
    const [url, init] = fetchMock.mock.calls[1];
    expect(url).toBe("/api/settings");
    expect(init.method).toBe("PUT");
    expect(JSON.parse(init.body)).toMatchObject({ llm_provider: "openai" });
  });

  it("fetches /api/ai", async () => {
    const body = { title: "t", lines: ["a"], provider: "gemini", provider_label: "G", provider_line: "p", key_set: false };
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await expect(getAiInfo()).resolves.toEqual(body);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/ai");
  });

  it("rejects /api/ai with ApiError on failure", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("{}", { status: 500 })));
    await expect(getAiInfo()).rejects.toMatchObject({ status: 500 });
  });
});

describe("draftCriteria", () => {
  it("posts the goal and metrics_only flag as JSON and returns the body", async () => {
    const body = { available: true, criteria: ["Did I state the aim?"], ai_tag: "AI-assisted, unvalidated", prompt_version: "v1" };
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } }),
    );
    vi.stubGlobal("fetch", fetchMock);
    await expect(draftCriteria("Explain the method", false)).resolves.toEqual(body);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/criteria/draft");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ goal: "Explain the method", metrics_only: false });
  });

  it("rejects with ApiError carrying the status on a 422", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("{}", { status: 422 })));
    await expect(draftCriteria("", false)).rejects.toMatchObject({ status: 422 });
  });
});

describe("extractRubric", () => {
  it("posts the file as the form field `file` to /criteria/extract and returns the body", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ text: "Be clear", chars: 8 }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const file = new File(["x"], "rubric.txt", { type: "text/plain" });
    await expect(extractRubric(file)).resolves.toEqual({ text: "Be clear", chars: 8 });
    expect(String(fetchMock.mock.calls[0][0])).toMatch(/\/criteria\/extract$/);
    expect(fetchMock.mock.calls[0][1].method).toBe("POST");
    expect((fetchMock.mock.calls[0][1].body as FormData).get("file")).toBeInstanceOf(File);
  });

  it("surfaces the 422 detail message", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: "No readable text." }), { status: 422 })),
    );
    await expect(extractRubric(new File(["x"], "a.pdf"))).rejects.toThrow("No readable text.");
  });

  it("falls back to a generic message when there is no detail", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("oops", { status: 500 })));
    await expect(extractRubric(new File(["x"], "a.pdf"))).rejects.toThrow(/could not be read/);
  });
});

describe("mediaUrl", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.resetModules();
  });

  it("uses no prefix without an API base", () => {
    expect(mediaUrl("a b")).toBe("/api/session/a%20b/media");
  });

  it("prefixes NEXT_PUBLIC_API_BASE", async () => {
    vi.stubEnv("NEXT_PUBLIC_API_BASE", "http://127.0.0.1:8000");
    vi.resetModules();
    const fresh = await import("./api");
    expect(fresh.mediaUrl("s1")).toBe("http://127.0.0.1:8000/api/session/s1/media");
  });
});
