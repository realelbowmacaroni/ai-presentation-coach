import re

import pytest

from coach.config import load_config
from coach.gating import axes
from coach.schemas import Event

CFG, _ = load_config()
BAD = re.compile(r"\b(good|bad|poor)\b", re.IGNORECASE)


def ev(metric="S1", tier="E4", status="M2", display="measured", **kw):
    extra = {"v1_passed": True} if status == "M1" else {}
    return Event(
        id="e1", metric=metric, t_start=0, t_end=1, evidence_tier=tier,
        measurement_status=status, display=display, pipeline_version="0.1.0",
        config_hash="h", **extra, **kw,
    )


def test_default_status_is_m2():
    assert axes.DEFAULT_STATUS == "M2"
    assert axes.status_for("S1", "0.1.0") == "M2"
    assert axes.classify(ev(), CFG).status == "M2"


def test_m1_needs_v1_record_with_pipeline_version():
    rec = axes.V1Record("S1", "0.1.0")
    assert axes.status_for("S1", "0.1.0", [rec]) == "M1"
    assert axes.status_for("S1", "0.2.0", [rec]) == "M2"
    assert axes.status_for("S2", "0.1.0", [rec]) == "M2"
    assert axes.status_for("S1", "0.1.0", [axes.V1Record("S1", "0.1.0", passed=False)]) == "M2"
    assert axes.classify(ev("S1", status="M1"), CFG, v1_records=[]).status == "M2"
    assert axes.classify(ev("S1"), CFG, v1_records=[rec]).status == "M1"


def test_m3_is_blocked():
    assert axes.status_for("S3", "0.1.0", blocked=True) == "M3"
    d = axes.classify(ev("S3", "E4", "M3", "experimental"), CFG)
    assert d.blocked and d.bucket == axes.DROPPED and d.caveat_text is None
    assert axes.classify(ev("S3", "E4", "M3"), CFG, v1_records=[axes.V1Record("S3", "0.1.0")]).blocked


def test_buckets():
    assert axes.classify(ev("S1"), CFG).bucket == axes.MEASURED
    assert axes.classify(ev("S3", display="experimental"), CFG).bucket == axes.EXPERIMENTAL
    assert axes.classify(ev("D2", "E3", display="experimental"), CFG).bucket == axes.EXPERIMENTAL
    assert axes.classify(ev("B4", display="shadow"), CFG).bucket == axes.SHADOW
    assert axes.classify(ev("D4"), CFG).bucket == axes.NOT_ASSESSED
    assert axes.classify(ev("G-CHK", "E2"), CFG).bucket == axes.AI_ASSISTED


def test_caveat_read_from_config():
    d = axes.classify(ev("S1"), CFG)
    assert d.caveat_key == "wpm_no_target"
    assert d.caveat_text == CFG["caveats"]["wpm_no_target"]
    assert axes.classify(ev("S1", caveat_key="pause_descriptive"), CFG).caveat_key == "pause_descriptive"
    assert axes.classify(ev("S1"), {"caveats": {}}).caveat_text is None


def test_d1b_uses_assertion_evidence_caveat():
    assert axes.caveat_key_for("D1b") == "assertion_evidence"
    d = axes.classify(ev("D1b", "E3"), CFG)
    assert d.caveat_key == "assertion_evidence"
    assert d.caveat_text == CFG["caveats"]["assertion_evidence"]


@pytest.mark.parametrize("metric", ["S1", "S2", "S3", "S4", "B1", "D1a", "D1c", "D2", "D3", "G-CHK"])
@pytest.mark.parametrize("tier", ["E1", "E2", "E3", "E4"])
def test_e3_e4_never_labelled_good_bad_poor(metric, tier):
    d = axes.classify(ev(metric, tier), CFG)
    assert not BAD.search(d.wording)
    assert not BAD.search(d.caveat_text or "")
    if tier in ("E3", "E4"):
        assert d.wording == axes.YOUR_CALL
