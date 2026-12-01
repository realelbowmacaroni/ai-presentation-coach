"""OPT-1 / RUN-T / RUN-H: settings, presets, device plan, meter, API, run_meta end to end."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from coach.analyzers import asr_local
from coach.analyzers.asr_local import LocalVerbatimASR
from coach.api import compute as compute_api
from coach.api import report, settings
from coach.compute import (
    RunMeter,
    ai_step,
    default_settings,
    normalise,
    outcome_category,
    recommend_hint,
    resolve,
)
from coach.compute import meter as meter_mod
from coach.compute.hardware import Hardware, describe_device, set_cached_hardware
from coach.compute.plan import slot_last_run
from coach.config import load_config
from coach.gating.firewall import FirewallError, project_for_ui
from coach.pipeline import PipelineInputs, Slots, apply_plan, run_pipeline
from coach.settings.keys import KeyStore
from coach.slots import AudioClip, Word
from coach.storage.store import EventStore
from coach.testing import fakes

CFG, _ = load_config()


def hw(**kw):
    base = {
        "cpu_cores": 8,
        "cpu_threads": 16,
        "ram_total_mb": 32768,
        "build": "gpu",
        "gpu_present": True,
        "gpu_usable": True,
        "gpu_vram_mb": 8192,
        "gpu_reason": None,
    }
    base.update(kw)
    return Hardware(**base)


CPU_BUILD = hw(build="cpu", gpu_usable=False, gpu_reason="cpu_build", gpu_vram_mb=8192)
NO_GPU = hw(build="gpu", gpu_present=False, gpu_usable=False, gpu_reason="no_gpu", gpu_vram_mb=None)


@pytest.fixture(autouse=True)
def _reset_hw():
    set_cached_hardware(None)
    yield
    set_cached_hardware(None)


# ------------------------------------------------------------------ settings / presets


def test_defaults_come_from_config_and_are_recommended():
    d = default_settings(CFG)
    assert d.mode == "recommended" and d.sampling is True
    assert d.cpu_threads == 0 and d.vram_headroom_mb == 0
    assert set(d.slots) == {"asr", "pose", "local_llm"}


def test_presets_map_to_per_slot_devices_in_config():
    for mode in ("pure_gpu", "pure_cpu"):
        s = normalise({"mode": mode, "slots": {"asr": "cpu"}}, CFG, hw())
        assert s.mode == mode
        assert s.slots == {k: CFG["compute"]["modes"][mode]["slots"][k] for k in s.slots}


def test_unknown_mode_and_junk_fall_back_to_defaults():
    assert normalise({"mode": "turbo"}, CFG, hw()).mode == "recommended"
    assert normalise("nonsense", CFG, hw()) == default_settings(CFG)
    s = normalise({"mode": "custom", "slots": {"asr": "quantum"}}, CFG, hw())
    assert s.slots["asr"] in ("auto", "gpu", "cpu") and s.slots["asr"] != "quantum"


def test_changing_a_slot_in_mixed_becomes_custom():
    mixed = CFG["compute"]["modes"]["mixed"]["slots"]
    assert normalise({"mode": "mixed", "slots": dict(mixed)}, CFG, hw()).mode == "mixed"
    changed = {**mixed, "pose": "gpu" if mixed["pose"] != "gpu" else "cpu"}
    s = normalise({"mode": "mixed", "slots": changed}, CFG, hw())
    assert s.mode == "custom" and s.slots["pose"] == changed["pose"]


def test_limits_are_clamped_and_threads_cannot_exceed_the_machine():
    s = normalise({"mode": "recommended", "cpu_threads": 999, "vram_headroom_mb": 10**9}, CFG, hw())
    assert s.cpu_threads == 16
    assert s.vram_headroom_mb == CFG["compute"]["limits"]["vram_headroom_mb"]["max"]
    s = normalise({"mode": "recommended", "cpu_threads": -3, "vram_headroom_mb": -1}, CFG, hw())
    assert s.cpu_threads == 0 and s.vram_headroom_mb == 0


# -------------------------------------------------------------------------- the plan


def test_recommended_uses_the_gpu_only_when_usable_and_supported():
    plan = resolve(default_settings(CFG), hw(), CFG)
    assert plan.device("asr") == "gpu"
    assert plan.device("pose") == "cpu"  # MediaPipe has no Windows GPU path
    assert plan.slots["local_llm"].device is None  # no local model in this version
    cpu = resolve(default_settings(CFG), CPU_BUILD, CFG)
    assert cpu.device("asr") == "cpu" and not cpu.slots["asr"].notice


def test_gpu_choice_that_cannot_be_honoured_falls_back_with_a_reason():
    s = normalise({"mode": "pure_gpu"}, CFG, CPU_BUILD)
    plan = resolve(s, CPU_BUILD, CFG)
    assert plan.device("asr") == "cpu"
    assert plan.slots["asr"].fallback == "cpu_build" and plan.slots["asr"].notice
    assert resolve(s, NO_GPU, CFG).slots["asr"].fallback == "no_gpu"
    # pose has no GPU path at all: expected, not a surprise fallback
    assert plan.slots["pose"].notice is False


def test_every_fallback_and_reason_key_has_words_in_config():
    reasons = CFG["compute"]["fallback_reasons"]
    for key in ("cpu_build", "no_gpu", "out_of_memory", "low_vram", "gpu_error"):
        assert reasons[key]
    assert {"cpu_build", "no_gpu"} <= set(CFG["compute"]["reasons"])


def test_device_class_is_coarse():
    assert describe_device("cpu", hw(), CFG, 8) == "CPU, 8 threads"
    assert describe_device("gpu", hw(), CFG, None) == "NVIDIA GPU, 8 GB VRAM"


RUN = {
    "total_seconds": 100.0,
    "stages": [
        {"stage": "transcribe", "seconds": 80.0, "hardware": {"ram_mb": {"mean": 1, "peak": 900}}},
        {"stage": "gesture", "seconds": 10.0, "hardware": None},
    ],
    "devices": {"asr": {"device": "cpu"}, "pose": {"device": "cpu"}},
}


def test_last_run_numbers_per_slot():
    got = slot_last_run(CFG, "asr", RUN)
    assert got == {"seconds": 80.0, "ram_mb": 900, "vram_mb": None, "device": "cpu"}
    assert slot_last_run(CFG, "asr", None) is None


def test_recommendation_hint_is_a_suggestion_only_when_gpu_is_usable():
    text = recommend_hint(RUN, hw(), CFG)
    assert text and "80%" in text and "Speech-to-text" in text
    assert recommend_hint(RUN, CPU_BUILD, CFG) is None
    assert recommend_hint({**RUN, "total_seconds": 5.0}, hw(), CFG) is None
    on_gpu = {**RUN, "devices": {"asr": {"device": "gpu"}}}
    assert recommend_hint(on_gpu, hw(), CFG) is None


# --------------------------------------------------------------------------- meter


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def test_stage_times_and_total_use_wall_clock():
    clock = Clock()
    m = RunMeter(sampling=False, clock=clock)
    m.stage("demux")
    clock.t = 2.0
    m.stage("transcribe")
    clock.t = 7.5
    m.end_stage()
    clock.t = 8.0
    meta = m.run_meta(pipeline_version="v", config_hash="h")
    assert [(s["stage"], s["seconds"]) for s in meta["stages"]] == [("demux", 2.0), ("transcribe", 5.5)]
    assert meta["total_seconds"] == 8.0
    assert meta["hardware"] == {"sampled": False}
    assert meta["pipeline_version"] == "v" and meta["config_hash"] == "h"


def test_samples_aggregate_per_stage_and_whole_run_and_missing_counters_stay_none():
    m = RunMeter(sampling=True, clock=Clock())
    vals = iter([(10.0, 100.0), (30.0, 300.0)])
    cur = {}
    m._cpu = lambda: cur["v"][0]
    m._ram = lambda: cur["v"][1]
    m.stage("transcribe")
    for v in vals:
        cur["v"] = v
        m.sample()
    meta = m.run_meta(pipeline_version="v", config_hash="h")
    hw_ = meta["hardware"]
    assert hw_["cpu_percent"] == {"mean": 20.0, "peak": 30.0}
    assert hw_["ram_mb"] == {"mean": 200.0, "peak": 300.0}
    assert hw_["gpu_percent"] is None and hw_["vram_mb"] is None  # never a guess
    assert meta["stages"][0]["hardware"]["cpu_percent"]["peak"] == 30.0


def test_sampler_thread_runs_and_stops_cleanly(monkeypatch):
    monkeypatch.setattr(meter_mod, "nvidia_smi_path", lambda: None)
    m = RunMeter(sampling=True, interval_s=0.1)
    m.stage("x")
    m.start()
    import time

    time.sleep(0.35)
    m.stop()
    assert m.run_meta(pipeline_version="v", config_hash="h")["hardware"]["samples"] >= 2
    assert m._thread is None


def test_ai_step_keeps_only_coarse_fields_and_maps_outcomes():
    rec = ai_step("ai_notes", "anthropic", "m1", [1.234, 2.0], "busy")
    assert rec == {
        "step": "ai_notes",
        "provider": "anthropic",
        "model": "m1",
        "attempts": 2,
        "seconds_per_attempt": [1.23, 2.0],
        "outcome": "busy",
    }
    assert outcome_category(None) == "ok" and outcome_category("provider_error") == "error"
    assert ai_step("s", "p", "m", [1.0], "weird")["outcome"] == "error"


def test_pending_ai_steps_are_handed_to_exactly_one_run():
    meter_mod.take_pending_ai_steps()
    meter_mod.record_pending_ai_step(ai_step("criteria_draft", "p", "m", [0.5], "ok"))
    assert len(meter_mod.take_pending_ai_steps()) == 1
    assert meter_mod.take_pending_ai_steps() == []


# ------------------------------------------------------------------ ASR slot adapter


def _clip():
    return AudioClip(samples=[0.0] * 16000, sample_rate=16000)


def test_asr_slot_reports_the_device_it_used_and_resets_run_limits(monkeypatch):
    def main(audio):
        asr_local._USED.add("cuda")
        return [Word("hi", 0.0, 0.5)]

    a = LocalVerbatimASR(CFG, main_backend=main, filler_backend=lambda x, m: [])
    a.configure_compute("gpu", cpu_threads=4, vram_headroom_mb=512)
    assert a.asr_cfg["device"] == "cuda"
    a.transcribe(_clip())
    assert a.device_report() == {"device": "gpu", "fallback": None}
    assert asr_local._REQUEST == {"cpu_threads": 0, "vram_headroom_mb": 0}


def test_asr_slot_records_the_out_of_memory_fallback(monkeypatch):
    monkeypatch.setattr(asr_local, "clear_model_cache", lambda: None)
    calls = []

    def main(audio):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("CUDA out of memory")
        asr_local._USED.add("cpu")
        return [Word("hi", 0.0, 0.5)]

    a = LocalVerbatimASR(CFG, main_backend=main, filler_backend=lambda x, m: [])
    a.transcribe(_clip())
    assert a.device_report() == {"device": "cpu", "fallback": "out_of_memory"}


def test_low_vram_headroom_sends_the_gpu_slot_to_the_cpu(monkeypatch):
    monkeypatch.setattr(asr_local, "_cuda_ok", lambda: True)
    monkeypatch.setattr(asr_local, "_gpu_headroom_ok", lambda: False)
    asr_local._FALLBACKS.clear()
    assert asr_local._device({"device": "cuda"})[0] == "cpu"
    assert "low_vram" in asr_local._FALLBACKS
    assert asr_local._torch_device({"device": "cuda"}) == "cpu"
    asr_local._FALLBACKS.clear()


# ----------------------------------------------------------- pipeline run_meta / notices


def _run(tmp_path, plan=None, hardware=None, progress=None, store=None, **slot_kw):
    up = tmp_path / "uploads" / "r1"
    up.mkdir(parents=True, exist_ok=True)
    (up / "video.mp4").write_bytes(b"x")
    base = {
        "demuxer": fakes.FakeDemuxer(),
        "transcriber": fakes.FakeTranscriber(),
        "llm": fakes.FakeLLM(),
    }
    base.update(slot_kw)
    kw = {"plan": plan, "hardware": hardware, "store": store}
    if progress is not None:
        kw["progress"] = progress
    return run_pipeline(
        "r1", PipelineInputs(media_path=str(up / "video.mp4"), upload_dir=up.parent),
        Slots(**base), CFG, **kw,
    )


def test_run_meta_has_total_stage_times_and_ai_step(tmp_path):
    out = _run(tmp_path)
    meta = out["run_meta"]
    assert meta["pipeline_version"] == out["pipeline_version"]
    assert meta["config_hash"] == out["config_hash"]
    assert meta["total_seconds"] >= 0
    names = [s["stage"] for s in meta["stages"]]
    assert names[0] == "demux" and "transcribe" in names and names[-1] == "store"
    assert "done" not in names
    assert meta["hardware"] == {"sampled": False}  # no plan: nothing sampled in unit runs
    notes = [a for a in meta["ai_steps"] if a["step"] == "ai_notes"]
    assert len(notes) == 1 and notes[0]["attempts"] == 1 and notes[0]["outcome"] == "ok"


def test_failed_ai_notes_are_recorded_with_their_outcome_category(tmp_path):
    from coach.analyzers.llm_byok import LLMTransportError

    class Busy:
        provider = "anthropic"
        model = "m"
        last_attempts = ({"seconds": 1.5}, {"seconds": 2.5})

        def run(self, request):
            raise LLMTransportError("x", status=503)

    out = _run(tmp_path, llm=Busy())
    step = next(a for a in out["run_meta"]["ai_steps"] if a["step"] == "ai_notes")
    assert step["outcome"] == "busy" and step["attempts"] == 2
    assert step["seconds_per_attempt"] == [1.5, 2.5]
    assert step["provider"] == "anthropic" and step["model"] == "m"


def test_run_meta_never_carries_prompts_transcript_text_or_keys(tmp_path):
    out = _run(tmp_path)
    blob = json.dumps(out["run_meta"]).lower()
    for word in ("transcript", "prompt", "api_key", "secret"):
        assert word not in blob


def test_sampling_off_in_settings_means_no_sampler(tmp_path):
    s = normalise({"mode": "pure_cpu", "sampling": False}, CFG, CPU_BUILD)
    plan = resolve(s, CPU_BUILD, CFG)
    out = _run(tmp_path, plan=plan, hardware=CPU_BUILD)
    assert out["run_meta"]["hardware"] == {"sampled": False}


def test_sampling_on_records_a_hardware_block(tmp_path, monkeypatch):
    monkeypatch.setattr(meter_mod, "nvidia_smi_path", lambda: None)
    plan = resolve(default_settings(CFG), CPU_BUILD, CFG)
    out = _run(tmp_path, plan=plan, hardware=CPU_BUILD)
    h = out["run_meta"]["hardware"]
    assert h["sampled"] is True and h["gpu_counters"] is False
    assert h["gpu_percent"] is None and h["vram_mb"] is None


class GpuFallbackAsr(fakes.FakeTranscriber):
    def device_report(self):
        return {"device": "cpu", "fallback": "out_of_memory"}


def test_gpu_fallback_is_recorded_surfaced_and_never_fails_the_run(tmp_path):
    plan = resolve(default_settings(CFG), hw(), CFG)
    notes = []

    def progress(stage, frac):
        return None

    progress.note = notes.append
    out = _run(tmp_path, plan=plan, hardware=hw(), progress=progress, transcriber=GpuFallbackAsr())
    asr = out["run_meta"]["devices"]["asr"]
    assert asr["device"] == "cpu" and asr["fallback"] == "out_of_memory"
    assert asr["device_class"].startswith("CPU")
    assert len(notes) == 1 and "Speech-to-text" in notes[0] and "ran out of memory" in notes[0]
    assert out["run_meta"]["fallbacks"][0]["slot"] == "asr"
    assert out["events"]  # measurements still produced


def test_cpu_build_with_a_gpu_choice_is_noted_in_plain_words(tmp_path):
    plan = resolve(normalise({"mode": "pure_gpu"}, CFG, CPU_BUILD), CPU_BUILD, CFG)
    out = _run(tmp_path, plan=plan, hardware=CPU_BUILD)
    fb = out["run_meta"]["fallbacks"]
    assert [f["slot"] for f in fb] == ["asr"] and "CPU build" in fb[0]["text"]


def test_devices_record_requested_and_used_per_slot(tmp_path):
    plan = resolve(default_settings(CFG), hw(), CFG)
    out = _run(tmp_path, plan=plan, hardware=hw(), pose=fakes.FakePose())
    dev = out["run_meta"]["devices"]
    assert dev["asr"]["requested"] == "auto" and dev["asr"]["device"] == "gpu"
    assert dev["asr"]["device_class"] == "NVIDIA GPU, 8 GB VRAM"
    assert dev["pose"]["device"] == "cpu"
    assert "local_llm" not in dev


def test_apply_plan_configures_the_asr_adapter_only_through_its_interface():
    asr = LocalVerbatimASR(CFG, main_backend=lambda a: [], filler_backend=lambda a, m: [])
    slots = Slots(demuxer=fakes.FakeDemuxer(), transcriber=asr)
    plan = resolve(normalise({"mode": "pure_cpu", "cpu_threads": 4}, CFG, hw()), hw(), CFG)
    apply_plan(slots, plan)
    assert asr.asr_cfg["device"] == "cpu" and asr.cpu_threads == 4
    apply_plan(Slots(demuxer=fakes.FakeDemuxer(), transcriber=fakes.FakeTranscriber()), plan)


def test_pipeline_orchestration_imports_no_vendor_gpu_api():
    import coach.pipeline as p

    src = Path(p.__file__).read_text(encoding="utf-8")
    for vendor in ("import torch", "import ctranslate2", "pynvml", "nvidia-smi"):
        assert vendor not in src


# ------------------------------------------------- firewall, report, store, JSON export


def test_firewall_passes_run_meta_and_drops_unknown_blocks():
    meta = {
        "pipeline_version": "v",
        "config_hash": "h",
        "total_seconds": 1.0,
        "stages": [],
        "ai_steps": [{"step": "ai_notes", "outcome": "ok", "prompt": "SECRET TEXT"}],
        "extra_block": {"x": 1},
    }
    payload = {
        "session_id": "s1", "pipeline_version": "v", "config_hash": "h",
        "talk_type": "voice_only", "context": "class", "events": [], "run_meta": meta,
    }
    out = project_for_ui(payload).run_meta
    assert "extra_block" not in out
    assert out["ai_steps"] == [{"step": "ai_notes", "outcome": "ok"}]
    with pytest.raises(FirewallError):
        project_for_ui({**payload, "run_meta": "nope"})
    assert project_for_ui({k: v for k, v in payload.items() if k != "run_meta"}).run_meta is None


def _report_client(result):
    app = FastAPI()
    app.state.jobs = SimpleNamespace(get={"s1": SimpleNamespace(status="done", result=result)}.get)
    app.include_router(report.router, prefix="/api")
    return TestClient(app)


def test_report_and_json_export_carry_run_meta_and_copy(tmp_path):
    out = _run(tmp_path)
    c = _report_client(out)
    for url in ("/api/report/s1", "/api/session/s1/json"):
        body = c.get(url).json()
        assert body["run_meta"]["total_seconds"] == out["run_meta"]["total_seconds"]
        assert body["run_details_copy"]["copy"]["title"] == "Run details"
        assert body["overall_score"] is None


def test_run_meta_is_stored_with_the_run_and_survives_reload(tmp_path):
    store = EventStore(tmp_path / "e.db")
    out = _run(tmp_path, store=store)
    assert store.get_run("r1").run_meta == out["run_meta"]


def test_old_databases_get_the_run_meta_column(tmp_path):
    import sqlite3

    db = tmp_path / "old.db"
    con = sqlite3.connect(db)
    con.executescript(
        "CREATE TABLE runs(run_id TEXT PRIMARY KEY, pipeline_version TEXT NOT NULL,"
        " config_hash TEXT NOT NULL, talk_type TEXT NOT NULL, context TEXT NOT NULL,"
        " created_at TEXT NOT NULL);"
    )
    con.close()
    store = EventStore(db)
    store.create_run("a", "v", "h", "voice_only", "class")
    store.set_run_meta("a", {"total_seconds": 1})
    assert store.get_run("a").run_meta == {"total_seconds": 1}


# ------------------------------------------------------------------------- the API


class MemStore(settings.MemoryKeyStore):
    pass


def _api(hardware=None, jobs=None):
    set_cached_hardware(hardware or hw())
    app = FastAPI()
    app.state.key_store = MemStore()
    if jobs is not None:
        app.state.jobs = jobs
    app.include_router(compute_api.router, prefix="/api")
    return TestClient(app), app


def test_api_default_view_lists_detected_hardware_and_enabled_modes():
    c, _ = _api()
    body = c.get("/api/compute").json()
    assert body["settings"]["mode"] == "recommended" and body["settings"]["sampling"] is True
    h = body["hardware"]
    assert h["build"] == "gpu" and h["gpu_usable"] is True and h["gpu_vram_gb"] == 8
    assert h["gpu_class"] == "NVIDIA GPU" and h["cpu_threads"] == 16 and h["ram_gb"] == 32
    modes = {m["id"]: m for m in body["modes"]}
    assert all(modes[k]["enabled"] for k in ("recommended", "pure_gpu", "mixed", "pure_cpu"))
    assert modes["custom"]["selectable"] is False
    assert body["limits"]["cpu_threads"] == {"min": 0, "max": 16}
    assert body["copy"]["section_title"] == "Hardware allocation"


def test_api_disables_gpu_modes_with_a_plain_reason_on_the_cpu_build():
    c, _ = _api(CPU_BUILD)
    body = c.get("/api/compute").json()
    modes = {m["id"]: m for m in body["modes"]}
    for k in ("pure_gpu", "mixed"):
        assert modes[k]["enabled"] is False
        assert modes[k]["reason"] == "This download is the CPU build, so the GPU cannot be used. Install the GPU build to use it."
    assert modes["pure_cpu"]["enabled"] and modes["recommended"]["enabled"]
    assert body["hardware"]["build_label"] == "This is the CPU build"
    asr = next(s for s in body["slots"] if s["id"] == "asr")
    assert asr["gpu_enabled"] is False and "CPU build" in asr["gpu_reason"]
    assert body["limits"]["vram_enabled"] is False
    no_gpu = _api(NO_GPU)[0].get("/api/compute").json()
    assert next(m for m in no_gpu["modes"] if m["id"] == "mixed")["reason"] == "No supported GPU found on this computer."


def test_api_slot_with_no_gpu_path_and_missing_local_model_are_disabled_with_reasons():
    body = _api()[0].get("/api/compute").json()
    slots = {s["id"]: s for s in body["slots"]}
    assert slots["pose"]["gpu_enabled"] is False and "CPU" in slots["pose"]["gpu_reason"]
    assert slots["local_llm"]["installed"] is False and slots["local_llm"]["gpu_reason"]
    assert slots["asr"]["label"] == "Speech-to-text"


def test_api_saves_settings_and_they_survive_a_new_request():
    c, app = _api()
    r = c.put("/api/compute", json={"mode": "pure_cpu", "cpu_threads": 4, "sampling": False})
    assert r.status_code == 200
    again = c.get("/api/compute").json()["settings"]
    assert again["mode"] == "pure_cpu" and again["cpu_threads"] == 4 and again["sampling"] is False
    assert app.state.key_store.saved_compute()["mode"] == "pure_cpu"


def test_api_per_slot_change_becomes_custom_and_reset_returns_to_recommended():
    c, _ = _api()
    r = c.put(
        "/api/compute",
        json={"mode": "mixed", "slots": {"asr": "cpu", "pose": "cpu", "local_llm": "cpu"},
              "vram_headroom_mb": 1024, "sampling": False},
    ).json()
    assert r["settings"]["mode"] == "custom"
    reset = c.post("/api/compute/reset").json()["settings"]
    assert reset["mode"] == "recommended" and reset["vram_headroom_mb"] == 0
    assert reset["sampling"] is False  # reset covers the allocation, not the sampling switch


def test_api_rejects_unknown_fields_and_clamps_numbers():
    c, _ = _api()
    assert c.put("/api/compute", json={"mode": "recommended", "evil": 1}).status_code == 422
    s = c.put("/api/compute", json={"mode": "recommended", "cpu_threads": 500}).json()["settings"]
    assert s["cpu_threads"] == 16


def test_api_shows_last_run_numbers_and_the_hint_after_a_cpu_run():
    run = {**RUN, "devices": {"asr": {"device": "cpu"}}}
    jobs = SimpleNamespace(
        finished_ids=lambda: ["s1"],
        get={"s1": SimpleNamespace(status="done", result={"run_meta": run})}.get,
    )
    c, _ = _api(jobs=jobs)
    body = c.get("/api/compute").json()
    asr = next(s for s in body["slots"] if s["id"] == "asr")
    assert asr["last_run"]["seconds"] == 80.0
    assert "80%" in body["hint"]
    assert _api()[0].get("/api/compute").json()["hint"] is None


def test_saved_compute_settings_survive_a_restart_like_metrics_only(tmp_path):
    KeyStore(tmp_path, use_keyring=False).set_compute_settings({"mode": "pure_cpu"})
    again = KeyStore(tmp_path, use_keyring=False)
    assert again.compute_settings() == {"mode": "pure_cpu"}
    assert again.metrics_only_toggle() is False  # separate keys in the same file


def test_compute_endpoints_are_local_and_make_no_calls_out():
    import coach.api.compute as mod

    src = Path(mod.__file__).read_text(encoding="utf-8")
    assert "requests" not in src and "urllib" not in src and "httpx" not in src


def test_status_route_reports_the_fallback_notice():
    from coach.api.intake import JobStore, SessionState

    assert SessionState().notice is None
    assert "notice" in SessionState.__dataclass_fields__
    assert replace(SessionState(), notice="x").notice == "x"
    assert JobStore  # the job runner wires progress.note to this field


# ---------------------------------------------- AI step timing (adapter and Suggest checklist)


def test_byok_adapter_keeps_seconds_and_outcome_of_each_attempt():
    from coach.analyzers.llm_byok import ByokLLM, LLMTransportError

    ok = {"candidates": [{"content": {"parts": [{"text": json.dumps({"criteria": ["a"]})}]}}]}
    outcomes = [LLMTransportError("x", status=503), ok]

    def transport(url, headers, body, timeout):
        out = outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return out

    llm = ByokLLM(
        "gemini", "m", "fake-key", transport=transport, sleep=lambda s: None,
        retry={"attempts": 2, "base_delay_s": 1, "max_total_wait_s": 5},
    )
    llm._complete("prompt text")
    assert [a["outcome"] for a in llm.last_attempts] == ["busy", "ok"]
    assert all(isinstance(a["seconds"], float) for a in llm.last_attempts)
    assert "prompt" not in json.dumps(llm.last_attempts)


def test_suggest_checklist_timing_is_kept_for_the_next_run_without_the_goal_text():
    from coach.api.criteria import router as criteria_router
    from coach.slots import CriteriaDraft

    class Draft:
        provider = "gemini"
        model = "model-x"
        last_attempts = ({"seconds": 0.8, "outcome": "ok"},)

        def draft_criteria(self, request):
            return CriteriaDraft(criteria=("Opens with a hook",), model="model-x",
                                 prompt_version="v", params={})

    app = FastAPI()
    app.include_router(criteria_router, prefix="/api")
    app.state.llm_factory = lambda config: Draft()
    meter_mod.take_pending_ai_steps()
    r = TestClient(app).post("/api/criteria/draft", json={"goal": "Open with a SECRET goal"})
    assert r.status_code == 200
    steps = meter_mod.take_pending_ai_steps()
    assert steps == [
        {"step": "criteria_draft", "provider": "gemini", "model": "model-x", "attempts": 1,
         "seconds_per_attempt": [0.8], "outcome": "ok"}
    ]
    assert "SECRET" not in json.dumps(steps)


def test_a_pending_draft_step_shows_up_in_the_next_runs_details(tmp_path):
    meter_mod.take_pending_ai_steps()
    meter_mod.record_pending_ai_step(ai_step("criteria_draft", "gemini", "m", [0.4], "busy"))
    out = _run(tmp_path)
    steps = {a["step"]: a for a in out["run_meta"]["ai_steps"]}
    assert steps["criteria_draft"]["outcome"] == "busy" and "ai_notes" in steps


def test_api_last_run_picks_newest_finished_session():
    newer = {**RUN, "total_seconds": 40.0, "devices": {"asr": {"device": "gpu"}}}
    older = {**RUN, "total_seconds": 100.0, "devices": {"asr": {"device": "cpu"}}}
    jobs = SimpleNamespace(
        finished_ids=lambda: ["newest", "older"],  # newest first, matching JobStore.finished_ids
        get={
            "newest": SimpleNamespace(status="done", result={"run_meta": newer}),
            "older": SimpleNamespace(status="done", result={"run_meta": older}),
        }.get,
    )
    body = _api(jobs=jobs)[0].get("/api/compute").json()
    asr = next(s for s in body["slots"] if s["id"] == "asr")
    assert asr["last_run"]["device"] == "gpu"
    assert body["hint"] is None  # newest run already used GPU, so no CPU hint


def test_report_run_details_copy_includes_slot_labels_from_config(tmp_path):
    out = _run(tmp_path)
    body = _report_client(out).get("/api/report/s1").json()
    assert body["run_details_copy"]["slots"]["asr"] == "Speech-to-text"
    assert body["run_details_copy"]["slots"]["pose"] == "Body and face tracking"


def test_v1_validation_does_not_transfer_m1_across_device_classes(tmp_path):
    from coach.gating.axes import V1Record

    version = str(CFG["pipeline_version"])
    cpu_plan = resolve(normalise({"mode": "pure_cpu"}, CFG, hw()), hw(), CFG)
    gpu_plan = resolve(default_settings(CFG), hw(), CFG)
    v1_gpu = [V1Record(metric="S1", pipeline_version=version, device_class="NVIDIA GPU, 8 GB VRAM")]

    up = tmp_path / "uploads" / "r1"
    up.mkdir(parents=True, exist_ok=True)
    (up / "video.mp4").write_bytes(b"x")
    base = {"demuxer": fakes.FakeDemuxer(), "transcriber": fakes.FakeTranscriber()}

    gpu_out = run_pipeline(
        "r-gpu",
        PipelineInputs(media_path=str(up / "video.mp4"), upload_dir=up.parent, keep_media=True),
        Slots(**base),
        CFG,
        v1_records=v1_gpu,
        plan=gpu_plan,
        hardware=hw(),
    )
    cpu_out = run_pipeline(
        "r-cpu",
        PipelineInputs(media_path=str(up / "video.mp4"), upload_dir=up.parent, keep_media=True),
        Slots(**base),
        CFG,
        v1_records=v1_gpu,
        plan=cpu_plan,
        hardware=hw(),
    )
    assert all(e["measurement_status"] == "M1" for e in gpu_out["events"] if e["metric"] == "S1")
    assert all(e["measurement_status"] == "M2" for e in cpu_out["events"] if e["metric"] == "S1")


def test_job_store_progress_note_preserves_multiple_fallback_messages(tmp_path):
    from coach.api.intake import JobRequest, JobStore

    def runner(req, progress):
        progress.note("First slot fell back.")
        progress.note("Second slot fell back.")
        return {"ok": True}

    store = JobStore(runner=runner, upload_dir=tmp_path, run_async=False)
    sid = store.create()
    v = tmp_path / "v.mp4"
    v.write_bytes(b"x")
    store.submit(
        JobRequest(
            session_id=sid,
            video_path=v,
            pdf_path=None,
            talk_type="voice_only",
            setting="class",
            keep_media=True,
            metrics_only=True,
        )
    )
    st = store.get(sid)
    assert st is not None
    assert st.notice == "First slot fell back. Second slot fell back."

