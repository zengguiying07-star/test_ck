#!/usr/bin/env python3
"""mitmproxy addon — capture mobile tracking/analytics events to NDJSON.

NDJSON (Newline Delimited JSON) format: one JSON object per line.
This enables O(1) append — no read+parse+rewrite of the entire file per event.

Auto-detects:
  - Platform from header (platform: 1=android, 2=ios) → _platform field
  - Report type from URL path (reportV2=business, reportTech=tech) → _report_type field

Auto-organizes output into captures/<session>/raw/ directory when output path
is a simple filename without directory prefix.

Spec-driven coverage (optional):
  When --set tracking_spec=<path> is provided, the addon tracks coverage
  against the expected events and outputs real-time progress + final
  capture_coverage.json on shutdown.

Usage:
  mitmdump -p 8080 --set listen_host=0.0.0.0 \\
    -s tracking_capture.py \\
    --set tracking_domain=appzb.test.4dim.ai,appbak.test.4dim.ai \\
    --set tracking_output=tracking_output.ndjson

  # With spec-driven coverage (doc-scoped capture — filter auto-enabled):
  --set tracking_spec=captures/<session>/capture_spec.json

  # Explicitly disable doc-scoped filter (capture all domain traffic + coverage):
  --set tracking_spec_filter=false

  # Strict: only exact spm+action from spec (default: SPM-level):
  --set tracking_spec_filter_strict=true

  # Optional filters:
  --set tracking_platform=android        # Only Android events
  --set tracking_report_type=business    # Only business tracking (reportV2)

  # Explicit session name (otherwise auto-generated from timestamp):
  --set tracking_session=my-test-session
"""

import atexit
import json
import os
import time
from datetime import datetime
from pathlib import Path
from mitmproxy import http, ctx

TRACKING_URL_KEYWORDS = [
    "report", "track", "event", "log", "analytics",
    "buried", "bury", "maidian", "beacon",
]
TRACKING_BODY_KEYS = [
    "event", "eventName", "event_name", "event_type",
    "type", "action", "tracking",
]

PLATFORM_MAP = {"1": "android", "2": "ios"}

REPORT_TYPE_MAP = {
    "reportV2": "business",
    "reportTech": "tech",
}


