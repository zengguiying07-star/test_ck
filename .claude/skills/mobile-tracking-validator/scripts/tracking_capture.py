#!/usr/bin/env python3
"""mitmproxy addon — capture mobile tracking/analytics events to NDJSON.

NDJSON (Newline Delimited JSON) format: one JSON object per line.
This enables O(1) append — no read+parse+rewrite of the entire file per event.

Auto-detects:
  - Platform from header (platform: 1=android, 2=ios) → _platform field
  - Report type from URL path (reportV2=business, reportTech=tech) → _report_type field

Usage:
  mitmdump -p 8080 --set listen_host=0.0.0.0 \\
    -s tracking_capture.py \\
    --set tracking_domain=appzb.test.4dim.ai,appbak.test.4dim.ai \\
    --set tracking_output=tracking_output.ndjson

  # Optional filters:
  --set tracking_platform=android        # Only Android events
  --set tracking_report_type=business    # Only business tracking (reportV2)

To convert NDJSON to a standard JSON array for downstream tools:
  python3 ndjson_to_array.py android_tracking.ndjson > android_tracking.json
"""

import json
from mitmproxy import http, ctx

TRACKING_URL_KEYWORDS = [
    "report", "track", "event", "log", "analytics",
    "buried", "bury", "maidian", "beacon",
]
TRACKING_BODY_KEYS = [
    "event", "eventName", "event_name", "event_type",
    "type", "action", "tracking",
]

# Header "platform" → internal label
PLATFORM_MAP = {"1": "android", "2": "ios"}

# URL path → report type label
REPORT_TYPE_MAP = {
    "reportV2": "business",
    "reportTech": "tech",
}


class TrackingCapture:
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

    def _is_tracking(self, flow: http.HTTPFlow) -> bool:
        url = flow.request.pretty_url

        domain = ctx.options.tracking_domain
        if domain:
            # Support comma-separated multi-domain
            domains = [d.strip() for d in domain.split(",")]
            if not any(d in url for d in domains):
                return False

        # Check URL path for tracking keywords
        path = flow.request.path.lower()
        if any(k in path for k in TRACKING_URL_KEYWORDS):
            return True

        # Check body content for tracking-related fields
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

    def response(self, flow: http.HTTPFlow):
        if not self._is_tracking(flow):
            return

        # Auto-detect platform from header
        header_platform = flow.request.headers.get("platform", "")
        platform_label = PLATFORM_MAP.get(header_platform)

        # Optional platform filter
        target = ctx.options.tracking_platform
        if target and platform_label != target.lower():
            return

        # Auto-detect report type from URL path
        report_type = None
        for keyword, label in REPORT_TYPE_MAP.items():
            if keyword in flow.request.path:
                report_type = label
                break

        # Optional report type filter
        type_target = ctx.options.tracking_report_type
        if type_target and report_type != type_target.lower():
            return

        entry = {
            "url": flow.request.pretty_url,
            "method": flow.request.method,
            "request_headers": dict(flow.request.headers),
            "request_body": flow.request.get_text(),
            "status_code": flow.response.status_code if flow.response else None,
            "timestamp": flow.request.timestamp_start,
            "_platform": platform_label,
            "_report_type": report_type,
        }

        output_path = ctx.options.tracking_output
        # NDJSON: append a single line — O(1), no read+parse+rewrite
        with open(output_path, "a") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

        ctx.log.info(
            f"[tracking-capture] [{platform_label or '?'}] "
            f"[{report_type or '?'}] {entry['method']} {entry['url']}"
        )


addons = [TrackingCapture()]
