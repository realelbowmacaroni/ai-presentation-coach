from coach.config import load_config
from coach.gating import manifest as m
from coach.gating.manifest import Exclusion, build_manifest, manifest_entries

COPY = {
    k: f"copy:{k}"
    for k in (
        *m.ALWAYS_EXCLUDED, m.NO_VIDEO, m.FRAMING_SKIP_B1, m.NO_PDF_TRACK_A, m.NO_PDF_TRACK_B,
        m.VOICE_ONLY_SLIDES, m.METRICS_ONLY_LLM_OFF, m.S3_UNAVAILABLE,
        m.S3_DISCOURSE_MARKERS,
    )
} | {m.BLOCKED_DETECTOR: "blocked {metric}", m.ANALYZER_FAILED: "{metric} failed: {reason}"}
CFG = {"copy": {"not_assessed": COPY}}


def keys(**ctx):
    return {e.key for e in manifest_entries(CFG, **ctx)}


def test_pip_skips_b1_listed():
    assert m.FRAMING_SKIP_B1 in keys(framing_ok=False, framing_skip_reason="pip")
    assert m.FRAMING_SKIP_B1 not in keys()
    assert "copy:framing_skip_b1" in build_manifest(CFG, framing_ok=False)


def test_no_pdf_lists_track_a():
    k = keys(has_pdf=False)
    assert {m.NO_PDF_TRACK_A, m.NO_PDF_TRACK_B} <= k
    assert m.NO_PDF_TRACK_A not in keys(has_pdf=True)


def test_voice_only_lists_slide_metrics_once():
    k = keys(voice_only=True, has_pdf=False)
    assert m.VOICE_ONLY_SLIDES in k and m.NO_PDF_TRACK_A not in k


def test_metrics_only_lists_llm_off():
    assert m.METRICS_ONLY_LLM_OFF in keys(metrics_only=True)
    assert m.METRICS_ONLY_LLM_OFF not in keys(metrics_only=False)


def test_s3_and_blocked_detectors():
    assert m.S3_UNAVAILABLE in keys(s3_available=False)
    assert "blocked B2" in build_manifest(CFG, blocked_metrics=["B2"])


def test_s3_discourse_markers_line_only_when_s3_runs():
    assert m.S3_DISCOURSE_MARKERS in keys(s3_available=True)
    assert "copy:s3_discourse_markers" in build_manifest(CFG)
    assert m.S3_DISCOURSE_MARKERS not in keys(s3_available=False)
    assert m.S3_DISCOURSE_MARKERS not in keys(blocked_metrics=["S3"])
    assert m.S3_DISCOURSE_MARKERS not in keys(s3_available=False, blocked_metrics=["S3"])
    # S3 analyzer failed (s3_available stays True): no count, so no line.
    assert m.S3_DISCOURSE_MARKERS not in keys(exclusions=[(m.ANALYZER_FAILED, "S3")])
    assert m.S3_DISCOURSE_MARKERS not in keys(exclusions=[Exclusion(m.ANALYZER_FAILED, "S3", "boom")])
    # A failure of a different analyzer does not hide it.
    assert m.S3_DISCOURSE_MARKERS in keys(exclusions=[(m.ANALYZER_FAILED, "S4")])


def test_accepts_analyzer_exclusions():
    out = build_manifest(
        CFG,
        exclusions=[
            Exclusion(m.FRAMING_SKIP_B1, "B1"),
            (m.ANALYZER_FAILED, "S2"),
            m.VOICE_ONLY_SLIDES,
            Exclusion(m.ANALYZER_FAILED, "S4", "boom"),
        ],
    )
    assert "S4 failed: boom" in out and "copy:framing_skip_b1" in out
    assert len(out) == len(set(out))


def test_never_empty_and_always_excluded():
    out = build_manifest(CFG)
    for k in ("overall_grade", "emotion_inference", "identity_inference"):
        assert f"copy:{k}" in out
    assert build_manifest({}) and build_manifest({"copy": {}})


def test_real_config_has_copy_for_every_key():
    cfg, _ = load_config()
    copy = cfg["copy"]["not_assessed"]
    keys = {
        *m.ALWAYS_EXCLUDED, m.NO_VIDEO, m.FRAMING_SKIP_B1,
        m.NO_PDF_TRACK_A, m.NO_PDF_TRACK_B, m.NO_SLIDE_TIMES,
        m.VOICE_ONLY_SLIDES, m.METRICS_ONLY_LLM_OFF, m.S3_UNAVAILABLE,
        m.BLOCKED_DETECTOR, m.ANALYZER_FAILED, m.S3_DISCOURSE_MARKERS,
    }
    assert keys <= set(copy)
    out = build_manifest(cfg, metrics_only=True, framing_ok=False, framing_skip_reason="r")
    assert out and not any(k in line for line in out for k in keys)
