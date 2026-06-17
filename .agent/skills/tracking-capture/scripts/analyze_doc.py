#!/usr/bin/env python3
"""Parse tracking documentation into a structured capture_spec.json.

Supports extensible parser architecture: currently handles Excel-exported Markdown
tables (Kiti format). Designed for future Excel/JSON Schema parser additions.

Output: capture_spec.json containing event definitions, field specs, and operation hints
for use by tracking_capture.py's real-time coverage tracking.

Usage:
  # List all modules
  python3 analyze_doc.py --doc kiti-ai-tracking-master.md --list-modules

  # Generate spec for a specific module
  python3 analyze_doc.py --doc kiti-ai-tracking-master.md \
    --module "登录注册" --output captures/session/capture_spec.json

  # Generate compatible output for compare_tracking.py
  python3 analyze_doc.py --doc kiti-ai-tracking-master.md \
    --module "登录注册" --compat-output master_doc.json
"""

import argparse
import json
import re
import sys
from abc import ABC, abstractmethod
from datetime import datetime
from pathlib import Path


# ---------------------------------------------------------------------------
# Parser interface and implementations
# ---------------------------------------------------------------------------

class DocParser(ABC):
    """Base class for tracking document parsers."""

    @abstractmethod
    def parse(self, path: str) -> dict:
        """Parse document and return full structured data."""
        ...

    @abstractmethod
    def list_modules(self, path: str) -> list[dict]:
        """Return list of modules with metadata: [{name, spm_count, event_count}]."""
        ...


