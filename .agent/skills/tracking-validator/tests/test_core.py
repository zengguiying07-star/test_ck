"""Core unit tests for tracking-validator scripts.

Tests pure functions from convert, compare, CH normalize, and privacy regex.
Run with: pytest tests/test_core.py -v
"""
import json
import os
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


class TestEnvConfig:
    """Tests for lib/env_config.py unified config loading."""

    def _setup_project(self, tmp_path, monkeypatch):
        (tmp_path / "config").mkdir()
        monkeypatch.chdir(tmp_path)
        for key in (
            "TRACKING_DOMAIN", "CH_USER", "CH_PASS", "SSH_HOST", "SSH_KEY", "SSH_REMOTE",
        ):
            monkeypatch.delenv(key, raising=False)
        from lib import env_config
        env_config.reset_load_cache()
        return env_config

    def test_load_env_from_config(self, tmp_path, monkeypatch):
        env_config = self._setup_project(tmp_path, monkeypatch)
        config_env = tmp_path / "config" / ".env"
        config_env.write_text("TRACKING_DOMAIN=test.example.com\nCH_USER=u1\n")

        loaded = env_config.load_env(migrate_legacy=False)
        assert loaded == config_env
        assert os.environ.get("TRACKING_DOMAIN") == "test.example.com"
        assert os.environ.get("CH_USER") == "u1"

    def test_shell_env_not_overwritten(self, tmp_path, monkeypatch):
        env_config = self._setup_project(tmp_path, monkeypatch)
        monkeypatch.setenv("CH_USER", "from_shell")
        (tmp_path / "config" / ".env").write_text("CH_USER=from_file\n")

        env_config.load_env(migrate_legacy=False)
        assert os.environ.get("CH_USER") == "from_shell"

    def test_legacy_migration_when_config_missing(self, tmp_path, monkeypatch):
        env_config = self._setup_project(tmp_path, monkeypatch)
        (tmp_path / ".env").write_text("CH_PASS=secret\nSSH_HOST=1.2.3.4\n")
        (tmp_path / "config" / ".env.example").write_text(
            "TRACKING_DOMAIN=example.com\nCH_USER=test\nCH_PASS=placeholder\n"
        )

        env_config.load_env(migrate_legacy=True)
        config_env = tmp_path / "config" / ".env"
        assert config_env.exists()
        values = env_config.parse_env_file(config_env)
        assert values["CH_PASS"] == "secret"
        assert values["SSH_HOST"] == "1.2.3.4"
        assert values["TRACKING_DOMAIN"] == "example.com"

    def test_both_env_files_warns_and_uses_config(self, tmp_path, monkeypatch, capsys):
        env_config = self._setup_project(tmp_path, monkeypatch)
        (tmp_path / ".env").write_text("CH_USER=legacy\n")
        (tmp_path / "config" / ".env").write_text("CH_USER=canonical\n")

        env_config.load_env(migrate_legacy=True)
        captured = capsys.readouterr()
        assert "WARNING" in captured.out
        assert os.environ.get("CH_USER") == "canonical"

    def test_ensure_env_config_detects_placeholder(self, tmp_path, monkeypatch):
        env_config = self._setup_project(tmp_path, monkeypatch)
        (tmp_path / "config" / ".env").write_text(
            "CH_PASS=your-password-here\nSSH_KEY=\n"
        )
        config = env_config.parse_env_file(tmp_path / "config" / ".env")
        assert config["CH_PASS"] in env_config.PLACEHOLDER_VALUES


