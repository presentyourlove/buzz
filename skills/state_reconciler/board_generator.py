"""
Board Generator for State Reconciler
單向編譯引擎：從 Git Notes 狀態自動產生對齊之 Markdown 看板
"""

import os
from typing import Dict, Any

class BoardGenerator:
    def __init__(self, repo_root: str):
        self.repo_root = repo_root

    def render_todo_list_markdown(self, states: Dict[str, Dict[str, Any]]) -> str:
        """渲染 DAILY_EVOLUTION_TODO_LIST.md"""
        rows = []
        # 按 task_id 排序
        for idx, (tid, item) in enumerate(sorted(states.items(), key=lambda x: str(x[0])), 1):
            status = item.get("status", "⏳ 待啟動")
            if "完成" in status or "complete" in status.lower():
                status_icon = "✅ 完成"
            elif "進行" in status or "progress" in status.lower():
                status_icon = "🔄 進行中"
            elif "阻塞" in status or "block" in status.lower():
                status_icon = "❌ 阻塞"
            else:
                status_icon = "⏳ 待啟動"

            rows.append(
                f"| {idx} | {item.get('task_id', tid)} | {item.get('title', '未命名任務')} | "
                f"{item.get('assignee', '未指派')} | {status_icon} | {item.get('priority', 'P1')} | "
                f"{item.get('evidence', '')} |"
            )

        content = (
            "---\n"
            "title: \"每日進化待辦看板 (由 state-reconciler 自動同步)\"\n"
            "tags: [daily-evolution, todo-board, auto-generated]\n"
            "status: active\n"
            "---\n\n"
            "# 每日進化待辦看板\n\n"
            "> **權威來源**：`refs/buzz/state/*` (Git Notes) ➔ 單向編譯生成，嚴禁手動編輯以防漂移。\n\n"
            "---\n\n"
            "## 📋 任務狀態總覽\n\n"
            "| # | 任務編號 | 任務名稱 | 負責人 | 狀態 | 優先級 | 備註 |\n"
            "|---|----------|----------|--------|------|--------|------|\n"
            + "\n".join(rows) + "\n\n"
            "---\n\n"
            "## 🎯 狀態定義\n"
            "- ✅ 完成：已驗收通過\n"
            "- 🔄 進行中：正在實作或審查\n"
            "- ⏳ 待啟動：尚未開始\n"
        )
        return content

    def write_boards(self, states: Dict[str, Dict[str, Any]]):
        """將編譯產出的內容寫入磁碟看板"""
        content = self.render_todo_list_markdown(states)

        todo_md = os.path.join(self.repo_root, "PLANS", "DAILY_EVOLUTION_TODO_LIST.md")
        todo_bare = os.path.join(self.repo_root, "PLANS", "DAILY_EVOLUTION_TODO_LIST")

        with open(todo_md, "w", encoding="utf-8") as f:
            f.write(content)
        with open(todo_bare, "w", encoding="utf-8") as f:
            f.write(content)
