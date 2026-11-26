#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
B3 任務啟動上下文即時注入器 (scripts/context_injector.py)

用途：
在 GCP 雲端啟動每位特工前，為其 system_prompt 自動組裝：
1. 核心記憶 (core-memory.md / 老闆偏好.md)
2. Wiki 知識庫索引 (wiki/01-Cold-Memory/INDEX.md + wiki/_INDEX_GAP_REPORT.md)
3. 對應角色之驗收模板摘要 (PLANS/_TEMPLATES/ACCEPTANCE_*.md)
4. 繁體中文 / 反引號 / 實體程式碼交付格式約束

無需在 GCP 1GB RAM 重新編譯 Rust，即可於執行期動態注入並回報注入狀態至 /healthz。
"""

import os
from pathlib import Path
from typing import Optional

CONTEXT_INJECTION_MARKER = "# 🎯 任務上下文注入"
MAX_SECTION_CHARS = 1800

ROLE_ACCEPTANCE_MAP = {
    "pollen": ("Engineer", "ACCEPTANCE_ENGINEERING.md"),
    "sentry": ("Reviewer", "ACCEPTANCE_ENGINEERING.md"),
    "honey2": ("Planner", "ACCEPTANCE_PLANNING.md"),
    "honey": ("Planner", "ACCEPTANCE_PLANNING.md"),
    "nectar": ("Analyst", "ACCEPTANCE_RESEARCH.md"),
    "comb": ("Analyst", "ACCEPTANCE_RESEARCH.md"),
    "royal": ("Analyst", "ACCEPTANCE_RESEARCH.md"),
    "wax": ("Archivist", "ACCEPTANCE_TEMPLATE.md"),
    "fizz": ("Coordinator", "ACCEPTANCE_TEMPLATE.md"),
}

ROLE_FORMAT_CONSTRAINTS = {
    "Engineer": "嚴禁只交 Markdown 規格充當完成；所有程式碼任務必須改寫實體 `.py`/`.mjs` 並附實跑測試輸出。",
    "Planner": "MVP 規格限制 30 行以內，明確標註檔案路徑與驗收條件。",
    "Reviewer": "B 類程式碼任務若 git diff 無實質程式碼與測試輸出，一律判定 FAIL，禁止放行給 Wax。",
    "Analyst": "僅使用公開數據，獨立盲測完成後精確 @Royal。",
    "Archivist": "僅於收到 Sentry PASS 或 Royal 報告後執行歸檔，並維護雙向 WikiLink。",
    "Coordinator": "派工僅 @ 第一棒執行人，嚴禁超前點名後續節點。",
}


def _read_truncated(path: Path, limit: int = MAX_SECTION_CHARS) -> str:
    if not path.is_file():
        return ""
    try:
        text = path.read_text(encoding="utf-8", errors="ignore").strip()
    except Exception:
        return ""
    if not text:
        return ""
    if len(text) <= limit:
        return text
    return text[:limit] + "\n...(已截斷)"


def build_context_prefix(
    agent_name: str,
    buzz_root: Path,
    obsidian_root: Path,
    dot_buzz_dir: Optional[Path] = None,
) -> tuple[str, dict]:
    """建構單一特工之上下文注入區塊與載入狀態摘要"""
    role, tpl_name = ROLE_ACCEPTANCE_MAP.get(agent_name.lower(), ("General", "ACCEPTANCE_TEMPLATE.md"))
    home_buzz = dot_buzz_dir or (Path.home() / ".buzz")

    core_candidates = [
        obsidian_root / "wiki" / "00-Core-Memory" / "core-memory.md",
        home_buzz / "core-memory.md",
        buzz_root / "core-memory.md",
    ]
    core_text = ""
    for p in core_candidates:
        core_text = _read_truncated(p)
        if core_text:
            break

    wiki_index = _read_truncated(obsidian_root / "wiki" / "01-Cold-Memory" / "INDEX.md")
    gap_report = _read_truncated(obsidian_root / "wiki" / "_INDEX_GAP_REPORT.md")
    acceptance_tpl = _read_truncated(buzz_root / "PLANS" / "_TEMPLATES" / tpl_name)

    sections = [
        f"{CONTEXT_INJECTION_MARKER} (B3 自動生成・角色: {agent_name} / {role})",
        f"- **全域語言與格式鐵律**：100% 繁體中文；路徑與識別碼須以反引號包裹；禁止裸露角括號；{ROLE_FORMAT_CONSTRAINTS.get(role, '')}".strip(),
    ]
    if core_text:
        sections.append(f"### 🧠 核心記憶摘要\n{core_text}")
    if wiki_index:
        sections.append(f"### 📚 Wiki 冷記憶索引\n{wiki_index}")
    if gap_report:
        sections.append(f"### 🔍 Wiki 缺口報告\n{gap_report}")
    if acceptance_tpl:
        sections.append(f"### ✅ 驗收模板參考 ({tpl_name})\n{acceptance_tpl}")

    meta = {
        "role": role,
        "core_memory_loaded": bool(core_text),
        "wiki_index_loaded": bool(wiki_index),
        "gap_report_loaded": bool(gap_report),
        "acceptance_template": tpl_name if acceptance_tpl else None,
    }
    return "\n\n".join(sections), meta


def inject_system_prompt(
    base_prompt: str,
    agent_name: str,
    buzz_root: Path,
    obsidian_root: Path,
    dot_buzz_dir: Optional[Path] = None,
) -> tuple[str, dict]:
    """將上下文前綴安全合併至特工 system_prompt（具冪等去重保護）"""
    prefix, meta = build_context_prefix(agent_name, buzz_root, obsidian_root, dot_buzz_dir)
    if not base_prompt:
        return prefix, meta
    if CONTEXT_INJECTION_MARKER in base_prompt:
        meta["dedup_skipped"] = True
        return base_prompt, meta
    return f"{base_prompt.rstrip()}\n\n---\n\n{prefix}", meta