class CoverageTracker:
    """Tracks event coverage against a capture_spec.json."""

    def __init__(self, spec_path: str):
        self._spec = self._load_spec(spec_path)
        self._spec_path = spec_path
        self._captured: dict[str, dict] = {}  # key -> {count, platforms}
        self._unexpected: dict[str, int] = {}  # key -> count
        self._start_time = time.time()
        self._last_summary_time = 0.0
        self._total_expected = self._spec.get("summary", {}).get("total_events", 0)
        self._event_index = self._build_index()

    def _load_spec(self, path: str) -> dict:
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def _build_index(self) -> dict[str, dict]:
        """Build lookup index: 'spm/action_name' -> event definition."""
        index = {}
        for ev in self._spec.get("events", []):
            key = f"{ev['spm']}/{ev['action_name']}"
            index[key] = ev
        return index

    @property
    def spec_spms(self) -> set[str]:
        """Return the set of SPMs defined in the spec (for filtering)."""
        return {ev["spm"] for ev in self._spec.get("events", [])}

    def is_in_spec(self, spm: str, action_name: str) -> bool:
        """Check if a specific event matches the spec (spm-level or exact match)."""
        return f"{spm}/{action_name}" in self._event_index

    def record_event(self, spm: str, action_name: str, platform: str | None) -> str:
        """Record a captured event. Returns log message for the terminal."""
        key = f"{spm}/{action_name}"

        if key in self._event_index:
            ev_def = self._event_index[key]
            if key not in self._captured:
                self._captured[key] = {"count": 0, "platforms": set()}
            self._captured[key]["count"] += 1
            if platform:
                self._captured[key]["platforms"].add(platform)

            covered = len(self._captured)
            label = ev_def.get("action_label", "")
            label_str = f" ({label})" if label else ""
            return (
                f"[coverage] HIT {spm} action={action_name}{label_str} "
                f" [{covered}/{self._total_expected}]"
            )
        else:
            self._unexpected[key] = self._unexpected.get(key, 0) + 1
            return f"[coverage] NEW {spm} action={action_name} (not in spec)"

    def should_print_summary(self) -> bool:
        """Check if 30 seconds have elapsed since last summary."""
        now = time.time()
        if now - self._last_summary_time >= 30:
            self._last_summary_time = now
            return True
        return False

    def get_summary_line(self) -> str:
        """Return periodic summary line."""
        covered = len(self._captured)
        missing = self._total_expected - covered
        extra = len(self._unexpected)
        rate = (covered / self._total_expected * 100) if self._total_expected else 0
        return (
            f"[coverage] === Progress: {covered}/{self._total_expected} "
            f"({rate:.0f}%) | Missing: {missing} | Extra: {extra} ==="
        )

    def generate_report(self, output_dir: str) -> str:
        """Generate capture_coverage.json and return its path."""
        duration = time.time() - self._start_time

        captured_events = []
        for key, data in self._captured.items():
            spm, action = key.rsplit("/", 1)
            captured_events.append({
                "spm": spm,
                "action_name": action,
                "count": data["count"],
                "platforms": sorted(data["platforms"]),
            })

        missing_events = []
        for key, ev_def in self._event_index.items():
            if key not in self._captured:
                missing_events.append({
                    "spm": ev_def["spm"],
                    "action_name": ev_def["action_name"],
                    "description": ev_def.get("description", ""),
                    "trigger_hint": ev_def.get("trigger_hint", ""),
                })

        unexpected_events = []
        for key, count in self._unexpected.items():
            spm, action = key.rsplit("/", 1)
            unexpected_events.append({
                "spm": spm,
                "action_name": action,
                "count": count,
            })

        covered = len(self._captured)
        report = {
            "spec_file": Path(self._spec_path).name,
            "session": Path(output_dir).name if output_dir else "",
            "duration_sec": round(duration, 1),
            "captured_events": captured_events,
            "missing_events": missing_events,
            "unexpected_events": unexpected_events,
            "coverage": {
                "total_expected": self._total_expected,
                "captured": covered,
                "missing": self._total_expected - covered,
                "rate": round(covered / self._total_expected, 3)
                if self._total_expected
                else 0,
            },
        }

        report_path = Path(output_dir) / "capture_coverage.json"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return str(report_path)

    def print_final_report(self):
        """Print human-readable coverage report to log."""
        covered = len(self._captured)
        rate = (covered / self._total_expected * 100) if self._total_expected else 0
        modules = ", ".join(self._spec.get("target_modules", []))

        lines = [
            "",
            "═" * 40,
            f"  抓包覆盖率报告",
            f"  模块: {modules}",
            f"  覆盖: {covered}/{self._total_expected} ({rate:.1f}%)",
            "",
        ]

        missing = [
            ev for key, ev in self._event_index.items()
            if key not in self._captured
        ]
        if missing:
            lines.append("  未捕获事件:")
            for ev in missing[:10]:
                desc = ev.get("description", "")[:35]
                hint = ev.get("trigger_hint", "")
                lines.append(f"  x action={ev['action_name']:>2} {desc}")
                if hint and hint != desc:
                    lines.append(f"             -> {hint[:50]}")
            if len(missing) > 10:
                lines.append(f"  ... 还有 {len(missing) - 10} 个未覆盖")

        if self._unexpected:
            lines.append("")
            lines.append(f"  文档外事件: {len(self._unexpected)} 种")

        lines.append("")
        lines.append("═" * 40)
        return "\n".join(lines)


