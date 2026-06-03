#!/usr/bin/env python3
"""End-to-end pipeline orchestrator for mobile tracking validation.

Chains all pipeline stages after capture: split → convert → compare → CH → checks → report.

Usage:
  python3 run_pipeline.py --input tracking_output.ndjson \\
    [--platform ios|android|both] \\
    [--session <name>] \\
    [--skip-ch] [--skip-compare] [--skip-checks] \\
    [--ch-wait 30] [--ch-retry 2] \\
    [--exclude-events <pattern...>] \\
    [--output-dir <dir>] \\
    [--title "报告标题"]

Each stage runs as a subprocess. Failures are logged but don't abort the pipeline.
"""

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

SCRIPTS_DIR = Path(__file__).parent


def run_stage(stage_num: int, desc: str, cmd: list[str],
              capture_stdout: bool = False) -> tuple[bool, str]:
    """Run a pipeline stage. Returns (success, stdout_or_empty)."""
    print(f"\n[stage {stage_num}] {desc}")
    print(f"  cmd: {' '.join(cmd[-5:])}")

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=300,
        )
        if result.returncode != 0:
            print(f"  WARNING: exit {result.returncode}")
            if result.stderr:
                for line in result.stderr.strip().split("\n")[:5]:
                    print(f"  stderr: {line}")
            return False, result.stdout
        print(f"  OK")
        return True, result.stdout
    except subprocess.TimeoutExpired:
        print(f"  ERROR: timeout (>300s)")
        return False, ""
    except Exception as e:
        print(f"  ERROR: {e}")
        return False, ""


