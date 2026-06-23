#!/usr/bin/env python3
"""End-to-end pipeline orchestrator for mobile tracking validation.

Chains all validation stages after capture: split → convert → compare → CH → checks.
Outputs report_bundle.json for tracking-report-generator to consume.

Usage:
  python3 run_pipeline.py --input tracking_output.ndjson \\
    [--platform ios|android|both] \\
    [--session <name>] \\
    [--skip-ch] [--skip-compare] [--skip-checks] \\
    [--ch-wait 30] [--ch-retry 2] \\
    [--exclude-events <pattern...>] \\
    [--output-dir <dir>] \\
    [--title "报告标题"]

ClickHouse validation is mandatory (requires config/.env with CH credentials).
If config/.env is missing, it is auto-created from template; placeholder values
trigger interactive prompts. Pipeline aborts if credentials cannot be resolved.
SSH tunnel is auto-managed: checks if port 8123 is open, starts tunnel if needed.
Output: report_bundle.json + various JSON artifacts in captures/<session>/.
"""

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

SCRIPTS_DIR = Path(__file__).parent
sys.path.insert(0, str(SCRIPTS_DIR))

from lib.capture_io import (
    count_captured_by_spec,
    filter_capture_entries_by_spec,
    load_events as load_capture_entries,
)
from lib.env_config import ensure_env_config, load_env

