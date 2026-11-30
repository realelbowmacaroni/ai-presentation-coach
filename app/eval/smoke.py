#!/usr/bin/env python
"""Smoke-test harness: run the pipeline over a local clip list.

Clip paths come from the runner (positional args or a gitignored list file) and
are never committed. Each clip is COPIED into a private temporary directory and
the pipeline runs on the copy, so the pipeline's raw-media auto-delete
(``purge_after_extraction``) can only ever touch the copy, never the original.

The report is a per-metric event count profile. No overall grade is computed
and no threshold judgment is printed. Clips are labelled ``clip-01``,
``clip-02``... and no path or file name is printed or written unless
``--include-paths`` is passed explicitly.

Modes:
  --fake       fake slots and synthetic inputs (no models, no media; CI-capable)
  (default)    real slots in Metrics-Only mode (zero third-party egress)
  --byok       real slots with the BYOK text LLM enabled (explicit opt-in)
  --self-test  run the harness on synthetic temp inputs and assert the summary
               leaks no input path and the originals are untouched
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

# Documented short list of clip categories, mirroring the archetypes in
# docs/specs/test-videos.md. "unknown" is used when a clip has no (valid) tag.
CATEGORIES = (
    "full-body-stage",
    "full-body-stage-prop",
    "whiteboard-lecture",
    "screen-only-voiceover",
    "voiceover-digital-board",
    "pip-webcam-demo",
    "cutout-greenscreen",
    "classroom-companion-pdf",
    "unfiltered-self-clip",
    "unknown",
)


def _bootstrap_import() -> None:
    """Make ``coach`` importable from a source checkout without installation."""
    try:
        import coach  # noqa: F401
    except ImportError:
        src = Path(__file__).resolve().parents[1] / "backend" / "src"
        sys.path.insert(0, str(src))


def parse_clip_list(text: str) -> list[tuple[str, str]]:
    """Lines of ``<path>`` or ``<path>\\t<category>``; ``#`` starts a comment."""
    out: list[tuple[str, str]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        path, _, cat = line.partition("\t")
        cat = cat.strip().lower()
        out.append((path.strip(), cat if cat in CATEGORIES else "unknown"))
    return out


def _failed_row(index: int, category: str, error: str, runtime_s: float = 0.0) -> dict[str, Any]:
    return {
        "clip": f"clip-{index:02d}",
        "category": category,
        "passed": False,
        "metric_counts": {},
        "not_assessed_count": 0,
        "error": error,
        "runtime_s": runtime_s,
    }


def run_clip(
    index: int, src: Path, category: str, work: Path, *, fake: bool, byok: bool, config: dict
) -> dict[str, Any]:
    """Run one clip on a private COPY and return its (path-free) result row."""
    from coach.pipeline import PipelineInputs, Slots, default_slots, run_pipeline

    label = f"clip-{index:02d}"
    start = time.perf_counter()
    try:
        upload = work / label
        upload.mkdir(parents=True)
        # Neutral name: neither the original name nor its directory reach the run.
        copy = upload / f"media{src.suffix.lower()}"
        shutil.copy2(src, copy)
        if fake:
            from coach.testing import fakes

            slots = Slots(
                demuxer=fakes.FakeDemuxer(),
                transcriber=fakes.FakeTranscriber(),
                prosody=fakes.FakeProsody(),
                pose=fakes.FakePose(),
                llm=fakes.FakeLLM() if byok else None,
            )
        else:
            slots = default_slots(config, metrics_only=not byok)
        inputs = PipelineInputs(
            media_path=str(copy),
            talk_type="voice_only",
            metrics_only=not byok,
            upload_dir=upload,  # purge is confined to this per-clip copy dir
        )
        report = run_pipeline(label, inputs, slots, config)
        counts: dict[str, int] = {}
        for ev in report.get("events", []):
            counts[ev["metric"]] = counts.get(ev["metric"], 0) + 1
        row: dict[str, Any] = {
            "clip": label,
            "category": category,
            "passed": report.get("overall_score") is None,
            "metric_counts": dict(sorted(counts.items())),
            "not_assessed_count": len(report.get("what_we_did_not_assess", [])),
        }
        if not row["passed"]:
            row["error"] = "overall_score was not null"
    except Exception as exc:  # noqa: BLE001 - report the type only; messages may hold paths
        row = _failed_row(index, category, type(exc).__name__)
    row["runtime_s"] = round(time.perf_counter() - start, 2)
    return row


def format_table(rows: list[dict[str, Any]]) -> str:
    head = f"{'clip':<9}{'category':<26}{'result':<8}{'events':<8}{'not-assessed':<14}{'runtime_s':<10}"
    lines = [head, "-" * len(head)]
    for r in rows:
        total = sum(r["metric_counts"].values())
        lines.append(
            f"{r['clip']:<9}{r['category']:<26}{('PASS' if r['passed'] else 'FAIL'):<8}"
            f"{total:<8}{r['not_assessed_count']:<14}{r['runtime_s']:<10}"
        )
        if r.get("path"):
            lines.append(f"          path: {r['path']}")
        if r["metric_counts"]:
            lines.append("          " + ", ".join(f"{m}={n}" for m, n in r["metric_counts"].items()))
        if r.get("error"):
            lines.append(f"          error: {r['error']}")
    passed = sum(1 for r in rows if r["passed"])
    lines.append(f"{passed}/{len(rows)} clips passed")
    return "\n".join(lines)


def run_harness(args: argparse.Namespace) -> int:
    _bootstrap_import()
    from coach.config import load_config

    config, _ = load_config()
    entries: list[tuple[str, str]] = []
    if args.clips:
        entries += parse_clip_list(Path(args.clips).read_text(encoding="utf-8"))
    entries += [(p, "unknown") for p in args.paths]

    with tempfile.TemporaryDirectory(prefix="smoke-") as tmp:
        tmp_path = Path(tmp)
        if args.fake and not entries:
            inputs_dir = tmp_path / "inputs"
            inputs_dir.mkdir()
            for i in range(1, 4):
                p = inputs_dir / f"synthetic{i}.mp4"
                p.write_bytes(b"synthetic")
                entries.append((str(p), "unknown"))
        if not entries:
            print("No clips given. Pass --clips <file> and/or paths, or use --fake.", file=sys.stderr)
            return 2

        rows = []
        for i, (path, cat) in enumerate(entries, 1):
            src = Path(path)
            if not src.is_file():
                row = _failed_row(i, cat, "input file not found")
            else:
                row = run_clip(
                    i, src, cat, tmp_path / "work", fake=args.fake, byok=args.byok, config=config
                )
            if args.include_paths:
                row["path"] = path
            rows.append(row)

        print(format_table(rows))
        summary = {
            "mode": "fake" if args.fake else ("byok" if args.byok else "metrics-only"),
            "overall_score": None,
            "clips": rows,
        }
        out = Path(args.summary) if args.summary else Path(tempfile.gettempdir()) / "smoke-summary.json"
        out.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(f"Summary written ({'with paths' if args.include_paths else 'path-free'}).")
        return 0 if all(r["passed"] for r in rows) else 1


def self_test() -> int:
    """Fake-mode run on synthetic temp inputs; assert no path leaks and originals survive."""
    with tempfile.TemporaryDirectory(prefix="smoke-selftest-") as tmp:
        root = Path(tmp)
        parent = root / "zz_private_dir_marker"
        parent.mkdir()
        names = ["zz_secret_clip_one.mp4", "zz_secret_clip_two.wav"]
        originals = []
        for n in names:
            p = parent / n
            p.write_bytes(b"synthetic")
            originals.append(p)
        listing = root / "list.txt"
        listing.write_text("\n".join(f"{p}\tfull-body-stage" for p in originals), encoding="utf-8")
        summary = root / "out" / "summary.json"
        summary.parent.mkdir()
        code = main(["--fake", "--clips", str(listing), "--summary", str(summary)])
        failures = []
        if code != 0:
            failures.append(f"harness exit code {code}")
        text = summary.read_text(encoding="utf-8") if summary.exists() else ""
        if not text:
            failures.append("summary file missing")
        for needle in [str(parent), parent.name, *names, *[p.stem for p in originals], str(root)]:
            if needle in text:
                failures.append("summary contains an input path component")
                break
        for word in ("good", "bad", "poor"):
            if word in text.lower():
                failures.append("summary contains a judgment word")
        for p in originals:
            if not p.exists():
                failures.append("original input was deleted")
        if failures:
            print("SELF-TEST FAIL: " + "; ".join(sorted(set(failures))))
            return 1
        print("SELF-TEST PASS")
        return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="smoke.py",
        description="Run the pipeline over a local clip list and print a per-clip pass/fail "
        "summary with per-metric event counts. Never computes an overall grade.",
        epilog="Categories: " + ", ".join(CATEGORIES),
    )
    ap.add_argument("paths", nargs="*", help="clip paths (copied; originals are never modified)")
    ap.add_argument(
        "--clips", help="text file: one path per line, optional '<path>TAB<category>', '#' comments"
    )
    ap.add_argument("--summary", help="summary JSON path (default: system temp dir, path-free)")
    ap.add_argument("--fake", action="store_true", help="fake slots + synthetic inputs (no models, no media)")
    ap.add_argument("--byok", action="store_true", help="enable the BYOK text LLM (default: Metrics-Only)")
    ap.add_argument(
        "--include-paths", action="store_true", help="write input paths into outputs (off by default)"
    )
    ap.add_argument("--self-test", action="store_true", help="run the built-in leak/safety self-test")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.self_test:
        return self_test()
    return run_harness(args)


if __name__ == "__main__":
    sys.exit(main())
