"""Shared I/O functions for loading and processing capture data.

Replaces the duplicated load_events() across 5+ scripts with a single,
robust implementation that reports parse failures.
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from typing import Any


def load_events(path: str) -> tuple[list[dict], int]:
    """Load NDJSON or JSON array capture file.

    Returns (events_list, skipped_count) where skipped_count is the number
    of lines/entries that failed to parse.

    Handles: JSON array, NDJSON, BOM prefix, empty lines.
    """
    skipped = 0
    try:
        with open(path, encoding="utf-8-sig") as f:
            first_char = f.read(1)
            f.seek(0)
            if first_char == "[":
                try:
                    data = json.load(f)
                    if isinstance(data, list):
                        return data, 0
                except json.JSONDecodeError:
                    f.seek(0)
                    pass

            # NDJSON fallback
            events = []
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    if isinstance(obj, dict):
                        events.append(obj)
                    elif isinstance(obj, list):
                        events.extend(item for item in obj if isinstance(item, dict))
                    else:
                        skipped += 1
                except json.JSONDecodeError:
                    skipped += 1
            return events, skipped
    except FileNotFoundError:
        print(f"WARNING: File not found: {path}", file=sys.stderr)
        return [], 0
    except OSError as e:
        print(f"WARNING: Cannot read {path}: {e}", file=sys.stderr)
        return [], 0


def split_by_platform(events: list[dict]) -> dict[str, list[dict]]:
    """Split events by _platform field.

    Returns {"android": [...], "ios": [...], "unknown": [...]}.
    """
    result: dict[str, list[dict]] = {"android": [], "ios": [], "unknown": []}
    for entry in events:
        platform = entry.get("_platform", "unknown")
        if platform not in result:
            result[platform] = []
        result[platform].append(entry)
    return result


def extract_event_items(entry: dict) -> list[dict]:
    """Parse request_body from a capture entry, return list of event dicts.

    Handles body as JSON string containing either a single object or array.
    Returns empty list on parse failure.
    """
    body_str = entry.get("request_body", "")
    if not body_str:
        return []
    try:
        body = json.loads(body_str)
    except (json.JSONDecodeError, TypeError):
        return []
    if isinstance(body, list):
        return [item for item in body if isinstance(item, dict)]
    if isinstance(body, dict):
        return [body]
    return []


def spec_spms_from_capture_spec(spec: dict) -> set[str]:
    """SPM set from capture_spec.json events list."""
    return {ev["spm"] for ev in spec.get("events", []) if ev.get("spm")}


def event_key(item: dict) -> str | None:
    """Return spm/action_name composite key, or None if incomplete."""
    spm = item.get("spm", "")
    action = item.get("action_name") or item.get("actionName") or ""
    if spm and action:
        return f"{spm}/{str(action).strip()}"
    return None


def spec_events_index(spec: dict) -> dict[str, dict]:
    """Index spec events by spm/action_name key.

    Supports flat {events: [...]} and nested {spms: [{events: [...]}]} formats.
    """
    index: dict[str, dict] = {}

    if "events" in spec and isinstance(spec["events"], list):
        for event in spec["events"]:
            key = event_key(event)
            if key:
                index[key] = dict(event)
    elif "spms" in spec:
        for spm_entry in spec["spms"]:
            spm = spm_entry.get("spm", "")
            for event in spm_entry.get("events", []):
                merged = dict(event)
                merged.setdefault("spm", spm)
                key = event_key(merged)
                if key:
                    index[key] = merged

    return index


def count_captured_by_spec(entries: list[dict], spec: dict) -> dict:
    """Count doc coverage: unique kinds vs raw upload volume.

    Returns metrics aligned with capture_spec spm/action_name keys.
    """
    spec_index = spec_events_index(spec)
    spec_total = len(spec_index)

    captured_counts: dict[str, int] = defaultdict(int)
    raw_upload_count = 0

    for entry in entries:
        for item in extract_event_items(entry):
            raw_upload_count += 1
            key = event_key(item)
            if key:
                captured_counts[key] += 1

    captured_keys = set(captured_counts.keys()) & set(spec_index.keys())
    unique_captured = len(captured_keys)
    unique_missing = spec_total - unique_captured
    coverage_rate = unique_captured / spec_total if spec_total else 1.0

    duplicate_upload_count = sum(
        max(0, captured_counts[k] - 1) for k in captured_keys
    )

    missing_events = []
    for key in sorted(set(spec_index.keys()) - captured_keys):
        info = spec_index[key]
        spm, _, action = key.partition("/")
        missing_events.append({
            "key": key,
            "spm": spm,
            "action_name": action,
            "description": info.get("description", ""),
            "trigger_hint": info.get("trigger_hint", ""),
        })

    captured_events = []
    for key in sorted(captured_keys):
        info = spec_index[key]
        spm, _, action = key.partition("/")
        captured_events.append({
            "key": key,
            "spm": spm,
            "action_name": action,
            "description": info.get("description", ""),
            "count": captured_counts[key],
        })

    unexpected_keys = sorted(set(captured_counts.keys()) - set(spec_index.keys()))
    unexpected_events = [
        {"key": k, "count": captured_counts[k]} for k in unexpected_keys
    ]

    return {
        "spec_total": spec_total,
        "unique_captured": unique_captured,
        "unique_missing": unique_missing,
        "raw_upload_count": raw_upload_count,
        "duplicate_upload_count": duplicate_upload_count,
        "coverage_rate": round(coverage_rate, 4),
        "missing_events": missing_events,
        "captured_events": captured_events,
        "unexpected_events": unexpected_events,
    }


def spec_event_keys_from_capture_spec(spec: dict) -> set[str]:
    """Exact spm/action_name keys from capture_spec.json."""
    keys: set[str] = set()
    for ev in spec.get("events", []):
        spm = ev.get("spm", "")
        action = str(ev.get("action_name", ""))
        if spm and action:
            keys.add(f"{spm}/{action}")
    return keys


def filter_event_items(
    items: list[dict],
    *,
    spec_spms: set[str],
    spec_event_keys: set[str] | None = None,
    strict: bool = False,
) -> list[dict]:
    """Keep only events allowed by capture_spec (mirrors tracking_capture addon)."""
    if not spec_spms and not spec_event_keys:
        return items
    kept: list[dict] = []
    for item in items:
        spm = item.get("spm", "")
        action = str(item.get("action_name", item.get("actionName", "")))
        if strict:
            if spm and action and f"{spm}/{action}" in (spec_event_keys or set()):
                kept.append(item)
        elif spm in spec_spms:
            kept.append(item)
    return kept


def filter_body_text_by_spec(
    body_text: str,
    *,
    spec_spms: set[str],
    spec_event_keys: set[str] | None = None,
    strict: bool = False,
) -> str | None:
    """Filter request_body JSON string; None if no events remain."""
    items = extract_event_items({"request_body": body_text})
    if not items:
        return body_text
    filtered = filter_event_items(
        items,
        spec_spms=spec_spms,
        spec_event_keys=spec_event_keys,
        strict=strict,
    )
    if not filtered:
        return None
    if len(filtered) == 1:
        return json.dumps(filtered[0], ensure_ascii=False)
    return json.dumps(filtered, ensure_ascii=False)


def filter_capture_entries_by_spec(
    entries: list[dict],
    spec: dict,
    *,
    strict: bool = False,
) -> tuple[list[dict], dict[str, int]]:
    """Filter NDJSON capture rows to doc-scoped events only.

    Returns (filtered_entries, stats).
    """
    spec_spms = spec_spms_from_capture_spec(spec)
    spec_event_keys = spec_event_keys_from_capture_spec(spec)
    stats = {
        "input_requests": len(entries),
        "output_requests": 0,
        "dropped_requests": 0,
        "events_before": 0,
        "events_after": 0,
    }
    if not spec_spms:
        stats["output_requests"] = len(entries)
        return entries, stats

    out: list[dict] = []
    for entry in entries:
        body = entry.get("request_body", "")
        stats["events_before"] += len(extract_event_items(entry))
        new_body = filter_body_text_by_spec(
            body if isinstance(body, str) else json.dumps(body, ensure_ascii=False),
            spec_spms=spec_spms,
            spec_event_keys=spec_event_keys,
            strict=strict,
        )
        if new_body is None:
            stats["dropped_requests"] += 1
            continue
        new_entry = dict(entry)
        new_entry["request_body"] = new_body
        out.append(new_entry)
        stats["events_after"] += len(extract_event_items(new_entry))
        stats["output_requests"] += 1
    return out, stats
