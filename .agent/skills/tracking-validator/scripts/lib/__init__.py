"""Shared library for tracking-validator scripts."""
from .capture_io import load_events, split_by_platform, extract_event_items
from .constants import (
    NATURAL_DIFF_PARAMS, SERVER_ONLY_FIELDS, CH_NATURAL_DIFF_FIELDS,
    FIELD_NAME_MAP, REPORT_TYPE_MAP,
)
from .session import infer_session_dir, ensure_reports_dir, infer_output_path
from .env_config import load_env, ensure_env_config, get_env, find_project_root
