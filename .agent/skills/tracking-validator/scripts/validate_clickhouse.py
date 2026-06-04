#!/usr/bin/env python3
"""Validate captured tracking events against ClickHouse data via SSH tunnel.

ClickHouse stores tracking events with a split model:
- Common fields → dedicated columns (spm, uid, traceId, platform, etc.)
- Variable/custom fields → extra (JSON string column)

This script batch-queries CH by traceId, merges extra JSON with columns, and diffs.

Credentials are read from:
  1. config/.env file (auto-loaded if exists)
  2. Environment variables (override .env values)

Environment variables:
  CH_USER      — ClickHouse user (required)
  CH_PASS      — ClickHouse password (required)
  CH_TABLE     — ClickHouse table, e.g. kiti.zb_app_event_report_new
  SSH_HOST     — Jump host (optional, skip to use --no-ssh-tunnel)
  SSH_USER     — SSH user (optional)
  SSH_KEY      — SSH private key path (default: ~/.ssh/id_rsa)
  SSH_REMOTE   — Remote ClickHouse host from jump box (default: 127.0.0.1)
  SSH_PORT     — SSH port (default: 22)
  CH_HTTP_PORT — ClickHouse HTTP port (default: 8123)

Usage:
  # Option 1: Create config/.env file (one-time setup)
  cp config/.env.example config/.env
  # Edit config/.env with your credentials
  python3 validate_clickhouse.py --input ios_tracking.json

  # Option 2: Set env vars manually
  export CH_USER=ck_user_test CH_PASS='your-password' ...
  python3 validate_clickhouse.py --input ios_tracking.json

  # With manual SSH tunnel:
  ssh -f -N -L 8123:172.29.14.23:8123 ec2-user@18.185.9.137 -i ~/.ssh/id_rsa
  python3 validate_clickhouse.py --input ios_tracking.json --no-ssh-tunnel
"""

import argparse
import base64
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib import request, parse


# ---------------------------------------------------------------------------
# Auto-load config/.env
# ---------------------------------------------------------------------------

def find_project_root() -> Path:
    """Find project root by looking for .git or captures/ directory."""
    # Prioritize current working directory
    cwd = Path.cwd()
    if (cwd / ".git").exists() or (cwd / "captures").exists() or (cwd / "config").exists():
        return cwd
    
    # Fallback to script's project root
    script_root = Path(__file__).resolve().parent.parent.parent.parent.parent
    if (script_root / ".git").exists() or (script_root / "config").exists():
        return script_root
    
    return cwd


def load_env_file():
    """Load environment variables from config/.env if it exists.
    
    Search order:
    1. CWD/config/.env (current project)
    2. Script's project root/config/.env (skill's home project)
    
    If no config found and CH_USER not set, creates example template.
    """
    search_paths = [
        Path.cwd() / "config" / ".env",
        Path(__file__).resolve().parent.parent.parent.parent.parent / "config" / ".env",
    ]
    
    for env_path in search_paths:
        if env_path.exists():
            loaded = []
            with open(env_path) as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    if "=" in line:
                        key, _, value = line.partition("=")
                        key = key.strip()
                        value = value.strip()
                        if key not in os.environ:
                            os.environ[key] = value
                            loaded.append(key)
            if loaded:
                print(f"[config] Loaded from {env_path}: {', '.join(loaded)}")
            return True
    
    # No config found - check if we need it
    if not os.environ.get("CH_USER"):
        # Create example in current working directory
        config_dir = Path.cwd() / "config"
        example_path = config_dir / ".env.example"
        env_path = config_dir / ".env"
        
        if not example_path.exists():
            config_dir.mkdir(parents=True, exist_ok=True)
            example_content = """# ClickHouse 配置模板
# 复制此文件为 .env 并填入实际值

# ClickHouse 认证
CH_USER=ck_user_test
CH_PASS=your-password-here

# ClickHouse 表名
CH_TABLE_BUSINESS=kiti.zb_app_event_report_new
CH_TABLE_TECH=kiti.zb_app_tech_event_report

# SSH 隧道配置（用于连接内网 ClickHouse）
SSH_HOST=your-jump-host
SSH_USER=ec2-user
SSH_REMOTE=clickhouse-internal-ip
# SSH_KEY=~/.ssh/id_rsa  # 可选，默认使用 ~/.ssh/id_rsa
"""
            with open(example_path, "w") as f:
                f.write(example_content)
            print(f"[config] Created {example_path}")
        
        print(f"[config] ClickHouse not configured. Run:")
        print(f"         cp config/.env.example config/.env")
        print(f"         # Edit config/.env with your credentials")
    
    return False