class TestEventVerification:
    """Tests for lib/event_verification.py kind-level rollup."""

    def _doc_coverage(self):
        return {
            "spec_total": 3,
            "captured_events": [
                {"key": "kiti.app.page/1", "spm": "kiti.app.page", "action_name": "1",
                 "description": "曝光", "count": 2},
                {"key": "kiti.app.page/2", "spm": "kiti.app.page", "action_name": "2",
                 "description": "点击", "count": 1},
            ],
            "missing_events": [
                {"key": "kiti.app.page/3", "spm": "kiti.app.page", "action_name": "3",
                 "description": "结果", "trigger_hint": "完成流程"},
            ],
        }

    def test_verified_when_ch_all_ok_single_platform(self):
        from lib.event_verification import build_event_verification_matrix

        ch = {
            "events": [
                {"spm": "kiti.app.page", "action_name": 1, "status": "ok"},
                {"spm": "kiti.app.page", "action_name": 1, "status": "ok"},
                {"spm": "kiti.app.page", "action_name": 2, "status": "ok"},
            ]
        }
        result = build_event_verification_matrix(
            self._doc_coverage(), ch_report=ch, platform_mode="android"
        )
        assert result["summary"]["verified"] == 2
        assert result["summary"]["partial"] == 0
        assert result["summary"]["missing"] == 1

    def test_partial_when_ch_has_diff(self):
        from lib.event_verification import build_event_verification_matrix

        ch = {
            "events": [
                {"spm": "kiti.app.page", "action_name": 1, "status": "diff",
                 "differences": [{"field": "spmpre2", "status": "missing_in_capture"}]},
            ]
        }
        result = build_event_verification_matrix(
            self._doc_coverage(), ch_report=ch, platform_mode="android"
        )
        verified = [e for e in result["events"] if e["overall"] == "verified"]
        partial = [e for e in result["events"] if e["overall"] == "partial"]
        assert len(verified) == 0
        assert any(e["key"] == "kiti.app.page/1" for e in partial)

    def test_compare_required_in_both_mode(self):
        from lib.event_verification import build_event_verification_matrix

        ch = {"events": [{"spm": "kiti.app.page", "action_name": 1, "status": "ok"}]}
        compare = {
            "events": [{
                "event_name": "[business] kiti.app.page/1",
                "android": {"a": 1},
                "ios": {"a": 2},
                "differences": {"a": {"android": 1, "ios": 2}},
            }]
        }
        doc = {
            "spec_total": 1,
            "captured_events": [
                {"key": "kiti.app.page/1", "spm": "kiti.app.page", "action_name": "1",
                 "description": "曝光", "count": 1},
            ],
            "missing_events": [],
        }
        result = build_event_verification_matrix(
            doc, ch_report=ch, compare=compare, platform_mode="both"
        )
        assert result["summary"]["verified"] == 0
        assert result["summary"]["partial"] == 1
        assert result["events"][0]["compare"] == "diff"

    def test_integrity_warning_blocks_verified(self):
        from lib.event_verification import build_event_verification_matrix

        ch = {"events": [{"spm": "kiti.app.page", "action_name": 1, "status": "ok"}]}
        integrity = {
            "violations": [{
                "event": "1",
                "field": "clientTs",
                "issue": "TIMESTAMP_OUT_OF_RANGE",
                "severity": "WARNING",
            }]
        }
        doc = {
            "spec_total": 1,
            "captured_events": [
                {"key": "kiti.app.page/1", "spm": "kiti.app.page", "action_name": "1",
                 "description": "曝光", "count": 1},
            ],
            "missing_events": [],
        }
        result = build_event_verification_matrix(
            doc, ch_report=ch, integrity=integrity, platform_mode="android"
        )
        assert result["summary"]["verified"] == 0
        assert result["events"][0]["integrity"] == "warn"


