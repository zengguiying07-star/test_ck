# CH 字段落库诊断手册

当 CH 对账出现 `missing_in_ch` 时，使用本手册解读 `reports/ch_field_diagnosis.json`。

## 数据流

```
validate_clickhouse.py
  → validation_report.json（含 ch_probe）
  → lib/ch_field_diagnosis.py + lib/ch_schema.py
  → ch_field_diagnosis.json
  → ch_diff_by_kind.json（字段级 hint）
  → Markdown / HTML 报告
```

## ch_probe 结构

每条有差异的事件可附带轻量探针（不存整行 CK 数据）：

```json
{
  "extra_top_keys": ["spm", "action_name", "sharechannel"],
  "nested_paths": ["biz.share_channel"],
  "non_empty_columns": ["spm", "traceid", "uid"]
}
```

## 诊断字段说明

| 字段 | 含义 |
|------|------|
| `schema.in_column` | 该字段是否为 CK 独立列 |
| `schema.expected_storage` | `column` 或 `extra` |
| `row_probe.nested_paths_found` | extra 中可能对应的嵌套路径 |
| `row_probe.similar_keys` | extra 顶层相似键（别名候选） |
| `sample_stats.matched_rows` | 参与采样的匹配行数 |
| `sample_stats.rows_with_field_in_extra` | extra 中含该字段的行数 |
| `hint` | 一句话排查提示 |
| `suggested_action` | 机器可读归因码 |

## 典型场景

### 1. ETL 未落库（check_etl_extra_drop）

- 表结构无独立列
- 所有匹配行 extra 均无该键
- **动作**：联系数据平台确认 ETL 是否丢弃该业务字段

### 2. 嵌套路径不一致（fix_nested_path_or_flatten）

- 抓包为顶层 `share_channel`
- extra 仅有 `biz.share_channel`
- **动作**：统一展平规则，或在对比侧做路径映射

### 3. 字段别名（check_field_alias）

- extra 有 `shareChannel`，抓包为 `share_channel`
- **动作**：在 ETL 或对比层统一命名

### 4. 列存在但未写入（check_etl_column_mapping）

- `DESCRIBE` 有该列
- 匹配行该列为空
- **动作**：查列级入库映射

## 兜底

诊断后仍确认为预期差异时：

```bash
python3 validate_clickhouse.py --input capture.ndjson \
  --ignore-fields share_channel share_url
```

或在 pipeline 中通过环境/脚本传参扩展 ignore 列表。