def main():
    parser = argparse.ArgumentParser(
        description="End-to-end tracking validation pipeline"
    )
    parser.add_argument("--input", "-i", required=True,
                        help="Capture NDJSON file")
    parser.add_argument("--platform", choices=["ios", "android", "both"], default="both",
                        help="Platform mode (default: both)")
    parser.add_argument("--session", help="Session name (for output organization)")
    parser.add_argument("--output-dir", "-d",
                        help="Output directory (default: same dir as input)")
    parser.add_argument("--skip-ch", action="store_true",
                        help="Skip ClickHouse validation")
    parser.add_argument("--skip-compare", action="store_true",
                        help="Skip cross-platform comparison")
    parser.add_argument("--skip-checks", action="store_true",
                        help="Skip enhanced validation checks")
    parser.add_argument("--ch-wait", type=int, default=30,
                        help="Seconds to wait before CH query (default: 30)")
    parser.add_argument("--ch-retry", type=int, default=2,
                        help="Retry count for not-found events (default: 2)")
    parser.add_argument("--exclude-events", nargs="*", default=[],
                        help="Event patterns to exclude from CH validation")
    parser.add_argument("--title", default="埋点验证报告",
                        help="Report title")
    parser.add_argument("--no-ssh-tunnel", action="store_true",
                        help="Use existing SSH tunnel for CH (no auto-tunnel)")
    parser.add_argument("--no-report", action="store_true",
                        help="Stop after validation, don't generate report (only output bundle)")
    args = parser.parse_args()

    input_path = Path(args.input).resolve()
    if not input_path.exists():
        print(f"ERROR: Input file not found: {input_path}", file=sys.stderr)
        sys.exit(1)

    output_dir = Path(args.output_dir) if args.output_dir else input_path.parent
    output_dir.mkdir(parents=True, exist_ok=True)

    print("=" * 60)
    print("  Mobile Tracking Validation Pipeline")
    print("=" * 60)
    print(f"  Input:    {input_path}")
    print(f"  Platform: {args.platform}")
    print(f"  Output:   {output_dir}")
    print(f"  Options:  skip-ch={args.skip_ch}, skip-compare={args.skip_compare}, "
          f"skip-checks={args.skip_checks}")
    print("=" * 60)

    report_args = ["--title", args.title, "--output",
                   str(output_dir / "tracking_report.md")]

    # Stage 1: Split by platform
    android_file = output_dir / "tracking_android.json"
    ios_file = output_dir / "tracking_ios.json"

    success, _ = run_stage(1, "Split by platform", [
        sys.executable, str(SCRIPTS_DIR / "split_capture.py"),
        str(input_path), "--output-dir", str(output_dir), "--prefix", "tracking"
    ])

    if not success:
        print("WARNING: Split failed, attempting to continue with raw input")

    # Stage 2: Convert for compare
    android_events = output_dir / "android_events.json"
    ios_events = output_dir / "ios_events.json"

    if args.platform in ("both", "android") and android_file.exists():
        success, stdout = run_stage(2, "Convert Android for compare", [
            sys.executable, str(SCRIPTS_DIR / "convert_for_compare.py"),
            str(android_file)
        ], capture_stdout=True)
        if success and stdout.strip():
            with open(android_events, "w") as f:
                f.write(stdout)
            report_args.extend(["--android", str(android_file)])

    if args.platform in ("both", "ios") and ios_file.exists():
        success, stdout = run_stage(2, "Convert iOS for compare", [
            sys.executable, str(SCRIPTS_DIR / "convert_for_compare.py"),
            str(ios_file)
        ], capture_stdout=True)
        if success and stdout.strip():
            with open(ios_events, "w") as f:
                f.write(stdout)
            report_args.extend(["--ios", str(ios_file)])

    # Stage 3: Cross-platform compare
    compare_output = output_dir / "compare_output.json"
    if (args.platform == "both" and not args.skip_compare
            and android_events.exists() and ios_events.exists()):
        success, stdout = run_stage(3, "Cross-platform comparison", [
            sys.executable, str(SCRIPTS_DIR / "compare_tracking.py"),
            str(android_events), str(ios_events)
        ], capture_stdout=True)
        if success and stdout.strip():
            with open(compare_output, "w") as f:
                f.write(stdout)
            report_args.extend(["--compare", str(compare_output)])
    else:
        print(f"\n[stage 3] SKIP — {'single platform' if args.platform != 'both' else 'user requested'}")

    # Stage 4: ClickHouse validation
    ch_output = output_dir / "validation_report.json"
    if not args.skip_ch:
        # Determine which capture file to use for CH
        ch_input = str(input_path)
        ch_cmd = [
            sys.executable, str(SCRIPTS_DIR / "validate_clickhouse.py"),
            ch_input,
            "--output", str(ch_output),
            "--wait-before-query", str(args.ch_wait),
            "--retry-not-found", str(args.ch_retry),
        ]
        if args.no_ssh_tunnel:
            ch_cmd.append("--no-ssh-tunnel")
        for pattern in args.exclude_events:
            ch_cmd.extend(["--exclude-events", pattern])

        success, _ = run_stage(4, "ClickHouse validation", ch_cmd)
        if ch_output.exists():
            report_args.extend(["--ch-report", str(ch_output)])
    else:
        print(f"\n[stage 4] SKIP — user requested --skip-ch")

    # Stage 5: Enhanced checks
    if not args.skip_checks:
        run_stage(5, "Enhanced validation checks", [
            sys.executable, str(SCRIPTS_DIR / "run_all_checks.py"),
            str(input_path)
        ])
        # run_all_checks writes to reports/ — auto-detected by generate_report
    else:
        print(f"\n[stage 5] SKIP — user requested --skip-checks")

    # Write report_bundle.json (always, regardless of --no-report)
    def _rel(p: Path) -> str | None:
        """Convert to path relative to output_dir, or None if not exists."""
        if p.exists():
            try:
                return str(p.relative_to(output_dir))
            except ValueError:
                return str(p)
        return None

    # Read checks_summary if available
    checks_summary_path = output_dir / "reports" / "checks_summary.json"
    checks_summary = {}
    if checks_summary_path.exists():
        try:
            with open(checks_summary_path) as f:
                raw = json.load(f)
            for k, v in raw.items():
                if k != "_totals" and isinstance(v, dict):
                    checks_summary[k] = v.get("status", "unknown")
        except (json.JSONDecodeError, OSError):
            pass

    bundle = {
        "version": "1.0",
        "session": args.session or output_dir.name,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "platform": args.platform,
        "title": args.title,
        "artifacts": {
            "android_capture": _rel(android_file),
            "ios_capture": _rel(ios_file),
            "compare": _rel(compare_output),
            "ch_report": _rel(ch_output),
            "reliability": _rel(output_dir / "reports" / "reliability_report.json"),
            "timeliness": _rel(output_dir / "reports" / "timeliness_report.json"),
            "privacy": _rel(output_dir / "reports" / "privacy_report.json"),
            "sequence": _rel(output_dir / "reports" / "sequence_report.json"),
            "doc": None,
        },
        "checks_summary": checks_summary,
        "pipeline_info": {
            "skip_ch": args.skip_ch,
            "skip_compare": args.skip_compare,
            "skip_checks": args.skip_checks,
            "ch_wait": args.ch_wait,
            "exclude_events": args.exclude_events,
        },
    }

    bundle_path = output_dir / "report_bundle.json"
    with open(bundle_path, "w") as f:
        json.dump(bundle, f, ensure_ascii=False, indent=2)
    print(f"\n[bundle] Written to {bundle_path}")

    # Stage 6: Generate report (unless --no-report)
    if not args.no_report:
        gen_cmd = [
            sys.executable, str(SCRIPTS_DIR / "generate_report.py"),
        ] + report_args

        run_stage(6, "Generate report", gen_cmd)

        report_path = output_dir / "tracking_report.md"
        print("\n" + "=" * 60)
        if report_path.exists():
            print(f"  Pipeline complete! Report: {report_path}")
        else:
            print("  Pipeline complete (with warnings). Check output above.")
        print("=" * 60)
    else:
        print("\n" + "=" * 60)
        print(f"  Pipeline complete (--no-report). Bundle: {bundle_path}")
        print(f"  To generate report later:")
        print(f"    python3 generate_report.py --bundle {bundle_path}")
        print("=" * 60)


if __name__ == "__main__":
    main()