class TrackingCapture:
    def __init__(self):
        self._resolved_output: str | None = None
        self._coverage: CoverageTracker | None = None
        self._session_dir: str | None = None
        self._atexit_registered = False

    def load(self, loader):
        loader.add_option(
            "tracking_domain", str, "",
            "Only capture traffic to this domain.",
        )
        loader.add_option(
            "tracking_output", str, "tracking_output.ndjson",
            "NDJSON file to append captured events to.",
        )
        loader.add_option(
            "tracking_platform", str, "",
            "Only capture events from this platform: android, ios, or empty for all.",
        )
        loader.add_option(
            "tracking_report_type", str, "",
            "Only capture this report type: business, tech, or empty for all.",
        )
        loader.add_option(
            "tracking_session", str, "",
            "Session name for output directory (default: auto-generated timestamp).",
        )
        loader.add_option(
            "tracking_spec", str, "",
            "Path to capture_spec.json for real-time coverage tracking.",
        )
        loader.add_option(
            "tracking_spec_filter", bool, False,
            "When True and spec is loaded, only write events matching spec SPMs. "
            "Auto-enabled when tracking_spec is set; set false to capture all domain traffic.",
        )
        loader.add_option(
            "tracking_spec_filter_strict", bool, False,
            "When True with spec filter, match exact spm+action_name from spec "
            "(default: SPM-level — any action under a spec SPM is kept).",
        )
        loader.add_option(
            "tracking_include_tech", bool, False,
            "Include tech events (reportTech). Default: skip tech, only capture business.",
        )

    def configure(self, updated):
        """Load spec and apply env-based defaults when configuration is ready."""
        if "tracking_domain" in updated:
            if not ctx.options.tracking_domain:
                env_domain = self._load_env_var("TRACKING_DOMAIN")
                if env_domain:
                    ctx.options.tracking_domain = env_domain
                    ctx.log.info(
                        f"[tracking-capture] Domain from env: {env_domain}"
                    )

        if "tracking_spec" in updated:
            spec_path = ctx.options.tracking_spec
            if spec_path and Path(spec_path).exists():
                try:
                    self._coverage = CoverageTracker(spec_path)
                    total = self._coverage._total_expected
                    ctx.log.info(
                        f"[tracking-capture] Spec loaded: {total} expected events"
                    )
                    if not self._atexit_registered:
                        atexit.register(self._atexit_handler)
                        self._atexit_registered = True

                    with open(spec_path, encoding="utf-8") as f:
                        spec_data = json.load(f)

                    # Auto-enable spec filter unless user explicitly set tracking_spec_filter
                    if ("tracking_spec_filter" not in updated
                            and not ctx.options.tracking_spec_filter):
                        ctx.options.tracking_spec_filter = True
                        ctx.log.info(
                            "[tracking-capture] Spec loaded — auto-enabling "
                            "tracking_spec_filter (doc-scoped capture only)"
                        )

                    # Auto-enable tech capture if spec contains tech SPMs
                    if not ctx.options.tracking_include_tech:
                        if spec_data.get("include_tech"):
                            ctx.options.tracking_include_tech = True
                            ctx.log.info(
                                "[tracking-capture] Spec contains tech SPMs, "
                                "auto-enabling tech capture"
                            )
                except Exception as e:
                    ctx.log.warn(f"[tracking-capture] Failed to load spec: {e}")

    @staticmethod
    def _load_env_var(name: str) -> str:
        """Read var from os.environ, falling back to config/.env and .env files."""
        val = os.environ.get(name, "")
        if val:
            return val
        for env_path in ("config/.env", ".env"):
            p = Path(env_path)
            if not p.exists():
                script_dir = Path(__file__).resolve().parent
                for _ in range(5):
                    candidate = script_dir / env_path
                    if candidate.exists():
                        p = candidate
                        break
                    if script_dir.parent == script_dir:
                        break
                    script_dir = script_dir.parent
            if p.exists():
                for line in p.read_text(encoding="utf-8").splitlines():
                    line = line.strip()
                    if line.startswith("#") or "=" not in line:
                        continue
                    key, _, value = line.partition("=")
                    if key.strip() == name:
                        return value.strip()
        return ""

    def _get_session_dir(self) -> str:
        session_dir = self._session_dir or ""
        if not session_dir and self._resolved_output:
            out_path = Path(self._resolved_output)
            if out_path.parent.name == "raw":
                session_dir = str(out_path.parent.parent)
        return session_dir

    def done(self):
        """Called when mitmproxy shuts down — output coverage report."""
        self._write_coverage_report(use_ctx_log=True)

    def _atexit_handler(self):
        """Fallback for when done() is not called (e.g. kill signal)."""
        self._write_coverage_report(use_ctx_log=False)

    def _write_coverage_report(self, use_ctx_log: bool = True):
        if not self._coverage:
            return
        session_dir = self._get_session_dir()
        if session_dir:
            try:
                report_path = self._coverage.generate_report(session_dir)
                if use_ctx_log:
                    ctx.log.info(
                        f"[tracking-capture] Coverage report: {report_path}"
                    )
            except Exception:
                pass
        try:
            final = self._coverage.print_final_report()
            if use_ctx_log:
                ctx.log.info(final)
            else:
                print(final)
        except Exception:
            pass

    def _resolve_output_path(self) -> str:
        """Resolve output path, auto-creating captures/<session>/raw/ if needed."""
        if self._resolved_output:
            return self._resolved_output

        raw_output = ctx.options.tracking_output
        output_path = Path(raw_output)

        if output_path.parent != Path(".") or "captures" in raw_output:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            self._resolved_output = str(output_path)
            return self._resolved_output

        session = ctx.options.tracking_session
        if not session:
            session = datetime.now().strftime("%Y-%m-%d_%H%M")
            platform = ctx.options.tracking_platform
            if platform:
                session += f"_{platform}"

        script_dir = Path(__file__).resolve().parent
        project_root = script_dir
        for _ in range(5):
            if (project_root / "captures").exists() or (project_root / ".git").exists():
                break
            if project_root.parent == project_root:
                break
            project_root = project_root.parent

        captures_dir = project_root / "captures" / session / "raw"
        captures_dir.mkdir(parents=True, exist_ok=True)

        self._session_dir = str(project_root / "captures" / session)
        self._resolved_output = str(captures_dir / output_path.name)
        ctx.log.info(f"[tracking-capture] Output: {self._resolved_output}")
        return self._resolved_output

    def _is_tracking(self, flow: http.HTTPFlow) -> bool:
        url = flow.request.pretty_url

        domain = ctx.options.tracking_domain
        if domain:
            domains = [d.strip() for d in domain.split(",")]
            if not any(d in url for d in domains):
                return False

        path = flow.request.path.lower()
        if any(k in path for k in TRACKING_URL_KEYWORDS):
            return True

        body = flow.request.get_text()
        if body:
            try:
                data = json.loads(body)
                if isinstance(data, dict) and any(
                    k in data for k in TRACKING_BODY_KEYS
                ):
                    return True
            except (json.JSONDecodeError, TypeError):
                pass

        return False

    def _parse_body_items(self, body_text: str) -> list[dict]:
        """Parse request body into a list of event dicts."""
        if not body_text:
            return []
        try:
            data = json.loads(body_text)
        except (json.JSONDecodeError, TypeError):
            return []
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
        if isinstance(data, dict):
            return [data]
        return []

    def _extract_all_events(self, body_text: str) -> list[tuple[str, str]]:
        """Extract all (spm, action_name) pairs from request body."""
        results = []
        for item in self._parse_body_items(body_text):
            spm = item.get("spm", "")
            action = str(item.get("action_name", item.get("actionName", "")))
            if spm and action:
                results.append((spm, action))
        return results

    def _event_matches_spec(self, item: dict) -> bool:
        """Return True if event should be kept under current spec filter settings."""
        if not self._coverage:
            return True
        spm = item.get("spm", "")
        action = str(item.get("action_name", item.get("actionName", "")))
        if ctx.options.tracking_spec_filter_strict:
            return bool(spm and action and self._coverage.is_in_spec(spm, action))
        return spm in self._coverage.spec_spms

    def _filter_body_by_spec(self, body_text: str) -> str | None:
        """Keep only in-spec events. Returns None if nothing remains."""
        if not self._coverage:
            return body_text
        items = self._parse_body_items(body_text)
        if not items:
            return body_text
        filtered = [item for item in items if self._event_matches_spec(item)]
        if not filtered:
            return None
        if len(filtered) == 1:
            return json.dumps(filtered[0], ensure_ascii=False)
        return json.dumps(filtered, ensure_ascii=False)

    def response(self, flow: http.HTTPFlow):
        if not self._is_tracking(flow):
            return

        header_platform = flow.request.headers.get("platform", "")
        platform_label = PLATFORM_MAP.get(header_platform)

        target = ctx.options.tracking_platform
        if target and platform_label != target.lower():
            return

        report_type = None
        for keyword, label in REPORT_TYPE_MAP.items():
            if keyword in flow.request.path:
                report_type = label
                break

        type_target = ctx.options.tracking_report_type
        if type_target and report_type != type_target.lower():
            return

        # Default: skip tech events unless explicitly included
        if (report_type == "tech"
                and not ctx.options.tracking_include_tech
                and not type_target):
            return

        body_text = flow.request.get_text()

        # Spec-based filtering: drop out-of-doc events; skip request if none remain
        if self._coverage and ctx.options.tracking_spec_filter:
            body_text = self._filter_body_by_spec(body_text)
            if body_text is None:
                return

        all_events: list[tuple[str, str]] = []
        if self._coverage:
            all_events = self._extract_all_events(body_text)

        entry = {
            "url": flow.request.pretty_url,
            "method": flow.request.method,
            "request_headers": dict(flow.request.headers),
            "request_body": body_text,
            "status_code": flow.response.status_code if flow.response else None,
            "timestamp": flow.request.timestamp_start,
            "_platform": platform_label,
            "_report_type": report_type,
        }

        output_path = self._resolve_output_path()
        with open(output_path, "a") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

        ctx.log.info(
            f"[tracking-capture] [{platform_label or '?'}] "
            f"[{report_type or '?'}] {entry['method']} {entry['url']}"
        )

        # Coverage tracking — process ALL events in the batch
        if self._coverage and all_events:
            for spm, action in all_events:
                msg = self._coverage.record_event(spm, action, platform_label)
                ctx.log.info(f"[tracking-capture] {msg}")

            if self._coverage.should_print_summary():
                ctx.log.info(
                    f"[tracking-capture] {self._coverage.get_summary_line()}"
                )


addons = [TrackingCapture()]
