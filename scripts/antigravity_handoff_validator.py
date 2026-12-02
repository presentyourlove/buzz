#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
A7: Antigravity 移交協議標準化驗證器 (scripts/antigravity_handoff_validator.py)

用途：
1. 解析並驗證標準 `antigravity_handoff` 移交區塊是否具備五大必填欄位：
   [MODULE], [MVP_TARGET], [INPUT_SPEC], [OUTPUT_SPEC], [ACCEPTANCE]。
2. 支援行內格式 (`[FIELD]: value` / `[FIELD] value`) 與 Markdown 標題格式 (`## [FIELD]`)。
3. 提供 `--self-test` 內建單元測試。
"""

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

REQUIRED_FIELDS: tuple[str, ...] = (
    "MODULE",
    "MVP_TARGET",
    "INPUT_SPEC",
    "OUTPUT_SPEC",
    "ACCEPTANCE",
)

PLACEHOLDER_VALUES: frozenset[str] = frozenset({"tbd", "todo", "n/a", "none", "..."})

FENCED_BLOCK_PATTERN = re.compile(
    r"```antigravity_handoff\s*\n(.*?)```",
    re.DOTALL | re.IGNORECASE,
)
INLINE_FIELD_PATTERN = re.compile(
    r"^\s*(?:#{1,6}\s*)?\[([A-Z0-9_]+)\]\s*:?\s*(.*)$"
)


@dataclass
class HandoffBlock:
    """解析後的標準 Antigravity 移交區塊結構。"""

    fields: dict[str, str] = field(default_factory=dict)
    raw_block: str = ""


@dataclass
class ValidationResult:
    """移交區塊驗證結果。"""

    valid: bool
    error_code: Optional[str] = None
    missing_fields: list[str] = field(default_factory=list)
    empty_fields: list[str] = field(default_factory=list)
    parsed_fields: dict[str, str] = field(default_factory=dict)
    message: str = ""


def extract_handoff_body(text: str) -> str:
    """優先擷取 fenced ```antigravity_handoff 區塊內容，否則回傳原文。"""
    match = FENCED_BLOCK_PATTERN.search(text or "")
    if match:
        return match.group(1)
    return text or ""


def parse_handoff_block(text: str) -> HandoffBlock:
    """從輸入文本解析所有 `[FIELD]` 鍵值對（支援多行內容累積）。"""
    body = extract_handoff_body(text)
    parsed: dict[str, list[str]] = {}
    current_key: Optional[str] = None

    for line in body.splitlines():
        field_match = INLINE_FIELD_PATTERN.match(line)
        if field_match:
            key = field_match.group(1).strip().upper()
            val = field_match.group(2).strip()
            current_key = key
            parsed.setdefault(key, [])
            if val:
                parsed[key].append(val)
        elif current_key is not None:
            stripped = line.strip()
            if stripped and stripped != "---":
                parsed[current_key].append(line.rstrip())

    merged = {k: "\n".join(v).strip() for k, v in parsed.items()}
    return HandoffBlock(fields=merged, raw_block=body)


def validate_handoff_block(text: str) -> ValidationResult:
    """驗證輸入文本是否符合 Antigravity 五大必填欄位移交規範。"""
    if not text or not text.strip():
        return ValidationResult(
            valid=False,
            error_code="HANDOFF_EMPTY_INPUT",
            missing_fields=list(REQUIRED_FIELDS),
            message="移交文本為空",
        )

    block = parse_handoff_block(text)
    missing = [f for f in REQUIRED_FIELDS if f not in block.fields]
    empty = [
        f
        for f in REQUIRED_FIELDS
        if f in block.fields
        and (
            not block.fields[f].strip()
            or block.fields[f].strip().lower() in PLACEHOLDER_VALUES
        )
    ]

    if missing:
        return ValidationResult(
            valid=False,
            error_code="HANDOFF_MISSING_FIELD",
            missing_fields=missing,
            empty_fields=empty,
            parsed_fields=block.fields,
            message=f"缺少必填欄位: {', '.join(missing)}",
        )

    if empty:
        return ValidationResult(
            valid=False,
            error_code="HANDOFF_EMPTY_VALUE",
            missing_fields=[],
            empty_fields=empty,
            parsed_fields=block.fields,
            message=f"欄位內容不得為空或佔位符: {', '.join(empty)}",
        )

    return ValidationResult(
        valid=True,
        error_code=None,
        missing_fields=[],
        empty_fields=[],
        parsed_fields=block.fields,
        message="Antigravity 移交區塊規格驗證通過 (5/5 欄位完整)",
    )


def run_self_tests() -> bool:
    """執行內建單元測試，驗證各種合法與非法移交格式。"""
    valid_sample = """
```antigravity_handoff
[MODULE]: crates/buzz-agent/src/semantic_router.rs
[MVP_TARGET]: 統一 Nostr 事件與外部內容語義路由，支援 NIP-ER kind:30300
[INPUT_SPEC]: RouterInput { NostrEvent | ExternalContent }
[OUTPUT_SPEC]: RouteDecision { target_channels, trigger_skills, confidence }
[ACCEPTANCE]: cargo test -p buzz-agent --lib semantic_router 全數通過
```
"""
    res_ok = validate_handoff_block(valid_sample)
    assert res_ok.valid, f"合法範本應該通過，卻失敗: {res_ok}"
    assert len(res_ok.parsed_fields) == 5

    # Markdown 標題多行形式也應能被正確解析
    heading_sample = """
## [MODULE]
compliance_sentinel
## [MVP_TARGET]
自動化合規審計
## [INPUT_SPEC]
{"agent_output": "text"}
## [OUTPUT_SPEC]
{"compliant": true}
## [ACCEPTANCE]
單元測試全通過
"""
    res_heading = validate_handoff_block(heading_sample)
    assert res_heading.valid, f"Markdown 標題形式應通過: {res_heading}"

    # 缺漏 ACCEPTANCE 應報 HANDOFF_MISSING_FIELD
    missing_sample = """
[MODULE]: test_mod
[MVP_TARGET]: target
[INPUT_SPEC]: in
[OUTPUT_SPEC]: out
"""
    res_missing = validate_handoff_block(missing_sample)
    assert not res_missing.valid
    assert res_missing.error_code == "HANDOFF_MISSING_FIELD"
    assert res_missing.missing_fields == ["ACCEPTANCE"]

    # 佔位符 TBD 應報 HANDOFF_EMPTY_VALUE
    tbd_sample = """
[MODULE]: test_mod
[MVP_TARGET]: TBD
[INPUT_SPEC]: in
[OUTPUT_SPEC]: out
[ACCEPTANCE]: pass
"""
    res_tbd = validate_handoff_block(tbd_sample)
    assert not res_tbd.valid
    assert res_tbd.error_code == "HANDOFF_EMPTY_VALUE"
    assert res_tbd.empty_fields == ["MVP_TARGET"]

    print("✅ [A7] Antigravity 移交協議驗證器 4/4 自測項目全部通過！")
    return True


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Antigravity 移交協議標準驗證器")
    parser.add_argument("--file", type=Path, help="待驗證的移交規格檔案路徑")
    parser.add_argument("--self-test", action="store_true", help="執行內建單元測試")
    parser.add_argument("--json", action="store_true", help="以 JSON 格式輸出結果")
    args = parser.parse_args(argv)

    if args.self_test:
        return 0 if run_self_tests() else 1

    if args.file:
        text = args.file.read_text(encoding="utf-8")
    else:
        text = sys.stdin.read()

    result = validate_handoff_block(text)
    if args.json:
        print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    else:
        print(result.message)
    return 0 if result.valid else 1


if __name__ == "__main__":
    sys.exit(main())
