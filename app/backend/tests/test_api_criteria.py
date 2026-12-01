import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from coach.api.criteria import router
from coach.config import load_config
from coach.slots import CriteriaDraft
from coach.testing.fakes import FakeLLM

CFG = load_config()[0]
LIMITS = CFG["criteria"]
GOAL_MAX = int(CFG["intake"]["goal_max_chars"])


class RecordingLLM(FakeLLM):
    def __init__(self):
        self.requests = []

    def draft_criteria(self, request):
        self.requests.append(request)
        return super().draft_criteria(request)


def make(llm=None, factory_returns_none=False):
    calls = {"n": 0}

    def factory(config):
        calls["n"] += 1
        return None if factory_returns_none else llm

    app = FastAPI()
    app.include_router(router, prefix="/api")
    app.state.llm_factory = factory
    return TestClient(app), calls


def test_draft_happy_path_uses_slot_g_and_config_limits():
    llm = RecordingLLM()
    c, calls = make(llm)
    r = c.post("/api/criteria/draft", json={"goal": "  Open with a hook. Close with a summary.  "})
    assert r.status_code == 200
    body = r.json()
    assert body["available"] is True
    assert body["ai_tag"] == LIMITS["ai_tag"] == "AI-assisted, unvalidated"
    assert body["prompt_version"] == "fake-crit-0"
    assert 0 < len(body["criteria"]) <= int(LIMITS["max_items"])
    assert all(len(i) <= int(LIMITS["max_chars_per_item"]) for i in body["criteria"])
    assert calls["n"] == 1
    req = llm.requests[0]
    assert req.goal == "Open with a hook. Close with a summary."
    assert (req.max_items, req.max_chars_per_item) == (
        int(LIMITS["max_items"]),
        int(LIMITS["max_chars_per_item"]),
    )
    assert "score" not in body and "overall_score" not in body


def test_metrics_only_never_touches_factory_or_llm():
    llm = RecordingLLM()
    c, calls = make(llm)
    r = c.post("/api/criteria/draft", json={"goal": "A goal", "metrics_only": True})
    assert r.status_code == 200
    body = r.json()
    assert body["available"] is False and body["reason"] == "metrics_only"
    assert body["message"] == LIMITS["unavailable_copy"]["metrics_only"] and body["criteria"] == []
    assert body["ai_tag"] == LIMITS["ai_tag"]
    assert calls["n"] == 0 and llm.requests == []


def test_no_llm_is_unavailable():
    c, calls = make(factory_returns_none=True)
    body = c.post("/api/criteria/draft", json={"goal": "A goal"}).json()
    assert body["available"] is False and body["reason"] == "provider_error"
    assert body["criteria"] == [] and calls["n"] == 1


def test_failure_is_unavailable_and_hides_exception_text():
    class Boom(FakeLLM):
        def draft_criteria(self, request):
            raise RuntimeError("secret-provider-detail sk-123")

    c, _ = make(Boom())
    r = c.post("/api/criteria/draft", json={"goal": "A goal"})
    assert r.status_code == 200
    assert r.json()["available"] is False and r.json()["reason"] == "provider_error"
    assert "secret-provider-detail" not in r.text and "sk-123" not in r.text


def test_factory_exception_is_failed_too():
    app = FastAPI()
    app.include_router(router, prefix="/api")

    def factory(config):
        raise RuntimeError("no keyring")

    app.state.llm_factory = factory
    r = TestClient(app).post("/api/criteria/draft", json={"goal": "x"})
    assert r.json()["reason"] == "provider_error" and "keyring" not in r.text


def test_returned_list_is_cleaned_again():
    mx, mc = int(LIMITS["max_items"]), int(LIMITS["max_chars_per_item"])

    class Messy(FakeLLM):
        def draft_criteria(self, request):
            items = ("  ok  ", "", "   ", "x" * (mc + 1)) + tuple(f"c{i}" for i in range(mx + 5))
            return CriteriaDraft(items, "m", "v")

    c, _ = make(Messy())
    body = c.post("/api/criteria/draft", json={"goal": "g"}).json()
    assert body["criteria"][0] == "ok"
    assert len(body["criteria"]) == mx
    assert all(i and len(i) <= mc for i in body["criteria"])


@pytest.mark.parametrize("goal", ["", "   \n ", "x" * (GOAL_MAX + 1)])
def test_empty_or_overlong_goal_is_422_and_factory_not_called(goal):
    c, calls = make(RecordingLLM())
    assert c.post("/api/criteria/draft", json={"goal": goal}).status_code == 422
    assert calls["n"] == 0


def test_goal_at_limit_is_accepted():
    c, _ = make(RecordingLLM())
    r = c.post("/api/criteria/draft", json={"goal": "x" * GOAL_MAX})
    assert r.status_code == 200 and r.json()["available"] is True

