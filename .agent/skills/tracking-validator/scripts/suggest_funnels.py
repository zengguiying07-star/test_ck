#!/usr/bin/env python3
"""Suggest funnel configurations based on captured event sequences.

Analyzes event streams grouped by sessionId, identifies common subsequences,
and generates a funnel_config.json template for use with check_event_sequence.py.

Usage:
  python3 suggest_funnels.py <capture.ndjson> [--output funnel_config.json] [--min-length 2] [--max-length 5]

Output: funnel_config.json with suggested funnels (user should review before use)
"""

import argparse
import json
import os
import sys
from collections import Counter, defaultdict


def load_events(path: str) -> list[dict]:
    with open(path) as f:
        first_char = f.read(1)
        f.seek(0)
        if first_char == "[":
            return json.load(f)
        return [json.loads(line) for line in f if line.strip()]


def extract_sessions(events: list[dict]) -> dict[str, list[str]]:
    """Group events by sessionId, returning ordered event name lists."""
    sessions: dict[str, list[tuple[float, str]]] = defaultdict(list)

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
            if not event_name:
                continue

            client_ts_raw = item.get("clientTs") or item.get("ts") or capture_ts
            try:
                ts = float(client_ts_raw)
                if ts > 1e12:
                    ts /= 1000.0
            except (TypeError, ValueError):
                ts = float(capture_ts)

            sessions[session_id].append((ts, event_name))

    result = {}
    for sid, events_list in sessions.items():
        events_list.sort(key=lambda x: x[0])
        result[sid] = [name for _, name in events_list]

    return result


def find_subsequences(sequences: list[list[str]], min_len: int = 2, max_len: int = 5) -> list[tuple[tuple[str, ...], int]]:
    """Find common ordered subsequences across sessions."""
    subseq_counter: Counter = Counter()

    for seq in sequences:
        unique_seq = []
        for e in seq:
            if not unique_seq or unique_seq[-1] != e:
                unique_seq.append(e)

        seen_in_session = set()
        for length in range(min_len, min(max_len + 1, len(unique_seq) + 1)):
            for i in range(len(unique_seq) - length + 1):
                subseq = tuple(unique_seq[i:i + length])
                if subseq not in seen_in_session:
                    seen_in_session.add(subseq)
                    subseq_counter[subseq] += 1

    return subseq_counter.most_common()


def _is_subsequence_of(short: tuple, long: tuple) -> bool:
    """Check if short is a contiguous subsequence of long."""
    ls, ll = len(short), len(long)
    if ls >= ll:
        return False
    for i in range(ll - ls + 1):
        if long[i:i + ls] == short:
            return True
    return False


def select_funnels(candidates: list[tuple[tuple[str, ...], int]],
                   min_occurrences: int = 2,
                   max_funnels: int = 10) -> list[dict]:
    """Select the best non-overlapping funnels from candidates."""
    selected = []
    used_subsequences = []
    used_names: dict[str, int] = {}

    for subseq, count in candidates:
        if count < min_occurrences:
            continue
        if len(subseq) < 2:
            continue

        is_subset = any(_is_subsequence_of(subseq, existing) for existing in used_subsequences)
        if is_subset:
            continue

        # Remove shorter sequences that are subsets of this one
        used_subsequences = [s for s in used_subsequences if not _is_subsequence_of(s, subseq)]
        used_subsequences.append(subseq)

        name = _generate_funnel_name(subseq)
        # Deduplicate names by appending a counter
        if name in used_names:
            used_names[name] += 1
            name = f"{name}({used_names[name]})"
        else:
            used_names[name] = 1

        selected.append({
            "name": name,
            "steps": list(subseq),
            "_occurrences": count,
            "_confidence": "high" if count >= 3 else ("medium" if count >= 2 else "low"),
        })

        if len(selected) >= max_funnels:
            break

    return selected


def _generate_funnel_name(steps: tuple[str, ...]) -> str:
    """Generate a human-readable funnel name from event steps."""
    parts = set()
    for step in steps:
        segments = step.split(".")
        for seg in segments[1:]:
            if seg not in ("app", "tech", "kiti", "0"):
                parts.add(seg)
                break

    if parts:
        return "→".join(list(parts)[:3]) + "漏斗"
    return f"{steps[0]}...{steps[-1]}"


def _infer_output(input_path: str) -> str:
    """Infer output path based on input location."""
    resolved = os.path.abspath(input_path)
    parts = resolved.split(os.sep)
    for i, part in enumerate(parts):
        if part == "captures" and i + 2 < len(parts):
            session_dir = os.sep.join(parts[:i + 2])
            return os.path.join(session_dir, "funnel_config.json")
    # Default: same directory as input
    return os.path.join(os.path.dirname(resolved) or ".", "funnel_config.json")


def main():
    parser = argparse.ArgumentParser(
        description="Suggest funnel configurations from captured event data"
    )
    parser.add_argument("input", help="Capture NDJSON or JSON file")
    parser.add_argument("--output", "-o", help="Output funnel_config.json path")
    parser.add_argument("--min-length", type=int, default=2,
                        help="Minimum funnel step count (default: 2)")
    parser.add_argument("--max-length", type=int, default=5,
                        help="Maximum funnel step count (default: 5)")
    parser.add_argument("--min-occurrences", type=int, default=2,
                        help="Minimum sessions a funnel must appear in (default: 2)")
    parser.add_argument("--max-funnels", type=int, default=10,
                        help="Maximum funnels to suggest (default: 10)")
    args = parser.parse_args()

    events = load_events(args.input)
    sessions = extract_sessions(events)

    print(f"[suggest] Loaded {sum(len(v) for v in sessions.values())} events "
          f"across {len(sessions)} sessions")

    if not sessions:
        print("[suggest] No sessions found, cannot suggest funnels", file=sys.stderr)
        sys.exit(1)

    sequences = list(sessions.values())
    candidates = find_subsequences(sequences, args.min_length, args.max_length)

    funnels = select_funnels(
        candidates,
        min_occurrences=args.min_occurrences,
        max_funnels=args.max_funnels,
    )

    if not funnels:
        print("[suggest] No funnel patterns detected")
        sys.exit(0)

    # Build output config (strip internal metadata for the final file)
    config = {
        "funnels": [
            {"name": f["name"], "steps": f["steps"]}
            for f in funnels
        ],
        "_metadata": {
            "generated_from": os.path.basename(args.input),
            "sessions_analyzed": len(sessions),
            "total_events": sum(len(v) for v in sessions.values()),
            "note": "Auto-generated. Review and adjust before use.",
        },
    }

    output_path = args.output or _infer_output(args.input)
    with open(output_path, "w") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)

    print(f"[suggest] Generated {len(funnels)} funnel suggestions → {output_path}")
    print()
    for i, funnel in enumerate(funnels, 1):
        confidence = funnel.get("_confidence", "?")
        occurrences = funnel.get("_occurrences", 0)
        print(f"  {i}. {funnel['name']} ({occurrences} sessions, {confidence})")
        print(f"     {' → '.join(funnel['steps'])}")
        print()


if __name__ == "__main__":
    main()
