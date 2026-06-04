#!/usr/bin/env python3
"""Analyze tracking event upload timeliness (client-to-server delay).

Compares clientTs (event trigger time on device) with the mitmproxy capture
timestamp to measure how long events sit in the client queue before upload.

Metrics:
  - Mean / Median / P95 / P99 / Max delay
  - Per-event-type breakdown
  - Events exceeding configurable threshold (default 30s)

Usage:
  python3 check_timeliness.py <capture.ndjson> [--threshold 30] [--output report.json]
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


def _parse_client_ts(value) -> float | None:
    """Parse clientTs which may be seconds, milliseconds epoch, or datetime string."""
    if value is None:
        return None

    # Numeric epoch (seconds or milliseconds)
    try:
        ts = float(value)
        if ts > 1e12:
            ts /= 1000.0
        if ts < 1e8:
            return None
        return ts
    except (TypeError, ValueError):
        pass

    # Datetime string formats (e.g., "2026-06-03 23:45:47")
    if isinstance(value, str) and not value.replace(".", "").replace("-", "").isdigit():
        from datetime import datetime
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S.%f"):
            try:
                return datetime.strptime(value, fmt).timestamp()
            except ValueError:
                continue

    return None


def percentile(sorted_list: list[float], p: float) -> float:
    if not sorted_list:
        return 0.0
    idx = int(len(sorted_list) * p / 100)
    idx = min(idx, len(sorted_list) - 1)
    return sorted_list[idx]


def analyze(events: list[dict], threshold_sec: float = 30.0) -> dict:
    delays: list[float] = []
    per_event: dict[str, list[float]] = defaultdict(list)
    exceeded: list[dict] = []
    skipped = 0

    for entry in events:
        capture_ts = entry.get("timestamp")
        if not capture_ts:
            skipped += 1
            continue

        body_str = entry.get("request_body", "")
        if not body_str:
            skipped += 1
            continue
        try:
            body = json.loads(body_str)
        except (json.JSONDecodeError, TypeError):
            skipped += 1
            continue

        items = body if isinstance(body, list) else [body]
        for item in items:
            if not isinstance(item, dict):
                continue

            client_ts_raw = (
                item.get("clientTs")
                or item.get("client_ts")
                or item.get("ts")
                or item.get("reportTime")
            )
            client_ts = _parse_client_ts(client_ts_raw)
            if client_ts is None:
                skipped += 1
                continue

            delay = float(capture_ts) - client_ts
            if delay < 0:
                delay = 0.0

            delays.append(delay)

            event_name = (
                item.get("spm")
                or item.get("action_name")
                or "unknown"
            )
            per_event[str(event_name)].append(delay)

            if delay > threshold_sec:
                exceeded.append({
                    "event": str(event_name),
                    "traceId": item.get("traceId", ""),
                    "delay_sec": round(delay, 2),
                    "clientTs": client_ts_raw,
                })

    if not delays:
        return {
            "status": "NO_DATA",
            "message": "No events with valid clientTs found",
            "skipped": skipped,
        }

    sorted_delays = sorted(delays)
    mean_delay = sum(delays) / len(delays)

    # Per-event summary (top 10 slowest)
    event_summary = []
    for name, d_list in per_event.items():
        sd = sorted(d_list)
        event_summary.append({
            "event": name,
            "count": len(d_list),
            "mean_sec": round(sum(d_list) / len(d_list), 2),
            "p95_sec": round(percentile(sd, 95), 2),
            "max_sec": round(sd[-1], 2),
        })
    event_summary.sort(key=lambda x: x["p95_sec"], reverse=True)

    report = {
        "total_events_analyzed": len(delays),
        "skipped": skipped,
        "threshold_sec": threshold_sec,
        "summary": {
            "mean_sec": round(mean_delay, 2),
            "median_sec": round(percentile(sorted_delays, 50), 2),
            "p95_sec": round(percentile(sorted_delays, 95), 2),
            "p99_sec": round(percentile(sorted_delays, 99), 2),
            "max_sec": round(sorted_delays[-1], 2),
        },
        "exceeded_threshold": {
            "count": len(exceeded),
            "ratio": round(len(exceeded) / len(delays), 4),
            "status": "PASS" if len(exceeded) / len(delays) < 0.05 else "WARN",
            "events": exceeded[:50],
        },
        "per_event_type": event_summary[:20],
    }
    return report


def _infer_output(input_path: str) -> str | None:
    abs_path = os.path.abspath(input_path)
    parent = os.path.dirname(abs_path)
    if os.path.basename(parent) == "raw":
        reports_dir = os.path.join(os.path.dirname(parent), "reports")
        os.makedirs(reports_dir, exist_ok=True)
        return os.path.join(reports_dir, "timeliness_report.json")
    return None


def main():
    p = argparse.ArgumentParser(description="Analyze tracking upload timeliness")
    p.add_argument("input", help="Capture NDJSON or JSON file")
    p.add_argument("--output", "-o", help="Output JSON path")
    p.add_argument("--threshold", type=float, default=30.0,
                   help="Delay threshold in seconds (default: 30)")
    args = p.parse_args()

    events = load_events(args.input)
    report = analyze(events, args.threshold)

    output_path = args.output or _infer_output(args.input)
    if output_path:
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, "w") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print(f"[timeliness] Report written to {output_path}", file=sys.stderr)
    else:
        json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
        print()


if __name__ == "__main__":
    main()
