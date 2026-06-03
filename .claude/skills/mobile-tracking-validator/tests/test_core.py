"""Core unit tests for mobile-tracking-validator scripts.

Tests pure functions from convert, compare, CH normalize, and privacy regex.
Run with: pytest tests/test_core.py -v
"""
import json
import sys
from pathlib import Path

# Add scripts to path
SCRIPTS_DIR = Path(__file__).parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))


class TestConvertForCompare:
    """Tests for convert_for_compare.py event name picking and dedup."""

    def test_pick_event_name_spm_priority(self):
        from convert_for_compare import pick_event_name
        item = {"spm": "kiti.live.room.enter", "action_name": "42"}
        assert pick_event_name(item, "http://x/reportV2") == "[business] kiti.live.room.enter"

    def test_pick_event_name_action_fallback(self):
        from convert_for_compare import pick_event_name
        item = {"action_name": "99"}
        assert pick_event_name(item, "http://x/reportTech") == "[tech] 99"

    def test_pick_event_name_url_fallback(self):
        from convert_for_compare import pick_event_name
        item = {}
        assert pick_event_name(item, "http://x/api/reportV2") == "[business] reportV2"

    def test_report_type_prefix(self):
        from convert_for_compare import _report_type_prefix
        assert _report_type_prefix("http://host/reportV2") == "[business] "
        assert _report_type_prefix("http://host/reportTech") == "[tech] "
        assert _report_type_prefix("http://host/other") == ""


class TestCompareTracking:
    """Tests for compare_tracking.py param comparison and flattening."""

    def test_flatten_dict_simple(self):
        from compare_tracking import flatten_dict
        d = {"a": 1, "b": {"c": 2}}
        flat = flatten_dict(d)
        assert flat == {"a": 1, "b.c": 2}

    def test_flatten_dict_nested(self):
        from compare_tracking import flatten_dict
        d = {"x": {"y": {"z": "deep"}}}
        flat = flatten_dict(d)
        assert flat == {"x.y.z": "deep"}

    def test_compare_params_identical(self):
        from compare_tracking import compare_params
        a = {"event_type": "click", "page": "home"}
        b = {"event_type": "click", "page": "home"}
        diffs = compare_params(a, b)
        assert diffs == []

    def test_compare_params_value_diff(self):
        from compare_tracking import compare_params
        a = {"event_type": "click"}
        b = {"event_type": "view"}
        diffs = compare_params(a, b)
        assert len(diffs) == 1
        assert diffs[0]["param"] == "event_type"
        assert diffs[0]["issue"] == "值不一致"

    def test_compare_params_missing_field(self):
        from compare_tracking import compare_params
        a = {"event_type": "click", "extra": "val"}
        b = {"event_type": "click"}
        diffs = compare_params(a, b)
        assert len(diffs) == 1
        assert "iOS 缺少" in diffs[0]["issue"]

    def test_compare_params_skips_natural_diff(self):
        from compare_tracking import compare_params
        a = {"platform": "1", "deviceId": "aaa", "event_type": "x"}
        b = {"platform": "2", "deviceId": "bbb", "event_type": "x"}
        diffs = compare_params(a, b)
        assert diffs == []

    def test_numeric_timestamp_skipped(self):
        from compare_tracking import compare_params
        a = {"ts": 1000, "count": 5}
        b = {"ts": 2000, "count": 10}
        diffs = compare_params(a, b)
        # ts is in _NUMERIC_SKIP_KEYS, count is not
        ts_diffs = [d for d in diffs if d["param"] == "ts"]
        count_diffs = [d for d in diffs if d["param"] == "count"]
        assert len(ts_diffs) == 0
        assert len(count_diffs) == 1


class TestPrivacyRegex:
    """Tests for check_privacy.py PII detection patterns."""

    def test_phone_number_detection(self):
        from check_privacy import PATTERNS
        regex = PATTERNS["phone_number"]["regex"]
        assert regex.search("13812345678")
        assert regex.search("call me at 13912345678 please")
        assert not regex.search("12345678901")  # starts with 1 but not 13-19

    def test_id_card_detection(self):
        from check_privacy import PATTERNS
        regex = PATTERNS["id_card"]["regex"]
        assert regex.search("110101199003071234")
        assert regex.search("11010119900307123X")
        assert not regex.search("1101011990030712")  # too short

    def test_email_detection(self):
        from check_privacy import PATTERNS
        regex = PATTERNS["email"]["regex"]
        assert regex.search("user@example.com")
        assert not regex.search("not-an-email")

    def test_skip_keys_not_flagged(self):
        from check_privacy import scan_event, SKIP_KEYS
        item = {"traceId": "13812345678", "sessionId": "13912345678"}
        violations = scan_event(item, "test_event")
        assert violations == []


class TestTimelinessParsing:
    """Tests for check_timeliness.py clientTs parsing."""

    def test_parse_epoch_seconds(self):
        from check_timeliness import _parse_client_ts
        assert _parse_client_ts(1700000000) == 1700000000.0

    def test_parse_epoch_milliseconds(self):
        from check_timeliness import _parse_client_ts
        result = _parse_client_ts(1700000000000)
        assert abs(result - 1700000000.0) < 0.01

    def test_parse_datetime_string(self):
        from check_timeliness import _parse_client_ts
        result = _parse_client_ts("2026-06-03 23:45:47")
        assert result is not None
        assert result > 1e9

    def test_parse_none(self):
        from check_timeliness import _parse_client_ts
        assert _parse_client_ts(None) is None

    def test_parse_garbage(self):
        from check_timeliness import _parse_client_ts
        assert _parse_client_ts("not-a-timestamp") is None


class TestReliabilityTraceExtraction:
    """Tests for check_reliability.py trace ID extraction."""

    def test_extract_trace_ids(self):
        from check_reliability import extract_trace_ids
        entry = {"request_body": json.dumps([
            {"traceId": "abc123", "event": "click"},
            {"traceId": "def456", "event": "view"},
        ])}
        ids = extract_trace_ids(entry)
        assert ids == ["abc123", "def456"]

    def test_extract_trace_ids_empty(self):
        from check_reliability import extract_trace_ids
        assert extract_trace_ids({}) == []
        assert extract_trace_ids({"request_body": ""}) == []
