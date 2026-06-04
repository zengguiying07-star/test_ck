"""Shared I/O functions for loading and processing capture data.

Replaces the duplicated load_events() across 5+ scripts with a single,
robust implementation that reports parse failures.
"""
from __future__ import annotations

import json
import sys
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
