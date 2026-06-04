#!/usr/bin/env python3
"""Spec-driven coverage check: detect missing events (漏报) and unexpected events (误报).

Compares captured NDJSON data against a capture_spec.json to determine:
  1. Which spec-defined events were NOT captured (missing/漏报)
  2. Which captured events are NOT in the spec (unexpected/误报)
  3. Overall coverage rate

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
from collections import defaultdict
from pathlib import Path


def load_events(path: str) -> list[dict]:
    with open(path) as f:
        first_char = f.read(1)
        f.seek(0)
        if first_char == "[":
            return json.load(f)
        return [json.loads(line) for line in f if line.strip()]


def load_spec(path: str) -> dict:
    with open(path) as f:
        return json.load(f)


def extract_captured_events(entries: list[dict]) -> dict[str, int]:
    """Extract event names from captured data with their occurrence counts."""
    event_counts: dict[str, int] = defaultdict(int)

    for entry in entries:
        body_str = entry.get("request_body", "")
        if not body_str:
            continue
        try:
            body = json.loads(body_str)
        except (json.JSONDecodeError, TypeError):
            continue

        items = body if isinstance(body, list) else [body]
        for item in items:
            if not isinstance(item, dict):
                continue
            name = (
                item.get("action_name")
                or item.get("actionName")
                or item.get("event_name")
            )
            if name:
                event_counts[str(name)] += 1

    return dict(event_counts)


def extract_spec_events(spec: dict) -> dict[str, dict]:
    """Extract expected events from capture_spec.json.

    Supports two formats:
      - Flat: {events: [{spm, action_name, ...}]}
      - Nested: {spms: [{spm, events: [{action_name, ...}]}]}

    Returns {action_name: {spm, action_num, ...}} for each event in the spec.
    """
    events_map: dict[str, dict] = {}

    # Format 1: flat events array (primary format from analyze_doc.py)
    if "events" in spec and isinstance(spec["events"], list):
        for event in spec["events"]:
            action_name = event.get("action_name", "")
            if action_name:
                events_map[action_name] = {
                    "spm": event.get("spm", ""),
                    "action_num": event.get("action_num"),
                    "fields": event.get("fields", {}),
                }

    # Format 2: nested spms structure
    elif "spms" in spec:
        for spm_entry in spec["spms"]:
            spm = spm_entry.get("spm", "")
            for event in spm_entry.get("events", []):
                action_name = event.get("action_name", "")
                if action_name:
                    events_map[action_name] = {
                        "spm": spm,
                        "action_num": event.get("action_num"),
                        "fields": event.get("fields", {}),
                    }

    return events_map


def analyze(
    captured_counts: dict[str, int],
    spec_events: dict[str, dict],
    coverage_threshold: float = 0.8,
) -> dict:
    captured_set = set(captured_counts.keys())
    spec_set = set(spec_events.keys())

    captured_from_spec = spec_set & captured_set
    missing = spec_set - captured_set
    unexpected = captured_set - spec_set

    coverage_rate = len(captured_from_spec) / len(spec_set) if spec_set else 1.0

    missing_events = []
    for name in sorted(missing):
        info = spec_events[name]
        missing_events.append({
            "action_name": name,
            "spm": info.get("spm", ""),
            "action_num": info.get("action_num"),
            "severity": "HIGH",
        })

    unexpected_events = []
    for name in sorted(unexpected):
        unexpected_events.append({
            "action_name": name,
            "count": captured_counts[name],
            "severity": "LOW",
        })

    if coverage_rate >= coverage_threshold and not missing_events:
        verdict = "pass"
    elif coverage_rate >= coverage_threshold * 0.6:
        verdict = "warn"
    else:
        verdict = "fail"

    return {
        "summary": {
            "total_spec_events": len(spec_set),
            "captured": len(captured_from_spec),
            "missing": len(missing),
            "unexpected": len(unexpected),
            "coverage_rate": round(coverage_rate, 4),
            "threshold": coverage_threshold,
            "verdict": verdict,
        },
        "missing_events": missing_events,
        "unexpected_events": unexpected_events,
        "captured_event_counts": {
            name: captured_counts[name]
            for name in sorted(captured_from_spec)
        },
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

    entries = load_events(args.input)
    spec = load_spec(args.spec)

    captured_counts = extract_captured_events(entries)
    spec_events = extract_spec_events(spec)

    if not spec_events:
        print("WARNING: No events found in spec, skipping coverage check",
              file=sys.stderr)
        report = {
            "summary": {"verdict": "skip", "reason": "empty spec"},
            "missing_events": [],
            "unexpected_events": [],
        }
    else:
        report = analyze(captured_counts, spec_events, args.threshold)

    output = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        with open(args.output, "w") as f:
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