def is_port_open(host: str, port: int, timeout: float = 2.0) -> bool:
    """Check if a TCP port is open."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except (OSError, socket.timeout):
        return False


def resolve_ssh_key() -> str | None:
    """Return expanded SSH private key path, or None to use OpenSSH defaults."""
    explicit = "SSH_KEY" in os.environ
    key_path = os.path.expanduser(os.environ.get("SSH_KEY", "~/.ssh/id_rsa"))
    if os.path.isfile(key_path):
        return key_path
    if explicit:
        print(f"[tunnel] ERROR: SSH_KEY not found: {key_path}")
    return None


def ensure_ssh_tunnel(local_port: int = 8123) -> bool:
    """Ensure SSH tunnel to ClickHouse is running. Returns True if ready."""
    if is_port_open("127.0.0.1", local_port):
        print(f"[tunnel] SSH tunnel already active on port {local_port}")
        return True

    ssh_host = os.environ.get("SSH_HOST")
    ssh_user = os.environ.get("SSH_USER", "ec2-user")
    ssh_remote = os.environ.get("SSH_REMOTE", "")

    if not ssh_host or not ssh_remote:
        print("[tunnel] SSH_HOST or SSH_REMOTE not set, cannot create tunnel")
        return False

    remote_host, _, remote_port = ssh_remote.partition(":")
    remote_port = remote_port or "8123"

    ssh_key = resolve_ssh_key()
    if "SSH_KEY" in os.environ and ssh_key is None:
        return False

    key_info = f" (key: {ssh_key})" if ssh_key else ""
    print(f"[tunnel] Starting SSH tunnel: localhost:{local_port} → {ssh_remote} via {ssh_user}@{ssh_host}{key_info}")
    try:
        cmd = [
            "ssh", "-f", "-N",
            "-o", "StrictHostKeyChecking=no",
            "-o", "ServerAliveInterval=60",
        ]
        if ssh_key:
            cmd.extend(["-i", ssh_key])
        cmd.extend([
            "-L", f"{local_port}:{remote_host}:{remote_port}",
            f"{ssh_user}@{ssh_host}",
        ])
        subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        for _ in range(10):
            time.sleep(1)
            if is_port_open("127.0.0.1", local_port):
                print(f"[tunnel] SSH tunnel established successfully")
                return True
        print("[tunnel] ERROR: tunnel started but port not reachable after 10s")
        return False
    except FileNotFoundError:
        print("[tunnel] ERROR: ssh command not found")
        return False
    except Exception as e:
        print(f"[tunnel] ERROR: {e}")
        return False


load_env()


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
                        help="(Deprecated) CH validation is now mandatory")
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
                        help="Report title (stored in bundle for report generator)")
    parser.add_argument("--doc",
                        help="Tracking doc JSON for compliance check (auto-detected from capture_spec.json)")
    parser.add_argument("--include-tech", action="store_true",
                        help="Include tech events in validation (default: skip)")
    parser.add_argument("--no-spec-filter", action="store_true",
                        help="Do not filter NDJSON by capture_spec.json SPMs")
    parser.add_argument("--spec-filter-strict", action="store_true",
                        help="Spec filter: exact spm+action match (default: SPM-level)")
    args = parser.parse_args()

    if args.skip_ch:
        print("[WARNING] --skip-ch 已废弃，CH 对账为必选项。仍将跳过本次执行。")

    if not args.skip_ch:
        ensure_env_config()

    input_path = Path(args.input).resolve()
    if not input_path.exists():
        print(f"ERROR: Input file not found: {input_path}", file=sys.stderr)
        sys.exit(1)

    # Determine output directory
    if args.output_dir:
        output_dir = Path(args.output_dir)
    elif "captures" in str(input_path):
        # Input is already in captures structure, use its parent
        output_dir = input_path.parent
        # If input is in raw/, go up one level to session root
        if output_dir.name == "raw":
            output_dir = output_dir.parent
    else:
        # Input is in project root — auto-create captures/<session>/ structure
        session_name = args.session or datetime.now().strftime("%Y-%m-%d_%H%M")
        if args.platform != "both":
            session_name += f"_{args.platform}"
        
        # Find project root (go up from input to find captures/ or .git)
        project_root = input_path.parent
        for _ in range(5):
            if (project_root / "captures").exists() or (project_root / ".git").exists():
                break
            if project_root.parent == project_root:
                break
            project_root = project_root.parent
        
        output_dir = project_root / "captures" / session_name
        print(f"[auto] Input in project root, output organized to: {output_dir}")
        
        # Move input file to captures/<session>/raw/
        raw_dir = output_dir / "raw"
        raw_dir.mkdir(parents=True, exist_ok=True)
        new_input_path = raw_dir / input_path.name
        if not new_input_path.exists():
            shutil.move(str(input_path), str(new_input_path))
            print(f"[auto] Moved input file to: {new_input_path}")
            input_path = new_input_path

    output_dir.mkdir(parents=True, exist_ok=True)

    # Auto-detect include_tech from capture_spec.json
    if not args.include_tech:
        spec_path = output_dir / "capture_spec.json"
        if spec_path.exists():
            try:
                with open(spec_path) as f:
                    spec = json.load(f)
                if spec.get("include_tech"):
                    args.include_tech = True
                    print("[auto] capture_spec contains tech SPMs, including tech events")
            except (json.JSONDecodeError, OSError):
                pass

    print("=" * 60)
    print("  Mobile Tracking Validation Pipeline")
    print("=" * 60)
    print(f"  Input:    {input_path}")
    print(f"  Platform: {args.platform}")
    print(f"  Output:   {output_dir}")
    print(f"  Options:  skip-ch={args.skip_ch}, skip-compare={args.skip_compare}, "
          f"skip-checks={args.skip_checks}, include-tech={args.include_tech}")
    print("=" * 60)

    # Ensure subdirectories exist
    raw_dir = output_dir / "raw"
    events_dir = output_dir / "events"
    reports_dir = output_dir / "reports"
    raw_dir.mkdir(parents=True, exist_ok=True)
    events_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    # Spec-scoped filter (align with tracking_capture doc-scoped capture)
    spec_filter_mode = None
    spec_filter_stats = None
    spec_data = None
    spec_path = output_dir / "capture_spec.json"
    if spec_path.exists() and not args.no_spec_filter:
        try:
            with open(spec_path, encoding="utf-8") as f:
                spec_data = json.load(f)
            entries, parse_skipped = load_capture_entries(str(input_path))
            if parse_skipped:
                print(f"[spec-filter] WARNING: skipped {parse_skipped} unparseable lines")
            filtered, spec_filter_stats = filter_capture_entries_by_spec(
                entries,
                spec_data,
                strict=args.spec_filter_strict,
            )
            filtered_path = raw_dir / "tracking_output_spec_scoped.ndjson"
            with open(filtered_path, "w", encoding="utf-8") as f:
                for entry in filtered:
                    f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            spec_filter_mode = (
                "doc_scoped_strict" if args.spec_filter_strict else "doc_scoped"
            )
            print(
                f"\n[spec-filter] {spec_filter_mode}: "
                f"{spec_filter_stats['input_requests']} requests → "
                f"{spec_filter_stats['output_requests']} "
                f"(dropped {spec_filter_stats['dropped_requests']}, "
                f"events {spec_filter_stats['events_before']} → "
                f"{spec_filter_stats['events_after']})"
            )
            input_path = filtered_path
        except (json.JSONDecodeError, OSError) as e:
            print(f"[spec-filter] WARNING: failed to apply capture_spec filter: {e}")

    # Document coverage summary (spm+action vs capture_spec)
    doc_coverage_summary = None
    doc_coverage_path = reports_dir / "doc_coverage_summary.json"
    if spec_path.exists():
        try:
            if spec_data is None:
                with open(spec_path, encoding="utf-8") as f:
                    spec_data = json.load(f)
            coverage_entries, _ = load_capture_entries(str(input_path))
            doc_coverage_summary = count_captured_by_spec(coverage_entries, spec_data)
            with open(doc_coverage_path, "w", encoding="utf-8") as f:
                json.dump(doc_coverage_summary, f, ensure_ascii=False, indent=2)
            print(
                f"\n[doc-coverage] {doc_coverage_summary['unique_captured']}/"
                f"{doc_coverage_summary['spec_total']} kinds, "
                f"{doc_coverage_summary['raw_upload_count']} raw uploads"
            )
        except (json.JSONDecodeError, OSError) as e:
            print(f"[doc-coverage] WARNING: failed to compute coverage: {e}")

    # Stage 1: Split by platform
    android_file = raw_dir / "tracking_android.json"
    ios_file = raw_dir / "tracking_ios.json"

    success, _ = run_stage(1, "Split by platform", [
        sys.executable, str(SCRIPTS_DIR / "split_capture.py"),
        str(input_path), "--output-dir", str(raw_dir), "--prefix", "tracking"
    ])

    if not success:
        print("WARNING: Split failed, attempting to continue with raw input")

    # Stage 2: Convert for compare
    android_events = events_dir / "android_events.json"
    ios_events = events_dir / "ios_events.json"

    if args.platform in ("both", "android") and android_file.exists():
        success, stdout = run_stage(2, "Convert Android for compare", [
            sys.executable, str(SCRIPTS_DIR / "convert_for_compare.py"),
            str(android_file)
        ], capture_stdout=True)
        if success and stdout.strip():
            with open(android_events, "w") as f:
                f.write(stdout)

    if args.platform in ("both", "ios") and ios_file.exists():
        success, stdout = run_stage(2, "Convert iOS for compare", [
            sys.executable, str(SCRIPTS_DIR / "convert_for_compare.py"),
            str(ios_file)
        ], capture_stdout=True)
        if success and stdout.strip():
            with open(ios_events, "w") as f:
                f.write(stdout)

    # Detect doc for compliance checking
    doc_path = None
    if args.doc:
        doc_path = Path(args.doc)
    else:
        # Auto-detect: capture_spec.json in session dir → generate compat doc
        spec_path = output_dir / "capture_spec.json"
        if spec_path.exists():
            print(f"\n[auto] Found capture_spec.json, generating compat doc for comparison")
            compat_doc = output_dir / "doc_compat.json"
            # Use analyze_doc's compat output mechanism (inline conversion)
            try:
                with open(spec_path) as f:
                    spec_data = json.load(f)
                compat = {}
                for ev in spec_data.get("events", []):
                    spm = ev.get("spm", "")
                    if spm not in compat:
                        compat[spm] = {
                            "params": {},
                            "required": ["spm", "action_name", "traceId", "uid", "platform"],
                            "module": "",
                        }
                    for fname, fdef in ev.get("fields", {}).items():
                        compat[spm]["params"][fname] = fdef.get("type", "string") if isinstance(fdef, dict) else "string"
                with open(compat_doc, "w") as f:
                    json.dump(compat, f, ensure_ascii=False, indent=2)
                doc_path = compat_doc
                print(f"  OK → {compat_doc}")
            except Exception as e:
                print(f"  WARNING: Failed to convert spec: {e}")

    # Stage 3: Cross-platform compare
    compare_output = reports_dir / "compare_output.json"
    if (args.platform == "both" and not args.skip_compare
            and android_events.exists() and ios_events.exists()):
        compare_cmd = [
            sys.executable, str(SCRIPTS_DIR / "compare_tracking.py"),
            str(android_events), str(ios_events)
        ]
        if doc_path and doc_path.exists():
            compare_cmd.append(str(doc_path))
        success, stdout = run_stage(3, "Cross-platform comparison", compare_cmd,
                                    capture_stdout=True)
        if success and stdout.strip():
            with open(compare_output, "w") as f:
                f.write(stdout)
    else:
        print(f"\n[stage 3] SKIP — {'single platform' if args.platform != 'both' else 'user requested'}")

    # Stage 4: ClickHouse validation (mandatory)
    ch_output = reports_dir / "validation_report.json"
    ch_success = False
    if args.skip_ch:
        print(f"\n[stage 4] SKIP — --skip-ch (deprecated)")
    else:
        tunnel_ok = ensure_ssh_tunnel(local_port=int(os.environ.get("CH_HTTP_PORT", "8123")))
        if not tunnel_ok:
            print(f"  WARNING: SSH tunnel unavailable, CH validation may fail")

        ch_input = str(input_path)
        ch_cmd = [
            sys.executable, str(SCRIPTS_DIR / "validate_clickhouse.py"),
            "--input", ch_input,
            "--output", str(ch_output),
            "--wait-before-query", str(args.ch_wait),
            "--retry-not-found", str(args.ch_retry),
            "--no-ssh-tunnel",
        ]
        for pattern in args.exclude_events:
            ch_cmd.extend(["--exclude-events", pattern])
        if not args.include_tech:
            ch_cmd.extend(["--exclude-report-type", "tech"])

        ch_success, _ = run_stage(4, "ClickHouse validation", ch_cmd)

    # Stage 4.5: CH field diagnosis + diff rollup
    ch_data = None
    ch_field_diagnosis = None
    ch_diff_by_kind = None
    ch_diff_path = reports_dir / "ch_diff_by_kind.json"
    ch_field_diagnosis_path = reports_dir / "ch_field_diagnosis.json"
    if ch_output.exists():
        try:
            with open(ch_output) as f:
                ch_data = json.load(f)
        except (json.JSONDecodeError, OSError) as exc:
            print(f"\n[ch-diagnosis] WARNING: failed to load CH report: {exc}")

    if ch_data and not args.skip_ch:
        try:
            from lib.ch_diff_summary import build_ch_diff_by_kind
            from lib.ch_field_diagnosis import build_ch_field_diagnosis
            from lib.ch_schema import fetch_table_columns
            from validate_clickhouse import ClickHouseClient

            schema_by_table: dict[str, set[str]] = {}
            if ensure_ssh_tunnel(local_port=int(os.environ.get("CH_HTTP_PORT", "8123"))):
                ch_client = ClickHouseClient(
                    host="127.0.0.1",
                    port=os.environ.get("CH_HTTP_PORT", "8123"),
                    user=os.environ.get("CH_USER", "default"),
                    password=os.environ.get("CH_PASS", ""),
                )
                for tbl in {ch_data.get("ch_table"), ch_data.get("ch_table_tech")} - {None, ""}:
                    try:
                        schema_by_table[tbl] = fetch_table_columns(ch_client, tbl)
                        print(f"[ch-diagnosis] schema {tbl}: {len(schema_by_table[tbl])} columns")
                    except Exception as exc:
                        print(f"[ch-diagnosis] WARNING: schema fetch failed for {tbl}: {exc}")

            ch_field_diagnosis = build_ch_field_diagnosis(ch_data, schema_by_table)
            with open(ch_field_diagnosis_path, "w") as f:
                json.dump(ch_field_diagnosis, f, ensure_ascii=False, indent=2)

            ch_diff_by_kind = build_ch_diff_by_kind(ch_data, field_diagnosis=ch_field_diagnosis)
            with open(ch_diff_path, "w") as f:
                json.dump(ch_diff_by_kind, f, ensure_ascii=False, indent=2)

            diagnosed = ch_field_diagnosis.get("summary", {}).get("fields_diagnosed", 0)
            print(f"[ch-diagnosis] {diagnosed} missing_in_ch fields diagnosed → {ch_field_diagnosis_path}")
        except Exception as exc:
            print(f"\n[ch-diagnosis] WARNING: failed to build field diagnosis: {exc}")
            if ch_data:
                try:
                    from lib.ch_diff_summary import build_ch_diff_by_kind
                    ch_diff_by_kind = build_ch_diff_by_kind(ch_data)
                    with open(ch_diff_path, "w") as f:
                        json.dump(ch_diff_by_kind, f, ensure_ascii=False, indent=2)
                except Exception as inner_exc:
                    print(f"[ch-diagnosis] WARNING: ch_diff_by_kind fallback failed: {inner_exc}")

    # Stage 5: Enhanced checks
    if not args.skip_checks:
        checks_cmd = [
            sys.executable, str(SCRIPTS_DIR / "run_all_checks.py"),
            str(input_path)
        ]
        if not args.include_tech:
            checks_cmd.extend(["--exclude-report-type", "tech"])
        run_stage(5, "Enhanced validation checks", checks_cmd)
        # run_all_checks writes to reports/ — auto-detected by generate_report
    else:
        print(f"\n[stage 5] SKIP — user requested --skip-checks")

    # Build verified events summary (kind-level rollup for report generator)
    verified_events_summary = None
    verified_events_path = reports_dir / "verified_events_summary.json"
    if doc_coverage_summary:
        try:
            from lib.event_verification import build_event_verification_matrix

            compare_data = None
            if compare_output and compare_output.exists():
                with open(compare_output) as f:
                    compare_data = json.load(f)
            integrity_data = None
            integrity_path = reports_dir / "integrity_report.json"
            if integrity_path.exists():
                with open(integrity_path) as f:
                    integrity_data = json.load(f)

            if ch_diff_by_kind is None and ch_data:
                from lib.ch_diff_summary import build_ch_diff_by_kind
                ch_diff_by_kind = build_ch_diff_by_kind(ch_data, field_diagnosis=ch_field_diagnosis)
                with open(ch_diff_path, "w") as f:
                    json.dump(ch_diff_by_kind, f, ensure_ascii=False, indent=2)

            verified_events_summary = build_event_verification_matrix(
                doc_coverage_summary,
                ch_report=ch_data,
                compare=compare_data,
                integrity=integrity_data,
                field_diagnosis=ch_field_diagnosis,
                platform_mode=args.platform,
            )
            if ch_field_diagnosis:
                verified_events_summary["ch_field_diagnosis"] = ch_field_diagnosis
            with open(verified_events_path, "w") as f:
                json.dump(verified_events_summary, f, ensure_ascii=False, indent=2)
            s = verified_events_summary["summary"]
            print(
                f"\n[verified-events] {s['verified']}/{s['total_spec']} verified, "
                f"{s['partial']} partial, {s['missing']} missing"
            )
        except Exception as exc:
            print(f"\n[verified-events] WARNING: failed to build summary: {exc}")

    # Write report_bundle.json (for tracking-report-generator to consume)
    def _rel(p: Path) -> str | None:
        """Convert to path relative to output_dir, or None if not exists."""
        if p.exists():
            try:
                return str(p.relative_to(output_dir))
            except ValueError:
                return str(p)
        return None

    # Read checks_summary if available
    checks_summary_path = reports_dir / "checks_summary.json"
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

    # Load capture coverage if available
    coverage_info = None
    coverage_path = output_dir / "capture_coverage.json"
    if coverage_path.exists():
        try:
            with open(coverage_path) as f:
                coverage_info = json.load(f).get("coverage")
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
            "reliability": _rel(reports_dir / "reliability_report.json"),
            "timeliness": _rel(reports_dir / "timeliness_report.json"),
            "privacy": _rel(reports_dir / "privacy_report.json"),
            "sequence": _rel(reports_dir / "sequence_report.json"),
            "coverage": _rel(reports_dir / "coverage_report.json"),
            "frequency": _rel(reports_dir / "frequency_report.json"),
            "integrity": _rel(reports_dir / "integrity_report.json"),
            "doc": _rel(doc_path) if doc_path else None,
            "capture_spec": _rel(output_dir / "capture_spec.json"),
            "capture_coverage": _rel(coverage_path),
            "doc_coverage": _rel(doc_coverage_path),
            "verified_events": _rel(verified_events_path),
            "ch_diff_by_kind": _rel(ch_diff_path),
            "ch_field_diagnosis": _rel(ch_field_diagnosis_path),
        },
        "checks_summary": checks_summary,
        "capture_coverage": coverage_info,
        "doc_coverage_summary": doc_coverage_summary,
        "verified_events_summary": verified_events_summary,
        "ch_field_diagnosis": ch_field_diagnosis,
        "include_tech": args.include_tech,
        "pipeline_info": {
            "skip_ch": args.skip_ch,
            "skip_compare": args.skip_compare,
            "skip_checks": args.skip_checks,
            "include_tech": args.include_tech,
            "ch_wait": args.ch_wait,
            "exclude_events": args.exclude_events,
            "filter_mode": spec_filter_mode,
            "spec_filter_stats": spec_filter_stats,
        },
    }

    bundle_path = output_dir / "report_bundle.json"
    with open(bundle_path, "w") as f:
        json.dump(bundle, f, ensure_ascii=False, indent=2)
    print("\n" + "=" * 60)
    print(f"  Validation complete!")
    print(f"  Output: {bundle_path}")
    print("=" * 60)


if __name__ == "__main__":
    main()