class TestChDiffSummary:
    """Tests for lib/ch_diff_summary.py kind-level CH diff aggregation."""

    def test_aggregate_same_field_across_uploads(self):
        from lib.ch_diff_summary import build_ch_diff_by_kind

        ch = {
            "events": [
                {"spm": "kiti.app.page", "action_name": 1, "status": "diff",
                 "differences": [{"field": "spmpre2", "status": "missing_in_capture",
                                  "captured": "(missing)", "clickhouse": ""}]},
                {"spm": "kiti.app.page", "action_name": 1, "status": "diff",
                 "differences": [{"field": "spmpre2", "status": "missing_in_capture",
                                  "captured": "(missing)", "clickhouse": ""}]},
                {"spm": "kiti.app.page", "action_name": 1, "status": "ok"},
            ]
        }
        result = build_ch_diff_by_kind(ch)
        assert result["summary"]["kinds_with_diff"] == 1
        kind = result["kinds"][0]
        assert kind["key"] == "kiti.app.page/1"
        assert kind["diff_uploads"] == 2
        assert len(kind["fields"]) == 1
        f = kind["fields"][0]
        assert f["field"] == "spmpre2"
        assert f["status"] == "missing_in_capture"
        assert f["count"] == 2
        assert f["upload_total"] == 3

    def test_multiple_fields_per_kind(self):
        from lib.ch_diff_summary import build_ch_diff_by_kind

        ch = {
            "events": [{
                "spm": "kiti.app.user_profile.share_panel",
                "action_name": 3,
                "status": "diff",
                "differences": [
                    {"field": "share_channel", "status": "missing_in_ch",
                     "captured": "2", "clickhouse": "(missing)"},
                    {"field": "share_url", "status": "missing_in_ch",
                     "captured": "https://s.test/share", "clickhouse": "(missing)"},
                    {"field": "spmpre1", "status": "missing_in_capture",
                     "captured": "(missing)", "clickhouse": "—"},
                ],
            }]
        }
        result = build_ch_diff_by_kind(ch)
        fields = {f["field"]: f for f in result["kinds"][0]["fields"]}
        assert fields["share_channel"]["status_label"] == "CH缺失"
        assert fields["spmpre1"]["status_label"] == "抓包缺失"

    def test_format_field_diff_summary(self):
        from lib.ch_diff_summary import format_field_diff_summary

        fields = [
            {"field": "spmpre2", "status": "missing_in_capture",
             "status_label": "抓包缺失", "count": 5, "upload_total": 5},
            {"field": "share_channel", "status": "missing_in_ch",
             "status_label": "CH缺失", "count": 1, "upload_total": 1},
        ]
        text = format_field_diff_summary(fields)
        assert "spmpre2 抓包缺失 (5/5)" in text
        assert "share_channel CH缺失 (1/1)" in text

    def test_verification_issues_use_field_summary(self):
        from lib.event_verification import build_event_verification_matrix

        ch = {
            "events": [
                {"spm": "kiti.app.page", "action_name": 1, "status": "diff",
                 "differences": [{"field": "spmpre2", "status": "missing_in_capture",
                                  "captured": "(missing)", "clickhouse": ""}]},
            ]
        }
        doc = {
            "spec_total": 1,
            "captured_events": [
                {"key": "kiti.app.page/1", "spm": "kiti.app.page", "action_name": "1",
                 "description": "曝光", "count": 1},
            ],
            "missing_events": [],
        }
        result = build_event_verification_matrix(doc, ch_report=ch, platform_mode="android")
        ev = result["events"][0]
        assert ev["ch_field_diffs"]
        assert "spmpre2 抓包缺失" in ev["issues"][0]


