#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
A2 Git 雙軌提交守門員 (git_dual_track_guard.py)

功能：
1. validate_commit_message：檢查提交訊息是否符合 Conventional Commits 規範。
2. scan_diff_for_violations：檢查暫存區新增行是否夾帶：
   - 未解決的 Git 衝突標記（<<<<<<< / ======= / >>>>>>>）
   - 潛在洩露的金鑰或 Nostr 私鑰（nsec1... / sk-or-v1-... / AIza... / ghp_...）
   - 硬編碼 Windows 絕對路徑（僅於程式碼/設定檔中警告，避免汙染跨平台環境）
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Optional

CONVENTIONAL_COMMIT_RE = re.compile(
    r"^(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)"
    r"(\([a-zA-Z0-9_./-]+\))?(!)?:\s+.+"
)

CONFLICT_MARKER_RE = re.compile(r"^(<{7}\s|={7}$|>{7}\s)")

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("nostr_nsec", re.compile(r"nsec1[023456789acdefghjklmnpqrstuvwxyz]{50,}")),
    ("openrouter_key", re.compile(r"sk-or-v1-[a-f0-9]{40,}")),
    ("github_pat", re.compile(r"ghp_[a-zA-Z0-9]{30,}")),
    ("google_api_key", re.compile(r"AIza[0-9A-Za-z_-]{35}")),
]

WINDOWS_PATH_RE = re.compile(r"(?:[A-Za-z]:\\{1,2}Users\\{1,2}|[A-Za-z]:/Users/|[A-Za-z]:\\{1,2}私人\\{1,2})")
CODE_EXTENSIONS = {".py", ".mjs", ".js", ".ts", ".rs", ".sh", ".json", ".yaml", ".yml", ".toml"}
GUARD_SELF_FILES = {"scripts/git_dual_track_guard.py"}


def validate_commit_message(msg: str) -> tuple[bool, str]:
    """驗證是否符合 Conventional Commits 格式"""
    first_line = (msg or "").strip().splitlines()[0] if (msg or "").strip() else ""
    if not first_line:
        return False, "Commit 訊息不可為空"
    if not CONVENTIONAL_COMMIT_RE.match(first_line):
        return False, f"不符合 Conventional Commits 格式: {first_line}"
    return True, "ok"


def scan_diff_for_violations(diff_text: str) -> dict:
    """掃描 unified diff 的新增行，回傳阻擋錯誤與跨平台警告"""
    blocking: list[dict] = []
    warnings: list[dict] = []
    current_file = "<unknown>"

    for raw_line in diff_text.splitlines():
        if raw_line.startswith("+++ b/"):
            current_file = raw_line[6:].strip()
            continue
        if not raw_line.startswith("+") or raw_line.startswith("+++ "):
            continue

        added_content = raw_line[1:]

        # 跳過守門員自身檔案的正則特徵定義
        if current_file in GUARD_SELF_FILES:
            continue

        if CONFLICT_MARKER_RE.match(added_content):
            blocking.append({
                "type": "conflict_marker",
                "file": current_file,
                "detail": "偵測到未解決的 Git 衝突標記",
            })

        for secret_name, pattern in SECRET_PATTERNS:
            if pattern.search(added_content):
                blocking.append({
                    "type": "secret_leak",
                    "file": current_file,
                    "detail": f"疑似硬編碼憑證 ({secret_name})",
                })

        suffix = Path(current_file).suffix.lower()
        if suffix in CODE_EXTENSIONS and WINDOWS_PATH_RE.search(added_content):
            # 若該行同時具備 win32 跨平台條件分支判斷則放行
            if "win32" not in added_content and "platform" not in added_content:
                warnings.append({
                    "type": "windows_path",
                    "file": current_file,
                    "detail": "程式碼中出現未受平台保護的 Windows 絕對路徑",
                })

    return {
        "ok": len(blocking) == 0,
        "blocking": blocking,
        "warnings": warnings,
    }


def check_staged(repo_root: Path, commit_message: Optional[str] = None) -> dict:
    """執行 Git 暫存區 Diff 與 Commit 訊息檢查"""
    diff_res = subprocess.run(
        ["git", "diff", "--cached", "--unified=0"],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    scan_res = scan_diff_for_violations(diff_res.stdout)

    if commit_message is not None:
        msg_ok, msg_detail = validate_commit_message(commit_message)
        if not msg_ok:
            scan_res["blocking"].append({
                "type": "invalid_commit_message",
                "file": "<commit-msg>",
                "detail": msg_detail,
            })
            scan_res["ok"] = False

    return scan_res


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Buzz Git 雙軌提交守門員")
    parser.add_argument("--repo-root", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--check-staged", action="store_true", help="檢查 Git 暫存區")
    parser.add_argument("--message", help="待驗證的 Commit 訊息")
    parser.add_argument("--json", action="store_true", help="輸出 JSON 格式")

    args = parser.parse_args(argv)
    repo_root = Path(args.repo_root).resolve()

    if args.check_staged:
        result = check_staged(repo_root, args.message)
    elif args.message:
        ok, detail = validate_commit_message(args.message)
        result = {
            "ok": ok,
            "blocking": [] if ok else [{"type": "invalid_commit_message", "file": "<commit-msg>", "detail": detail}],
            "warnings": [],
        }
    else:
        parser.print_help()
        return 1

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        if result["ok"]:
            print("✅ [git-guard] 暫存區與提交規範檢查通過")
        else:
            print("❌ [git-guard] 偵測到阻擋級違規：")
            for item in result["blocking"]:
                print(f"   - [{item['type']}] {item['file']}: {item['detail']}")
        for warn in result["warnings"]:
            print(f"⚠️ [git-guard] 警告 [{warn['type']}] {warn['file']}: {warn['detail']}")

    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
