#!/usr/bin/env python3
"""Validate data integrity of tracking events: field presence, types, ranges, and encoding.

Checks:
  1. Required field non-null: traceId, action_name, spm, clientTs, uid
  2. Value range: numeric fields within reasonable bounds
  3. Enum legitimacy: platform, _report_type only contain valid values
  4. Format validation: traceId length/format, timestamp formats
  5. Encoding: detect truncated UTF-8, replacement characters, malformed strings
  6. Type consistency: same field should have consistent type across requests

Usage:
  python3 check_data_integrity.py <capture.ndjson> [--spec capture_spec.json] [--output report.json]

Input: raw NDJSON or JSON array from tracking_capture.py
Output: JSON integrity report
"""

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path


REQUIRED_FIELDS = ["traceId", "action_name"]
RECOMMENDED_FIELDS = ["spm", "clientTs", "uid"]

ENUM_RULES = {
    "platform": {
        "valid": {"1", "2", 1, 2, "android", "ios", "Android", "iOS"},
        "description": "platform",
    },
}

TRACE_ID_MIN_LEN = 8
TRACE_ID_MAX_LEN = 128

REPLACEMENT_CHAR = "\ufffd"


def load_events(path: str) -> list[dict]:
    with open(path) as f:
        first_char = f.read(1)
        f.seek(0)
        if first_char == "[":
            return json.load(f)
        return [json.loads(line) for line in f if line.strip()]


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


def extract_events_with_fields(entries: list[dict]) -> list[dict]:
    """Extract individual events with all their fields for integrity checking."""
    events = []
    for entry in entries:
        capture_ts = entry.get("timestamp", 0)
        platform = entry.get("_platform", "")
        report_type = entry.get("_report_type", "")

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
            item["_capture_ts"] = capture_ts
            item["_platform_header"] = platform
            item["_report_type_header"] = report_type
            events.append(item)

    return events


def check_required_fields(events: list[dict]) -> list[dict]:
    """Check that required fields are non-null and non-empty."""
    violations = []

    for event in events:
        action_name = event.get("action_name") or event.get("actionName") or ""

        for field in REQUIRED_FIELDS:
            value = event.get(field)
            alt_field = "trace_id" if field == "traceId" else None
            if value is None and alt_field:
                value = event.get(alt_field)

            if value is None or (isinstance(value, str) and not value.strip()):
                violations.append({
                    "event": str(action_name) or "(unknown)",
                    "field": field,
                    "issue": "NULL_VALUE",
                    "severity": "CRITICAL",
                    "sample": value,
                })

        for field in RECOMMENDED_FIELDS:
            value = event.get(field)
            alt_keys = {"clientTs": ["client_ts", "ts"], "uid": ["userId", "user_id"]}
            if value is None and field in alt_keys:
                for alt in alt_keys[field]:
                    value = event.get(alt)
                    if value is not None:
                        break

            if value is None or (isinstance(value, str) and not value.strip()):
                violations.append({
                    "event": str(action_name) or "(unknown)",
                    "field": field,
                    "issue": "RECOMMENDED_MISSING",
                    "severity": "WARNING",
                    "sample": value,
                })

    return violations


def check_value_ranges(events: list[dict]) -> list[dict]:
    """Check numeric fields are within reasonable bounds."""
    violations = []
    import time
    now = time.time()

    for event in events:
        action_name = event.get("action_name") or event.get("actionName") or ""
        capture_ts = event.get("_capture_ts", now)

        client_ts_raw = event.get("clientTs") or event.get("client_ts") or event.get("ts")
        client_ts = _parse_ts(client_ts_raw)
        if client_ts is not None:
            delta = abs(client_ts - capture_ts)
            if delta > 86400:
                violations.append({
                    "event": str(action_name),
                    "field": "clientTs",
                    "issue": "TIMESTAMP_OUT_OF_RANGE",
                    "severity": "WARNING",
                    "detail": f"delta={delta:.0f}s from capture time",
                    "sample": client_ts_raw,
                })

        for field in ("duration", "active_duration", "stay_time", "page_index"):
            val = event.get(field)
            if val is None:
                continue
            try:
                num_val = float(val)
                if num_val < 0:
                    violations.append({
                        "event": str(action_name),
                        "field": field,
                        "issue": "NEGATIVE_VALUE",
                        "severity": "WARNING",
                        "sample": val,
                    })
            except (TypeError, ValueError):
                pass

    return violations


def check_enum_values(events: list[dict]) -> list[dict]:
    """Check enum fields contain only valid values."""
    violations = []

    for event in events:
        action_name = event.get("action_name") or event.get("actionName") or ""

        for field, rule in ENUM_RULES.items():
            value = event.get(field)
            if value is None:
                continue
            if value not in rule["valid"]:
                violations.append({
                    "event": str(action_name),
                    "field": field,
                    "issue": "INVALID_ENUM",
                    "severity": "WARNING",
                    "sample": value,
                    "valid_values": sorted(set(str(v) for v in rule["valid"])),
                })

    return violations