def test_saved_metrics_only_setting_blocks_drafting_server_side():
    from types import SimpleNamespace

    llm = RecordingLLM()
    c, calls = make(llm)
    c.app.state.settings_state = SimpleNamespace(metrics_only=True)
    r = c.post("/api/criteria/draft", json={"goal": "A goal", "metrics_only": False})
    assert r.status_code == 200
    assert r.json()["available"] is False and r.json()["reason"] == "metrics_only"
    assert calls["n"] == 0 and llm.requests == []

# ---- POST /criteria/extract -------------------------------------------------

INTAKE = CFG["intake"]
COPY = INTAKE["rubric_copy"]
MAX_BYTES = int(INTAKE["rubric_max_bytes"])


def extract(c, name, data, content_type="application/octet-stream"):
    return c.post("/api/criteria/extract", files={"file": (name, data, content_type)})


def make_pdf(*page_texts):
    pymupdf = pytest.importorskip("pymupdf")
    doc = pymupdf.open()
    for text in page_texts:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text)
    try:
        return doc.tobytes()
    finally:
        doc.close()


def test_extract_txt_happy_path_strips_and_reports_chars():
    c, calls = make(RecordingLLM())
    r = extract(c, "rubric.txt", b"  1. Open with a hook.\n2. Close with a summary.  \n")
    assert r.status_code == 200
    assert r.json() == {
        "text": "1. Open with a hook.\n2. Close with a summary.",
        "chars": len("1. Open with a hook.\n2. Close with a summary."),
    }
    assert calls["n"] == 0


def test_extract_md_happy_path_and_uppercase_suffix():
    c, _ = make(RecordingLLM())
    r = extract(c, "Rubric.MD", b"# Rubric\n- Clear opening\n")
    assert r.status_code == 200
    assert r.json()["text"] == "# Rubric\n- Clear opening"


def test_extract_handles_utf8_bom_and_non_ascii():
    c, _ = make(RecordingLLM())
    r = extract(c, "rubric.txt", b"\xef\xbb\xbf" + "Caf\u00e9 intro".encode())
    assert r.status_code == 200
    assert r.json()["text"] == "Caf\u00e9 intro"


def test_extract_pdf_happy_path():
    data = make_pdf("Open with a hook", "Close with a summary")
    c, _ = make(RecordingLLM())
    r = extract(c, "rubric.pdf", data, "application/pdf")
    assert r.status_code == 200
    body = r.json()
    assert "Open with a hook" in body["text"] and "Close with a summary" in body["text"]
    assert body["chars"] == len(body["text"])


def test_extract_pdf_unavailable_uses_config_copy(monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "pymupdf", None)  # import now raises ImportError
    c, _ = make(RecordingLLM())
    r = extract(c, "rubric.pdf", b"%PDF-1.4 anything")
    assert r.status_code == 422
    assert r.json() == {"detail": COPY["pdf_unavailable"]}


def test_extract_text_files_work_without_pdf_support(monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "pymupdf", None)
    c, _ = make(RecordingLLM())
    assert extract(c, "rubric.txt", b"plain text").status_code == 200


def test_extract_corrupt_pdf_is_unreadable_without_library_details():
    pytest.importorskip("pymupdf")
    c, _ = make(RecordingLLM())
    r = extract(c, "rubric.pdf", b"this is not a pdf at all")
    assert r.status_code == 422
    assert r.json() == {"detail": COPY["unreadable"]}


def test_extract_bad_type():
    c, _ = make(RecordingLLM())
    for name in ("rubric.docx", "rubric", "rubric.txt.exe"):
        r = extract(c, name, b"text")
        assert r.status_code == 422 and r.json() == {"detail": COPY["bad_type"]}
    for ext in INTAKE["rubric_types"]:
        assert ext in COPY["bad_type"]


def test_extract_no_file_is_422():
    c, _ = make(RecordingLLM())
    assert c.post("/api/criteria/extract").status_code == 422


def test_extract_empty_file():
    c, _ = make(RecordingLLM())
    r = extract(c, "rubric.txt", b"")
    assert r.status_code == 422 and r.json() == {"detail": COPY["empty"]}


def test_extract_too_big(monkeypatch):
    import coach.api.criteria as mod

    small = {**CFG, "intake": {**INTAKE, "rubric_max_bytes": 100}}
    monkeypatch.setattr(mod, "load_config", lambda: (small, "h"))
    c, _ = make(RecordingLLM())
    assert extract(c, "rubric.txt", b"x" * 100).status_code == 200
    r = extract(c, "rubric.txt", b"x" * 101)
    assert r.status_code == 422 and r.json() == {"detail": COPY["too_big"]}


def test_extract_too_big_with_real_limit():
    c, _ = make(RecordingLLM())
    r = extract(c, "rubric.txt", b"x" * (MAX_BYTES + 1))
    assert r.status_code == 422 and r.json() == {"detail": COPY["too_big"]}


