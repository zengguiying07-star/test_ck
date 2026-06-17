#!/usr/bin/env python3
"""Spec-driven coverage check: detect missing events (漏报) and unexpected events (误报).

Compares captured NDJSON data against a capture_spec.json to determine:
  1. Which spec-defined events were NOT captured (missing/漏报)
  2. Which captured events are NOT in the spec (unexpected/误报)
  3. Overall coverage rate

Uses spm/action_name composite keys (aligned with capture_coverage.json).

Usage:
  python3 check_coverage.py <capture.ndjson> --spec capture_spec.json [--output report.json]

Input:
  - NDJSON or JSON array from tracking_capture.py
  - capture_spec.json from analyze_doc.py (tracking-capture skill)

Output: JSON coverage report
"""

import argparse
import json
import sys
from pathlib import Path

from lib.capture_io import count_captured_by_spec, load_events


def load_spec(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def analyze(coverage: dict, coverage_threshold: float = 0.8) -> dict:
    """Build coverage report from count_captured_by_spec output."""
    spec_total = coverage["spec_total"]
    unique_captured = coverage["unique_captured"]
    unique_missing = coverage["unique_missing"]
    unexpected = coverage.get("unexpected_events", [])
    coverage_rate = coverage["coverage_rate"]

    missing_events = []
    for ev in coverage.get("missing_events", []):
        missing_events.append({
            "key": ev.get("key", ""),
            "spm": ev.get("spm", ""),
            "action_name": ev.get("action_name", ""),
            "description": ev.get("description", ""),
            "trigger_hint": ev.get("trigger_hint", ""),
            "severity": "HIGH",
        })

    unexpected_events = []
    for ev in unexpected:
        key = ev.get("key", "")
        spm, _, action = key.partition("/")
        unexpected_events.append({
            "key": key,
            "spm": spm,
            "action_name": action,
            "count": ev.get("count", 0),
            "severity": "LOW",
        })

    if coverage_rate >= coverage_threshold and not missing_events:
        verdict = "pass"
    elif coverage_rate >= coverage_threshold * 0.6:
        verdict = "warn"
    else:
        verdict = "fail"

    captured_event_counts = {
        ev["key"]: ev.get("count", 0)
        for ev in coverage.get("captured_events", [])
    }

    return {
        "summary": {
            "total_spec_events": spec_total,
            "captured": unique_captured,
            "missing": unique_missing,
            "unexpected": len(unexpected_events),
            "coverage_rate": coverage_rate,
            "threshold": coverage_threshold,
            "verdict": verdict,
            "raw_upload_count": coverage.get("raw_upload_count", 0),
            "duplicate_upload_count": coverage.get("duplicate_upload_count", 0),
        },
        "missing_events": missing_events,
        "unexpected_events": unexpected_events,
        "captured_event_counts": captured_event_counts,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Spec-driven coverage check for tracking events"
    )
    parser.add_argument("input", help="Capture NDJSON or JSON array file")
    parser.add_argument("--spec", required=True, help="Path to capture_spec.json")
    parser.add_argument("--output", help="Output file path (default: stdout)")
    parser.add_argument(
        "--threshold", type=float, default=0.8,
        help="Coverage rate threshold for pass/fail (default: 0.8)"
    )
    args = parser.parse_args()

    if not Path(args.input).exists():
        print(f"ERROR: Input file not found: {args.input}", file=sys.stderr)
        sys.exit(1)
    if not Path(args.spec).exists():
        print(f"ERROR: Spec file not found: {args.spec}", file=sys.stderr)
        sys.exit(1)

    entries, skipped = load_events(args.input)
    if skipped:
        print(f"WARNING: skipped {skipped} unparseable lines", file=sys.stderr)
    spec = load_spec(args.spec)

    spec_index_size = len(spec.get("events", [])) or sum(
        len(s.get("events", [])) for s in spec.get("spms", [])
    )
    if not spec_index_size:
        print("WARNING: No events found in spec, skipping coverage check",
              file=sys.stderr)
        report = {
            "summary": {"verdict": "skip", "reason": "empty spec"},
            "missing_events": [],
            "unexpected_events": [],
        }
    else:
        coverage = count_captured_by_spec(entries, spec)
        report = analyze(coverage, args.threshold)

    output = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output)
        print(f"Coverage report written to {args.output}", file=sys.stderr)
        summary = report["summary"]
        print(
            f"  Coverage: {summary.get('captured', 0)}/{summary.get('total_spec_events', 0)} "
            f"({summary.get('coverage_rate', 0):.1%}) — {summary.get('verdict', 'unknown')}",
            file=sys.stderr,
        )
    else:
        print(output)


if __name__ == "__main__":
    main()
