#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
A3 技能雜湊鎖與雙軌分支門禁腳本 (scripts/git_skills_lock_hook.py)

功能：
1. pre-commit / pre-push / pre-receive / ci 驗證：
   - 偵測變更檔案是否觸及 `skills/`（排除 `skills/skills.lock` 本身）。
   - 若觸及且 `skills/skills.lock` 未同步通過 `scripts/skills_lock.py verify`，立即拒絕提交/推送，
     並提示明確指令：`python3 scripts/skills_lock.py generate`。
2. 雙軌分支與語義標籤門禁 (`main` / `release` / `refs/tags/v*`)：
   - 當目標為 `release` 分支或 `v*` 標籤時，額外強制驗證 `python3 -m skills.qa_guard --gate=acceptance` 通過。
3. --install-hooks：自動安裝輕量攔截器至 `.git/hooks/pre-commit`、`.git/hooks/pre-push` 與 `.git/hooks/pre-receive`。
4. --test：執行完整單元測試驗證所有攔截與放行邊界。
"""

import argparse
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Iterable, Optional

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

from skills_lock import verify_lock  # type: ignore

SEMVER_TAG_PREFIX = "refs/tags/v"
RELEASE_BRANCH_REFS = {"refs/heads/release", "release"}


def has_skill_changes(changed_paths: Iterable[str]) -> bool:
    """判斷異動清單是否包含 skills/ 下的非鎖檔變更"""
    for raw in changed_paths:
        norm = raw.strip().replace("\\", "/")
        if not norm.startswith("skills/"):
            continue
        if norm == "skills/skills.lock":
            continue
        return True
    return False


def is_release_target(target_ref: str) -> bool:
    """判斷目標 ref 是否屬於 release 軌道或語義化版本標籤"""
    ref = (target_ref or "").strip()
    return ref in RELEASE_BRANCH_REFS or ref.startswith(SEMVER_TAG_PREFIX) or ref.startswith("v")


def collect_staged_files(repo_root: Path) -> list[str]:
    """取得 git staged 異動檔案清單"""
    res = subprocess.run(
        ["git", "diff", "--cached", "--name-only"],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        return []
    return [line.strip() for line in res.stdout.splitlines() if line.strip()]


def collect_diff_files(repo_root: Path, base_ref: str = "HEAD~1", head_ref: str = "HEAD") -> list[str]:
    """取得兩個 Git ref 之間的異動檔案清單"""
    res = subprocess.run(
        ["git", "diff", "--name-only", base_ref, head_ref],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        return []
    return [line.strip() for line in res.stdout.splitlines() if line.strip()]


def verify_skills_lock_gate(
    repo_root: Path,
    changed_files: Optional[list[str]] = None,
    force_check: bool = False,
) -> tuple[bool, str]:
    """執行 A3 技能鎖雜湊驗證閘門"""
    files = changed_files if changed_files is not None else []
    if not force_check and files and not has_skill_changes(files):
        return True, "✅ 本次變更未涉及 skills/ 腳本，免驗鎖檔直接放行。"

    res = verify_lock(repo_root)
    if res.get("valid"):
        return True, f"✅ [A3 技能鎖門禁] 全部 {res.get('total_skills', 0)} 個技能雜湊驗證一致 (clean)。"

    drifted = res.get("drifted") or []
    untracked = res.get("untracked") or []
    missing = res.get("missing") or []
    details = []
    if drifted:
        details.append(f"已漂移: {', '.join(d['name'] for d in drifted)}")
    if untracked:
        details.append(f"未納入鎖檔: {', '.join(untracked)}")
    if missing:
        details.append(f"已刪除未更新: {', '.join(missing)}")

    msg = (
        "❌ [A3 技能鎖門禁阻斷] 偵測到 skills/ 變更但 skills/skills.lock 尚未同步更新！\n"
        f"   差異明細: {' | '.join(details) or res.get('status')}\n"
        "   👉 請先執行以下指令重新產生鎖檔並加入提交：\n"
        "      python3 scripts/skills_lock.py generate\n"
        "      git add skills/skills.lock"
    )
    return False, msg


def verify_release_acceptance_gate(repo_root: Path, module: str = "skills/qa-guard") -> tuple[bool, str]:
    """針對 release 分支或 v* 標籤強制執行 qa_guard --gate=acceptance"""
    env = os.environ.copy()
    env.setdefault("BUZZ_ROOT", str(repo_root))
    res = subprocess.run(
        [sys.executable, "-m", "skills.qa_guard", "--gate=acceptance", f"--module={module}"],
        cwd=str(repo_root),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode == 0:
        return True, f"✅ [A3 Release 雙軌門禁] {module} 已通過 qa_guard --gate=acceptance 驗收！"
    tail = (res.stdout + "\n" + res.stderr).strip()[-600:]
    return False, f"❌ [A3 Release 雙軌門禁阻斷] {module} 未通過驗收閘門：\n{tail}"


def install_git_hooks(repo_root: Path) -> list[Path]:
    """將 A3 攔截器安全寫入 .git/hooks/（保留既有 hook 邏輯）"""
    hooks_dir = repo_root / ".git" / "hooks"
    hooks_dir.mkdir(parents=True, exist_ok=True)
    installed: list[Path] = []

    hook_specs = {
        "pre-commit": 'python3 scripts/git_skills_lock_hook.py --mode=pre-commit || exit 1\n',
        "pre-push": 'python3 scripts/git_skills_lock_hook.py --mode=pre-push --target-ref="${1:-}" || exit 1\n',
        "pre-receive": (
            'while read oldrev newrev refname; do\n'
            '  python3 scripts/git_skills_lock_hook.py --mode=pre-receive --target-ref="$refname" || exit 1\n'
            'done\n'
        ),
    }

    for hook_name, snippet in hook_specs.items():
        hook_path = hooks_dir / hook_name
        marker = "# === BUZZ A3 SKILLS LOCK GATE ==="
        if hook_path.exists():
            content = hook_path.read_text(encoding="utf-8", errors="ignore")
            if marker not in content:
                if not content.endswith("\n"):
                    content += "\n"
                content += f"\n{marker}\n{snippet}"
                hook_path.write_text(content, encoding="utf-8")
        else:
            hook_path.write_text(f"#!/usr/bin/env bash\nset -e\n\n{marker}\n{snippet}", encoding="utf-8")

        try:
            current_mode = hook_path.stat().st_mode
            hook_path.chmod(current_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        except Exception:
            pass
        installed.append(hook_path)

    return installed


class GitSkillsLockHookTest(unittest.TestCase):
    """A3 Git 門禁與雙軌驗證單元測試"""

    def setUp(self):
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="a3_hook_test_"))
        (self.tmp_dir / "skills" / "demo-skill").mkdir(parents=True, exist_ok=True)
        (self.tmp_dir / "skills" / "demo-skill" / "run.py").write_text("print('ok')\n", encoding="utf-8")
        from skills_lock import generate_lock  # type: ignore
        generate_lock(self.tmp_dir)

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_reject_modified_skill_without_lock_update(self):
        """修改技能腳本但未更新 skills.lock 時必須被拒絕並提示重新生成指令"""
        (self.tmp_dir / "skills" / "demo-skill" / "run.py").write_text("print('modified')\n", encoding="utf-8")
        ok, msg = verify_skills_lock_gate(self.tmp_dir, ["skills/demo-skill/run.py"])
        self.assertFalse(ok)
        self.assertIn("python3 scripts/skills_lock.py generate", msg)

    def test_pass_when_lock_updated(self):
        """重新產生 skills.lock 後必須通過檢查"""
        (self.tmp_dir / "skills" / "demo-skill" / "run.py").write_text("print('modified')\n", encoding="utf-8")
        from skills_lock import generate_lock  # type: ignore
        generate_lock(self.tmp_dir)
        ok, msg = verify_skills_lock_gate(self.tmp_dir, ["skills/demo-skill/run.py", "skills/skills.lock"])
        self.assertTrue(ok, msg)

    def test_skip_unrelated_files(self):
        """未修改 skills/ 目錄時直接放行"""
        (self.tmp_dir / "skills" / "demo-skill" / "run.py").write_text("print('drifted')\n", encoding="utf-8")
        ok, _ = verify_skills_lock_gate(self.tmp_dir, ["README.md", "docs/guide.md"])
        self.assertTrue(ok)

    def test_release_target_detection(self):
        """驗證 release 分支與語義化版本標籤識別"""
        self.assertTrue(is_release_target("refs/heads/release"))
        self.assertTrue(is_release_target("release"))
        self.assertTrue(is_release_target("refs/tags/v1.2.3"))
        self.assertFalse(is_release_target("refs/heads/main"))
        self.assertFalse(is_release_target("sync/auto"))


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="A3 技能雜湊鎖與雙軌分支 Git 門禁")
    parser.add_argument("--mode", choices=["pre-commit", "pre-push", "pre-receive", "ci"], default="ci")
    parser.add_argument("--target-ref", default="", help="目標分支或標籤名稱")
    parser.add_argument("--repo-root", default=str(REPO_ROOT), help="Repo 根目錄")
    parser.add_argument("--install-hooks", action="store_true", help="安裝 Git Hooks 至 .git/hooks/")
    parser.add_argument("--test", action="store_true", help="執行單元測試")
    args = parser.parse_args(argv)

    if args.test:
        suite = unittest.TestLoader().loadTestsFromTestCase(GitSkillsLockHookTest)
        res = unittest.TextTestRunner(verbosity=2).run(suite)
        return 0 if res.wasSuccessful() else 1

    repo = Path(args.repo_root).resolve()

    if args.install_hooks:
        paths = install_git_hooks(repo)
        print("✅ 已安裝 A3 Git Hooks:")
        for p in paths:
            print(f"   - {p}")
        return 0

    changed = collect_staged_files(repo) if args.mode == "pre-commit" else collect_diff_files(repo)
    force = args.mode in ("ci", "pre-receive", "pre-push")
    ok, msg = verify_skills_lock_gate(repo, changed_files=changed, force_check=force)
    print(msg)
    if not ok:
        return 1

    if is_release_target(args.target_ref):
        rel_ok, rel_msg = verify_release_acceptance_gate(repo)
        print(rel_msg)
        if not rel_ok:
            return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