# Auto-load on import
load_env_file()


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

BATCH_SIZE = 100  # traceIds per ClickHouse query

SERVER_ONLY_FIELDS = {"savetime", "sourceip", "ip", "app_id", "logreporttype", "roomid"}

FIELD_NAME_MAP = {"vendeor": "vendor"}  # App has a typo → correct column name

NATURAL_DIFF_FIELDS = {"signature", "logstreamname"}

CLIENT_TS_FIELD = "clientts"

# URL path keyword → report type label
REPORT_TYPE_TABLE_MAP = {
    "reportV2": "business",
    "reportTech": "tech",
}


def normalize_val(v):
    """Normalize for comparison — handles Python bool vs JSON bool casing."""
    s = str(v)
    if s.lower() in ("false", "true"):
        return s.lower()
    return s


def resolve_table(event: dict, args) -> str:
    """Determine ClickHouse table for an event.

    Priority:
    1. _report_type field → lookup in REPORT_TYPE_TABLE_MAP
    2. URL path keyword → lookup in REPORT_TYPE_TABLE_MAP
    3. Fall back to args.ch_table (user-provided default)
    """
    report_type = event.get("_report_type")
    if not report_type:
        url = event.get("_capture_url", "") or event.get("url", "")
        for keyword, label in REPORT_TYPE_TABLE_MAP.items():
            if keyword in url:
                report_type = label
                break

    if report_type == "tech":
        return args.ch_table_tech
    # business or unknown → default table
    return args.ch_table


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args():
    p = argparse.ArgumentParser(
        description="Validate captured tracking events against ClickHouse"
    )
    p.add_argument("--input", required=True, help="Captured tracking JSON file")
    p.add_argument("--ch-table", help="ClickHouse table for business events (or CH_TABLE / CH_TABLE_BUSINESS env var)")
    p.add_argument("--ch-table-tech", help="ClickHouse table for tech events (or CH_TABLE_TECH env var, falls back to --ch-table)")
    p.add_argument("--ch-user", help="ClickHouse user (or set CH_USER env var)")
    p.add_argument("--ch-pass", help="ClickHouse password (or set CH_PASS env var)")
    p.add_argument("--ch-http-port", help="ClickHouse HTTP port (or CH_HTTP_PORT env var, default 8123)")
    p.add_argument("--match-key", default="traceId", help="Match key field (default: traceId)")
    p.add_argument("--ssh-host", help="SSH jump host (or SSH_HOST env var)")
    p.add_argument("--ssh-user", help="SSH user (or SSH_USER env var)")
    p.add_argument("--ssh-port", help="SSH port (or SSH_PORT env var, default 22)")
    p.add_argument("--ssh-key", help="SSH private key (or SSH_KEY env var, default ~/.ssh/id_rsa)")
    p.add_argument("--ssh-remote-host", help="CH host from jump box (or SSH_REMOTE env var)")
    p.add_argument("--no-ssh-tunnel", action="store_true", help="Skip SSH, connect to localhost")
    p.add_argument("--time-window-sec", type=int, default=10, help="Fallback time window (default: 10s)")
    p.add_argument("--ignore-fields", nargs="*", default=[], help="Extra fields to skip")
    p.add_argument("--output", default="validation_report.json", help="Output path")
    p.add_argument("--verbose", "-v", action="store_true", help="Print all diffs")
    p.add_argument("--wait-before-query", type=int, default=0,
                   help="Seconds to wait before querying CH (allows write pipeline to flush)")
    p.add_argument("--retry-not-found", type=int, default=0,
                   help="Retry not-found events N times with increasing delay (5s, 10s, ...)")
    p.add_argument("--exclude-events", nargs="*", default=[],
                   help="Event spm/action_name patterns to exclude from validation "
                        "(e.g., kiti.app.tech.http)")
    return p.parse_args()


