#!/usr/bin/env python3
"""Convert capture JSON to compare_tracking.py input format.

Capture format (from tracking_capture.py):
  [{url, request_body: "[{...}, {...}]"}, ...]

Compare format (expected by compare_tracking.py):
  {event_name: {params: {...}, url: "..."}, ...}

Event name is determined by (in order):
  1. spm field (e.g., "kiti.live.room.room_show") — most readable, follows SPM a.b.c.d convention
  2. action_name field (fallback, e.g., "1")
  3. URL path suffix

Usage:
  python3 convert_for_compare.py ios_tracking.json > ios_events.json
  python3 convert_for_compare.py android_tracking.json > android_events.json
  python3 compare_tracking.py android_events.json ios_events.json [doc.json]
"""

import json
import sys
from collections import defaultdict


def _report_type_prefix(url: str) -> str:
    """Extract report type prefix from URL path."""
    if "reportTech" in url:
        return "[tech] "
    elif "reportV2" in url:
        return "[business] "
    return ""


def pick_event_name(item: dict, url: str) -> str:
    """Choose the best event name for grouping, with report type prefix."""
    prefix = _report_type_prefix(url)

    spm = item.get("spm", "")
    action = item.get("action_name") or item.get("actionName") or ""
    if spm:
        spm = str(spm).strip()
        if action is not None and str(action).strip():
            return prefix + f"{spm}/{str(action).strip()}"
        return prefix + spm

    if action is not None and str(action).strip():
        return prefix + str(action).strip()

    # Fallback: last path segment of URL
    path = url.split("?")[0]
    return prefix + (path.rstrip("/").rsplit("/", 1)[-1] or "unknown")


def main():
    if len(sys.argv) < 2:
        print("Usage: convert_for_compare.py <capture.json>")
        sys.exit(1)

    with open(sys.argv[1]) as f:
        first_char = f.read(1)
        f.seek(0)
        if first_char == "[":
            raw = json.load(f)  # JSON array
        else:
            # NDJSON: one JSON object per line
            raw = []
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    raw.append(json.loads(line))
                except json.JSONDecodeError:
                    continue

    result = {}
    event_groups = defaultdict(list)
    total_raw_events = 0

    for entry in raw:
        url = entry.get("url", "")
        body_str = entry.get("request_body", "")
        if not body_str:
            continue
        try:
            body = json.loads(body_str)
        except json.JSONDecodeError:
            continue

        items = body if isinstance(body, list) else [body]
        for item in items:
            if not isinstance(item, dict):
                continue
            total_raw_events += 1
            name = pick_event_name(item, url)
            event_groups[name].append({"params": item, "url": url})

    # Collect traceId duplicates across all events
    trace_id_counts = defaultdict(int)
    trace_id_events = defaultdict(list)
    for name, entries in event_groups.items():
        for e in entries:
            tid = e["params"].get("traceId")
            if tid:
                trace_id_counts[tid] += 1
                trace_id_events[tid].append(name)

    duplicate_trace_ids = {
        tid: {"count": cnt, "events": list(set(trace_id_events[tid]))}
        for tid, cnt in trace_id_counts.items() if cnt > 1
    }

    # Merge duplicates: keep the richest params (most keys)
    for name, entries in event_groups.items():
        if len(entries) == 1:
            result[name] = entries[0]
        else:
            best = max(entries, key=lambda e: len(e["params"]))
            best["_duplicates"] = len(entries) - 1
            result[name] = best

    # Store metadata in a reserved key (skipped by compare_tracking.py)
    result["_meta"] = {
        "duplicate_trace_ids": duplicate_trace_ids,
        "total_events": sum(len(entries) for entries in event_groups.values()),
        "total_raw_events": total_raw_events,
        "unique_events": len(event_groups),
        "unique_event_keys": len(event_groups),
    }

    json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    print()


if __name__ == "__main__":
    main()