class MarkdownDocParser(DocParser):
    """Parser for Excel-exported Markdown tables (Kiti format)."""

    CATEGORY_KEYWORDS = {
        "exposure": [
            "曝光", "展示", "show", "display", "expose",
            "头像", "按钮", "入口", "列表", "面板", "窗口", "卡片", "横幅",
            "icon", "btn", "panel", "avatar", "list", "entrance", "banner",
            "气泡", "弹窗", "消息",
        ],
        "click": ["点击", "click", "tap", "select", "选择", "confirm", "cancel"],
        "result": ["成功", "失败", "success", "fail", "完成", "error"],
        "duration": ["时长", "耗时", "duration", "cost"],
        "slide": ["滑动", "swipe", "slide"],
    }

    MODULE_CATEGORY_HINTS = {
        "曝光": "exposure",
        "展示": "exposure",
        "show": "exposure",
        "点击": "click",
        "click": "click",
    }

    def parse(self, path: str) -> dict:
        with open(path, encoding="utf-8") as f:
            content = f.read()
        return self._parse_content(content, source_path=path)

    def list_modules(self, path: str) -> list[dict]:
        with open(path, encoding="utf-8") as f:
            content = f.read()

        modules = self._extract_raw_modules(content)
        result = []
        for mod in modules:
            events = self._extract_action_names(
                mod["raw_section"], mod["spm"], mod["title"]
            )
            result.append({
                "name": mod["title"],
                "spms": mod["spm"],
                "event_count": len(events),
            })
        return result

    def _parse_content(self, content: str, source_path: str = "") -> dict:
        common_fields = self._extract_common_fields(content)
        raw_modules = self._extract_raw_modules(content)

        all_events = []
        target_modules = []

        doc_format = self._detect_format(content)
        for mod in raw_modules:
            target_modules.append(mod["title"])
            events = self._extract_action_names(
                mod["raw_section"], mod["spm"], mod["title"]
            )
            if doc_format == "t233":
                fields = self._extract_t233_fields(mod["raw_section"])
            else:
                fields = self._extract_fields(mod["raw_section"])

            for event in events:
                event["fields"] = self._match_fields_to_event(
                    fields, event["action_name"]
                )
                all_events.append(event)

        by_category = {}
        for ev in all_events:
            cat = ev.get("category", "other")
            by_category[cat] = by_category.get(cat, 0) + 1

        has_tech = any(".tech." in ev.get("spm", "") for ev in all_events)

        return {
            "version": "1.0",
            "source_doc": Path(source_path).name if source_path else "",
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "target_modules": target_modules,
            "include_tech": has_tech,
            "events": all_events,
            "summary": {
                "total_events": len(all_events),
                "by_category": by_category,
            },
            "common_fields": list(common_fields.keys()),
        }

    def _extract_common_fields(self, content: str) -> dict:
        fields = {}
        match = re.search(
            r"## 公共字段\b.*?\n\n(.*?)\n---\n", content, re.DOTALL
        )
        if not match:
            return fields

        for line in match.group(1).split("\n"):
            m = re.match(
                r"\|\d+\|([^|]+)\|([^|]+)\|([^|]*)\|([^|]*)\|([^|]*)\|", line
            )
            if not m:
                continue
            field_name = m.group(1).strip()
            field_type = m.group(2).strip()
            if field_name and re.match(r"^[a-zA-Z_][a-zA-Z0-9_-]*$", field_name):
                fields[field_name] = field_type
        return fields

    def _detect_format(self, content: str) -> str:
        """Detect document format: 't233' (需求交付 MD) or 'kiti' (主文档 Excel 导出)."""
        if re.search(r"action_name 定义（仅数字）", content):
            return "t233"
        if re.search(r"## \d+\.\s+.+\s+`(?:kiti[\w.-]*\.)", content):
            return "t233"
        return "kiti"

    def _extract_t233_modules(self, content: str) -> list[dict]:
        modules = []
        sections = re.split(r"\n(?=## )", content)
        for section in sections:
            if not section.strip():
                continue
            first_line = section.split("\n", 1)[0]
            m = re.match(r"## \d+\.\s+(.+?)\s+`([^`]+)`", first_line)
            if not m:
                continue
            title, spm = m.group(1).strip(), m.group(2).strip()
            modules.append({
                "title": title,
                "spm": [spm],
                "raw_section": section,
            })
        return modules

    def _extract_t233_action_names(
        self, section: str, spm_list: list[str], module_name: str = ""
    ) -> list[dict]:
        events = []
        primary_spm = spm_list[0] if spm_list else ""
        in_action_table = False

        for line in section.split("\n"):
            if not line.startswith("|"):
                if in_action_table and line.strip() and not line.startswith("###"):
                    break
                continue
            if "action_name" in line and "含义" in line:
                in_action_table = True
                continue
            if line.strip().startswith("|---"):
                continue
            if not in_action_table:
                continue

            cells = [c.strip() for c in line.split("|")]
            cells = [c for c in cells if c != ""]
            if len(cells) < 2 or not cells[0].isdigit():
                continue

            action_num, raw_desc = cells[0], cells[1]
            description = self._clean_description(raw_desc)
            category = self._infer_category(raw_desc, module_name)
            events.append({
                "spm": primary_spm,
                "action_name": action_num,
                "action_num": action_num,
                "action_label": "",
                "description": description,
                "category": category,
                "trigger_hint": self._generate_trigger_hint(description, category),
            })
        return events

    def _extract_t233_fields(self, section: str) -> list[dict]:
        fields = []
        field_section = re.search(
            r"### \d+\.\d+ 业务字段\n+(.*?)(?=\n## |\Z)", section, re.DOTALL
        )
        if not field_section:
            return fields

        for line in field_section.group(1).split("\n"):
            if not line.startswith("|"):
                continue
            cells = [c.strip() for c in line.split("|")]
            cells = [c for c in cells if c != ""]
            if len(cells) < 2:
                continue
            name, desc = cells[0], cells[1]
            if not self._is_field_name(name) or name in ("字段名", "action_name"):
                continue
            timing = cells[2] if len(cells) > 2 else ""
            condition = self._extract_t233_field_condition(timing)
            fields.append({
                "name": name,
                "description": desc[:200],
                "condition": condition,
                "values": self._extract_enum_values(desc),
            })
        return fields

    def _extract_t233_field_condition(self, timing: str) -> str:
        if not timing or "所有 action" in timing:
            return ""
        action_refs = re.findall(r"action[=为]([\d、,/\s]+)", timing)
        if action_refs:
            nums = re.findall(r"\d+", action_refs[0])
            if nums:
                return "action为" + "/".join(nums)
        return timing

    def _extract_raw_modules(self, content: str) -> list[dict]:
        if self._detect_format(content) == "t233":
            return self._extract_t233_modules(content)

        modules = []
        sections = re.split(r"\n(?=## )", content)

        for section in sections:
            if not section.strip():
                continue
            first_line = section[:80]
            if "公共字段" in first_line or "模块索引" in first_line:
                continue
            if not re.search(r"\*\*SPM.*?\*\*", section):
                continue

            title_match = re.match(r"## (.+)", section)
            title = title_match.group(1).strip() if title_match else "Unknown"

            spm_list = []
            spm_section = re.search(r"\*\*SPM.*?\*\*\n((?:- .+\n?)*)", section)
            if spm_section:
                spm_list = re.findall(r"`([^`]+)`", spm_section.group(1))

            if not spm_list:
                spm_list = re.findall(
                    r"`([a-z_]+\.[a-z_]+\.[a-z_]+\.[a-z_]+)`", section[:600]
                )

            if spm_list:
                modules.append({
                    "title": title,
                    "spm": spm_list,
                    "raw_section": section,
                })

        return modules

    def _extract_action_names(self, section: str, spm_list: list[str],
                               module_name: str = "") -> list[dict]:
        """Extract individual action_name events from a module section."""
        if "action_name 定义（仅数字）" in section:
            t233_events = self._extract_t233_action_names(
                section, spm_list, module_name
            )
            if t233_events:
                return t233_events

        events = []
        primary_spm = spm_list[0] if spm_list else ""

        # Strategy: find the action_name definition and gather all values,
        # whether they're in a single cell (compact format) or spread across
        # multiple table rows (one value per row).

        lines = section.split("\n")
        action_cell_content = ""
        action_line_idx = -1

        # Step 1: Find the line containing "action_name" and get initial values
        for idx, line in enumerate(lines):
            if "action_name" not in line:
                continue
            if "|" not in line:
                continue
            cells = line.split("|")
            for i, cell in enumerate(cells):
                if "action_name" in cell:
                    # Get values from this cell or subsequent cells in same row
                    if re.search(r"\d+\s*[-–—.]?\s*\S", cell):
                        action_cell_content = cell
                    for j in range(i + 1, len(cells)):
                        if re.search(r"\d+\s*[-–—.]?\s*\S", cells[j]):
                            action_cell_content += " / " + cells[j]
                    action_line_idx = idx
                    break
            if action_line_idx >= 0:
                break

        # Step 2: Gather continuation rows after the action_name line
        # These are rows where field name column is empty but value column
        # has numbered definitions (e.g., "||10||||2. sub_tab_click...||")
        if action_line_idx >= 0:
            for idx in range(action_line_idx + 1, len(lines)):
                line = lines[idx]
                if not line.startswith("|"):
                    if line.strip() == "" or line.startswith("---"):
                        break
                    continue
                cells = [c.strip() for c in line.split("|")]
                # Stop if we hit a new field name definition
                has_new_field = False
                for c in cells:
                    if self._is_field_name(c) and c != "action_name":
                        has_new_field = True
                        break
                if has_new_field:
                    break
                # Stop at section separators
                if line.strip().startswith("|---"):
                    continue
                # Gather numbered definitions from this row
                for c in cells:
                    if re.search(r"\d+\s*[-–—.]?\s*\S", c):
                        action_cell_content += " / " + c
                    elif re.search(r"以下为", c):
                        # Marker like "以下为数值类型" - skip but continue
                        continue

        if not action_cell_content:
            return events

        # Parse action values from collected content
        # Pattern: "N - label（desc）" or "N. label" or "N label" or "N - Chinese desc"
        action_defs = re.findall(
            r"(\d+)\s*[-–—.]?\s*([^/|\n]+?)(?:\s*[/|]|\s*$)",
            action_cell_content,
        )

        seen_actions = set()
        for action_num, raw_desc in action_defs:
            raw_desc = raw_desc.strip().rstrip("）) ").strip()
            if not raw_desc or len(raw_desc) < 2:
                continue
            # Skip obvious non-action entries (single letters, pure numbers)
            if re.match(r"^[a-z]$", raw_desc) or raw_desc.isdigit():
                continue
            # Deduplicate by action number
            if action_num in seen_actions:
                continue
            seen_actions.add(action_num)

            label = self._extract_label(raw_desc)
            description = self._clean_description(raw_desc)
            category = self._infer_category(raw_desc, module_name)

            # Use English label as action_name if available (matches app behavior),
            # fall back to numeric code for Chinese-only events
            actual_action_name = label if label else action_num

            events.append({
                "spm": primary_spm,
                "action_name": actual_action_name,
                "action_num": action_num,
                "action_label": label,
                "description": description,
                "category": category,
                "trigger_hint": self._generate_trigger_hint(description, category),
            })

        return events

    def _extract_fields(self, section: str) -> list[dict]:
        """Extract field definitions from a module section."""
        fields = []
        lines = section.split("\n")

        for line in lines:
            if not line.startswith("|"):
                continue
            cells = [c.strip() for c in line.split("|")]
            # Look for field definition rows
            # Typical pattern: |row|...|field_name|description/values|...|
            for i, cell in enumerate(cells):
                if not cell:
                    continue
                if self._is_field_name(cell) and cell not in (
                    "action_name", "spm", "字段名", "打点事件"
                ):
                    desc = cells[i + 1] if i + 1 < len(cells) else ""
                    condition = self._extract_condition(desc)
                    values = self._extract_enum_values(desc)
                    fields.append({
                        "name": cell,
                        "description": desc[:200],
                        "condition": condition,
                        "values": values,
                    })
                    break

        return fields

    def _match_fields_to_event(self, fields: list[dict], action_num: str) -> dict:
        """Determine which fields apply to a specific action_name value."""
        result = {}
        for field in fields:
            cond = field.get("condition", "")
            # If no condition, field applies to all actions
            # If condition mentions specific actions, check if ours is included
            if cond:
                action_refs = re.findall(r"(\d+)", cond)
                if action_refs and action_num not in action_refs:
                    continue

            entry = {"type": "string"}
            if field.get("values"):
                entry["values"] = field["values"]
            if field.get("condition"):
                entry["condition"] = field["condition"]
            result[field["name"]] = entry

        return result

    def _extract_label(self, raw: str) -> str:
        """Extract English label from description like 'register_type_show（注册页面曝光）'."""
        # Try to find English identifier
        m = re.match(r"([a-zA-Z_][a-zA-Z0-9_]*)", raw)
        if m:
            return m.group(1)
        # Generate from Chinese
        return ""

    def _clean_description(self, raw: str) -> str:
        """Clean up description text."""
        # Remove parenthesized English label at start
        cleaned = re.sub(r"^[a-zA-Z_][a-zA-Z0-9_]*\s*[（(]", "", raw)
        cleaned = cleaned.rstrip("）)")
        if not cleaned:
            cleaned = raw
        # Remove leading/trailing whitespace and punctuation
        return cleaned.strip().rstrip("；;。.")

    def _infer_category(self, desc: str, module_name: str = "") -> str:
        """Infer event category from description text, with module-name fallback."""
        desc_lower = desc.lower()
        for category, keywords in self.CATEGORY_KEYWORDS.items():
            if any(kw in desc_lower for kw in keywords):
                return category
        if module_name:
            for hint_kw, hint_cat in self.MODULE_CATEGORY_HINTS.items():
                if hint_kw in module_name:
                    return hint_cat
        return "other"

    def _generate_trigger_hint(self, description: str, category: str) -> str:
        """Generate a user operation hint based on event description."""
        if category == "exposure":
            return f"进入相关页面触发: {description}"
        elif category == "click":
            return f"点击操作: {description}"
        elif category == "result":
            return f"完成相关流程: {description}"
        elif category == "duration":
            return f"等待流程完成: {description}"
        return description

    # Values that appear in table cells but are not actual field names
    FIELD_NAME_BLACKLIST = {
        "row", "A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M",
        "N", "O", "P", "spm", "action_name", "string", "int", "boolean",
        "true", "false", "Android", "iOS",
    }

    def _is_field_name(self, text: str) -> bool:
        """Check if text looks like a valid field name."""
        if not text or len(text) > 50:
            return False
        if " " in text:
            return False
        if re.search(r"[一-鿿]", text):
            return False
        if text.isdigit():
            return False
        if text in self.FIELD_NAME_BLACKLIST:
            return False
        # Reject SPM-like patterns (dots with 3+ segments)
        if text.count(".") >= 2:
            return False
        # Reject version-like patterns
        if re.match(r"^\d+\.\d+", text):
            return False
        if not re.match(r"^[a-zA-Z_][a-zA-Z0-9_-]*$", text):
            return False
        # Reject PascalCase single words without underscore (likely person names
        # or example data values, e.g. "Laura", "Alicia")
        if (re.match(r"^[A-Z][a-z]+$", text)
                and "_" not in text and len(text) < 15):
            return False
        return True

    def _extract_condition(self, desc: str) -> str:
        """Extract condition clause like '当action为2/7时上报'."""
        m = re.search(r"(当action[^;；|/\n]{3,40})", desc)
        if m:
            return m.group(1)
        m = re.search(r"(action为[\d/,]+时[^;；|/\n]{0,20})", desc)
        if m:
            return m.group(1)
        return ""

    def _extract_enum_values(self, desc: str) -> list[str]:
        """Extract enumeration values from description."""
        values = []
        # Pattern: "N - label" enumerations
        enum_matches = re.findall(r"(\d+)\s*[-–—]\s*([a-zA-Z_][a-zA-Z0-9_]*)", desc)
        if enum_matches:
            for num, label in enum_matches:
                values.append(label)
        return values


