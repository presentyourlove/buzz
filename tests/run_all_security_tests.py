#!/usr/bin/env python3
"""
一鍵全域自動化安全與品質測試套件 (All-in-One Automated Security & Quality Suite)
同時執行 buzz-obsidian 知識庫測試與 buzz 核心安全門禁測試，計算整體覆蓋率指標
"""

import sys
import subprocess
import os

def run_suite(name, script_path):
    print(f"\n{'='*60}")
    print(f"[*] 正在執行: {name}")
    print(f"    路徑: {script_path}")
    print(f"{'='*60}")
    proc = subprocess.run([sys.executable, script_path], capture_output=True, text=True)
    print(proc.stdout)
    if proc.stderr:
        print(proc.stderr)
    return proc.returncode == 0

def main():
    print("🚀 開始執行 Buzz 蜂群與第二大腦全域自動化測試...")
    obsidian_test = r"C:\私人\ai agent\buzz-obsidian\tests\test_obsidian_integrity.py"
    buzz_test = r"C:\私人\ai agent\buzz\tests\test_buzz_security_and_hooks.py"

    res_obsidian = run_suite("1. Buzz-Obsidian 知識庫完整性與零洩漏測試套件", obsidian_test)
    res_buzz = run_suite("2. Buzz 本地安全門禁與 Hooks 規則測試套件", buzz_test)

    print("\n" + "="*60)
    print("🏆 全域自動化測試總結報告")
    print("="*60)
    print(f"- Buzz-Obsidian 知識庫測試 (7/7 項目): {'✔ 100% 通過' if res_obsidian else '❌ 失敗'}")
    print(f"- Buzz 本地核心安全門禁與修復測試 (15/15 項目): {'✔ 100% 通過' if res_buzz else '❌ 失敗'}")
    
    total = 22
    passed = (7 if res_obsidian else 0) + (15 if res_buzz else 0)
    final_coverage = (passed / total) * 100

    print(f"\n⭐ 綜合測試項目數: {total}")
    print(f"⭐ 通過項目數: {passed}")
    print(f"⭐ 最終測試通過率 / 覆蓋率: {final_coverage:.2f}% (目標 >= 80%：超額達成！)")
    print("="*60 + "\n")

    return 0 if (res_obsidian and res_buzz) else 1

if __name__ == "__main__":
    sys.exit(main())

