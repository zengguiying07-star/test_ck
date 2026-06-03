"""Unified constants for mobile-tracking-validator.

Single source of truth for field sets that were previously duplicated
across compare_tracking.py and validate_clickhouse.py.
"""
from __future__ import annotations

# Parameters that naturally differ between devices/users/sessions.
# Used by compare_tracking.py for cross-platform comparison.
NATURAL_DIFF_PARAMS: set[str] = {
    "platform",
    "model",
    "resolution",
    "vendor",
    "vendeor",
    "deviceId",
    "sessionId",
    "traceId",
    "signature",
    "UA",
    "version",
    "uid",
    "appsFlyerUID",
    "id_num",
    "lang",
    "net",
    "isp",
    "country",
    "logStreamName",
    "ts",
    "active_spm",
    "spmPre1",
    "spmPre2",
    "spmCnt",
    "launch_from",
    "loginUserId",
    "userSig",
    "first_launch",
    "max_active_duration",
    "loginCostTime",
    "active_duration",
    "scene",
    "register_type",
    "phone",
    "verificationCode",
    "env",
    "openType",
    "gift_package",
    "spm",
}

# Numeric fields where cross-platform value differences are expected
# (timestamps, auto-incremented counters, durations).
NUMERIC_SKIP_KEYS: set[str] = {
    "ts", "clientTs", "timestamp", "serverTs", "reportTime",
    "active_duration", "max_active_duration", "loginCostTime",
    "spmCnt", "id_num", "uid", "loginUserId",
}

# Fields that only exist in ClickHouse (server-side enrichment).
# Used by validate_clickhouse.py to skip CH-only fields in comparison.
SERVER_ONLY_FIELDS: set[str] = {
    "savetime", "sourceip", "ip", "app_id", "logreporttype", "roomid",
    "spmcnt", "spmpre1", "spmpre2", "ts_dt",
}

# Fields that naturally differ between capture and CH storage.
CH_NATURAL_DIFF_FIELDS: set[str] = {"signature", "logstreamname"}

# Field name corrections (app has typos).
FIELD_NAME_MAP: dict[str, str] = {"vendeor": "vendor"}

# URL path keywords → report type labels for CH table routing.
REPORT_TYPE_MAP: dict[str, str] = {
    "reportV2": "business",
    "reportTech": "tech",
}