def resolve_config(args):
    """Merge CLI args with env vars. CLI takes precedence."""
    env = os.environ
    args.ch_user = args.ch_user or env.get("CH_USER", "default")
    args.ch_pass = args.ch_pass or env.get("CH_PASS", "")
    args.ch_http_port = args.ch_http_port or env.get("CH_HTTP_PORT", "8123")

    # Table resolution: --ch-table > CH_TABLE_BUSINESS > CH_TABLE
    args.ch_table = args.ch_table or env.get("CH_TABLE_BUSINESS") or env.get("CH_TABLE", "")
    # Tech table: --ch-table-tech > CH_TABLE_TECH > falls back to ch_table
    args.ch_table_tech = args.ch_table_tech or env.get("CH_TABLE_TECH") or args.ch_table

    args.ssh_host = args.ssh_host or env.get("SSH_HOST")
    args.ssh_user = args.ssh_user or env.get("SSH_USER")
    args.ssh_port = args.ssh_port or env.get("SSH_PORT", "22")
    args.ssh_key = args.ssh_key or env.get("SSH_KEY", os.path.expanduser("~/.ssh/id_rsa"))
    args.ssh_remote_host = args.ssh_remote_host or env.get("SSH_REMOTE", "127.0.0.1")

    if not args.ch_pass:
        print("ERROR: CH_PASS env var is required (or --ch-pass)")
        sys.exit(1)


# ---------------------------------------------------------------------------
# SSH tunnel
# ---------------------------------------------------------------------------

def start_ssh_tunnel(args):
    from sshtunnel import SSHTunnelForwarder

    tunnel = SSHTunnelForwarder(
        (args.ssh_host, int(args.ssh_port)),
        ssh_username=args.ssh_user,
        ssh_pkey=args.ssh_key if args.ssh_key else None,
        remote_bind_address=(args.ssh_remote_host, int(args.ch_http_port)),
        local_bind_address=("127.0.0.1", int(args.ch_http_port)),
    )
    tunnel.start()
    print(f"[tunnel] localhost:{args.ch_http_port} → {args.ssh_host} → "
          f"{args.ssh_remote_host}:{args.ch_http_port}")
    return tunnel


# ---------------------------------------------------------------------------
# ClickHouse HTTP client
# ---------------------------------------------------------------------------

class ClickHouseClient:
    def __init__(self, host="127.0.0.1", port="8123", user="default", password=""):
        self.base = f"http://{host}:{port}/"
        self.auth = base64.b64encode(f"{user}:{password}".encode()).decode()

    def query(self, sql: str) -> list[dict]:
        if "FORMAT" not in sql.upper():
            sql += " FORMAT JSONEachRow"
        url = self.base + "?" + parse.urlencode({"query": sql})
        req = request.Request(url, headers={"Authorization": f"Basic {self.auth}"})
        with request.urlopen(req, timeout=30) as resp:
            body = resp.read().decode("utf-8")
        if not body.strip():
            return []
        return [json.loads(line) for line in body.strip().split("\n") if line]


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------

def load_captured_events(path: str) -> list[dict]:
    """Parse tracking JSON (array or NDJSON) into a flat list of event dicts."""
    with open(path) as f:
        first_char = f.read(1)
        f.seek(0)
        if first_char == "[":
            raw = json.load(f)  # JSON array format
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

    events = []
    for entry in raw:
        body_str = entry.get("request_body", "")
        if not body_str:
            continue
        try:
            body = json.loads(body_str)
        except json.JSONDecodeError:
            continue
        items = body if isinstance(body, list) else [body]
        for item in items:
            if isinstance(item, dict):
                item["_capture_url"] = entry.get("url")
                item["_capture_ts"] = entry.get("timestamp")
                item["_report_type"] = entry.get("_report_type")
                events.append(item)
    return events


def flatten(d: dict, parent: str = "") -> dict:
    items = {}
    for k, v in d.items():
        if k.startswith("_"):
            continue
        new_key = f"{parent}.{k}" if parent else k
        if isinstance(v, dict):
            items.update(flatten(v, new_key))
        elif isinstance(v, list):
            items[new_key] = json.dumps(v, ensure_ascii=False)
        else:
            items[new_key] = v
    return items


# ---------------------------------------------------------------------------
# Batch query
# ---------------------------------------------------------------------------

