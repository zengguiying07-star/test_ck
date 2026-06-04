"""Session directory management utilities.

Provides path inference and directory creation helpers for the
captures/<session>/<subdir>/ structure.
"""
from __future__ import annotations

import os
from pathlib import Path


def infer_session_dir(input_path: str) -> Path:
    """Infer session directory from an input file path.

    Rules:
    - If path contains 'captures/<session>/', return that session dir
    - If parent directory is 'raw', return grandparent
    - Otherwise return the parent directory of the input file
    """
    resolved = Path(input_path).resolve()
    parts = resolved.parts

    # Look for captures/<session>/ pattern
    for i, part in enumerate(parts):
        if part == "captures" and i + 1 < len(parts):
            return Path(*parts[:i + 2])

    # If file is in a 'raw' subdirectory, session is the parent
    if resolved.parent.name == "raw":
        return resolved.parent.parent

    return resolved.parent


def ensure_reports_dir(session_dir: Path) -> Path:
    """Create and return the reports/ subdirectory."""
    reports_dir = session_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    return reports_dir


def infer_output_path(input_path: str, output_filename: str) -> str:
    """Infer where to write an output file based on input location.

    If input is inside a session directory (captures/<session>/raw/),
    output goes to captures/<session>/reports/<filename>.
    Otherwise output goes to the same directory as the input.
    """
    session_dir = infer_session_dir(input_path)
    reports_dir = ensure_reports_dir(session_dir)
    return str(reports_dir / output_filename)
