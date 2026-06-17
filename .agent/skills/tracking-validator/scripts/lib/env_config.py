"""Unified environment configuration for tracking tools.

Canonical config file: config/.env (template: config/.env.example).
Legacy root .env is migrated on first load when config/.env is missing.
Shell-exported variables always take precedence over file values.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

CANONICAL_ENV = "config/.env"
LEGACY_ENV = ".env"
EXAMPLE_ENV = "config/.env.example"

PLACEHOLDER_VALUES = {"your-password-here", ""}

DEFAULT_ENV_TEMPLATE = """\
# 项目配置模板
# 复制此文件为 .env 并填入实际值

# 埋点抓包 — 目标域名（逗号分隔多域名）
TRACKING_DOMAIN=appzb.test.4dim.ai,appbak.test.4dim.ai

# ClickHouse 认证
CH_USER=ck_user_test
CH_PASS=your-password-here

# ClickHouse 表名
CH_TABLE_BUSINESS=kiti.zb_app_event_report_new
CH_TABLE_TECH=kiti.zb_app_tech_event_report
CH_HTTP_PORT=8123

# SSH 隧道配置（用于连接内网 ClickHouse）
SSH_HOST=18.185.9.137
SSH_USER=ec2-user
SSH_REMOTE=172.29.14.23:8123
SSH_KEY=
SSH_PORT=22
"""

# Module-level cache so repeated load_env() calls are cheap/noisy-log-free.
_loaded_from: Path | None = None
_migration_done = False


def find_project_root(start: Path | None = None) -> Path:
    """Find project root by looking for .git, captures/, or config/."""
    candidates: list[Path] = []
    if start:
        candidates.append(start.resolve())
    candidates.append(Path.cwd().resolve())

    script_root = Path(__file__).resolve().parent.parent.parent.parent.parent
    if script_root not in candidates:
        candidates.append(script_root)

    for p in candidates:
        if (p / ".git").exists() or (p / "captures").exists() or (p / "config").exists():
            return p
    return candidates[0]


def parse_env_file(env_path: Path) -> dict[str, str]:
    """Parse a .env file into a dict, ignoring comments and blank lines."""
    result: dict[str, str] = {}
    if not env_path.exists():
        return result
    with open(env_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                key, _, value = line.partition("=")
                result[key.strip()] = value.strip()
    return result


def update_env_file(env_path: Path, updates: dict[str, str]) -> None:
    """Update specific keys in a .env file, preserving comments and order."""
    if not env_path.exists():
        lines: list[str] = []
    else:
        lines = env_path.read_text(encoding="utf-8").splitlines(keepends=True)

    remaining = dict(updates)
    new_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.partition("=")[0].strip()
            if key in remaining:
                new_lines.append(f"{key}={remaining.pop(key)}\n")
                continue
        new_lines.append(line if line.endswith("\n") else line + "\n")
    for key, value in remaining.items():
        new_lines.append(f"{key}={value}\n")
    env_path.parent.mkdir(parents=True, exist_ok=True)
    env_path.write_text("".join(new_lines), encoding="utf-8")


def _merge_env_dicts(*dicts: dict[str, str]) -> dict[str, str]:
    """Later dicts override earlier ones for non-empty values."""
    merged: dict[str, str] = {}
    for d in dicts:
        for key, value in d.items():
            if value != "":
                merged[key] = value
    return merged


def _write_env_from_dict(env_path: Path, values: dict[str, str], template_path: Path | None) -> None:
    """Write config/.env preserving template comments where possible."""
    env_path.parent.mkdir(parents=True, exist_ok=True)
    if template_path and template_path.exists():
        lines = template_path.read_text(encoding="utf-8").splitlines(keepends=True)
        new_lines: list[str] = []
        written: set[str] = set()
        for line in lines:
            stripped = line.strip()
            if stripped and not stripped.startswith("#") and "=" in stripped:
                key = stripped.partition("=")[0].strip()
                if key in values:
                    new_lines.append(f"{key}={values[key]}\n")
                    written.add(key)
                    continue
            new_lines.append(line if line.endswith("\n") else line + "\n")
        for key, value in values.items():
            if key not in written:
                new_lines.append(f"{key}={value}\n")
        env_path.write_text("".join(new_lines), encoding="utf-8")
    else:
        content = "\n".join(f"{k}={v}" for k, v in sorted(values.items())) + "\n"
        env_path.write_text(content, encoding="utf-8")


def _handle_legacy_migration(project_root: Path) -> None:
    """Migrate or warn about legacy root .env."""
    global _migration_done
    if _migration_done:
        return
    _migration_done = True

    legacy_path = project_root / LEGACY_ENV
    canonical_path = project_root / CANONICAL_ENV
    example_path = project_root / EXAMPLE_ENV

    if not legacy_path.exists():
        return

    legacy_values = parse_env_file(legacy_path)
    if not legacy_values:
        return

    if not canonical_path.exists():
        example_values = parse_env_file(example_path) if example_path.exists() else {}
        merged = _merge_env_dicts(example_values, legacy_values)
        _write_env_from_dict(canonical_path, merged, example_path)
        print(
            f"[config] Migrated legacy {legacy_path} → {canonical_path}. "
            f"You may delete {legacy_path}."
        )
        return

    canonical_values = parse_env_file(canonical_path)
    conflicts = [
        key for key in legacy_values
        if key in canonical_values and legacy_values[key] != canonical_values[key]
    ]
    if conflicts:
        print(
            f"[config] WARNING: Both {legacy_path} and {canonical_path} exist. "
            f"Using {canonical_path} only. Conflicting keys: {', '.join(sorted(conflicts))}. "
            f"Consider deleting {legacy_path}."
        )
    else:
        print(
            f"[config] WARNING: Legacy {legacy_path} detected but ignored. "
            f"Use {canonical_path} only; you may delete {legacy_path}."
        )


def _apply_env_file(env_path: Path) -> list[str]:
    """Load file values into os.environ without overriding existing shell vars."""
    loaded: list[str] = []
    with open(env_path, encoding="utf-8") as f:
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
    return loaded


def load_env(*, migrate_legacy: bool = True, quiet: bool = False) -> Path | None:
    """Load config/.env into os.environ. Returns path loaded, or None."""
    global _loaded_from

    project_root = find_project_root()
    canonical_path = project_root / CANONICAL_ENV

    if migrate_legacy:
        _handle_legacy_migration(project_root)

    if not canonical_path.exists():
        if not quiet:
            print(f"[config] No {CANONICAL_ENV} found under {project_root}")
        return None

    if _loaded_from == canonical_path:
        return canonical_path

    loaded = _apply_env_file(canonical_path)
    _loaded_from = canonical_path
    if loaded and not quiet:
        print(f"[config] Loaded from {canonical_path}: {', '.join(loaded)}")
    return canonical_path


def get_env(key: str, default: str = "") -> str:
    """Return env var after ensuring config/.env is loaded."""
    load_env(quiet=True)
    return os.environ.get(key, default)


def ensure_env_config(*, interactive: bool = True, exit_on_create: bool = True) -> bool:
    """Ensure config/.env exists and contains valid CH/SSH credentials.

    - Missing file: auto-create from .env.example or built-in template.
    - Placeholder values: interactively prompt user to fill in when interactive.
    - Non-interactive terminal with missing values: abort with clear message.
    """
    project_root = find_project_root()
    env_path = project_root / CANONICAL_ENV
    example_path = project_root / EXAMPLE_ENV

    load_env(migrate_legacy=True, quiet=True)

    if not env_path.exists():
        env_path.parent.mkdir(parents=True, exist_ok=True)
        if example_path.exists():
            shutil.copy2(str(example_path), str(env_path))
            print(f"[config] 已从模板创建 {env_path}")
        else:
            env_path.write_text(DEFAULT_ENV_TEMPLATE, encoding="utf-8")
            print(f"[config] 已创建默认配置 {env_path}")
        if exit_on_create:
            print(f"[config] *** 请编辑 {env_path} 填入实际凭证后重新运行 ***")
            sys.exit(1)

    load_env(migrate_legacy=False, quiet=True)

    config = parse_env_file(env_path)
    missing: list[tuple[str, str]] = []

    if not config.get("CH_PASS") or config["CH_PASS"] in PLACEHOLDER_VALUES:
        missing.append(("CH_PASS", "ClickHouse 密码"))
    if not config.get("SSH_KEY"):
        missing.append(("SSH_KEY", "SSH 私钥路径（如 ~/.ssh/id_rsa）"))

    if not missing:
        return True

    if not interactive or not sys.stdin.isatty():
        print("[config] ERROR: 以下配置缺失且当前非交互终端，无法提示输入:")
        for key, desc in missing:
            print(f"  - {key}: {desc}")
        print(f"  请编辑 {env_path} 补全后重新运行")
        sys.exit(1)

    print(f"[config] 检测到 {len(missing)} 项配置需要补全:")
    updates: dict[str, str] = {}
    for key, desc in missing:
        value = input(f"  请输入 {desc} ({key}): ").strip()
        if not value:
            print(f"  ERROR: {key} 不能为空，CH 对账为必选项")
            sys.exit(1)
        updates[key] = value
        os.environ[key] = value

    update_env_file(env_path, updates)
    print(f"[config] 已更新 {env_path}")
    return True


def reset_load_cache() -> None:
    """Reset module cache — for tests only."""
    global _loaded_from, _migration_done
    _loaded_from = None
    _migration_done = False