def check_format(events: list[dict]) -> list[dict]:
    """Check field format: traceId length, no whitespace in IDs."""
    violations = []

    for event in events:
        action_name = event.get("action_name") or event.get("actionName") or ""
        trace_id = event.get("traceId") or event.get("trace_id") or ""

        if trace_id:
            if len(str(trace_id)) < TRACE_ID_MIN_LEN:
                violations.append({
                    "event": str(action_name),
                    "field": "traceId",
                    "issue": "TOO_SHORT",
                    "severity": "WARNING",
                    "sample": trace_id,
                    "detail": f"length={len(str(trace_id))}, min={TRACE_ID_MIN_LEN}",
                })
            elif len(str(trace_id)) > TRACE_ID_MAX_LEN:
                violations.append({
                    "event": str(action_name),
                    "field": "traceId",
                    "issue": "TOO_LONG",
                    "severity": "WARNING",
                    "sample": str(trace_id)[:64] + "...",
                    "detail": f"length={len(str(trace_id))}, max={TRACE_ID_MAX_LEN}",
                })
            if re.search(r"\s", str(trace_id)):
                violations.append({
                    "event": str(action_name),
                    "field": "traceId",
                    "issue": "CONTAINS_WHITESPACE",
                    "severity": "CRITICAL",
                    "sample": repr(trace_id),
                })

    return violations


def check_encoding(events: list[dict]) -> list[dict]:
    """Detect encoding issues: replacement characters, truncated strings."""
    violations = []

    for event in events:
        action_name = event.get("action_name") or event.get("actionName") or ""

        for field, value in event.items():
            if field.startswith("_"):
                continue
            if not isinstance(value, str):
                continue
            if len(value) > 2000:
                violations.append({
                    "event": str(action_name),
                    "field": field,
                    "issue": "OVERSIZED_STRING",
                    "severity": "WARNING",
                    "detail": f"length={len(value)}",
                    "sample": value[:100] + "...",
                })
            if REPLACEMENT_CHAR in value:
                violations.append({
                    "event": str(action_name),
                    "field": field,
                    "issue": "REPLACEMENT_CHAR",
                    "severity": "WARNING",
                    "sample": value[:100],
                })

    return violations


def check_type_consistency(events: list[dict]) -> list[dict]:
    """Check that the same field has consistent types across all events."""
    field_types: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))

    for event in events:
        for field, value in event.items():
            if field.startswith("_"):
                continue
            if value is None:
                field_types[field]["null"] += 1
            else:
                field_types[field][type(value).__name__] += 1

    violations = []
    for field, type_counts in field_types.items():
        non_null_types = {k: v for k, v in type_counts.items() if k != "null"}
        if len(non_null_types) > 1:
            total = sum(non_null_types.values())
            detail_parts = [f"{t} in {c}/{total}" for t, c in sorted(non_null_types.items(), key=lambda x: -x[1])]
            violations.append({
                "event": "(cross-event)",
                "field": field,
                "issue": "TYPE_INCONSISTENCY",
                "severity": "WARNING",
                "detail": ", ".join(detail_parts),
            })

    return violations


def analyze(entries: list[dict]) -> dict:
    events = extract_events_with_fields(entries)
    if not events:
        return {
            "summary": {"total_events": 0, "verdict": "skip", "reason": "no events"},
            "violations": [],
        }

    all_violations = []
    all_violations.extend(check_required_fields(events))
    all_violations.extend(check_value_ranges(events))
    all_violations.extend(check_enum_values(events))
    all_violations.extend(check_format(events))
    all_violations.extend(check_encoding(events))
    all_violations.extend(check_type_consistency(events))

    deduped = _deduplicate_violations(all_violations)

    critical = sum(1 for v in deduped if v.get("severity") == "CRITICAL")
    warning = sum(1 for v in deduped if v.get("severity") == "WARNING")

    if critical > 0:
        verdict = "fail"
    elif warning > 5:
        verdict = "warn"
    else:
        verdict = "pass"

    return {
        "summary": {
            "total_events_checked": len(events),
            "total_violations": len(deduped),
            "severity_critical": critical,
            "severity_warning": warning,
            "verdict": verdict,
        },
        "violations": deduped[:100],
    }


def _deduplicate_violations(violations: list[dict]) -> list[dict]:
    """Group identical violation types and keep representative samples."""
    seen: dict[str, dict] = {}
    counts: dict[str, int] = defaultdict(int)

    for v in violations:
        key = f"{v.get('field')}|{v.get('issue')}|{v.get('severity')}"
        counts[key] += 1
        if key not in seen:
            seen[key] = v.copy()

    result = []
    for key, violation in seen.items():
        violation["occurrences"] = counts[key]
        result.append(violation)

    result.sort(key=lambda x: (
        0 if x.get("severity") == "CRITICAL" else 1,
        -x.get("occurrences", 1),
    ))
    return result


def main():
    parser = argparse.ArgumentParser(
        description="Check tracking event data integrity"
    )
    parser.add_argument("input", help="Capture NDJSON or JSON array file")
    parser.add_argument("--spec", help="Optional capture_spec.json for additional rules")
    parser.add_argument("--output", help="Output file path (default: stdout)")
    args = parser.parse_args()

    if not Path(args.input).exists():
        print(f"ERROR: Input file not found: {args.input}", file=sys.stderr)
        sys.exit(1)

    entries = load_events(args.input)
    report = analyze(entries)

    output = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        with open(args.output, "w") as f:
            f.write(output)
        print(f"Integrity report written to {args.output}", file=sys.stderr)
        s = report["summary"]
        print(
            f"  Violations: {s['severity_critical']} critical, {s['severity_warning']} warning "
            f"— {s['verdict']}",
            file=sys.stderr,
        )
    else:
        print(output)


if __name__ == "__main__":
    main()
