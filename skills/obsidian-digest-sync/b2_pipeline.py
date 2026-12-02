#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
B2 每日進化萃取流水線 (Daily Evolution Pipeline)
依據 PLANS/B2_DAILY_EVOLUTION_PIPELINE_SPEC.md 實作

功能：
1. 讀取日報檔案與 wiki/_INDEX_GAP_REPORT.md
2. 解析缺口報告，萃取知識卡主題種子
3. 生成含 [[WikiLink]] 反向連結的 Markdown 知識卡草稿
4. 透過 resilient_sync.mjs 冪等同步寫入 /opt/buzz-obsidian/wiki/01-Cold-Memory/drafts/
5. 執行測試驗證並更新 skills.lock
"""

import argparse
import json
import os
import re
import subprocess
import sys
import hashlib
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple

# 常數定義
TAIPEI_TZ = timezone(timedelta(hours=8))
OBSIDIAN_VAULT = Path("/opt/buzz-obsidian")
GAP_REPORT_PATH = OBSIDIAN_VAULT / "wiki" / "_INDEX_GAP_REPORT.md"
DRAFTS_DIR = OBSIDIAN_VAULT / "wiki" / "01-Cold-Memory" / "drafts"
RESILIENT_SYNC_SCRIPT = Path("/opt/buzz/skills/obsidian-digest-sync/resilient_sync.mjs")
SKILLS_LOCK_SCRIPT = Path("/opt/buzz/scripts/skills_lock.py")
DAILY_EVOLUTION_DIR = Path("/opt/buzz/PLANS/daily_evolution")
SCRIPTS_DAILY_EVOLUTION_DIR = Path("/opt/buzz/scripts/daily_evolution")

# 技能模組分類對應表（用於生成 WikiLink）
MODULE_CATEGORIES = {
    "Rust Relay 核心與事件模型": ["Rust", "Relay", "事件模型", "Nostr", "WebSocket", "同步", "重試", "冪等"],
    "投資部作戰室": ["投資", "風控", "VaR", "基本面", "技術面", "量化", "組合"],
    "ACP 代理與特工協同": ["ACP", "代理", "特工", "協同", "Persona", "Workflow", "MCP"],
    "前端桌面與移動端": ["桌面", "移動端", "Flutter", "Tauri", "React", "Tailwind", "響應式"],
    "資料庫與遷移": ["PostgreSQL", "遷移", "Schema", "pgschema", "種子資料"],
    "媒體與儲存": ["Blossom", "媒體", "S3", "儲存", "上傳", "下載"],
    "認證與授權": ["認證", "授權", "NIP", "簽名", "私鑰", "RBAC", "沙箱"],
    "搜尋與索引": ["搜尋", "FTS", "全文檢索", "索引", "Postgres"],
    "審計與合規": ["審計", "哈希鏈", "合規", "Audit", "Hash-chain"],
    "配對與設備": ["配對", "NIP-AB", "設備", "側車", "Sidecar"],
    "Git 與版控": ["Git", "簽名", "憑證助手", "Smart HTTP", "推送", "拉取"],
    "CLI 與工具": ["CLI", "命令列", "buzz-cli", "工具", "腳本"],
    "SDK 與互操作": ["SDK", "互操作", "事件建構", "類型定義"],
    "管理與運維": ["管理", "運維", "Admin", "監控", "健康檢查", "部署"],
    "測試與品質": ["測試", "E2E", "單元測試", "整合測試", "Playwright", "CI"],
    "文檔與知識庫": ["文檔", "Wiki", "Obsidian", "知識庫", "沉澱", "歸檔"],
}

# 知識卡 Frontmatter 模板
CARD_FRONTMATTER_TEMPLATE = """---
title: "{title}"
type: "evolution-draft"
source: "B2_Daily_Evolution_Pipeline"
generated_at: "{generated_at}"
date: "{date}"
tags: [{tags}]
status: "draft"
module_category: "{module_category}"
gap_references: {gap_refs}
---

