#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
A3 技能版本與雜湊鎖定管理器 (skills.lock)

功能：
1. generate：掃描 skills/ 下所有技能目錄，推斷 runtime 並計算決定性 SHA-256 內容雜湊，產出 skills/skills.lock。
2. verify：比對目前技能檔案與 skills/skills.lock 的雜湊差異，偵測未鎖定或已漂移技能。
3. diff：以人類可讀格式列出詳細差異。
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

SCHEMA_VERSION = "1.0.0"
LOCK_FILENAME = "skills.lock"
IGNORED_SKILL_DIRS = {"__pycache__", ".pytest_cache", "_TEMPLATE", ".git", "node_modules"}
IGNORED_SUBDIRS = {"__pycache__", ".pytest_cache", "node_modules", "target", ".git"}
IGNORED_FILE_SUFFIXES = {".pyc", ".pyo", ".log"}
TEXT_NORMALIZE_SUFFIXES = {
    ".py", ".mjs", ".js", ".ts", ".rs", ".md", ".json", ".toml",
    ".sh", ".yaml", ".yml", ".txt", ".cfg", ".ini",
}


def _infer_runtime(skill_dir: Path) -> str:
    """依據目錄檔案構成推斷技能執行環境"""
    if (skill_dir / "Cargo.toml").exists():
        return "rust"
    if any(skill_dir.glob("*.py")):
        return "python"
    if (skill_dir / "package.json").exists() or any(skill_dir.glob("*.mjs")) or any(skill_dir.glob("*.js")):
        return "node"
    return "doc"


def _read_skill_version(skill_dir: Path) -> str:
    """從 manifest.json 或 SKILL.md 讀取版本號"""
    manifest = skill_dir / "manifest.json"
    if manifest.exists():
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("version"):
                return str(data["version"])
        except Exception:
            pass

    skill_md = skill_dir / "SKILL.md"
    if skill_md.exists():
        try:
            text = skill_md.read_text(encoding="utf-8", errors="ignore")
            match = re.search(r"^version:\s*[\"']?([^\"'\r\n]+)", text, re.MULTILINE)
            if match:
                return match.group(1).strip()
        except Exception:
            pass

    return "1.0.0"


def _should_skip_file(rel_parts: tuple[str, ...], file_name: str, suffix: str) -> bool:
    """過濾不應納入雜湊計算的快取或產出物"""
    if file_name == LOCK_FILENAME:
        return True
    if any(part in IGNORED_SUBDIRS for part in rel_parts):
        return True
    if suffix.lower() in IGNORED_FILE_SUFFIXES:
        return True
    return False


def _hash_skill_dir(skill_dir: Path) -> tuple[str, int]:
    """對技能目錄下所有有效檔案依路徑排序計算跨平台一致的 SHA-256 雜湊"""
    hasher = hashlib.sha256()
    candidates: list[tuple[str, Path]] = []

    for item in skill_dir.rglob("*"):
        if not item.is_file():
            continue
        rel = item.relative_to(skill_dir)
        if _should_skip_file(rel.parts[:-1], item.name, item.suffix):
            continue
        candidates.append((rel.as_posix(), item))

    candidates.sort(key=lambda pair: pair[0])

    for rel_posix, item in candidates:
        raw = item.read_bytes()
        # 文字檔統一轉成 LF 換行，確保 Windows 與 Linux GCP 雜湊完全一致
        if item.suffix.lower() in TEXT_NORMALIZE_SUFFIXES:
            raw = raw.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        hasher.update(rel_posix.encode("utf-8"))
        hasher.update(b"\x00")
        hasher.update(raw)
        hasher.update(b"\x00")

    return hasher.hexdigest(), len(candidates)


def _resolve_git_ref(repo_root: Path) -> str:
    """取得當前 Git Commit 短雜湊"""
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if res.returncode == 0:
            return res.stdout.strip()
    except Exception:
        pass
    return "unknown"


def scan_skills(repo_root: Path) -> dict[str, dict]:
    """掃描 skills/ 目錄並建構技能鎖定資訊字典"""
    skills_dir = repo_root / "skills"
    if not skills_dir.exists():
        return {}

    git_ref = _resolve_git_ref(repo_root)
    result: dict[str, dict] = {}

    for entry in sorted(skills_dir.iterdir(), key=lambda p: p.name):
        if not entry.is_dir():
            continue
        if entry.name in IGNORED_SKILL_DIRS or entry.name.startswith("."):
            continue

        content_sha256, file_count = _hash_skill_dir(entry)
        result[entry.name] = {
            "name": entry.name,
            "version": _read_skill_version(entry),
            "runtime": _infer_runtime(entry),
            "content_sha256": content_sha256,
            "file_count": file_count,
            "git_ref": git_ref,
        }

    return result