def batch_fetch(ch: ClickHouseClient, table: str, match_key: str,
                trace_ids: list[str]) -> dict[str, dict]:
    """Query ClickHouse for multiple traceIds in batches. Returns {traceId: row}."""
    result = {}
    for batch_start in range(0, len(trace_ids), BATCH_SIZE):
        batch = trace_ids[batch_start:batch_start + BATCH_SIZE]
        quoted = ", ".join(f"'{tid}'" for tid in batch)
        sql = f"SELECT * FROM {table} WHERE {match_key} IN ({quoted})"
        rows = ch.query(sql)
        for row in rows:
            result[row[match_key]] = row
        print(f"[batch] {batch_start + len(batch)}/{len(trace_ids)} traceIds queried, "
              f"got {len(rows)} rows")
    return result


# ---------------------------------------------------------------------------
# CH record normalization
# ---------------------------------------------------------------------------

def normalize_ch_record(ch_row: dict) -> dict:
    """Merge CH columns + parsed extra JSON. Remap clientTs → ts.

    Also applies FIELD_NAME_MAP to CH-side extra fields (e.g., vendeor → vendor)
    so they align with the capture-side remapping.
    """
    extra_str = ch_row.pop("extra", "{}")
    ch_row.pop("saveTime", None)
    ch_row.pop("sourceIp", None)
    ch_row.pop("ip", None)
    ch_row.pop("app_id", None)
    ch_row.pop("ts", None)  # server-side ts, use extra.clientTs instead

    try:
        extra = json.loads(extra_str) if extra_str else {}
    except json.JSONDecodeError:
        extra = {}

    if "clientTs" in extra:
        extra["ts"] = extra.pop("clientTs")

    # Merge extra + columns. Columns take precedence for shared keys.
    merged = dict(extra)
    merged.update(ch_row)

    # Apply same field name remapping to CH side for consistent comparison
    for old_key, new_key in FIELD_NAME_MAP.items():
        if old_key in merged and (new_key not in merged or not merged[new_key]):
            merged[new_key] = merged.pop(old_key)

    return flatten(merged)


# ---------------------------------------------------------------------------
# Field comparison
# ---------------------------------------------------------------------------

def compare(captured: dict, ch_normalized: dict, ignore: set) -> list[dict]:
    cap_flat = flatten(captured)
    cap_lower = {}
    for k, v in cap_flat.items():
        key = FIELD_NAME_MAP.get(k.lower(), k.lower())
        cap_lower[key] = v

    ch_lower = {k.lower(): v for k, v in ch_normalized.items()}
    all_keys = set(cap_lower.keys()) | set(ch_lower.keys())
    diffs = []

    for key in sorted(all_keys):
        if key.startswith("_"):
            continue
        if key in SERVER_ONLY_FIELDS:
            continue
        if key in NATURAL_DIFF_FIELDS or key in ignore:
            continue
        if key == CLIENT_TS_FIELD:
            continue

        in_cap = key in cap_lower
        in_ch = key in ch_lower

        if in_cap and in_ch:
            cap_val = cap_lower[key]
            ch_val = ch_lower[key]
            if normalize_val(cap_val) != normalize_val(ch_val):
                diffs.append({
                    "field": key,
                    "captured": cap_val,
                    "clickhouse": ch_val,
                    "status": "mismatch",
                })
        elif in_cap and not in_ch:
            diffs.append({
                "field": key,
                "captured": cap_lower[key],
                "clickhouse": "(missing)",
                "status": "missing_in_ch",
            })
        else:
            diffs.append({
                "field": key,
                "captured": "(missing)",
                "clickhouse": ch_lower[key],
                "status": "missing_in_capture",
            })

    return diffs


# ---------------------------------------------------------------------------
# Fallback query (per-event, only when batch doesn't find it)
# ---------------------------------------------------------------------------

