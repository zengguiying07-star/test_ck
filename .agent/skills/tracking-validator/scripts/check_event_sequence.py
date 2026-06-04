#!/usr/bin/env python3
"""Validate event sequences (funnel order) within user sessions.

Checks that events follow expected temporal ordering as defined in a funnel
configuration file. Detects:
  - Out-of-order steps (e.g., room_leave before room_enter)
  - Missing intermediate steps (funnel breakpoints)
  - Funnel completion rates

Usage:
  python3 check_event_sequence.py <capture.ndjson> --config funnel_config.json [--output report.json]

Funnel config format:
  {
    "funnels": [
      {"name": "直播间漏斗", "steps": ["room_cover_show", "room_enter", "room_leave"]},
      {"name": "购买漏斗", "steps": ["goods_show", "click_buy", "pay_success"]}
    ]
  }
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


def load_config(path: str) -> dict:
    with open(path) as f:
        return json.load(f)


def extract_event_stream(events: list[dict]) -> list[dict]:
    """Extract a flat time-ordered stream of (sessionId, event_name, timestamp)."""
    stream = []
    for entry in events:
        capture_ts = entry.get("timestamp", 0)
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
            session_id = (
                item.get("sessionId")
                or item.get("session_id")
                or "_default"
            )
            event_name = (
                item.get("spm")
                or item.get("action_name")
                or ""
            )
            client_ts_raw = item.get("clientTs") or item.get("ts") or capture_ts
            try:
                client_ts = float(client_ts_raw)
                if client_ts > 1e12:
                    client_ts /= 1000.0
            except (TypeError, ValueError):
                client_ts = float(capture_ts)

            if event_name:
                stream.append({
                    "session_id": str(session_id),
                    "event": str(event_name),
                    "timestamp": client_ts,
                    "traceId": item.get("traceId", ""),
                })

    stream.sort(key=lambda x: x["timestamp"])
    return stream


def check_funnel(
    session_events: list[dict],
    funnel_steps: list[str],
) -> dict:
    """Check a single session against a funnel definition.

    Returns step reached, order violations, and whether funnel completed.
    """
    step_occurrences: dict[str, list[float]] = defaultdict(list)
    for ev in session_events:
        if ev["event"] in funnel_steps:
            step_occurrences[ev["event"]].append(ev["timestamp"])

    # Determine furthest step reached
    reached_idx = -1
    for i, step in enumerate(funnel_steps):
        if step in step_occurrences:
            reached_idx = i

    # Check ordering: each step's first occurrence should be after previous step
    order_violations = []
    prev_ts = 0.0
    for i, step in enumerate(funnel_steps):
        if step not in step_occurrences:
            continue
        first_ts = min(step_occurrences[step])
        if first_ts < prev_ts and prev_ts > 0:
            order_violations.append({
                "step": step,
                "step_index": i,
                "issue": f"出现时间早于前序步骤",
                "step_ts": first_ts,
                "prev_step_ts": prev_ts,
            })
        prev_ts = first_ts

    # Missing steps (gaps in the funnel)
    missing_steps = []
    if reached_idx > 0:
        for i in range(reached_idx):
            if funnel_steps[i] not in step_occurrences:
                missing_steps.append({
                    "step": funnel_steps[i],
                    "step_index": i,
                    "issue": "漏斗中间步骤缺失",
                })

    completed = reached_idx == len(funnel_steps) - 1 and len(order_violations) == 0

    return {
        "steps_reached": reached_idx + 1,
        "total_steps": len(funnel_steps),
        "completed": completed,
        "order_violations": order_violations,
        "missing_steps": missing_steps,
    }


def analyze(events: list[dict], config: dict) -> dict:
    stream = extract_event_stream(events)

    # Group by session
    sessions: dict[str, list[dict]] = defaultdict(list)
    for ev in stream:
        sessions[ev["session_id"]].append(ev)

    funnels_config = config.get("funnels", [])
    funnel_results = []

    for funnel_def in funnels_config:
        funnel_name = funnel_def["name"]
        steps = funnel_def["steps"]

        session_results = []
        completed_count = 0
        started_count = 0
        violation_count = 0

        for sid, sess_events in sessions.items():
            # Only check sessions that have at least one event in this funnel
            relevant = [e for e in sess_events if e["event"] in steps]
            if not relevant:
                continue

            started_count += 1
            result = check_funnel(sess_events, steps)

            if result["completed"]:
                completed_count += 1
            if result["order_violations"] or result["missing_steps"]:
                violation_count += 1
                session_results.append({
                    "session_id": sid,
                    **result,
                })

        completion_rate = completed_count / max(started_count, 1)

        # Step-by-step drop-off
        step_counts = []
        for i, step in enumerate(steps):
            count = sum(
                1 for sid, sess in sessions.items()
                if any(e["event"] == step for e in sess)
            )
            step_counts.append({"step": step, "sessions": count})

        funnel_results.append({
            "funnel_name": funnel_name,
            "steps": steps,
            "sessions_started": started_count,
            "sessions_completed": completed_count,
            "completion_rate": round(completion_rate, 4),
            "sessions_with_violations": violation_count,
            "step_dropoff": step_counts,
            "violations": session_results[:20],
        })

    report = {
        "total_sessions": len(sessions),
        "total_events_in_stream": len(stream),
        "funnels_checked": len(funnels_config),
        "funnels": funnel_results,
        "status": "PASS" if all(
            f["sessions_with_violations"] == 0 for f in funnel_results
        ) else "WARN",
    }
    return report


def _infer_output(input_path: str) -> str | None:
    abs_path = os.path.abspath(input_path)
    parent = os.path.dirname(abs_path)
    if os.path.basename(parent) == "raw":
        reports_dir = os.path.join(os.path.dirname(parent), "reports")
        os.makedirs(reports_dir, exist_ok=True)
        return os.path.join(reports_dir, "sequence_report.json")
    return None


def main():
    p = argparse.ArgumentParser(description="Validate event sequence/funnel ordering")
    p.add_argument("input", help="Capture NDJSON or JSON file")
    p.add_argument("--config", "-c", required=True, help="Funnel config JSON file")
    p.add_argument("--output", "-o", help="Output JSON path")
    args = p.parse_args()

    events = load_events(args.input)
    config = load_config(args.config)
    report = analyze(events, config)

    output_path = args.output or _infer_output(args.input)
    if output_path:
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, "w") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print(f"[sequence] Report written to {output_path}", file=sys.stderr)
    else:
        json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
        print()


if __name__ == "__main__":
    main()
