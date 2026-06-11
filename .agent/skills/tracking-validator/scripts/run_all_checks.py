#!/usr/bin/env python3
"""Orchestrator: run all validation checks on a capture session and output
results to the session's reports/ directory.

This script is the single entry point for running all enhanced validation
checks after data capture. It auto-detects available data and runs applicable
checks, skipping those that lack required inputs (e.g., funnel config, spec).

Usage:
  python3 run_all_checks.py <capture_file_or_session_dir> [options]

Examples:
  # From raw NDJSON file (auto-detects session dir)
  python3 run_all_checks.py captures/2026-06-03_2040_ios-business/raw/tracking_output.ndjson

  # From session directory
  python3 run_all_checks.py captures/2026-06-03_2040_ios-business/

  # With funnel config
  python3 run_all_checks.py captures/session/raw/tracking.ndjson --funnel-config funnel_config.json

  # Custom timeliness threshold
  python3 run_all_checks.py captures/session/ --timeliness-threshold 60

  # Skip specific checks
  python3 run_all_checks.py captures/session/ --skip coverage frequency

Output:
  All check results are written as JSON to <session>/reports/:
    - reliability_report.json
    - timeliness_report.json
    - privacy_report.json
    - sequence_report.json (requires funnel config)
    - coverage_report.json (requires capture_spec.json)
    - frequency_report.json
    - integrity_report.json
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


SCRIPTS_DIR = Path(__file__).parent


def find_session_and_input(target: str) -> tuple[Path, Path]:
    """Resolve target to (session_dir, raw_ndjson_file)."""
    target_path = Path(target).resolve()

    if target_path.is_file():
        # Direct file reference — walk up to find session dir
        # Expected: captures/<session>/raw/<file>.ndjson
        if target_path.parent.name == "raw":
            session_dir = target_path.parent.parent
        else:
            session_dir = target_path.parent
        return session_dir, target_path

    if target_path.is_dir():
        # Session directory — look for raw/*.ndjson
        raw_dir = target_path / "raw"
        if raw_dir.is_dir():
            candidates = sorted(raw_dir.glob("*.ndjson"), key=os.path.getmtime, reverse=True)
            if candidates:
                return target_path, candidates[0]
        # Maybe it IS the raw dir
        if target_path.name == "raw":
            candidates = sorted(target_path.glob("*.ndjson"), key=os.path.getmtime, reverse=True)
            if candidates:
                return target_path.parent, candidates[0]
        raise FileNotFoundError(
            f"No .ndjson files found in {raw_dir}. Run tracking_capture.py first."
        )

    raise FileNotFoundError(f"Target not found: {target}")


def run_check(script_name: str, args: list[str], label: str, summary: dict) -> dict | None:
    """Run a check script. Records result in summary dict. Returns None always."""
    script_path = SCRIPTS_DIR / script_name
    if not script_path.exists():
        print(f"  [{label}] SKIP — script not found: {script_path}", file=sys.stderr)
        summary[label] = {"status": "skip", "reason": "script not found"}
        return None

    cmd = [sys.executable, str(script_path)] + args
    print(f"  [{label}] Running: {' '.join(cmd[-3:])}")

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode != 0:
            err_msg = result.stderr[:500] or result.stdout[:200]
            print(f"  [{label}] FAILED (exit {result.returncode}): {err_msg[:200]}",
                  file=sys.stderr)
            summary[label] = {"status": "fail", "exit_code": result.returncode,
                              "error": err_msg[:500]}
            return None
        print(f"  [{label}] OK")
        summary[label] = {"status": "pass"}
        return None
    except subprocess.TimeoutExpired:
        print(f"  [{label}] TIMEOUT (>120s)", file=sys.stderr)
        summary[label] = {"status": "fail", "reason": "timeout (>120s)"}
        return None
    except Exception as e:
        print(f"  [{label}] ERROR: {e}", file=sys.stderr)
        summary[label] = {"status": "fail", "reason": str(e)}
        return None


def main():
    parser = argparse.ArgumentParser(
        description="Run all tracking validation checks on a capture session"
    )
    parser.add_argument("target",
                        help="Path to capture NDJSON file or session directory")
    parser.add_argument("--funnel-config",
                        help="Funnel configuration JSON file for event sequence check")
    parser.add_argument("--timeliness-threshold", type=int, default=30,
                        help="Timeliness delay threshold in seconds (default: 30)")
    parser.add_argument("--skip", nargs="*", default=[],
                        help="Checks to skip: reliability, timeliness, privacy, sequence, coverage, frequency, integrity")
    parser.add_argument("--exclude-report-type", nargs="*", default=[],
                        help="Exclude events by report type before running checks (e.g., tech)")
    args = parser.parse_args()

    # Resolve paths
    try:
        session_dir, input_file = find_session_and_input(args.target)
    except FileNotFoundError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    reports_dir = session_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    # Pre-filter: exclude events by report type (e.g., tech)
    _temp_file = None
    if args.exclude_report_type:
        exclude_types = {t.lower() for t in args.exclude_report_type}
        filtered_path = reports_dir / f"_filtered_input.ndjson"
        total, kept = 0, 0
        with open(input_file) as fin, open(filtered_path, "w") as fout:
            for line in fin:
                total += 1
                try:
                    entry = json.loads(line)
                    if entry.get("_report_type") in exclude_types:
                        continue
                except (json.JSONDecodeError, TypeError):
                    pass
                fout.write(line)
                kept += 1
        removed = total - kept
        if removed:
            print(f"[filter] Pre-filtered {removed}/{total} events with report_type in {args.exclude_report_type}")
        input_file = filtered_path
        _temp_file = filtered_path

    print(f"Session: {session_dir}")
    print(f"Input:   {input_file}")
    print(f"Reports: {reports_dir}")
    print(f"---")

    results_manifest = {}
    checks_summary = {}
    skip_set = set(s.lower() for s in args.skip)

    # 1. Reliability check
    if "reliability" not in skip_set:
        output_path = reports_dir / "reliability_report.json"
        run_check(
            "check_reliability.py",
            [str(input_file), "--output", str(output_path)],
            "reliability", checks_summary
        )
        if output_path.exists():
            results_manifest["reliability"] = str(output_path)
    else:
        checks_summary["reliability"] = {"status": "skip", "reason": "user requested"}

    # 2. Timeliness check
    if "timeliness" not in skip_set:
        output_path = reports_dir / "timeliness_report.json"
        run_check(
            "check_timeliness.py",
            [str(input_file),
             "--threshold", str(args.timeliness_threshold),
             "--output", str(output_path)],
            "timeliness", checks_summary
        )
        if output_path.exists():
            results_manifest["timeliness"] = str(output_path)
    else:
        checks_summary["timeliness"] = {"status": "skip", "reason": "user requested"}

    # 3. Privacy check
    if "privacy" not in skip_set:
        output_path = reports_dir / "privacy_report.json"
        run_check(
            "check_privacy.py",
            [str(input_file), "--output", str(output_path)],
            "privacy", checks_summary
        )
        if output_path.exists():
            results_manifest["privacy"] = str(output_path)
    else:
        checks_summary["privacy"] = {"status": "skip", "reason": "user requested"}

    # 4. Event sequence/funnel check
    if "sequence" not in skip_set:
        funnel_config = args.funnel_config
        if not funnel_config:
            candidates = [
                session_dir / "funnel_config.json",
                session_dir / "raw" / "funnel_config.json",
                Path.cwd() / "funnel_config.json",
                SCRIPTS_DIR / "funnel_config.json",
            ]
            for c in candidates:
                if c.exists():
                    funnel_config = str(c)
                    break

        if funnel_config and Path(funnel_config).exists():
            output_path = reports_dir / "sequence_report.json"
            run_check(
                "check_event_sequence.py",
                [str(input_file), "--config", funnel_config, "--output", str(output_path)],
                "sequence", checks_summary
            )
            if output_path.exists():
                results_manifest["sequence"] = str(output_path)
        else:
            suggested_config = session_dir / "funnel_config.json"
            print("  [sequence] No funnel config found, auto-generating suggestions...")
            run_check(
                "suggest_funnels.py",
                [str(input_file), "--output", str(suggested_config)],
                "suggest-funnels", checks_summary
            )
            if suggested_config.exists():
                output_path = reports_dir / "sequence_report.json"
                run_check(
                    "check_event_sequence.py",
                    [str(input_file), "--config", str(suggested_config),
                     "--output", str(output_path)],
                    "sequence", checks_summary
                )
                if output_path.exists():
                    results_manifest["sequence"] = str(output_path)
    else:
        checks_summary["sequence"] = {"status": "skip", "reason": "user requested"}

    # 5. Coverage check (requires capture_spec.json)
    if "coverage" not in skip_set:
        spec_path = None
        spec_candidates = [
            session_dir / "capture_spec.json",
            session_dir / "raw" / "capture_spec.json",
        ]
        for c in spec_candidates:
            if c.exists():
                spec_path = c
                break

        if spec_path:
            output_path = reports_dir / "coverage_report.json"
            run_check(
                "check_coverage.py",
                [str(input_file), "--spec", str(spec_path), "--output", str(output_path)],
                "coverage", checks_summary
            )
            if output_path.exists():
                results_manifest["coverage"] = str(output_path)
        else:
            print("  [coverage] SKIP — no capture_spec.json found")
            checks_summary["coverage"] = {"status": "skip", "reason": "no capture_spec.json"}
    else:
        checks_summary["coverage"] = {"status": "skip", "reason": "user requested"}

    # 6. Frequency check
    if "frequency" not in skip_set:
        output_path = reports_dir / "frequency_report.json"
        freq_args = [str(input_file), "--output", str(output_path)]
        rules_path = session_dir / "frequency_rules.json"
        if rules_path.exists():
            freq_args.extend(["--rules", str(rules_path)])
        run_check(
            "check_frequency.py",
            freq_args,
            "frequency", checks_summary
        )
        if output_path.exists():
            results_manifest["frequency"] = str(output_path)
    else:
        checks_summary["frequency"] = {"status": "skip", "reason": "user requested"}

    # 7. Data integrity check
    if "integrity" not in skip_set:
        output_path = reports_dir / "integrity_report.json"
        integrity_args = [str(input_file), "--output", str(output_path)]
        spec_path_for_integrity = None
        for c in [session_dir / "capture_spec.json", session_dir / "raw" / "capture_spec.json"]:
            if c.exists():
                spec_path_for_integrity = c
                break
        if spec_path_for_integrity:
            integrity_args.extend(["--spec", str(spec_path_for_integrity)])
        run_check(
            "check_data_integrity.py",
            integrity_args,
            "integrity", checks_summary
        )
        if output_path.exists():
            results_manifest["integrity"] = str(output_path)
    else:
        checks_summary["integrity"] = {"status": "skip", "reason": "user requested"}

    # Write manifest for generate_report.py
    manifest_path = reports_dir / "checks_manifest.json"
    with open(manifest_path, "w") as f:
        json.dump(results_manifest, f, indent=2)

    # Write checks summary (pass/fail/skip with reasons)
    summary_path = reports_dir / "checks_summary.json"
    passed = sum(1 for v in checks_summary.values() if v.get("status") == "pass")
    failed = sum(1 for v in checks_summary.values() if v.get("status") == "fail")
    skipped = sum(1 for v in checks_summary.values() if v.get("status") == "skip")
    checks_summary["_totals"] = {"passed": passed, "failed": failed, "skipped": skipped}
    with open(summary_path, "w") as f:
        json.dump(checks_summary, f, indent=2, ensure_ascii=False)

    print(f"---")
    print(f"Results: {passed} passed, {failed} failed, {skipped} skipped")
    print(f"Manifest:  {manifest_path}")
    print(f"Summary:   {summary_path}")

    if results_manifest:
        print(f"\nReport artifacts:")
        for check_type, path in results_manifest.items():
            print(f"  {check_type}: {path}")

    # Cleanup temp filtered file
    if _temp_file and _temp_file.exists():
        _temp_file.unlink()

    # Exit with failure code if any check failed
    if failed > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