class TestChFieldDiagnosis:
    """Tests for lib/ch_field_diagnosis.py storage gap diagnosis."""

    def test_nested_path_mismatch(self):
        from lib.ch_field_diagnosis import diagnose_missing_field

        probes = [{
            "extra_top_keys": ["biz"],
            "nested_paths": ["biz.share_channel"],
            "non_empty_columns": ["spm", "traceid"],
        }]
        result = diagnose_missing_field(
            "share_channel",
            columns={"spm", "traceid", "extra"},
            probes=probes,
        )
        assert result["suggested_action"] == "fix_nested_path_or_flatten"
        assert "biz.share_channel" in result["hint"]

    def test_field_alias(self):
        from lib.ch_field_diagnosis import diagnose_missing_field

        probes = [{
            "extra_top_keys": ["sharechannel"],
            "nested_paths": [],
            "non_empty_columns": ["spm"],
        }]
        result = diagnose_missing_field(
            "share_channel",
            columns={"spm", "extra"},
            probes=probes,
        )
        assert result["suggested_action"] == "check_field_alias"
        assert "sharechannel" in result["row_probe"]["similar_keys"]

    def test_column_exists_but_empty(self):
        from lib.ch_field_diagnosis import diagnose_missing_field

        probes = [{
            "extra_top_keys": [],
            "nested_paths": [],
            "non_empty_columns": ["spm"],
        }]
        result = diagnose_missing_field(
            "share_channel",
            columns={"spm", "share_channel", "extra"},
            probes=probes,
        )
        assert result["suggested_action"] == "check_etl_column_mapping"
        assert result["schema"]["in_column"] is True

    def test_extra_systemic_drop(self):
        from lib.ch_field_diagnosis import build_ch_field_diagnosis

        ch_report = {
            "ch_table": "kiti.zb_app_event_report_new",
            "events": [
                {
                    "spm": "kiti.app.share",
                    "action_name": 1,
                    "status": "diff",
                    "ch_table": "kiti.zb_app_event_report_new",
                    "ch_probe": {
                        "extra_top_keys": ["spm"],
                        "nested_paths": ["spm"],
                        "non_empty_columns": ["spm", "traceid"],
                    },
                    "differences": [
                        {"field": "share_url", "status": "missing_in_ch",
                         "captured": "https://x", "clickhouse": "(missing)"},
                    ],
                },
                {
                    "spm": "kiti.app.share",
                    "action_name": 1,
                    "status": "diff",
                    "ch_table": "kiti.zb_app_event_report_new",
                    "ch_probe": {
                        "extra_top_keys": ["spm"],
                        "nested_paths": ["spm"],
                        "non_empty_columns": ["spm", "traceid"],
                    },
                    "differences": [
                        {"field": "share_url", "status": "missing_in_ch",
                         "captured": "https://y", "clickhouse": "(missing)"},
                    ],
                },
            ],
        }
        schema = {"kiti.zb_app_event_report_new": {"spm", "traceid", "extra"}}
        result = build_ch_field_diagnosis(ch_report, schema)
        field = result["fields"][0]
        assert field["field"] == "share_url"
        assert field["suggested_action"] == "check_etl_extra_drop"
        assert field["occurrence_count"] == 2

    def test_diff_summary_merges_hint(self):
        from lib.ch_diff_summary import build_ch_diff_by_kind
        from lib.ch_field_diagnosis import build_ch_field_diagnosis

        ch_report = {
            "ch_table": "kiti.zb_app_event_report_new",
            "events": [{
                "spm": "kiti.app.share",
                "action_name": 1,
                "status": "diff",
                "ch_table": "kiti.zb_app_event_report_new",
                "ch_probe": {
                    "extra_top_keys": [],
                    "nested_paths": [],
                    "non_empty_columns": ["spm"],
                },
                "differences": [
                    {"field": "share_url", "status": "missing_in_ch",
                     "captured": "https://x", "clickhouse": "(missing)"},
                ],
            }],
        }
        diagnosis = build_ch_field_diagnosis(
            ch_report,
            {"kiti.zb_app_event_report_new": {"spm", "extra"}},
        )
        diff = build_ch_diff_by_kind(ch_report, field_diagnosis=diagnosis)
        field = diff["kinds"][0]["fields"][0]
        assert field["field"] == "share_url"
        assert field.get("hint")
        assert field.get("suggested_action")

    def test_build_ch_probe(self):
        from lib.ch_field_diagnosis import build_ch_probe

        probe = build_ch_probe({
            "spm": "kiti.app.page",
            "traceId": "abc",
            "extra": '{"shareChannel":"wechat","biz":{"share_channel":"wechat"}}',
        })
        assert "sharechannel" in probe["extra_top_keys"]
        assert "biz.share_channel" in probe["nested_paths"]
        assert "spm" in probe["non_empty_columns"]