def test_extract_whitespace_only_text_has_no_text():
    c, _ = make(RecordingLLM())
    r = extract(c, "rubric.md", b" \n\t \r\n ")
    assert r.status_code == 422 and r.json() == {"detail": COPY["no_text"]}


def test_extract_blank_pdf_page_has_no_text():
    data = make_pdf("")
    c, _ = make(RecordingLLM())
    r = extract(c, "scan.pdf", data, "application/pdf")
    assert r.status_code == 422 and r.json() == {"detail": COPY["no_text"]}


def test_extract_too_long_but_exact_limit_ok():
    c, _ = make(RecordingLLM())
    assert extract(c, "rubric.txt", b"x" * GOAL_MAX).status_code == 200
    r = extract(c, "rubric.txt", b"x" * (GOAL_MAX + 1))
    assert r.status_code == 422 and r.json() == {"detail": COPY["too_long"]}


def test_extract_invalid_utf8_is_unreadable():
    c, _ = make(RecordingLLM())
    r = extract(c, "rubric.txt", b"ok \xff\xfe\x80 broken")
    assert r.status_code == 422 and r.json() == {"detail": COPY["unreadable"]}


def test_extract_works_in_metrics_only_and_never_calls_slot_g():
    from types import SimpleNamespace

    llm = RecordingLLM()
    c, calls = make(llm)
    c.app.state.settings_state = SimpleNamespace(metrics_only=True)
    r = extract(c, "rubric.txt", b"Open with a hook.")
    assert r.status_code == 200 and r.json()["text"] == "Open with a hook."
    assert calls["n"] == 0 and llm.requests == []


def test_extract_writes_nothing_to_disk(tmp_path, monkeypatch):
    import tempfile

    work = tmp_path / "cwd"
    work.mkdir()
    spool = tmp_path / "tmp"
    spool.mkdir()
    monkeypatch.chdir(work)
    monkeypatch.setattr(tempfile, "tempdir", str(spool))
    c, _ = make(RecordingLLM())
    r = extract(c, "rubric.txt", b"Open with a hook.")
    assert r.status_code == 200
    assert list(work.iterdir()) == [] and list(spool.iterdir()) == []
    r = extract(c, "rubric.exe", b"nope")
    assert r.status_code == 422
    assert list(work.iterdir()) == [] and list(spool.iterdir()) == []


# ---------------------------------------------------- own timeout and retry (#321)


def test_criteria_has_its_own_short_limits_in_config():
    assert 0 < float(LIMITS["timeout_s"]) < float(CFG["llm"]["timeout_s"])
    assert int(LIMITS["retry_attempts"]) in (0, 1)  # at most one retry


def test_factory_gets_the_criteria_limits_and_shared_config_is_untouched():
    seen = []

    def factory(config):
        seen.append(config)
        return RecordingLLM()

    app = FastAPI()
    app.include_router(router, prefix="/api")
    app.state.llm_factory = factory
    assert TestClient(app).post("/api/criteria/draft", json={"goal": "g"}).json()["available"]
    llm = seen[0]["llm"]
    assert llm["timeout_s"] == float(LIMITS["timeout_s"])
    assert llm["retry"]["attempts"] == 1 + int(LIMITS["retry_attempts"])
    # the report-notes limits and the rest of the retry numbers are not changed for others
    assert CFG["llm"]["timeout_s"] != llm["timeout_s"]
    assert load_config()[0]["llm"]["retry"]["attempts"] == CFG["llm"]["retry"]["attempts"]
    assert llm["retry"]["base_delay_s"] == CFG["llm"]["retry"]["base_delay_s"]


def test_real_adapter_tries_at_most_twice_with_the_short_timeout(monkeypatch):
    from coach import pipeline
    from coach.analyzers.llm_byok import LLMTransportError

    class Store:
        def get_secret(self, provider):
            return "fake-key-not-real-123"

        def selected_provider(self):
            return "gemini"

    timeouts = []

    def transport(url, headers, body, timeout):
        timeouts.append(timeout)
        raise LLMTransportError("provider returned HTTP 503", status=503)

    def factory(config, store=None):
        llm, reason = pipeline.resolve_llm(config, False, store=Store(), transport=transport)
        llm._sleep = lambda s: None  # never really wait in a test
        return llm, reason

    monkeypatch.setattr("coach.api.criteria.default_llm_factory", factory)
    app = FastAPI()
    app.include_router(router, prefix="/api")
    body = TestClient(app).post("/api/criteria/draft", json={"goal": "g"}).json()
    assert body["available"] is False and body["reason"] == "busy"
    assert len(timeouts) == 1 + int(LIMITS["retry_attempts"]) <= 2
    assert set(timeouts) == {float(LIMITS["timeout_s"])}