def fallback_query(ch: ClickHouseClient, table: str, event: dict,
                   time_window_sec: int) -> dict | None:
    """Try matching by uid + action_name + clientTs time window."""
    uid = event.get("uid", "")
    action = event.get("action_name", "")
    ts = event.get("ts", "")
    if not (uid and action and ts):
        return None
    try:
        ts_ms = int(ts)
        window_ms = time_window_sec * 1000
        sql = (
            f"SELECT * FROM {table} "
            f"WHERE uid = '{uid}' "
            f"AND JSONExtractString(extra, 'action_name') = '{action}' "
            f"AND toInt64(JSONExtractString(extra, 'clientTs')) "
            f"  BETWEEN {ts_ms - window_ms} AND {ts_ms + window_ms} "
            f"LIMIT 1"
        )
        rows = ch.query(sql)
        return rows[0] if rows else None
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    args = parse_args()
    resolve_config(args)
    tunnel = None

    try:
        if not args.no_ssh_tunnel:
            if not args.ssh_host or not args.ssh_user:
                print("ERROR: --ssh-host/--ssh-user required, or set SSH_HOST/SSH_USER, or --no-ssh-tunnel")
                sys.exit(1)
            tunnel = start_ssh_tunnel(args)

        ch = ClickHouseClient(
            host="127.0.0.1",
            port=args.ch_http_port,
            user=args.ch_user,
            password=args.ch_pass,
        )

        events = load_captured_events(args.input)
        print(f"[input] Loaded {len(events)} events from {args.input}")

        # Wait before querying (allow write pipeline to flush)
        if args.wait_before_query > 0:
            print(f"[wait] Waiting {args.wait_before_query}s for CH write pipeline to flush...")
            time.sleep(args.wait_before_query)

        # Exclude events matching patterns
        if args.exclude_events:
            exclude_patterns = [p.lower() for p in args.exclude_events]
            original_count = len(events)

            def _matches_exclude(e):
                spm = str(e.get("spm") or "").lower()
                action = str(e.get("action_name") or "").lower()
                return any(pat in spm or pat in action for pat in exclude_patterns)

            events = [e for e in events if not _matches_exclude(e)]
            excluded = original_count - len(events)
            if excluded:
                print(f"[exclude] Removed {excluded} events matching: {', '.join(args.exclude_events)}")

        ignore = {f.lower() for f in (args.ignore_fields or [])}
        match_key = args.match_key

        # Separate events with and without match key
        with_key = []
        without_key = []
        for i, event in enumerate(events):
            if event.get(match_key):
                with_key.append((i, event))
            else:
                without_key.append((i, event))

        # Group events with key by their target CH table
        table_events: dict[str, list] = {}
        for i, event in with_key:
            tbl = resolve_table(event, args)
            table_events.setdefault(tbl, []).append((i, event))

        # Batch query each table separately
        all_ch_rows: dict[str, dict[str, dict]] = {}
        for tbl, tbl_events in table_events.items():
            trace_ids = [e[match_key] for _, e in tbl_events]
            print(f"[table] {tbl}: querying {len(trace_ids)} traceIds...")
            all_ch_rows[tbl] = batch_fetch(ch, tbl, match_key, trace_ids)

        # Results
        results_data = {
            "report_time": datetime.now().isoformat(),
            "input_file": args.input,
            "ch_table": args.ch_table,
            "ch_table_tech": args.ch_table_tech,
            "total_events": len(events),
            "matched": 0,
            "not_found": 0,
            "not_found_in_ch": 0,
            "errors": 0,
            "events": [],
        }

        # Events without match key
        for i, event in without_key:
            results_data["not_found"] += 1
            results_data["events"].append({
                "index": i,
                "action_name": event.get("action_name"),
                "spm": event.get("spm"),
                "status": "skipped_no_match_key",
            })

        # Events with match key
        for i, event in with_key:
            tid = event[match_key]
            tbl = resolve_table(event, args)
            ch_rows = all_ch_rows.get(tbl, {})
            ch_row = ch_rows.get(tid)

            # Fallback if not found in batch
            if not ch_row:
                ch_row = fallback_query(ch, tbl, event, args.time_window_sec)

            if not ch_row:
                results_data["not_found"] += 1
                results_data["events"].append({
                    "index": i,
                    "action_name": event.get("action_name"),
                    "spm": event.get("spm"),
                    match_key: tid,
                    "uid": event.get("uid"),
                    "ts": event.get("ts"),
                    "ch_table": tbl,
                    "status": "not_found_in_ch",
                })
                continue

            results_data["matched"] += 1
            ch_normalized = normalize_ch_record(ch_row)
            diffs = compare(event, ch_normalized, ignore)

            results_data["events"].append({
                "index": i,
                "action_name": event.get("action_name"),
                "spm": event.get("spm"),
                match_key: tid,
                "uid": event.get("uid"),
                "ch_table": tbl,
                "status": "ok" if not diffs else "diff",
                "differences": diffs,
            })

            if args.verbose and diffs:
                print(f"\n[{i}] [{tbl}] {event.get('spm', '?')} / action={event.get('action_name', '?')} "
                      f"({len(diffs)} diffs):")
                for d in diffs:
                    print(f"  {d['status']:20s} {d['field']:30s} "
                          f"cap={str(d.get('captured', ''))[:50]:50s} "
                          f"ch={str(d.get('clickhouse', ''))[:50]}")

        # Retry not-found events with increasing delay
        if args.retry_not_found > 0:
            not_found_events = [
                e for e in results_data["events"]
                if e.get("status") == "not_found_in_ch" and e.get(match_key)
            ]
            if not_found_events:
                for retry_round in range(1, args.retry_not_found + 1):
                    delay = retry_round * 5
                    print(f"[retry {retry_round}/{args.retry_not_found}] "
                          f"{len(not_found_events)} not-found events, waiting {delay}s...")
                    time.sleep(delay)

                    retry_ids_by_table: dict[str, list[str]] = {}
                    for e in not_found_events:
                        tbl = e.get("ch_table", "")
                        if tbl:
                            retry_ids_by_table.setdefault(tbl, []).append(e[match_key])

                    newly_found = 0
                    for tbl, ids in retry_ids_by_table.items():
                        retry_rows = batch_fetch(ch, tbl, match_key, ids)
                        for e in list(not_found_events):
                            tid = e.get(match_key)
                            if tid and tid in retry_rows:
                                ch_normalized = normalize_ch_record(retry_rows[tid])
                                orig_event = None
                                for _, ev in with_key:
                                    if ev.get(match_key) == tid:
                                        orig_event = ev
                                        break
                                if orig_event:
                                    diffs = compare(orig_event, ch_normalized, ignore)
                                    e["status"] = "ok" if not diffs else "diff"
                                    e["differences"] = diffs
                                    e["_retry_round"] = retry_round
                                    results_data["matched"] += 1
                                    results_data["not_found"] -= 1
                                    not_found_events.remove(e)
                                    newly_found += 1

                    print(f"[retry {retry_round}] Found {newly_found} additional events")
                    if not not_found_events:
                        break

        # Summary
        total = len(events)
        ok = sum(1 for e in results_data["events"] if e["status"] == "ok")
        diff = sum(1 for e in results_data["events"] if e["status"] == "diff")

        # Per-table breakdown
        table_stats = {}
        for e in results_data["events"]:
            tbl = e.get("ch_table", "N/A")
            if tbl not in table_stats:
                table_stats[tbl] = {"total": 0, "ok": 0, "diff": 0, "not_found": 0}
            table_stats[tbl]["total"] += 1
            if e["status"] == "ok":
                table_stats[tbl]["ok"] += 1
            elif e["status"] == "diff":
                table_stats[tbl]["diff"] += 1
            elif e["status"] == "not_found_in_ch":
                table_stats[tbl]["not_found"] += 1

        summary = (
            f"[summary] Total: {total} | Matched: {results_data['matched']} | "
            f"OK: {ok} | Diffs: {diff} | "
            f"Not found: {results_data['not_found']} | Errors: {results_data['errors']}"
        )
        print(f"\n{summary}")
        for tbl, stats in sorted(table_stats.items()):
            print(f"  [{tbl}] total={stats['total']} ok={stats['ok']} "
                  f"diff={stats['diff']} not_found={stats['not_found']}")

        results_data["summary_line"] = summary
        results_data["ok_count"] = ok
        results_data["diff_count"] = diff
        results_data["table_stats"] = table_stats

        with open(args.output, "w") as f:
            json.dump(results_data, f, ensure_ascii=False, indent=2, default=str)
        print(f"[output] Report written to {args.output}")

    finally:
        if tunnel:
            tunnel.stop()
            print("[tunnel] SSH tunnel closed")


if __name__ == "__main__":
    main()
