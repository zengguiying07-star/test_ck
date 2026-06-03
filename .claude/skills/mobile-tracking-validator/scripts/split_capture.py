#!/usr/bin/env python3
"""Split capture data by platform into separate JSON files.

Replaces inline Python code that was previously embedded in SKILL.md.
Reads NDJSON or JSON array, splits by _platform field, and writes
per-platform JSON array files.

Usage:
  python3 split_capture.py tracking_output.ndjson [--output-dir .] [--prefix tracking]

Output:
  <output-dir>/<prefix>_android.json
  <output-dir>/<prefix>_ios.json
"""

import argparse
import json
import os
import sys
from collections import defaultdict


def load_events(path: str) -> list[dict]:
    """Load NDJSON or JSON array."""
    with open(path, encoding="utf-8-sig") as f:
        first_char = f.read(1)
        f.seek(0)
        if first_char == "[":
            return json.load(f)
        events = []
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return events


def main():
    parser = argparse.ArgumentParser(
        description="Split capture data by platform"
    )
    parser.add_argument("input", help="Capture NDJSON or JSON file")
    parser.add_argument("--output-dir", "-d", default=".",
                        help="Output directory (default: current dir)")
    parser.add_argument("--prefix", "-p", default="tracking",
                        help="Output file prefix (default: tracking)")
    args = parser.parse_args()

    events = load_events(args.input)
    if not events:
        print("ERROR: No events loaded", file=sys.stderr)
        sys.exit(1)

    # Split by platform
    by_platform: dict[str, list[dict]] = defaultdict(list)
    by_type: dict[str, int] = defaultdict(int)

    for entry in events:
        platform = entry.get("_platform", "unknown")
        report_type = entry.get("_report_type", "unknown")
        by_platform[platform].append(entry)
        by_type[f"{platform}_{report_type}"] += 1

    os.makedirs(args.output_dir, exist_ok=True)

    # Write output files
    written = {}
    for platform, entries in sorted(by_platform.items()):
        if platform == "unknown" and len(by_platform) > 1:
            continue
        filename = f"{args.prefix}_{platform}.json"
        output_path = os.path.join(args.output_dir, filename)
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(entries, f, ensure_ascii=False, indent=2)
        written[platform] = (output_path, len(entries))

    # Summary
    print(f"[split] Input: {len(events)} entries from {args.input}")
    print(f"[split] Platforms detected: {list(by_platform.keys())}")
    for platform, (path, count) in written.items():
        print(f"[split]   {platform}: {count} entries → {path}")
    print(f"[split] By type: {dict(by_type)}")

    if not written:
        print("WARNING: No platform data found to split", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