def generate_lock(repo_root: Path, output_path: Optional[Path] = None) -> dict:
    """產生並寫入 skills/skills.lock"""
    target = output_path or (repo_root / "skills" / LOCK_FILENAME)
    skills = scan_skills(repo_root)
    lock_data = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_ref": _resolve_git_ref(repo_root),
        "skills": skills,
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(lock_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return lock_data


def verify_lock(repo_root: Path, lock_path: Optional[Path] = None) -> dict:
    """驗證現行 skills/ 目錄與 skills.lock 的一致性"""
    target = lock_path or (repo_root / "skills" / LOCK_FILENAME)
    current = scan_skills(repo_root)

    if not target.exists():
        return {
            "valid": False,
            "status": "missing_lock",
            "total_skills": len(current),
            "drifted": [],
            "missing": [],
            "untracked": sorted(current.keys()),
            "message": f"找不到鎖定檔案: {target}",
        }

    try:
        lock_data = json.loads(target.read_text(encoding="utf-8"))
        locked_skills = lock_data.get("skills", {})
    except Exception as exc:
        return {
            "valid": False,
            "status": "corrupt_lock",
            "total_skills": len(current),
            "drifted": [],
            "missing": [],
            "untracked": [],
            "message": f"解析鎖定檔案失敗: {exc}",
        }

    drifted: list[dict] = []
    missing: list[str] = []
    untracked: list[str] = []

    for name, locked_meta in sorted(locked_skills.items()):
        if name not in current:
            missing.append(name)
            continue
        cur_meta = current[name]
        if cur_meta["content_sha256"] != locked_meta.get("content_sha256"):
            drifted.append({
                "name": name,
                "expected_sha256": locked_meta.get("content_sha256", "")[:12],
                "actual_sha256": cur_meta["content_sha256"][:12],
                "runtime": cur_meta["runtime"],
            })

    for name in sorted(current.keys()):
        if name not in locked_skills:
            untracked.append(name)

    is_valid = not (drifted or missing or untracked)
    return {
        "valid": is_valid,
        "status": "ok" if is_valid else "drifted",
        "total_skills": len(current),
        "locked_skills": len(locked_skills),
        "drifted": drifted,
        "missing": missing,
        "untracked": untracked,
        "message": "所有技能通過雜湊鎖定驗證" if is_valid else "偵測到技能變更或未鎖定技能",
    }


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Buzz skills.lock 技能版本鎖定工具")
    parser.add_argument(
        "action",
        choices=["generate", "verify", "diff"],
        help="執行動作：generate (產生)、verify (驗證)、diff (列出差異)",
    )
    parser.add_argument(
        "--repo-root",
        default=str(Path(__file__).resolve().parents[1]),
        help="專案根目錄路徑",
    )
    parser.add_argument("--strict", action="store_true", help="嚴格模式：驗證不通過時回傳非零退出碼")
    parser.add_argument("--json", action="store_true", help="以 JSON 格式輸出驗證結果")

    args = parser.parse_args(argv)
    repo_root = Path(args.repo_root).resolve()

    if args.action == "generate":
        lock_data = generate_lock(repo_root)
        print(f"✅ 已產出 skills/skills.lock（共鎖定 {len(lock_data['skills'])} 個技能，git_ref={lock_data['git_ref']}）")
        return 0

    result = verify_lock(repo_root)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        if result["valid"]:
            print(f"✅ [skills.lock] 驗證通過（共 {result['total_skills']} 個技能，無漂移）")
        else:
            print(f"⚠️ [skills.lock] {result['message']} (status={result['status']})")
            for item in result["drifted"]:
                print(f"   - 雜湊漂移: {item['name']} ({item['expected_sha256']} -> {item['actual_sha256']})")
            for name in result["missing"]:
                print(f"   - 遺失技能: {name}")
            for name in result["untracked"]:
                print(f"   - 未鎖定新增: {name}")

    if args.strict and not result["valid"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