class ExcelDocParser(DocParser):
    """Placeholder for future Excel (.xlsx) direct parsing."""

    def parse(self, path: str) -> dict:
        raise NotImplementedError(
            "Excel parser not yet implemented. "
            "Please export to Markdown first, or contribute an implementation."
        )

    def list_modules(self, path: str) -> list[dict]:
        raise NotImplementedError("Excel parser not yet implemented.")


class JsonSchemaDocParser(DocParser):
    """Parser for pre-structured JSON Schema format."""

    def parse(self, path: str) -> dict:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        # Assume the JSON is already in capture_spec format
        if "events" in data and "version" in data:
            return data
        raise ValueError("JSON file does not match expected capture_spec schema.")

    def list_modules(self, path: str) -> list[dict]:
        data = self.parse(path)
        modules = {}
        for ev in data.get("events", []):
            mod = ev.get("module", "Unknown")
            if mod not in modules:
                modules[mod] = {"name": mod, "spms": [], "event_count": 0}
            modules[mod]["event_count"] += 1
        return list(modules.values())


# ---------------------------------------------------------------------------
# Parser registry
# ---------------------------------------------------------------------------

PARSERS = {
    ".md": MarkdownDocParser,
    ".markdown": MarkdownDocParser,
    ".xlsx": ExcelDocParser,
    ".xls": ExcelDocParser,
    ".json": JsonSchemaDocParser,
}


