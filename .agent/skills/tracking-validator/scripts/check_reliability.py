#!/usr/bin/env python3
"""Analyze tracking request reliability: HTTP status codes, retry behavior, and data loss risk.

Checks:
  1. Status code distribution (200 / 4xx / 5xx / other)
  2. Retry detection: same traceId with a later successful request
  3. Failed-and-not-retried events (data loss risk)
  4. Duplicate successful uploads (same traceId, multiple 200s)

Usage:
  python3 check_reliability.py <capture.ndjson> [--output report.json] [--threshold 0.01]

Input: raw NDJSON or JSON array from tracking_capture.py
Output: JSON report to stdout or file
"""

import argparse
import json
import os
import sys
from collections import defaultdict


def load_events(path: str) -> list[dict]:
    with open(path) as f:
        first_char = f.read(1)
        f.seek(0)
        if first_char == "[":
            return json.load(f)
        return [json.loads(line) for line in f if line.strip()]


def extract_trace_ids(entry: dict) -> list[str]:
    """Extract all traceIds from a request body (may contain multiple events)."""
    body_str = entry.get("request_body", "")
    if not body_str:
        return []
    try:
        body = json.loads(body_str)
    except (json.JSONDecodeError, TypeError):
        return []
    items = body if isinstance(body, list) else [body]
    ids = []
    for item in items:
        if isinstance(item, dict):
            tid = item.get("traceId") or item.get("trace_id")
            if tid:
                ids.append(str(tid))
    return ids


def analyze(events: list[dict], loss_threshold: float = 0.01) -> dict:
    # Status code distribution
    status_dist: dict[str, int] = defaultdict(int)
    total_requests = len(events)

    # Group by traceId: list of (timestamp, status_code)
    trace_history: dict[str, list[dict]] = defaultdict(list)

    for entry in events:
        status = entry.get("status_code")
        ts = entry.get("timestamp", 0)
        status_key = str(status) if status else "unknown"
        status_dist[status_key] += 1

        for tid in extract_trace_ids(entry):
            trace_history[tid].append({
                "timestamp": ts,
                "status_code": status,
                "url": entry.get("url", ""),
            })

    # Classify status codes
    success_count = status_dist.get("200", 0)
    client_error = sum(v for k, v in status_dist.items() if k.startswith("4"))
    server_error = sum(v for k, v in status_dist.items() if k.startswith("5"))
    other_error = total_requests - success_count - client_error - server_error

    # Analyze retry behavior per traceId
    retried_success = []       # Failed then succeeded
    retried_still_failed = []  # Failed, retried, still failed
    not_retried = []           # Failed once, no retry
    duplicate_success = []     # Multiple 200s for same traceId

    for tid, history in trace_history.items():
        if len(history) <= 1:
            h = history[0]
            if h["status_code"] != 200:
                not_retried.append({"traceId": tid, "status_code": h["status_code"]})
            continue

        sorted_h = sorted(history, key=lambda x: x["timestamp"])
        statuses = [h["status_code"] for h in sorted_h]
        success_list = [s for s in statuses if s == 200]

        if len(success_list) > 1:
            duplicate_success.append({
                "traceId": tid,
                "success_count": len(success_list),
                "total_attempts": len(statuses),
            })
        elif len(success_list) == 1 and statuses[0] != 200:
            retried_success.append({
                "traceId": tid,
                "attempts": len(statuses),
                "final_status": statuses[-1],
            })
        elif len(success_list) == 0:
            retried_still_failed.append({
                "traceId": tid,
                "attempts": len(statuses),
                "statuses": statuses,
            })

    # Loss risk assessment
    total_unique_traces = len(trace_history)
    lost_count = len(not_retried) + len(retried_still_failed)
    loss_rate = lost_count / max(total_unique_traces, 1)

    report = {
        "total_requests": total_requests,
        "total_unique_trace_ids": total_unique_traces,
        "status_distribution": {
            "200_success": success_count,
            "4xx_client_error": client_error,
            "5xx_server_error": server_error,
            "other": other_error,
            "success_rate": round(success_count / max(total_requests, 1), 4),
        },
        "retry_analysis": {
            "retried_and_succeeded": len(retried_success),
            "retried_still_failed": len(retried_still_failed),
            "failed_not_retried": len(not_retried),
            "duplicate_success": len(duplicate_success),
        },
        "data_loss_risk": {
            "lost_event_count": lost_count,
            "loss_rate": round(loss_rate, 4),
            "threshold": loss_threshold,
            "status": "PASS" if loss_rate <= loss_threshold else "FAIL",
        },
        "details": {
            "not_retried": not_retried[:50],
            "retried_still_failed": retried_still_failed[:20],
            "duplicate_success": duplicate_success[:20],
            "retried_success": retried_success[:20],
        },
    }
    return report


def _infer_output(input_path: str) -> str | None:
    abs_path = os.path.abspath(input_path)
    parent = os.path.dirname(abs_path)
    if os.path.basename(parent) == "raw":
        reports_dir = os.path.join(os.path.dirname(parent), "reports")
        os.makedirs(reports_dir, exist_ok=True)
        return os.path.join(reports_dir, "reliability_report.json")
    return None


def main():
    p = argparse.ArgumentParser(description="Analyze tracking upload reliability")
    p.add_argument("input", help="Capture NDJSON or JSON file")
    p.add_argument("--output", "-o", help="Output JSON path")
    p.add_argument("--threshold", type=float, default=0.01,
                   help="Acceptable loss rate threshold (default: 0.01 = 1%%)")
    args = p.parse_args()

    events = load_events(args.input)
    report = analyze(events, args.threshold)

    output_path = args.output or _infer_output(args.input)
    if output_path:
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, "w") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print(f"[reliability] Report written to {output_path}", file=sys.stderr)
    else:
        json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
        print()


if __name__ == "__main__":
    main()
