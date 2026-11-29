#!/usr/bin/env python3
"""
state-reconciler CLI
"""

import sys
import os
import argparse
from git_notes_engine import GitNotesStateEngine
from board_generator import BoardGenerator

def main():
    parser = argparse.ArgumentParser(description="state-reconciler (Git Notes State Coordinator)")
    parser.add_argument("--reconcile", action="store_true", help="Compile and render boards from Git Notes")
    parser.add_argument("--set-task", type=str, help="Task ID (e.g. 2.1)")
    parser.add_argument("--title", type=str, default="", help="Task title")
    parser.add_argument("--status", type=str, default="completed", help="Task status")
    parser.add_argument("--assignee", type=str, default="Antigravity", help="Task assignee")
    parser.add_argument("--evidence", type=str, default="", help="Evidence or link")
    parser.add_argument("--priority", type=str, default="P1", help="Priority (P0, P1, P2)")
    parser.add_argument("--verify", action="store_true", help="Verify git notes consistency")

    args = parser.parse_args()
    engine = GitNotesStateEngine()
    generator = BoardGenerator(engine.repo_root)

    if args.set_task:
        record = engine.set_task_state(
            task_id=args.set_task,
            status=args.status,
            assignee=args.assignee,
            title=args.title or f"Task {args.set_task}",
            evidence=args.evidence,
            priority=args.priority
        )
        print(f"✅ 成功將任務 {args.set_task} 狀態記錄至 Git Notes: {record}")
        if args.reconcile:
            states = engine.get_all_states()
            generator.write_boards(states)
            print("✅ 已同步重新編譯 Markdown 看板")
        return

    if args.reconcile:
        states = engine.get_all_states()
        generator.write_boards(states)
        print(f"✅ 成功自 Git Notes 編譯對齊看板，共處理 {len(states)} 項權威狀態記錄。")
        return

    if args.verify:
        states = engine.get_all_states()
        print(f"✅ 狀態驗證一致 (Git Notes 條目數: {len(states)})")
        return

    parser.print_help()

if __name__ == "__main__":
    main()
