#!/usr/bin/env python3
"""Parse Kiti master tracking document into structured JSON for doc compliance.

Converts kiti-ai-tracking-master.md (Excel-exported Markdown) into a format
compatible with compare_tracking.py's --doc parameter.

Output format: {event_spm: {params: {field: type}, required: [...]}}

Usage:
  python3 parse_master_doc.py kiti-ai-tracking-master.md > master_doc.json
  python3 compare_tracking.py android.json ios.json master_doc.json
"""

import json
import re
import sys
from collections import OrderedDict


def parse_master(md_path: str) -> dict:
    """Parse the master document and return structured event definitions."""
    with open(md_path) as f:
        content = f.read()

    # Extract public fields first (always included for all events)
    public_fields = _extract_public_fields(content)

    # Extract module sections
    modules = _extract_modules(content)

    # Build output: SPM → {params, required}
    result = {}
    for module in modules:
        spm_list = module.get("spm", [])
        fields = module.get("fields", {})
        # Merge public + module-specific fields
        all_fields = {}
        all_fields.update(public_fields)
        all_fields.update(fields)
        # action_name is universal
        all_fields["action_name"] = "int"

        for spm in spm_list:
            # Determine required fields: common ones that should always be present
            required = _infer_required(spm, module.get("title", ""))
            result[spm] = {
                "params": all_fields,
                "required": required,
                "module": module.get("title", ""),
            }

    return result


def _extract_public_fields(content: str) -> dict:
    """Extract public/global fields from the 公共字段 section."""
    fields = {}
    # Find just the public fields section — stop at the first --- separator
    match = re.search(
        r'## 公共字段\b.*?\n\n(.*?)\n---\n',
        content, re.DOTALL
    )
    if not match:
        return fields

    section = match.group(1)
    for line in section.split("\n"):
        m = re.match(r'\|\d+\|([^|]+)\|([^|]+)\|([^|]*)\|([^|]*)\|([^|]*)\|', line)
        if not m:
            continue
        field_name = m.group(1).strip()
        field_type = m.group(2).strip()
        if field_name and field_name not in ("spm", "spm-cnt", "spm-pre1", "spm-pre2",
                                               "traceId", "ts", "UA", "version", "uid",
                                               "platform", "lang", "deviceId", "sessionId",
                                               "model", "roomId", "country", "net", "ip",
                                               "resolution", "isp", "vendor", "id_num"):
            fields[field_name] = _normalize_type(field_type)

    return fields


def _extract_modules(content: str) -> list[dict]:
    """Extract all module sections from the master document."""
    modules = []
    # Split by ## headings that aren't 公共字段
    sections = re.split(r'\n(?=## )', content)

    for section in sections:
        # Skip non-module sections
        if "公共字段" in section[:50] or "模块索引" in section[:50]:
            continue
        if not re.search(r'\*\*SPM.*?\*\*', section):
            continue

        title_match = re.match(r'## (.+)', section)
        title = title_match.group(1).strip() if title_match else "Unknown"

        # Extract SPM identifiers
        spm_list = []
        spm_section = re.search(r'\*\*SPM.*?\*\*\n((?:- .+\n?)*)', section)
        if spm_section:
            spm_list = re.findall(r'`([^`]+)`', spm_section.group(1))

        if not spm_list:
            # Try alternate SPM format
            spm_list = re.findall(r'`([a-z_]+\.[a-z_]+\.[a-z_]+\.[a-z_]+)`',
                                  section[:500])

        # Extract fields from table
        fields = _extract_module_fields(section)

        if spm_list:
            modules.append({
                "title": title,
                "spm": spm_list,
                "fields": fields,
            })

    return modules


def _extract_module_fields(section: str) -> dict:
    """Extract field definitions from a module's table.

    Only keeps entries that look like real field names (snake_case identifiers),
    filtering out module labels, descriptions, and header values.
    """
    fields = {}
    # Find the data table
    table_match = re.search(
        r'\*\*全量行数据.*?\*\*\n\n((?:\|.+\|\n)+)',
        section
    )
    if not table_match:
        return fields

    table = table_match.group(1)

    for line in table.split("\n"):
        m = re.match(r'\|(\d+)\|(.*)\|$', line.rstrip())
        if not m:
            continue

        cells = [c.strip() for c in m.group(2).split("|")]
        # Column C (index 2) = field name
        if len(cells) < 3:
            continue

        field_name = cells[2]
        field_type = cells[1] if len(cells) > 1 else ""

        # --- Filtering: only accept genuine field names ---

        # Skip empty or common header values
        if not field_name:
            continue
        if field_name in ("字段名", "打点事件", "spm", "action_name",
                          "参考文档", "右侧为对应值"):
            continue

        # Skip values that don't look like field identifiers
        # Valid field names: snake_case, camelCase, or dot.separated
        # Invalid: contains Chinese, spaces, is purely numeric, or too long
        if not _is_valid_field_name(field_name):
            continue

        if field_name:
            fields[field_name] = _normalize_type(field_type)

    return fields


def _is_valid_field_name(name: str) -> bool:
    """Check if a string looks like a real field name (not a label/description)."""
    # Must be reasonable length
    if len(name) > 50:
        return False
    # Must not contain spaces
    if " " in name:
        return False
    # Must not contain Chinese characters
    if re.search(r'[一-鿿]', name):
        return False
    # Must not be purely numeric
    if name.isdigit():
        return False
    # Must not look like a version number (e.g., "1.0.2")
    if re.match(r'^\d+\.\d+', name):
        return False
    # Must contain at least one letter or underscore
    if not re.search(r'[a-zA-Z_]', name):
        return False
    # Must be a valid identifier (alphanumeric + underscore + dot + hyphen)
    if not re.match(r'^[a-zA-Z_][a-zA-Z0-9_.-]*$', name):
        return False
    return True


def _normalize_type(raw_type: str) -> str:
    """Normalize type string to standard type names."""
    raw = raw_type.lower().strip()
    type_map = {
        "string": "string", "str": "string",
        "int": "int", "integer": "int", "number": "number",
        "float": "float", "double": "number",
        "boolean": "boolean", "bool": "boolean",
        "array": "array", "list": "array",
        "object": "object", "json": "object",
    }
    return type_map.get(raw, "string")


def _infer_required(spm: str, module_title: str) -> list[str]:
    """Infer which fields are likely required based on SPM and module context.

    Public fields (traceId, uid, platform, etc.) are always required.
    action_name and spm are always required.
    """
    required = [
        "spm", "action_name", "traceId", "uid",
        "platform", "app_version", "event_time",
    ]

    # Tech events: add common tech fields
    if "tech" in spm.lower() or "技术" in module_title:
        required.extend(["error_code", "error_msg"])

    return required


def main():
    if len(sys.argv) < 2:
        print("Usage: parse_master_doc.py <kiti-ai-tracking-master.md>")
        sys.exit(1)

    result = parse_master(sys.argv[1])
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    print()


if __name__ == "__main__":
    main()