def get_parser(path: str, parser_name: str = "") -> DocParser:
    """Select parser based on file extension or explicit name."""
    if parser_name:
        name_map = {
            "markdown": MarkdownDocParser,
            "excel": ExcelDocParser,
            "json": JsonSchemaDocParser,
        }
        cls = name_map.get(parser_name.lower())
        if not cls:
            raise ValueError(f"Unknown parser: {parser_name}")
        return cls()

    ext = Path(path).suffix.lower()
    cls = PARSERS.get(ext)
    if not cls:
        raise ValueError(
            f"No parser for extension '{ext}'. Supported: {list(PARSERS.keys())}"
        )
    return cls()


# ---------------------------------------------------------------------------
# Output generation
# ---------------------------------------------------------------------------

def generate_compat_output(spec: dict) -> dict:
    """Generate compare_tracking.py compatible format: {spm: {params, required, module}}."""
    result = {}
    for event in spec.get("events", []):
        spm = event["spm"]
        if spm not in result:
            result[spm] = {
                "params": {},
                "required": ["spm", "action_name", "traceId", "uid", "platform"],
                "module": "",
            }
        # Merge fields
        for fname, fdef in event.get("fields", {}).items():
            result[spm]["params"][fname] = fdef.get("type", "string")

    return result


def print_operation_guide(spec: dict):
    """Print human-readable operation guide to stderr."""
    modules = ", ".join(spec.get("target_modules", []))
    events = spec.get("events", [])
    total = spec["summary"]["total_events"]

    print(f"\n{'═' * 50}", file=sys.stderr)
    print(f"  埋点抓包操作指引", file=sys.stderr)
    print(f"  模块: {modules}", file=sys.stderr)
    print(f"  预期事件数: {total}", file=sys.stderr)
    print(f"{'═' * 50}", file=sys.stderr)

    by_cat = {}
    for ev in events:
        cat = ev.get("category", "other")
        by_cat.setdefault(cat, []).append(ev)

    cat_labels = {
        "exposure": "曝光事件（进入页面自动触发）",
        "click": "点击事件（需手动操作）",
        "result": "结果事件（流程完成后触发）",
        "duration": "时长事件（等待后触发）",
        "slide": "滑动事件",
        "other": "其他事件",
    }

    for cat, cat_events in by_cat.items():
        label = cat_labels.get(cat, cat)
        print(f"\n  [{label}] ({len(cat_events)} 个)", file=sys.stderr)
        for ev in cat_events[:20]:
            action = ev["action_name"]
            desc = ev.get("description", "")[:40]
            hint = ev.get("trigger_hint", "")[:50]
            print(f"    action={action:>2}  {desc}", file=sys.stderr)
            if hint and hint != desc:
                print(f"             → {hint}", file=sys.stderr)

    print(f"\n{'═' * 50}\n", file=sys.stderr)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Parse tracking documentation into capture_spec.json"
    )
    parser.add_argument(
        "--doc", required=True, help="Path to tracking documentation file"
    )
    parser.add_argument(
        "--module", action="append", default=[],
        help="Target module name(s) to extract (repeatable). If empty, extracts all.",
    )
    parser.add_argument(
        "--list-modules", action="store_true",
        help="List all modules and exit",
    )
    parser.add_argument(
        "--output", "-o", help="Output path for capture_spec.json"
    )
    parser.add_argument(
        "--compat-output",
        help="Also output compare_tracking.py compatible JSON to this path",
    )
    parser.add_argument(
        "--parser", default="",
        help="Force parser type: markdown, excel, json",
    )
    parser.add_argument(
        "--guide", action="store_true",
        help="Print human-readable operation guide to stderr",
    )

    args = parser.parse_args()

    doc_parser = get_parser(args.doc, args.parser)

    # List modules mode
    if args.list_modules:
        modules = doc_parser.list_modules(args.doc)
        print(f"{'模块名':<25} {'SPM 数':<8} {'事件数':<8}")
        print("-" * 45)
        for mod in modules:
            spms = ", ".join(mod.get("spms", [])[:2])
            print(
                f"{mod['name']:<25} {len(mod.get('spms', [])):<8} "
                f"{mod['event_count']:<8} {spms}"
            )
        print(f"\n共 {len(modules)} 个模块")
        return

    # Parse full document
    full_spec = doc_parser.parse(args.doc)

    # Filter by module if specified
    if args.module:
        module_names = set(args.module)
        filtered_events = [
            ev for ev in full_spec["events"]
            if any(m in full_spec.get("target_modules", [])
                   for m in module_names)
        ]
        # Re-filter: need to match events by their parent module
        # Since events don't carry module info yet, filter at parse time
        # Re-parse with module filter
        with open(args.doc, encoding="utf-8") as f:
            content = f.read()

        md_parser = MarkdownDocParser()
        raw_modules = md_parser._extract_raw_modules(content)
        filtered_modules = [
            m for m in raw_modules
            if m["title"] in module_names
        ]

        all_events = []
        for mod in filtered_modules:
            events = md_parser._extract_action_names(
                mod["raw_section"], mod["spm"], mod["title"]
            )
            fields = md_parser._extract_fields(mod["raw_section"])
            for event in events:
                event["fields"] = md_parser._match_fields_to_event(
                    fields, event["action_name"]
                )
                all_events.append(event)

        by_category = {}
        for ev in all_events:
            cat = ev.get("category", "other")
            by_category[cat] = by_category.get(cat, 0) + 1

        full_spec["events"] = all_events
        full_spec["target_modules"] = list(module_names)
        full_spec["summary"] = {
            "total_events": len(all_events),
            "by_category": by_category,
        }

    # Print operation guide
    if args.guide:
        print_operation_guide(full_spec)

    # Output
    output_json = json.dumps(full_spec, ensure_ascii=False, indent=2)

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(output_json + "\n", encoding="utf-8")
        print(f"Spec written to: {args.output}", file=sys.stderr)
    else:
        print(output_json)

    # Compatible output for compare_tracking.py
    if args.compat_output:
        compat = generate_compat_output(full_spec)
        compat_path = Path(args.compat_output)
        compat_path.parent.mkdir(parents=True, exist_ok=True)
        compat_path.write_text(
            json.dumps(compat, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"Compat output written to: {args.compat_output}", file=sys.stderr)


if __name__ == "__main__":
    main()
