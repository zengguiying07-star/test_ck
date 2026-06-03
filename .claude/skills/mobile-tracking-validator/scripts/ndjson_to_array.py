#!/usr/bin/env python3
"""Convert NDJSON (one JSON per line) to a standard JSON array.

Usage:
  python3 ndjson_to_array.py tracking.ndjson > tracking.json
  python3 ndjson_to_array.py tracking.ndjson --output tracking.json

This is a lightweight bridge: tracking_capture.py writes NDJSON for O(1) append
performance, and this script converts it to the array format that downstream
tools expect.
"""

import argparse
import json
import sys


def main():
    p = argparse.ArgumentParser(
        description="Convert NDJSON to JSON array"
    )
    p.add_argument("input", help="NDJSON input file")
    p.add_argument("--output", "-o", help="Output file (default: stdout)")
    args = p.parse_args()

    events = []
    with open(args.input) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError as e:
                print(f"WARNING: skipping malformed line: {e}", file=sys.stderr)
                continue

    out = open(args.output, "w") if args.output else sys.stdout
    try:
        json.dump(events, out, ensure_ascii=False, indent=2)
        if args.output:
            print(f"Converted {len(events)} events → {args.output}", file=sys.stderr)
    finally:
        if args.output:
            out.close()


if __name__ == "__main__":
    main()
