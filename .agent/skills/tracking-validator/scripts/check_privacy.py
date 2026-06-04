#!/usr/bin/env python3
"""Scan tracking events for privacy/PII compliance violations.

Detects sensitive data transmitted in plaintext:
  - Phone numbers (Chinese mobile: 1[3-9]XXXXXXXXX)
  - National ID numbers (18 digits)
  - Email addresses
  - High-precision GPS coordinates (>4 decimal places)
  - IPv4 addresses in parameter values
  - Bank card numbers (16-19 digits starting with common BINs)

Usage:
  python3 check_privacy.py <capture.ndjson> [--output report.json]
"""

import argparse
import json
import os
import re
import sys
from collections import defaultdict


# Regex patterns for PII detection
PATTERNS = {
    "phone_number": {
        "regex": re.compile(r"\b1[3-9]\d{9}\b"),
        "severity": "CRITICAL",
        "description": "中国手机号码明文",
    },
    "id_card": {
        "regex": re.compile(r"\b\d{17}[\dXx]\b"),
        "severity": "CRITICAL",
        "description": "身份证号码明文",
    },
    "email": {
        "regex": re.compile(r"\b[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}\b"),
        "severity": "WARNING",
        "description": "邮箱地址明文",
    },
    "high_precision_gps": {
        "regex": re.compile(r"\b\d{1,3}\.\d{5,}\b"),
        "severity": "WARNING",
        "description": "高精度GPS坐标（小数点后>=5位）",
    },
    "ipv4_address": {
        "regex": re.compile(
            r"\b(?:(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\.){3}(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\b"
        ),
        "severity": "WARNING",
        "description": "IPv4地址明文",
    },
    "bank_card": {
        "regex": re.compile(r"\b[3-6]\d{15,18}\b"),
        "severity": "CRITICAL",
        "description": "疑似银行卡号",
    },
}

# Keys that naturally contain numeric/IP-like values and should be skipped
SKIP_KEYS = {
    "traceId", "trace_id", "sessionId", "session_id", "deviceId", "device_id",
    "uid", "appsFlyerUID", "id_num", "version", "resolution", "ts", "clientTs",
    "timestamp", "signature", "userSig", "loginUserId", "spmCnt",
    "active_duration", "max_active_duration", "loginCostTime",
}

# Keys likely to contain GPS data (only flag if high precision)
GPS_KEYS = {"lat", "lng", "latitude", "longitude", "gps_lat", "gps_lng"}


def load_events(path: str) -> list[dict]:
    with open(path) as f:
        first_char = f.read(1)
        f.seek(0)
        if first_char == "[":
            return json.load(f)
        return [json.loads(line) for line in f if line.strip()]


def flatten_values(d: dict, parent_key: str = "") -> list[tuple[str, str]]:
    """Recursively flatten dict, yielding (key_path, string_value) pairs."""
    results = []
    for k, v in d.items():
        full_key = f"{parent_key}.{k}" if parent_key else k
        if isinstance(v, dict):
            results.extend(flatten_values(v, full_key))
        elif isinstance(v, list):
            for i, item in enumerate(v):
                if isinstance(item, dict):
                    results.extend(flatten_values(item, f"{full_key}[{i}]"))
                else:
                    results.append((f"{full_key}[{i}]", str(item)))
        else:
            results.append((full_key, str(v)))
    return results


def scan_event(item: dict, event_name: str) -> list[dict]:
    """Scan a single event dict for PII violations."""
    violations = []
    kv_pairs = flatten_values(item)

    for key, value in kv_pairs:
        leaf_key = key.rsplit(".", 1)[-1].split("[")[0]
        if leaf_key in SKIP_KEYS:
            continue

        for pattern_name, pattern_info in PATTERNS.items():
            # GPS check only for GPS-related keys
            if pattern_name == "high_precision_gps" and leaf_key.lower() not in GPS_KEYS:
                continue
            # Bank card: skip if value length doesn't match
            if pattern_name == "bank_card" and not (16 <= len(value.strip()) <= 19):
                continue

            matches = pattern_info["regex"].findall(value)
            if matches:
                violations.append({
                    "type": pattern_name,
                    "severity": pattern_info["severity"],
                    "description": pattern_info["description"],
                    "event": event_name,
                    "key": key,
                    "matched_value": matches[0][:20] + "..." if len(matches[0]) > 20 else matches[0],
                    "full_value_length": len(value),
                })
    return violations


def analyze(events: list[dict]) -> dict:
    all_violations: list[dict] = []
    events_scanned = 0

    for entry in events:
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
            events_scanned += 1
            event_name = (
                item.get("spm")
                or item.get("action_name")
                or "unknown"
            )
            violations = scan_event(item, str(event_name))
            all_violations.extend(violations)

    # Group by severity
    by_severity: dict[str, list] = defaultdict(list)
    for v in all_violations:
        by_severity[v["severity"]].append(v)

    # Group by type
    by_type: dict[str, int] = defaultdict(int)
    for v in all_violations:
        by_type[v["type"]] += 1

    critical_count = len(by_severity.get("CRITICAL", []))
    warning_count = len(by_severity.get("WARNING", []))

    report = {
        "events_scanned": events_scanned,
        "total_violations": len(all_violations),
        "status": "FAIL" if critical_count > 0 else ("WARN" if warning_count > 0 else "PASS"),
        "summary": {
            "critical": critical_count,
            "warning": warning_count,
        },
        "by_type": dict(by_type),
        "violations": {
            "critical": by_severity.get("CRITICAL", [])[:50],
            "warning": by_severity.get("WARNING", [])[:50],
        },
    }
    return report


def _infer_output(input_path: str) -> str | None:
    abs_path = os.path.abspath(input_path)
    parent = os.path.dirname(abs_path)
    if os.path.basename(parent) == "raw":
        reports_dir = os.path.join(os.path.dirname(parent), "reports")
        os.makedirs(reports_dir, exist_ok=True)
        return os.path.join(reports_dir, "privacy_report.json")
    return None


def main():
    p = argparse.ArgumentParser(description="Scan tracking events for PII violations")
    p.add_argument("input", help="Capture NDJSON or JSON file")
    p.add_argument("--output", "-o", help="Output JSON path")
    args = p.parse_args()

    events = load_events(args.input)
    report = analyze(events)

    output_path = args.output or _infer_output(args.input)
    if output_path:
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, "w") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print(f"[privacy] Report written to {output_path}", file=sys.stderr)
    else:
        json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
        print()

    # Always exit 0 — status is conveyed via JSON "status" field
    # (previously sys.exit(1) on FAIL which broke run_all_checks orchestration)


if __name__ == "__main__":
    main()
