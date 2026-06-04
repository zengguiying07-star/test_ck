#!/usr/bin/env python3
"""Compare mobile tracking/analytics events between Android and iOS.

Takes two JSON files (one per platform) and produces a structured diff.
Each file should be a JSON object mapping event_name -> parameters.
"""

import json
import sys
from typing import Any

# Parameters that naturally differ between devices/users/sessions — not tracking bugs.
NATURAL_DIFF_PARAMS = {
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

# Numeric fields where value differences are expected (timestamps, counters, durations)
_NUMERIC_SKIP_KEYS = {
    "ts", "clientTs", "timestamp", "serverTs", "reportTime",
    "active_duration", "max_active_duration", "loginCostTime",
    "spmCnt", "id_num", "uid", "loginUserId",
}


def flatten_dict(d: dict, parent_key: str = "") -> dict:
    """Flatten nested dicts with dot-notation keys."""
    items = {}
    for k, v in d.items():
        new_key = f"{parent_key}.{k}" if parent_key else k
        if isinstance(v, dict):
            items.update(flatten_dict(v, new_key))
        elif isinstance(v, list):
            items[new_key] = json.dumps(v, ensure_ascii=False)
        else:
            items[new_key] = v
    return items


def compare_params(android: dict, ios: dict) -> list[dict]:
    """Compare flattened params between two platforms."""
    a_flat = flatten_dict(android)
    i_flat = flatten_dict(ios)

    all_keys = set(a_flat.keys()) | set(i_flat.keys())
    diffs = []

    for key in sorted(all_keys):
        # Skip params that naturally differ between devices/platforms
        if key in NATURAL_DIFF_PARAMS:
            continue

        in_a = key in a_flat
        in_i = key in i_flat

        if in_a and in_i:
            a_val = a_flat[key]
            i_val = i_flat[key]
            # Only skip numeric diff for timestamp/ID/counter fields
            if isinstance(a_val, (int, float)) and isinstance(i_val, (int, float)):
                if key in _NUMERIC_SKIP_KEYS:
                    continue
            if str(a_val) != str(i_val):
                diffs.append({
                    "param": key,
                    "android_value": a_val,
                    "ios_value": i_val,
                    "issue": "值不一致",
                })
        elif in_a and not in_i:
            diffs.append({
                "param": key,
                "android_value": a_flat[key],
                "ios_value": "(缺失)",
                "issue": "iOS 缺少此参数",
            })
        else:
            diffs.append({
                "param": key,
                "android_value": "(缺失)",
                "ios_value": i_flat[key],
                "issue": "Android 缺少此参数",
            })

    return diffs


def compare_against_doc(
    event_name: str,
    android_params: dict | None,
    ios_params: dict | None,
    doc: dict,
) -> list[dict]:
    """Compare captured params against documentation."""
    results = []
    doc_params = doc.get("params", {})
    doc_required = doc.get("required", [])

    for param_name, param_def in doc_params.items():
        expected_type = param_def if isinstance(param_def, str) else param_def.get("type", "any")
        is_required = param_name in doc_required

        a_ok = _check_param(android_params, param_name, expected_type) if android_params else "未上报"
        i_ok = _check_param(ios_params, param_name, expected_type) if ios_params else "未上报"

        if a_ok != True or i_ok != True or is_required:
            results.append({
                "param": param_name,
                "doc_type": expected_type,
                "required": is_required,
                "android_status": a_ok if a_ok is True else (a_ok or "✅"),
                "ios_status": i_ok if i_ok is True else (i_ok or "✅"),
            })

    return results


def _check_param(params: dict | None, param_name: str, expected_type: str) -> str | bool:
    """Check if a param exists and has the right type. Returns True if OK, or error string."""
    if params is None:
        return "未上报"
    flat = flatten_dict(params)
    if param_name not in flat:
        return "❌ 缺失"
    value = flat[param_name]
    type_map = {
        "string": str,
        "number": (int, float),
        "boolean": bool,
        "array": list,
        "object": dict,
        "int": int,
        "float": float,
    }
    expected = type_map.get(expected_type)
    if expected and not isinstance(value, expected):
        return f"❌ 类型错误 (期望 {expected_type}, 实际 {type(value).__name__})"
    return True


# ---------------------------------------------------------------------------
# Naming convention checks
# ---------------------------------------------------------------------------

def _to_snake_case(name: str) -> str:
    """Convert camelCase or PascalCase to snake_case."""
    result = []
    for i, ch in enumerate(name):
        if ch.isupper():
            if i > 0 and name[i - 1].islower():
                result.append("_")
            result.append(ch.lower())
        else:
            result.append(ch)
    return "".join(result)


def _normalize_key(key: str) -> str:
    """Normalize a key for synonym detection: lowercase, remove underscores."""
    return key.lower().replace("_", "")


def check_naming_conventions(android_params: dict | None, ios_params: dict | None) -> list[dict]:
    """Detect naming convention issues: camelCase params and cross-platform synonyms.

    Returns a list of naming issues found.
    """
    issues = []

    a_flat = flatten_dict(android_params or {})
    i_flat = flatten_dict(ios_params or {})

    # 1. Detect camelCase params on each platform
    for platform_label, flat in [("Android", a_flat), ("iOS", i_flat)]:
        for key in flat:
            # Skip natural-diff params and known non-snake-case identifiers
            if key in NATURAL_DIFF_PARAMS:
                continue
            if key in ("UA", "appsFlyerUID", "ttId", "spmCnt"):
                continue
            # camelCase: has uppercase letters and no underscores or dots
            has_upper = any(c.isupper() for c in key)
            has_underscore = "_" in key
            if has_upper and not has_underscore:
                snake = _to_snake_case(key)
                issues.append({
                    "type": "camelCase",
                    "platform": platform_label,
                    "param": key,
                    "suggestion": snake,
                    "message": f"{platform_label} 参数 `{key}` 使用了驼峰命名，建议改为 `{snake}`",
                })

    # 2. Detect cross-platform synonyms (different names, same meaning)
    _skip_keys = NATURAL_DIFF_PARAMS | {"UA", "appsFlyerUID", "ttId", "spmCnt"}
    a_norm = {_normalize_key(k): k for k in a_flat if k not in _skip_keys}
    i_norm = {_normalize_key(k): k for k in i_flat if k not in _skip_keys}

    for norm_key in set(a_norm.keys()) & set(i_norm.keys()):
        a_orig = a_norm[norm_key]
        i_orig = i_norm[norm_key]
        if a_orig != i_orig:
            # Same normalized form but different original — possible synonym
            issues.append({
                "type": "synonym",
                "param_android": a_orig,
                "param_ios": i_orig,
                "message": f"疑似同义不同名：Android `{a_orig}` ↔ iOS `{i_orig}`",
            })

    return issues


# ---------------------------------------------------------------------------
# Failure state field check
# ---------------------------------------------------------------------------

def check_failure_fields(event_name: str, android_params: dict | None,
                         ios_params: dict | None) -> list[dict]:
    """Check that failure/error events include error_code or error_msg fields.

    Returns a list of missing-field warnings.
    """
    warnings = []
    raw_name = event_name.lower()
    # Strip [business] / [tech] prefix if present
    for prefix in ("[business] ", "[tech] "):
        if raw_name.startswith(prefix):
            raw_name = raw_name[len(prefix):]

    is_failure_event = any(
        kw in raw_name for kw in ["error", "fail", "exception"]
    )
    if not is_failure_event:
        return warnings

    for platform_label, params in [("Android", android_params), ("iOS", ios_params)]:
        if params is None:
            continue
        flat = flatten_dict(params)
        has_error_code = any(
            k in flat for k in ["error_code", "errorCode", "error_code"]
        )
        has_error_msg = any(
            k in flat for k in ["error_msg", "errorMsg", "error_message"]
        )
        if not has_error_code and not has_error_msg:
            warnings.append({
                "type": "missing_failure_fields",
                "platform": platform_label,
                "event": event_name,
                "message": f"{platform_label} 失败事件 `{event_name}` 缺少 error_code 或 error_msg 字段",
            })

    return warnings


METADATA_KEYS = {"_meta"}


def check_duplicates(android_data: dict, ios_data: dict) -> dict:
    """Detect duplicate traceIds and estimate loss rates per platform.

    Uses ``_meta.duplicate_trace_ids`` produced by convert_for_compare.py and
    ``_duplicates`` counts attached to individual events.
    """
    report: dict[str, Any] = {"android": {}, "ios": {}}

    for label, data in [("android", android_data), ("ios", ios_data)]:
        meta = data.get("_meta", {})
        dup_traces = meta.get("duplicate_trace_ids", {})
        total = meta.get("total_events", 0)
        unique = meta.get("unique_events", 0)

        dup_event_list = []
        for event_name, info in data.items():
            if event_name in METADATA_KEYS or not isinstance(info, dict):
                continue
            dup_count = info.get("_duplicates", 0)
            if dup_count > 0:
                dup_event_list.append({
                    "event": event_name,
                    "extra_copies": dup_count,
                })

        report[label] = {
            "total_events": total,
            "unique_events": unique,
            "duplicate_trace_ids": dup_traces,
            "duplicate_trace_id_count": len(dup_traces),
            "events_with_duplicates": dup_event_list,
        }

    return report


def check_volume_anomalies(
    android_data: dict, ios_data: dict, threshold: float = 0.5,
) -> list[dict]:
    """Detect events whose occurrence counts differ significantly between platforms.

    ``threshold`` is the relative difference (0.5 = 50 %).  Events present on
    only one platform are reported separately by the main comparison logic,
    so they are skipped here.
    """
    anomalies: list[dict] = []

    a_counts: dict[str, int] = {}
    for name, info in android_data.items():
        if name in METADATA_KEYS or not isinstance(info, dict):
            continue
        a_counts[name] = 1 + info.get("_duplicates", 0)

    i_counts: dict[str, int] = {}
    for name, info in ios_data.items():
        if name in METADATA_KEYS or not isinstance(info, dict):
            continue
        i_counts[name] = 1 + info.get("_duplicates", 0)

    common = set(a_counts.keys()) & set(i_counts.keys())
    for name in sorted(common):
        a_n = a_counts[name]
        i_n = i_counts[name]
        max_n = max(a_n, i_n)
        if max_n == 0:
            continue
        diff_ratio = abs(a_n - i_n) / max_n
        if diff_ratio > threshold:
            anomalies.append({
                "event": name,
                "android_count": a_n,
                "ios_count": i_n,
                "diff_ratio": round(diff_ratio, 2),
            })

    # Overall volume
    total_a = sum(a_counts.values())
    total_i = sum(i_counts.values())
    total_max = max(total_a, total_i, 1)
    overall_ratio = abs(total_a - total_i) / total_max

    return {
        "threshold": threshold,
        "total_android": total_a,
        "total_ios": total_i,
        "overall_diff_ratio": round(overall_ratio, 2),
        "anomalies": anomalies,
    }


def main():
    if len(sys.argv) < 3:
        print("Usage: compare_tracking.py <android.json> <ios.json> [doc.json]")
        sys.exit(1)

    with open(sys.argv[1]) as f:
        android_data = json.load(f)
    with open(sys.argv[2]) as f:
        ios_data = json.load(f)

    doc_data = None
    if len(sys.argv) > 3:
        with open(sys.argv[3]) as f:
            doc_data = json.load(f)

    # Android and iOS data can be {event_name: params} or {event_name: {params: ..., url: ...}}
    all_events = (set(android_data.keys()) | set(ios_data.keys())) - METADATA_KEYS

    results = {"events": [], "summary": {}}

    for event in sorted(all_events):
        a_event = android_data.get(event)
        i_event = ios_data.get(event)

        a_params = a_event.get("params", a_event) if isinstance(a_event, dict) else None
        i_params = i_event.get("params", i_event) if isinstance(i_event, dict) else None

        event_result = {
            "event_name": event,
            "android": a_params,
            "ios": i_params,
            "differences": compare_params(a_params or {}, i_params or {}),
        }

        # Naming convention checks
        naming_issues = check_naming_conventions(a_params, i_params)
        if naming_issues:
            event_result["naming_issues"] = naming_issues

        # Failure field checks
        failure_warnings = check_failure_fields(event, a_params, i_params)
        if failure_warnings:
            event_result["failure_warnings"] = failure_warnings

        if doc_data:
            # Strip [business]/[tech] prefix for matching against doc (SPM paths)
            doc_key = event
            for prefix in ("[business] ", "[tech] "):
                if doc_key.startswith(prefix):
                    doc_key = doc_key[len(prefix):]
                    break
            if doc_key in doc_data:
                event_result["doc_comparison"] = compare_against_doc(
                    event, a_params, i_params, doc_data[doc_key]
                )

        results["events"].append(event_result)

    results["duplicates"] = check_duplicates(android_data, ios_data)
    results["volume_anomalies"] = check_volume_anomalies(android_data, ios_data)

    # Populate summary
    events = results["events"]
    matched = sum(1 for e in events if e.get("android") and e.get("ios"))
    android_only = sum(1 for e in events if e.get("android") and not e.get("ios"))
    ios_only = sum(1 for e in events if e.get("ios") and not e.get("android"))
    with_diffs = sum(1 for e in events if e.get("differences"))
    results["summary"] = {
        "total_events": len(events),
        "matched": matched,
        "android_only": android_only,
        "ios_only": ios_only,
        "events_with_differences": with_diffs,
    }

    print(json.dumps(results, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
