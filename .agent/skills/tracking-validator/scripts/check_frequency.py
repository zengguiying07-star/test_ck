#!/usr/bin/env python3
"""Analyze event upload frequency: duplicates, debounce violations, and anomalies.

Checks:
  1. Duplicate uploads: same traceId appearing multiple times (non-retry)
  2. Debounce violations: same event firing rapidly within a short window
  3. Frequency anomalies: event count suspiciously high relative to session duration
  4. Single-fire constraint: events expected to fire once per session

Usage:
  python3 check_frequency.py <capture.ndjson> [--rules frequency_rules.json] [--output report.json]

Input: raw NDJSON or JSON array from tracking_capture.py
Output: JSON frequency report
"""

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path


# Built-in heuristic rules when no rules file is provided
DEFAULT_DEBOUNCE_MS = 300
DEFAULT_MAX_PER_SECOND = 10
SINGLE_FIRE_PATTERNS = [
    r"^app_launch$",
    r"^app_start$",
    r"^first_",
    r"_first$",
    r"^register_",
]


def load_events(path: str) -> list[dict]:
    with open(path) as f:
        first_char = f.read(1)
        f.seek(0)
        if first_char == "[":
            return json.load(f)
        return [json.loads(line) for line in f if line.strip()]


def load_rules(path: str) -> dict:
    with open(path) as f:
        return json.load(f)


def _parse_ts(value) -> float | None:
    if value is None:
        return None
    try:
        ts = float(value)
        if ts > 1e12:
            ts /= 1000.0
        if ts < 1e8:
            return None
        return ts
    except (TypeError, ValueError):
        return None


def extract_event_stream(entries: list[dict]) -> list[dict]:
    """Extract flat event stream with timing info."""
    stream = []
    for entry in entries:
        capture_ts = entry.get("timestamp", 0)
        status_code = entry.get("status_code", 200)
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
            action_name = (
                item.get("action_name")
                or item.get("actionName")
                or item.get("event_name")
                or ""
            )
            trace_id = item.get("traceId") or item.get("trace_id") or ""
            session_id = (
                item.get("sessionId")
                or item.get("session_id")
                or item.get("sid")
                or "unknown"
            )
            client_ts = _parse_ts(
                item.get("clientTs") or item.get("client_ts") or item.get("ts")
            )

            stream.append({
                "action_name": str(action_name),
                "trace_id": str(trace_id),
                "session_id": str(session_id),
                "client_ts": client_ts or capture_ts,
                "capture_ts": capture_ts,
                "status_code": status_code,
            })

    stream.sort(key=lambda x: x["client_ts"])
    return stream


def check_duplicates(stream: list[dict]) -> list[dict]:
    """Detect same traceId appearing multiple times with success status (non-retry)."""
    trace_occurrences: dict[str, list[dict]] = defaultdict(list)

    for event in stream:
        tid = event["trace_id"]
        if tid:
            trace_occurrences[tid].append(event)

    duplicates = []
    for tid, occurrences in trace_occurrences.items():
        success_count = sum(
            1 for o in occurrences if o["status_code"] == 200
        )
        if success_count > 1:
            duplicates.append({
                "traceId": tid,
                "action_name": occurrences[0]["action_name"],
                "count": success_count,
                "session": occurrences[0]["session_id"],
            })

    return duplicates


def check_debounce(stream: list[dict], rules: dict | None) -> list[dict]:
    """Detect rapid repeated fires of the same event within debounce window."""
    debounce_ms = DEFAULT_DEBOUNCE_MS
    event_rules: dict[str, int] = {}

    if rules:
        for rule in rules.get("rules", []):
            if "debounce_ms" in rule:
                pattern = rule.get("event", "")
                if pattern == "*" or not pattern:
                    debounce_ms = rule["debounce_ms"]
                else:
                    event_rules[pattern] = rule["debounce_ms"]

    session_events: dict[str, list[dict]] = defaultdict(list)
    for event in stream:
        key = f"{event['session_id']}|{event['action_name']}"
        session_events[key].append(event)

    violations = []
    for key, events in session_events.items():
        if len(events) < 2:
            continue

        action_name = events[0]["action_name"]
        if not action_name or not action_name.endswith(("_click", "_tap", "_press")):
            effective_debounce = 0
            for pattern, ms in event_rules.items():
                if _match_pattern(action_name, pattern):
                    effective_debounce = ms
                    break
            if not effective_debounce:
                continue
        else:
            effective_debounce = debounce_ms
            for pattern, ms in event_rules.items():
                if _match_pattern(action_name, pattern):
                    effective_debounce = ms
                    break

        rapid_fires = 0
        for i in range(1, len(events)):
            delta_ms = (events[i]["client_ts"] - events[i - 1]["client_ts"]) * 1000
            if 0 < delta_ms < effective_debounce:
                rapid_fires += 1

        if rapid_fires > 0:
            violations.append({
                "action_name": action_name,
                "session": events[0]["session_id"],
                "window_ms": effective_debounce,
                "rapid_fires": rapid_fires + 1,
                "total_fires": len(events),
            })

    return violations


