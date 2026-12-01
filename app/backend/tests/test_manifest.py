from coach.config import load_config
from coach.gating import manifest as m
from coach.gating.manifest import Exclusion, build_manifest, manifest_entries

COPY = {
    k: f"copy:{k}"
    for k in (
        *m.ALWAYS_EXCLUDED, m.NO_VIDEO, m.FRAMING_SKIP_B1, m.NO_PDF_TRACK_A, m.NO_PDF_TRACK_B,
        m.VOICE_ONLY_SLIDES, m.METRICS_ONLY_LLM_OFF, m.S3_UNAVAILABLE,
        m.S3_DISCOURSE_MARKERS, m.SPEECH_ONLY_OVERRIDE,
    )
} | {m.D2_AUTO_SYNC_UNAVAILABLE: "d2 {metric} unavailable"} | {m.BLOCKED_DETECTOR: "blocked {metric}", m.ANALYZER_FAILED: "{metric} failed: {reason}"}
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
        m.NO_PDF_TRACK_A, m.NO_PDF_TRACK_B,
        m.VOICE_ONLY_SLIDES, m.METRICS_ONLY_LLM_OFF, m.S3_UNAVAILABLE,
        m.BLOCKED_DETECTOR, m.ANALYZER_FAILED, m.S3_DISCOURSE_MARKERS,
    }
    assert keys <= set(copy)
    out = build_manifest(cfg, metrics_only=True, framing_ok=False, framing_skip_reason="r")
    assert out and not any(k in line for line in out for k in keys)


SLIDE_B1_KEYS = {
    m.NO_VIDEO, m.FRAMING_SKIP_B1, m.VOICE_ONLY_SLIDES, m.NO_PDF_TRACK_A, m.NO_PDF_TRACK_B,
}


def test_speech_only_override_line_and_no_visual_lines():
    ctx = {
        "speech_only": True, "has_video": False, "framing_ok": False,
        "voice_only": True, "has_pdf": False,
    }
    k = keys(**ctx)
    assert m.SPEECH_ONLY_OVERRIDE in k
    assert not (SLIDE_B1_KEYS & k)
    out = build_manifest(CFG, **ctx)
    assert "copy:speech_only_override" in out
    assert not any(f"copy:{x}" in out for x in SLIDE_B1_KEYS)
    # Without the override the visual lines return and the override line is absent.
    k2 = keys(has_video=False, has_pdf=False)
    assert m.SPEECH_ONLY_OVERRIDE not in k2 and {m.NO_VIDEO, m.NO_PDF_TRACK_A} <= k2


def test_d2_auto_sync_unavailable_renders_configured_copy():
    cfg, _ = load_config()
    out = build_manifest(cfg, exclusions=[Exclusion(m.D2_AUTO_SYNC_UNAVAILABLE, "D2")])
    line = next(x for x in out if "automatic slide sync" in x)
    assert "D2" in line
    assert "type" not in line.lower() and "enter" not in line.lower()


def test_new_copy_has_no_judgement_or_manual_timestamp_wording():
    cfg, _ = load_config()
    copy = cfg["copy"]["not_assessed"]
    for key in (m.SPEECH_ONLY_OVERRIDE, m.D2_AUTO_SYNC_UNAVAILABLE, "slide_sync_low_confidence"):
        text = copy[key].lower()
        for banned in (
            "good", "bad", "poor", "aim for", "type in", "typing", "type ", "enter",
            "not included yet", "in this version", "yet",
        ):
            assert banned not in text, (key, banned)
    assert cfg["intake"]["goal_max_chars"] == 8000


def test_slide_sync_copy_names_both_skipped_metrics_and_current_state():
    cfg, _ = load_config()
    copy = cfg["copy"]["not_assessed"]
    assert "slide_dwell_time" not in copy  # D3 is measured now; nothing emits this key
    for key in (m.D2_AUTO_SYNC_UNAVAILABLE, "slide_sync_low_confidence"):
        line = build_manifest(cfg, exclusions=[Exclusion(key, "D2")])[-1]
        assert "D2" in line and "D3" in line and "time per slide" in line
    unavailable = copy[m.D2_AUTO_SYNC_UNAVAILABLE]
    assert "was not available for this run" in unavailable


def test_reason_codes_decode_to_plain_sentences():
    cfg, _ = load_config()
    out = build_manifest(cfg, framing_ok=False, framing_skip_reason="wrists_not_in_frame_or_low_visibility")
    assert any("Your hands weren't reliably visible in the frame." in line for line in out)
    out = build_manifest(cfg, framing_ok=False, framing_skip_reason="some_unknown_code")
    text = " ".join(out)
    assert "some_unknown_code" not in text
    assert cfg["legend"]["reasons"]["generic"] in text


def test_manifest_lines_never_lead_with_a_bare_metric_id():
    cfg, _ = load_config()
    out = build_manifest(
        cfg,
        blocked_metrics=["S4"],
        exclusions=[
            (m.ANALYZER_FAILED, "B2"),
            Exclusion(m.ANALYZER_FAILED, "D1a and D1c", "the PDF is password-protected"),
            Exclusion(m.ANALYZER_FAILED, "X9", "some_unknown_code"),
        ],
    )
    joined = " ".join(out)
    assert "Pitch variation (S4) was not shown" in joined
    assert "Illustrative gestures (B2) could not be computed" in joined
    assert "Slide clutter and Slide contrast (D1a and D1c) could not be computed" in joined
    assert "Other measurement (X9) could not be computed" in joined
    assert "some_unknown_code" not in joined


def test_legend_config_covers_every_lane_badge_and_name():
    legend = load_config()[0]["legend"]
    assert set(legend["tiers"]) == {"E1", "E2", "E3", "E4"}
    assert set(legend["statuses"]) == {"M1", "M2", "M3"}
    for metric in ("S1", "S2", "S3", "S4", "S5", "B1", "B2", "B3", "D1", "D1a", "D1b", "D1c", "D2", "D3"):
        assert metric in legend["metric_names"]
    for lane in (*legend["metric_names"], "notes", "checklist"):
        if lane in legend["timeline"]["lanes"]:
            assert legend["timeline"]["lanes"][lane]["unit"]
    banned = __import__("re").compile(r"\b(good|bad|poor)\b|aim for", __import__("re").I)
    assert not banned.search(str(legend))
