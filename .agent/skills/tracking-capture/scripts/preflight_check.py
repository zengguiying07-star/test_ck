#!/usr/bin/env python3
"""Preflight check — verify the environment is ready for mobile tracking validation.

Usage:
  python3 preflight_check.py [--domain example.com] [--json]

Exit codes:
  0 — all blocking checks passed (ready to go)
  1 — one or more blockers failed (must fix before proceeding)
  2 — only warnings (can proceed, but some features limited)
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from typing import Any


# Minimum Python version required
MIN_PYTHON = (3, 9)

# ---------------------------------------------------------------------------
# Individual check functions — each returns (status, detail, remedy)
# status: "pass" | "fail" | "warn" | "manual"
# ---------------------------------------------------------------------------

def check_python() -> dict[str, str]:
    v = sys.version_info
    ver_str = f"{v.major}.{v.minor}.{v.micro}"
    if v >= MIN_PYTHON:
        return {"status": "pass", "detail": ver_str, "remedy": ""}
    return {
        "status": "fail",
        "detail": ver_str,
        "remedy": f"Install Python >= {MIN_PYTHON[0]}.{MIN_PYTHON[1]}",
    }


def check_mitmdump() -> dict[str, str]:
    path = shutil.which("mitmdump")
    if not path:
        return {
            "status": "fail",
            "detail": "not found",
            "remedy": "pip install mitmproxy  or  brew install mitmproxy",
        }
    try:
        out = subprocess.check_output([path, "--version"], stderr=subprocess.STDOUT, timeout=10)
        ver = out.decode().strip().split()[-1]
        return {"status": "pass", "detail": f"{path} (v{ver})", "remedy": ""}
    except Exception as e:
        return {"status": "fail", "detail": str(e), "remedy": "Reinstall: pip install mitmproxy"}


def _lan_priority(ip: str) -> int:
    """Score an IP by how likely it is to be a local WiFi/LAN address.
    Lower score = higher priority (better candidate for phone proxy).
    """
    octets = ip.split(".")
    first = int(octets[0])
    second = int(octets[1]) if len(octets) > 1 else 0

    if first == 192 and second == 168:
        return 0  # 192.168.x.x — home/office WiFi (most common)
    if first == 10:
        return 1  # 10.x.x.x — corporate LAN
    if first == 172 and 16 <= second <= 31:
        return 2  # 172.16-31.x.x — private range
    if first == 169 and second == 254:
        return 90  # link-local (no DHCP, almost useless)
    if first == 100 and 64 <= second <= 127:
        return 80  # 100.64-127.x.x — CGNAT/VPN, phone can't reach
    return 50  # unknown / public


def check_lan_ip() -> dict[str, str]:
    """Find the best LAN IPv4 address for phone proxy connection.
    Prioritizes private WiFi ranges over VPN/CGNAT addresses.
    """
    import socket

    candidates: list[str] = []

    # Method 1: enumerate all interfaces via netifaces-like approach
    try:
        import fcntl
        import struct
        import array

        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # SIOCGIFCONF — get list of interfaces (macOS/Linux)
        max_bytes = 4096
        buf = array.array("B", b"\0" * max_bytes)
        ifconf = struct.pack("iL", max_bytes, buf.buffer_info()[0])
        result = fcntl.ioctl(sock.fileno(), 0xC0086924, ifconf)  # SIOCGIFCONF
        size = struct.unpack("iL", result)[0]
        data = buf.tobytes()[:size]

        offset = 0
        while offset < size:
            # macOS: struct sockaddr has sa_len
            sa_len = data[offset + 16]
            ifreq_len = 16 + max(sa_len, 16)
            sa_family = data[offset + 17]
            if sa_family == socket.AF_INET:
                ip = socket.inet_ntoa(data[offset + 20: offset + 24])
                if not ip.startswith("127."):
                    candidates.append(ip)
            offset += ifreq_len
        sock.close()
    except Exception:
        pass

    # Method 2: parse ifconfig / ip addr output
    if not candidates:
        for cmd in (["ifconfig"], ["ip", "addr"], ["ipconfig"]):
            if not shutil.which(cmd[0]):
                continue
            try:
                out = subprocess.check_output(cmd, timeout=10).decode()
                for line in out.split("\n"):
                    line = line.strip()
                    if "inet " in line and "127.0.0.1" not in line:
                        parts = line.split()
                        for p in parts:
                            # Handle CIDR notation (e.g., 192.168.1.5/24)
                            bare = p.split("/")[0]
                            if bare.count(".") == 3 and not bare.startswith("127."):
                                candidates.append(bare)
                break  # first working command is enough
            except Exception:
                continue

    # Method 3: socket connect fallback (gets default route IP)
    if not candidates:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(2)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            if ip and not ip.startswith("127."):
                candidates.append(ip)
        except Exception:
            pass

    if not candidates:
        return {
            "status": "fail",
            "detail": "could not detect LAN IP",
            "remedy": "Run: ifconfig | grep 'inet ' | grep -v 127.0.0.1",
        }

    # Deduplicate, remove broadcast addresses, sort by LAN priority
    unique = list(dict.fromkeys(candidates))
    unique = [ip for ip in unique if not ip.endswith(".255") and not ip.endswith(".0")]
    unique.sort(key=_lan_priority)
    best = unique[0]

    detail = best
    if len(unique) > 1:
        others = ", ".join(unique[1:])
        detail = f"{best} (also found: {others})"

    return {"status": "pass", "detail": detail, "remedy": ""}


def check_ssh_key() -> dict[str, str]:
    key_path = os.environ.get("SSH_KEY", os.path.expanduser("~/.ssh/id_rsa"))
    if os.path.isfile(key_path):
        return {"status": "pass", "detail": key_path, "remedy": ""}
    return {
        "status": "warn",
        "detail": f"{key_path} not found",
        "remedy": "Generate: ssh-keygen -t rsa  or set SSH_KEY env var. "
                  "Only needed for ClickHouse validation (Phase 4).",
    }


def check_ch_env() -> dict[str, str]:
    missing = []
    for var in ("CH_USER", "CH_PASS"):
        if not os.environ.get(var):
            missing.append(var)

    # At least one table config needed (CH_TABLE_BUSINESS, CH_TABLE, or CH_TABLE_TECH)
    has_table = bool(
        os.environ.get("CH_TABLE_BUSINESS")
        or os.environ.get("CH_TABLE")
    )

    if not missing and has_table:
        table = os.environ.get("CH_TABLE_BUSINESS") or os.environ.get("CH_TABLE")
        tech = os.environ.get("CH_TABLE_TECH", "(falls back to business table)")
        return {
            "status": "pass",
            "detail": f"CH_USER={os.environ['CH_USER']} "
                      f"business_table={table} "
                      f"tech_table={tech}",
            "remedy": "",
        }
    if not has_table:
        missing.append("CH_TABLE (or CH_TABLE_BUSINESS)")
    return {
        "status": "fail",
        "detail": f"missing: {', '.join(missing)}",
        "remedy": "Set env vars: CH_USER, CH_PASS, CH_TABLE_BUSINESS (or CH_TABLE).\n"
                  "  Optional: CH_TABLE_TECH for tech event validation.",
    }


def check_sshtunnel() -> dict[str, str]:
    try:
        import sshtunnel  # noqa: F401
        return {"status": "pass", "detail": "available", "remedy": ""}
    except ImportError:
        # Auto-install sshtunnel
        try:
            subprocess.check_call(
                [sys.executable, "-m", "pip", "install", "sshtunnel"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=60,
            )
            import sshtunnel  # noqa: F401, F811
            return {"status": "pass", "detail": "auto-installed", "remedy": ""}
        except Exception as e:
            return {
                "status": "fail",
                "detail": f"auto-install failed: {e}",
                "remedy": "pip install sshtunnel",
            }


def check_phone() -> dict[str, str]:
    return {
        "status": "manual",
        "detail": "Cannot auto-check phone configuration",
        "remedy": (
            "On the phone:\n"
            "  1. Install CA cert: visit http://mitm.it in phone browser\n"
            "     iOS: also enable in Settings → General → About → Certificate Trust\n"
            "  2. Set WiFi proxy to MANUAL, server=<LAN_IP>, port=8080"
        ),
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

CHECKS = [
    ("mitmdump", check_mitmdump, "MITM proxy capture tool"),
    ("python", check_python, f"Python >= {MIN_PYTHON[0]}.{MIN_PYTHON[1]}"),
    ("lan_ip", check_lan_ip, "Local network IP (phone connects to this)"),
    ("ssh_key", check_ssh_key, "SSH key for ClickHouse tunnel"),
    ("ch_env", check_ch_env, "ClickHouse credentials (env vars)"),
    ("sshtunnel", check_sshtunnel, "Python sshtunnel package"),
    ("phone", check_phone, "Phone proxy + CA certificate"),
]


def run_checks() -> list[dict[str, Any]]:
    results = []
    for name, fn, desc in CHECKS:
        entry = {"name": name, "description": desc}
        try:
            entry.update(fn())
        except Exception as e:
            entry.update({"status": "fail", "detail": str(e), "remedy": "Unexpected error"})
        results.append(entry)
    return results


def format_text(results: list[dict]) -> str:
    lines = ["=" * 64]
    lines.append("  Mobile Tracking Validator — Preflight Check")
    lines.append("=" * 64)

    status_icon = {"pass": "PASS", "fail": "FAIL", "warn": "WARN", "manual": "TODO"}

    for i, r in enumerate(results, 1):
        name = r["name"]
        icon = status_icon.get(r["status"], "???")
        detail = r.get("detail", "")
        lines.append(f"\n  [{i}/{len(results)}] {name:12s} [{icon:4s}]  {detail}")
        if r.get("remedy"):
            for line in r["remedy"].split("\n"):
                lines.append(f"          → {line}")

    blockers = [r for r in results if r["status"] == "fail"]
    warnings = [r for r in results if r["status"] == "warn"]
    manuals = [r for r in results if r["status"] == "manual"]

    lines.append(f"\n{'=' * 64}")
    if blockers:
        lines.append(f"  BLOCKERS ({len(blockers)}): Fix these before proceeding.")
    if warnings:
        lines.append(f"  WARNINGS ({len(warnings)}): Can proceed, but some features limited.")
    if manuals:
        lines.append(f"  MANUAL ({len(manuals)}): Complete these actions on the phone.")
    if not blockers:
        lines.append("  Ready to start. Run the mitmdump command from Phase 1.")
    lines.append("=" * 64)
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description="Preflight check for mobile tracking validator")
    p.add_argument("--json", action="store_true", help="Output as JSON")
    p.add_argument("--domain", help="Target domain (shown in summary, not validated)")
    p.add_argument("--mode", choices=["capture", "compare", "full"], default="full",
                   help="Check mode: capture (no CH required), compare (no CH), full (all checks)")
    args = p.parse_args()

    results = run_checks()

    # Downgrade CH-related checks to "warn" in capture/compare modes
    if args.mode in ("capture", "compare"):
        for r in results:
            if r["name"] in ("ch_env", "sshtunnel", "ssh_key") and r["status"] == "fail":
                r["status"] = "warn"
                r["remedy"] = f"(Not required in '{args.mode}' mode) " + r.get("remedy", "")

    if args.json:
        out = {"domain": args.domain, "checks": results}
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(format_text(results))

    # Exit code
    has_blockers = any(r["status"] == "fail" for r in results)
    has_warnings = any(r["status"] in ("warn", "manual") for r in results)
    if has_blockers:
        sys.exit(1)
    elif has_warnings:
        sys.exit(2)
    else:
        sys.exit(0)


if __name__ == "__main__":
    main()