def check_frequency_anomalies(stream: list[dict], rules: dict | None) -> list[dict]:
    """Detect suspiciously high event rates."""
    max_per_second = DEFAULT_MAX_PER_SECOND
    if rules:
        for rule in rules.get("rules", []):
            if "max_per_second" in rule and rule.get("event", "*") == "*":
                max_per_second = rule["max_per_second"]

    session_events: dict[str, list[dict]] = defaultdict(list)
    for event in stream:
        key = f"{event['session_id']}|{event['action_name']}"
        session_events[key].append(event)

    anomalies = []
    for key, events in session_events.items():
        if len(events) < 5:
            continue

        action_name = events[0]["action_name"]
        ts_values = [e["client_ts"] for e in events]
        duration_s = max(ts_values) - min(ts_values) if len(ts_values) > 1 else 1
        if duration_s < 0.1:
            duration_s = 0.1

        rate = len(events) / duration_s
        if rate > max_per_second:
            anomalies.append({
                "action_name": action_name,
                "session": events[0]["session_id"],
                "count": len(events),
                "duration_s": round(duration_s, 2),
                "rate_per_second": round(rate, 2),
                "threshold": max_per_second,
                "verdict": "SUSPICIOUS",
            })

    return anomalies


def check_single_fire(stream: list[dict], rules: dict | None) -> list[dict]:
    """Detect events that should fire only once per session but fired multiple times."""
    patterns = list(SINGLE_FIRE_PATTERNS)
    max_per_session_rules: dict[str, int] = {}

    if rules:
        for rule in rules.get("rules", []):
            if "max_per_session" in rule:
                max_per_session_rules[rule["event"]] = rule["max_per_session"]

    session_event_counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for event in stream:
        session_event_counts[event["session_id"]][event["action_name"]] += 1

    violations = []
    for session_id, event_counts in session_event_counts.items():
        for action_name, count in event_counts.items():
            max_allowed = None

            for pattern, limit in max_per_session_rules.items():
                if _match_pattern(action_name, pattern):
                    max_allowed = limit
                    break

            if max_allowed is None:
                for pat in patterns:
                    if re.search(pat, action_name):
                        max_allowed = 1
                        break

            if max_allowed is not None and count > max_allowed:
                violations.append({
                    "action_name": action_name,
                    "session": session_id,
                    "count": count,
                    "max_allowed": max_allowed,
                })

    return violations


def _match_pattern(name: str, pattern: str) -> bool:
    """Simple glob-style matching: *_click matches banner_click."""
    if not pattern:
        return False
    regex = pattern.replace("*", ".*")
    return bool(re.fullmatch(regex, name))


def analyze(entries: list[dict], rules: dict | None = None) -> dict:
    stream = extract_event_stream(entries)
    if not stream:
        return {
            "summary": {"total_events": 0, "verdict": "skip", "reason": "no events"},
            "duplicate_events": [],
            "debounce_violations": [],
            "frequency_anomalies": [],
            "single_fire_violations": [],
        }

    duplicates = check_duplicates(stream)
    debounce_violations = check_debounce(stream, rules)
    anomalies = check_frequency_anomalies(stream, rules)
    single_fire = check_single_fire(stream, rules)

    total_issues = len(duplicates) + len(debounce_violations) + len(anomalies) + len(single_fire)

    if total_issues == 0:
        verdict = "pass"
    elif len(anomalies) > 0 or len(duplicates) > 3:
        verdict = "fail"
    else:
        verdict = "warn"

    return {
        "summary": {
            "total_events": len(stream),
            "duplicates": len(duplicates),
            "debounce_violations": len(debounce_violations),
            "frequency_anomalies": len(anomalies),
            "single_fire_violations": len(single_fire),
            "verdict": verdict,
        },
        "duplicate_events": duplicates[:50],
        "debounce_violations": debounce_violations[:50],
        "frequency_anomalies": anomalies[:50],
        "single_fire_violations": single_fire[:50],
    }


def main():
    parser = argparse.ArgumentParser(
        description="Check tracking event upload frequency and deduplication"
    )
    parser.add_argument("input", help="Capture NDJSON or JSON array file")
    parser.add_argument("--rules", help="Optional frequency rules JSON file")
    parser.add_argument("--output", help="Output file path (default: stdout)")
    args = parser.parse_args()

    if not Path(args.input).exists():
        print(f"ERROR: Input file not found: {args.input}", file=sys.stderr)
        sys.exit(1)

    entries = load_events(args.input)
    rules = load_rules(args.rules) if args.rules and Path(args.rules).exists() else None

    report = analyze(entries, rules)

    output = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        with open(args.output, "w") as f:
            f.write(output)
        print(f"Frequency report written to {args.output}", file=sys.stderr)
        s = report["summary"]
        print(
            f"  Issues: {s['duplicates']} duplicates, {s['debounce_violations']} debounce, "
            f"{s['frequency_anomalies']} anomalies — {s['verdict']}",
            file=sys.stderr,
        )
    else:
        print(output)


if __name__ == "__main__":
    main()
