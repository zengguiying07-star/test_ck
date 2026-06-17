"""Core unit tests for tracking-validator scripts.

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
        assert pick_event_name(item, "http://x/reportV2") == "[business] kiti.live.room.enter/42"

    def test_pick_event_name_spm_only(self):
        from convert_for_compare import pick_event_name
        item = {"spm": "kiti.live.room.enter"}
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


class TestSpecScopedFilter:
    """Tests for lib.capture_io doc-scoped filtering (mirrors tracking_capture)."""

    SPEC = {
        "events": [
            {"spm": "kiti.app.user_profile.page", "action_name": "1"},
            {"spm": "kiti.app.user_profile.page", "action_name": "2"},
        ]
    }

    def test_spm_level_keeps_same_spm_any_action(self):
        from lib.capture_io import filter_event_items, spec_spms_from_capture_spec

        items = [
            {"spm": "kiti.app.user_profile.page", "action_name": "99"},
            {"spm": "kiti.home.homepage.me", "action_name": "1"},
        ]
        spms = spec_spms_from_capture_spec(self.SPEC)
        kept = filter_event_items(items, spec_spms=spms, strict=False)
        assert len(kept) == 1
        assert kept[0]["action_name"] == "99"

    def test_strict_keeps_only_listed_actions(self):
        from lib.capture_io import (
            filter_event_items,
            spec_event_keys_from_capture_spec,
            spec_spms_from_capture_spec,
        )

        items = [
            {"spm": "kiti.app.user_profile.page", "action_name": "1"},
            {"spm": "kiti.app.user_profile.page", "action_name": "99"},
        ]
        kept = filter_event_items(
            items,
            spec_spms=spec_spms_from_capture_spec(self.SPEC),
            spec_event_keys=spec_event_keys_from_capture_spec(self.SPEC),
            strict=True,
        )
        assert len(kept) == 1
        assert kept[0]["action_name"] == "1"

    def test_filter_body_drops_mixed_batch_noise(self):
        from lib.capture_io import filter_body_text_by_spec, spec_spms_from_capture_spec

        body = json.dumps([
            {"spm": "kiti.app.user_profile.page", "action_name": "1"},
            {"spm": "kiti.home.homepage.me", "action_name": "1"},
        ])
        out = filter_body_text_by_spec(
            body,
            spec_spms=spec_spms_from_capture_spec(self.SPEC),
            strict=False,
        )
        assert out is not None
        parsed = json.loads(out)
        assert isinstance(parsed, dict)
        assert parsed["spm"] == "kiti.app.user_profile.page"

    def test_filter_capture_entries_stats(self):
        from lib.capture_io import filter_capture_entries_by_spec

        entries = [
            {
                "request_body": json.dumps([
                    {"spm": "kiti.app.user_profile.page", "action_name": "1"},
                    {"spm": "kiti.home.homepage.me", "action_name": "1"},
                ])
            },
            {
                "request_body": json.dumps([
                    {"spm": "kiti.home.homepage.me", "action_name": "1"},
                ])
            },
        ]
        out, stats = filter_capture_entries_by_spec(entries, self.SPEC)
        assert stats["input_requests"] == 2
        assert stats["output_requests"] == 1
        assert stats["dropped_requests"] == 1
        assert stats["events_before"] == 3
        assert stats["events_after"] == 1
        assert len(out) == 1


class TestEventKey:
    """Tests for lib.capture_io event_key and doc coverage counting."""

    def test_event_key_composite(self):
        from lib.capture_io import event_key

        assert event_key({"spm": "kiti.app.page", "action_name": "1"}) == "kiti.app.page/1"
        assert event_key({"spm": "a", "actionName": "2"}) == "a/2"
        assert event_key({"spm": "a"}) is None
        assert event_key({"action_name": "1"}) is None

    def test_spec_events_index(self):
        from lib.capture_io import spec_events_index
        spec = {
            "events": [
                {"spm": "a.b", "action_name": "1", "description": "曝光"},
                {"spm": "a.b", "action_name": "2", "description": "点击"},
            ]
        }
        idx = spec_events_index(spec)
        assert set(idx.keys()) == {"a.b/1", "a.b/2"}
        assert idx["a.b/1"]["description"] == "曝光"

    def test_count_captured_by_spec_kinds_and_duplicates(self):
        from lib.capture_io import count_captured_by_spec

        spec = {
            "events": [
                {"spm": "kiti.app.page", "action_name": "1", "description": "show"},
                {"spm": "kiti.app.page", "action_name": "2", "description": "click"},
            ]
        }
        entries = [{
            "request_body": json.dumps([
                {"spm": "kiti.app.page", "action_name": "1"},
                {"spm": "kiti.app.page", "action_name": "1"},
                {"spm": "kiti.app.page", "action_name": "2"},
            ])
        }]
        result = count_captured_by_spec(entries, spec)
        assert result["spec_total"] == 2
        assert result["unique_captured"] == 2
        assert result["raw_upload_count"] == 3
        assert result["duplicate_upload_count"] == 1
        assert result["unique_missing"] == 0

    def test_count_captured_distinguishes_same_action_different_spm(self):
        from lib.capture_io import count_captured_by_spec

        spec = {
            "events": [
                {"spm": "a.page", "action_name": "1"},
                {"spm": "b.page", "action_name": "1"},
            ]
        }
        entries = [{
            "request_body": json.dumps([
                {"spm": "a.page", "action_name": "1"},
                {"spm": "b.page", "action_name": "1"},
            ])
        }]
        result = count_captured_by_spec(entries, spec)
        assert result["unique_captured"] == 2

    def test_missing_events_include_description(self):
        from lib.capture_io import count_captured_by_spec

        spec = {
            "events": [
                {
                    "spm": "kiti.app.page",
                    "action_name": "9",
                    "description": "缺失事件",
                    "trigger_hint": "点击头像",
                },
            ]
        }
        result = count_captured_by_spec([], spec)
        assert result["unique_missing"] == 1
        assert result["missing_events"][0]["description"] == "缺失事件"
        assert result["missing_events"][0]["trigger_hint"] == "点击头像"