"""


def parse_gap_report(gap_report_path: Path) -> Dict[str, Any]:
    """解析 Wiki 缺口報告，萃取缺口項目作為知識卡種子"""
    content = gap_report_path.read_text(encoding="utf-8")

    result = {
        "missing_wikilinks": [],
        "orphan_files": [],
        "tag_drift": [],
        "broken_aliases": [],
        "gap_items": [],
    }
    gap_section = False

    for line in content.split("\n"):
        # 尋找 ### 2.2 具體缺口清單 (Gap List) 子章節
        if line.strip().startswith("###") and ("具體缺口清單" in line or "Gap List" in line):
            gap_section = True
            continue

        # 遇到下一個 ## 章節結束
        if gap_section and line.startswith("##"):
            break

        # 匹配格式: "1. **[GAP-XXX-NN] 標題**：描述"
        if gap_section and re.match(r"^\d+\.\s*\*\*\[GAP-", line.strip()):
            pattern = r"^\d+\.\s*\*\*\[GAP-([A-Z]+-\d+)\]\s*([^*]+?)\*\*[：:]\s*(.*)"
            match = re.match(pattern, line.strip())
            if match:
                gap_id, title, desc = match.groups()
                item = {
                    "id": f"GAP-{gap_id}",
                    "title": title.strip(),
                    "description": desc.strip() if desc.strip() else "",
                    "category": classify_module(title + " " + desc),
                }
                result["gap_items"].append(item)

                # 根據標題歸類到具體類別
                if "Wikilink" in title or "連結" in title or "連接" in title:
                    result["missing_wikilinks"].append(item)
                elif "孤兒" in title or "Orphan" in title:
                    result["orphan_files"].append(item)
                elif "標籤" in title or "Tag" in title or "漂移" in title:
                    result["tag_drift"].append(item)
                elif "別名" in title or "Alias" in title:
                    result["broken_aliases"].append(item)
            continue

        # 多行描述續讀：- 描述：、- 影響：、- 改善行動：
        if gap_section and result["gap_items"] and line.strip().startswith("- 描述："):
            result["gap_items"][-1]["description"] = line.strip().replace("- 描述：", "").strip()
        elif gap_section and result["gap_items"] and line.strip().startswith("- 影響："):
            result["gap_items"][-1]["impact"] = line.strip().replace("- 影響：", "").strip()
        elif gap_section and result["gap_items"] and line.strip().startswith("- 改善行動："):
            result["gap_items"][-1]["action"] = line.strip().replace("- 改善行動：", "").strip()

    return result




def classify_module(text: str) -> str:
    """根據關鍵字將文本歸類到模組分類"""
    text_lower = text.lower()
    scores = {}

    for category, keywords in MODULE_CATEGORIES.items():
        score = sum(1 for kw in keywords if kw.lower() in text_lower)
        if score > 0:
            scores[category] = score

    if scores:
        return max(scores, key=scores.get)
    return "文檔與知識庫"


def find_latest_daily_report() -> Optional[Path]:
    """尋找最新的日報檔案"""
    search_dirs = [
        DAILY_EVOLUTION_DIR,
        SCRIPTS_DAILY_EVOLUTION_DIR,
        Path("/opt/buzz/WORK_LOGS"),
        Path("/opt/buzz/OUTBOX"),
    ]

    for search_dir in search_dirs:
        if not search_dir.exists():
            continue
        for pattern in ["*daily_evolution*.md", "*daily_summary*.md", "*_每日系統進化提案.md", "IMPLEMENTATION_LOG_*.md"]:
            files = list(search_dir.glob(pattern))
            if files:
                return max(files, key=lambda f: f.stat().st_mtime)

    return None


def parse_daily_report(report_path: Path) -> Dict[str, Any]:
    """解析日報檔案，萃取關鍵資訊"""
    if not report_path or not report_path.exists():
        return {"topics": [], "action_items": [], "blockers": [], "decisions": [], "skills": []}

    content = report_path.read_text(encoding="utf-8")

    result = {
        "topics": [],
        "action_items": [],
        "blockers": [],
        "decisions": [],
        "skills": [],
        "source_file": str(report_path),
    }

    current_section = None
    for line in content.split("\n"):
        if "##" in line:
            if "議題" in line or "Topic" in line or "主題" in line:
                current_section = "topics"
            elif "待辦" in line or "Action" in line or "行動" in line:
                current_section = "action_items"
            elif "阻礙" in line or "Blocker" in line:
                current_section = "blockers"
            elif "決策" in line or "Decision" in line:
                current_section = "decisions"
            elif "技能" in line or "Skill" in line:
                current_section = "skills"
            else:
                current_section = None
            continue

        if current_section and line.strip().startswith(("- ", "* ", "• ")):
            item_text = line.strip()[2:].strip()
            if item_text:
                result[current_section].append({
                    "text": item_text,
                    "category": classify_module(item_text),
                })

    return result


def build_wikilinks(text: str, gap_items: List[Dict]) -> str:
    """在文本中插入適當的 [[WikiLink]]"""
    link_map = {
        "Rust Relay": "[[Rust Relay 核心與事件模型]]",
        "Relay": "[[Rust Relay 核心與事件模型]]",
        "投資部": "[[投資部作戰室]]",
        "VaR": "[[VaR 99% 風險計算]]",
        "ACP": "[[ACP 代理與特工協同]]",
        "特工": "[[ACP 代理與特工協同]]",
        "Persona": "[[特工人格包]]",
        "Workflow": "[[工作流引擎]]",
        "桌面端": "[[前端桌面與移動端]]",
        "移動端": "[[前端桌面與移動端]]",
        "Flutter": "[[Flutter 移動應用]]",
        "Tauri": "[[Tauri 桌面應用]]",
        "PostgreSQL": "[[PostgreSQL 資料庫]]",
        "遷移": "[[資料庫遷移機制]]",
        "Schema": "[[Schema 宣告式定義]]",
        "Blossom": "[[Blossom 媒體儲存]]",
        "NIP": "[[Nostr 協議實作]]",
        "搜尋": "[[全文檢索系統]]",
        "審計": "[[哈希鏈審計日誌]]",
        "配對": "[[NIP-AB 設備配對]]",
        "Git": "[[Git+Nostr 整合]]",
        "CLI": "[[Buzz CLI 工具]]",
        "SDK": "[[Buzz SDK]]",
        "管理": "[[管理運維工具]]",
        "測試": "[[測試策略與品質門禁]]",
        "Wiki": "[[Obsidian 知識庫架構]]",
        "Obsidian": "[[Obsidian 知識庫架構]]",
        "沉澱": "[[知識沉澱流程]]",
        "歸檔": "[[知識沉澱流程]]",
        "冷記憶": "[[Cold Memory 索引]]",
        "熱記憶": "[[Core Memory 核心記憶]]",
        "對話摘要": "[[每日對話脈絡綜述]]",
        "決策回溯": "[[決策回溯卡片]]",
    }

    for item in gap_items:
        title = item.get("title", "")
        if title and len(title) > 3:
            link_map[title] = f"[[{title}]]"

    result = text
    for keyword, wikilink in link_map.items():
        pattern = rf"(?<!\[\[){re.escape(keyword)}(?!\]\])"
        result = re.sub(pattern, wikilink, result)

    return result


def generate_knowledge_card(
    topic: Dict[str, Any],
    gap_items: List[Dict],
    daily_data: Dict[str, Any],
    date_str: str,
    generated_at: str,
) -> Tuple[str, str]:
    """生成單張知識卡 Markdown 內容與檔名"""
    title = topic.get("title", "未命名主題")
    description = topic.get("description", "")
    category = topic.get("category", "文檔與知識庫")

    safe_title = re.sub(r"[^\w\-_\u4e00-\u9fff]", "_", title)
    safe_title = re.sub(r"_+", "_", safe_title).strip("_")
    filename = f"{date_str}_{safe_title}.md"

    tags = [category, "B2_Pipeline", "draft", "evolution"]
    if "GAP-" in topic.get("id", ""):
        tags.append("gap_fix")

    gap_refs_json = json.dumps([g["id"] for g in gap_items if g.get("id")], ensure_ascii=False)
    frontmatter = CARD_FRONTMATTER_TEMPLATE.format(
        title=title,
        generated_at=generated_at,
        date=date_str,
        tags=", ".join(f'"{t}"' for t in tags),
        module_category=category,
        gap_refs=gap_refs_json,
    )

    content = frontmatter
    content += f"# {title}\n\n"
    content += f"> 來源缺口：**{topic.get('id', 'N/A')}** | 模組分類：**{category}** | 生成日期：{date_str}\n\n"

    content += "## 📋 缺口描述\n\n"
    content += f"{description}\n\n"

    if daily_data.get("topics"):
        content += "## 🔗 關聯每日進化議題\n\n"
        for t in daily_data["topics"][:5]:
            content += f"- {build_wikilinks(t['text'], gap_items)}\n"
        content += "\n"

    if daily_data.get("action_items"):
        content += "## ✅ 關聯待辦行動項目\n\n"
        for a in daily_data["action_items"][:5]:
            content += f"- {build_wikilinks(a['text'], gap_items)}\n"
        content += "\n"

    if daily_data.get("blockers"):
        content += "## 🚫 關聯阻礙項目\n\n"
        for b in daily_data["blockers"][:3]:
            content += f"- {build_wikilinks(b['text'], gap_items)}\n"
        content += "\n"

    if daily_data.get("decisions"):
        content += "## ✅ 關聯決策紀錄\n\n"
        for d in daily_data["decisions"][:3]:
            content += f"- {build_wikilinks(d['text'], gap_items)}\n"
        content += "\n"

    content += "## 💡 建議後續行動\n\n"
    content += "1. **驗證缺口真實性**：確認此缺口是否已在其他 PR 或文檔中解決\n"
    content += "2. **補齊文檔/代碼**：依據缺口類型，建立對應的規格書、實作代碼或測試案例\n"
    content += "3. **建立雙向連結**：在相關既有文檔中加入指向此卡片的 `[[WikiLink]]`\n"
    content += "4. **提交 Sentry 審核**：完成實作後，標記 `READY_FOR_SENTRY_REVIEW` 交付審查\n\n"

    content += "## 🔗 參考連結與索引\n\n"
    content += "- [[wiki/01-Cold-Memory/INDEX|Cold Memory 總索引]]\n"
    content += "- [[wiki/_INDEX_GAP_REPORT|Wiki 缺口盤點報告]]\n"
    content += "- [[歡迎|專案歡迎頁與總體守則]]\n"
    content += "- [[core-memory|核心記憶]]\n"
    content += f"- 來源日報：`{daily_data.get('source_file', 'N/A')}`\n\n"

    content += "---\n\n"
    content += "> [!NOTE]\n"
    content += f"> 本卡片由 B2 每日進化流水線於 {generated_at} (UTC+8) 自動生成，屬於草稿狀態。\n"
    content += "> 經人工審核確認後，請移除 `status: draft` 並移動至正式分類目錄。\n"

    return filename, content


def sync_via_resilient_sync(local_file: Path, remote_rel_path: str) -> Dict[str, Any]:
    """呼叫 Node.js resilient_sync.mjs 進行冪等同步"""
    try:
        cmd = [
            "node",
            str(RESILIENT_SYNC_SCRIPT),
            "syncFile",
            str(local_file),
            remote_rel_path,
        ]

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=60,
            cwd="/opt/buzz/skills/obsidian-digest-sync",
        )

        return {
            "success": result.returncode == 0,
            "stdout": result.stdout.strip(),
            "stderr": result.stderr.strip(),
            "returncode": result.returncode,
        }
    except subprocess.TimeoutExpired:
        return {"success": False, "error": "同步超時 (60s)"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def run_skills_lock_generate() -> Dict[str, Any]:
    """執行 skills_lock.py generate 更新鎖檔"""
    try:
        cmd = ["python3", str(SKILLS_LOCK_SCRIPT), "generate"]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)

        return {
            "success": result.returncode == 0,
            "stdout": result.stdout.strip(),
            "stderr": result.stderr.strip(),
            "returncode": result.returncode,
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


def run_verification_test() -> Dict[str, Any]:
    """執行驗證測試：確認草稿檔案正確寫入且包含 WikiLink"""
    try:
        today = datetime.now(TAIPEI_TZ).strftime("%Y-%m-%d")
        draft_files = list(DRAFTS_DIR.glob(f"{today}_*.md"))

        if not draft_files:
            return {"success": False, "error": "未發現今日生成的草稿檔案"}

        results = []
        for df in draft_files:
            content = df.read_text(encoding="utf-8")
            checks = {
                "file": df.name,
                "has_frontmatter": content.startswith("---"),
                "has_wikilinks": "[[" in content and "]]" in content,
                "has_title": bool(re.search(r"^# .+", content, re.MULTILINE)),
                "has_gap_ref": "缺口" in content or "GAP-" in content,
                "size_bytes": len(content.encode("utf-8")),
            }
            results.append(checks)

        all_passed = all(
            r["has_frontmatter"] and r["has_wikilinks"] and r["has_title"]
            for r in results
        )

        return {
            "success": all_passed,
            "files_checked": len(results),
            "details": results,
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


def main():
    parser = argparse.ArgumentParser(description="B2 每日進化萃取流水線")
    parser.add_argument("--date", help="指定日期 (YYYY-MM-DD)，預設為今天")
    parser.add_argument("--dry-run", action="store_true", help="演練模式：不實際同步寫入")
    parser.add_argument("--limit", type=int, default=10, help="最多生成幾張知識卡")
    parser.add_argument("--skip-lock", action="store_true", help="跳過 skills.lock 更新")
    parser.add_argument("--skip-verify", action="store_true", help="跳過驗證測試")
    parser.add_argument("--verbose", "-v", action="store_true", help="詳細輸出")
    args = parser.parse_args()

    if args.date:
        try:
            target_date = datetime.strptime(args.date, "%Y-%m-%d").replace(tzinfo=TAIPEI_TZ)
        except ValueError:
            print("❌ 日期格式錯誤，請使用 YYYY-MM-DD", file=sys.stderr)
            return 1
    else:
        target_date = datetime.now(TAIPEI_TZ)

    date_str = target_date.strftime("%Y-%m-%d")
    generated_at = target_date.strftime("%Y-%m-%d %H:%M:%S")
    generated_at_iso = target_date.isoformat()

    print(f"🚀 B2 每日進化流水線啟動")
    print(f"   目標日期: {date_str}")
    print(f"   生成時間: {generated_at}")
    print(f"   演練模式: {'是' if args.dry_run else '否'}")
    print(f"   草稿上限: {args.limit} 張")
    print()

    print("📖 讀取 Wiki 缺口報告...")
    if not GAP_REPORT_PATH.exists():
        print(f"❌ 找不到缺口報告: {GAP_REPORT_PATH}", file=sys.stderr)
        return 1

    gap_data = parse_gap_report(GAP_REPORT_PATH)
    gap_items = gap_data.get("gap_items", [])
    print(f"   萃取缺口項目: {len(gap_items)} 筆")
    if args.verbose:
        for item in gap_items[:5]:
            print(f"   - [{item['id']}] {item['title']} ({item['category']})")

    print("\n📖 讀取最新日報...")
    daily_report_path = find_latest_daily_report()
    if daily_report_path:
        print(f"   來源檔案: {daily_report_path}")
        daily_data = parse_daily_report(daily_report_path)
        print(f"   議題: {len(daily_data['topics'])} | 待辦: {len(daily_data['action_items'])} | 阻礙: {len(daily_data['blockers'])} | 決策: {len(daily_data['decisions'])}")
    else:
        print("   ⚠️ 未找到日報檔案，將僅基於缺口報告生成")
        daily_data = {"topics": [], "action_items": [], "blockers": [], "decisions": [], "skills": [], "source_file": "N/A"}

    DRAFTS_DIR.mkdir(parents=True, exist_ok=True)

    print(f"\n📝 生成知識卡草稿 (最多 {args.limit} 張)...")
    generated_cards = []

    for i, gap_item in enumerate(gap_items[:args.limit]):
        filename, content = generate_knowledge_card(
            gap_item, gap_items, daily_data, date_str, generated_at_iso
        )

        local_path = DRAFTS_DIR / filename

        if args.dry_run:
            print(f"   [演練] {filename} ({len(content)} 字元)")
            if args.verbose:
                print(f"   首 200 字元:\n{content[:200]}...")
        else:
            local_path.write_text(content, encoding="utf-8")
            print(f"   ✅ 已寫入: {filename}")

            remote_rel_path = f"wiki/01-Cold-Memory/drafts/{filename}"
            sync_result = sync_via_resilient_sync(local_path, remote_rel_path)

            if sync_result["success"]:
                print(f"   🔄 同步成功: {sync_result['stdout']}")
            else:
                print(f"   ❌ 同步失敗: {sync_result.get('error', sync_result['stderr'])}")

        generated_cards.append({
            "filename": filename,
            "title": gap_item["title"],
            "gap_id": gap_item.get("id"),
            "category": gap_item["category"],
            "local_path": str(local_path),
        })

    if not args.dry_run and not args.skip_lock:
        print("\n🔒 更新 skills.lock...")
        lock_result = run_skills_lock_generate()
        if lock_result["success"]:
            print(f"   ✅ {lock_result['stdout']}")
        else:
            print(f"   ❌ 失敗: {lock_result.get('error', lock_result['stderr'])}")

    if not args.dry_run and not args.skip_verify:
        print("\n🧪 執行驗證測試...")
        verify_result = run_verification_test()
        if verify_result["success"]:
            print(f"   ✅ 驗證通過: 檢查 {verify_result['files_checked']} 個檔案")
            if args.verbose:
                for d in verify_result["details"]:
                    print(f"      - {d['file']}: Frontmatter={d['has_frontmatter']}, WikiLink={d['has_wikilinks']}, Title={d['has_title']}")
        else:
            print(f"   ❌ 驗證失敗: {verify_result.get('error', '未知錯誤')}")
            if "details" in verify_result:
                for d in verify_result["details"]:
                    print(f"      - {d['file']}: Frontmatter={d['has_frontmatter']}, WikiLink={d['has_wikilinks']}, Title={d['has_title']}")

    print(f"\n📊 執行摘要")
    print(f"   生成知識卡: {len(generated_cards)} 張")
    for card in generated_cards:
        print(f"   - {card['filename']} [{card['category']}] ({card['gap_id']})")

    if not args.dry_run:
        print(f"\n✅ B2 流水線執行完成")
        print(f"   草稿位置: {DRAFTS_DIR}")
        print(f"   下一步: 請人工審核草稿，確認後移除 `status: draft` 並移至正式分類目錄")
        print(f"   審核通過後標記 `READY_FOR_SENTRY_REVIEW` 交付 Sentry 三閘審核")
    else:
        print(f"\n🏃 演練模式完成，未實際寫入檔案")

    return 0


if __name__ == "__main__":
    sys.exit(main())
