#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GCP 雲端遷移包還原與跨平台路徑正規化工具
功能：
1. 解壓 buzz_gcp_cloud_bundle.tar.gz 至 Linux 標準目錄：
   - memory_obsidian/  -> /opt/buzz-obsidian
   - appdata_agents/   -> ~/.config/buzz-agents
   - dot_buzz/         -> ~/.buzz
   - secrets_and_tools/-> /opt/buzz (含 .env 及 tools/)
   - gcp_deploy/       -> /opt/buzz/deploy/gcp-e2-micro
2. 自動清洗並正規化 managed-agents.json 與 global-agent-config.json：
   - 將 Windows 路徑 (C:\\私人\\...) 自動轉換為 Linux 路徑 (/opt/buzz...)
   - 強制調整 e2-micro (1GB RAM) 省記憶體參數 (parallelism=1, mcp_command=.sh)
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.parse
from pathlib import Path


def replace_win_paths(text: str, home_dir: str, buzz_root: str, obsidian_root: str) -> str:
    replacements = [
        (r"[cC]:\\\\私人\\\\ai agent\\\\buzz-obsidian", obsidian_root),
        (r"[cC]:/私人/ai agent/buzz-obsidian", obsidian_root),
        (r"[cC]:\\私人\\ai agent\\buzz-obsidian", obsidian_root),
        (r"[cC]:\\\\私人\\\\ai agent\\\\buzz", buzz_root),
        (r"[cC]:/私人/ai agent/buzz", buzz_root),
        (r"[cC]:\\私人\\ai agent\\buzz", buzz_root),
        (r"[cC]:\\\\Users\\\\user\\\\\.buzz", f"{home_dir}/.buzz"),
        (r"[cC]:/Users/user/\.buzz", f"{home_dir}/.buzz"),
        (r"[cC]:\\Users\\user\\\.buzz", f"{home_dir}/.buzz"),
        (r"[cC]:\\\\私人\\\\tools", f"{buzz_root}/tools"),
        (r"[cC]:/私人/tools", f"{buzz_root}/tools"),
        (r"[cC]:\\私人\\tools", f"{buzz_root}/tools"),
    ]
    out = text
    for pattern, repl in replacements:
        out = re.sub(pattern, repl, out)
    return out


def normalize_agent_configs(agents_dir: Path, home_dir: str, buzz_root: str, obsidian_root: str):
    managed_path = agents_dir / "agents" / "managed-agents.json"
    if not managed_path.exists():
        managed_path = agents_dir / "managed-agents.json"

    if managed_path.exists():
        raw = managed_path.read_text(encoding="utf-8")
        # 備份原檔
        (managed_path.with_suffix(".json.pre_gcp_bak")).write_text(raw, encoding="utf-8")
        records = json.loads(raw)
        for rec in records:
            if rec.get("system_prompt"):
                rec["system_prompt"] = replace_win_paths(rec["system_prompt"], home_dir, buzz_root, obsidian_root)
            if rec.get("acp_command"):
                rec["acp_command"] = "buzz-acp"
            if rec.get("mcp_command") or rec.get("pubkey"):
                rec["mcp_command"] = f"{buzz_root}/tools/buzz-composite-mcp.sh"
            # e2-micro 1GB RAM 降載保護
            if isinstance(rec.get("parallelism"), int):
                rec["parallelism"] = 1
            env_vars = rec.get("env_vars") or {}
            if env_vars:
                env_vars["BUZZ_ROOT"] = buzz_root
                env_vars["OBSIDIAN_ROOT"] = obsidian_root
                env_vars["CARGO_BUILD_JOBS"] = "1"
                rec["env_vars"] = env_vars
        managed_path.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"✅ 已完成 {managed_path} 路徑正規化與 1GB RAM 參數調優 ({len(records)} 筆)")

    # 同步一份至 ~/.config/buzz-agents/agents/managed-agents.json 確保路徑一致
    nested_dir = agents_dir / "agents"
    nested_dir.mkdir(parents=True, exist_ok=True)
    for fname in ["managed-agents.json", "global-agent-config.json", "teams.json"]:
        src = agents_dir / fname
        dst = nested_dir / fname
        if src.exists() and not dst.exists():
            shutil.copy2(src, dst)
        elif dst.exists() and not src.exists():
            shutil.copy2(dst, src)


def main():
    if len(sys.argv) < 2:
        print("用法: python3 restore_cloud_migration.py <buzz_gcp_cloud_bundle.tar.gz>")
        sys.exit(1)

    bundle_path = Path(sys.argv[1]).resolve()
    if not bundle_path.exists():
        print(f"❌ 找不到遷移包: {bundle_path}")
        sys.exit(1)

    home_dir = str(Path.home())
    buzz_root = os.environ.get("BUZZ_ROOT", "/opt/buzz")
    obsidian_root = os.environ.get("OBSIDIAN_ROOT", "/opt/buzz-obsidian")
    agents_dir = Path(os.environ.get("BUZZ_APPDATA_DIR", f"{home_dir}/.config/buzz-agents"))
    dot_buzz_dir = Path(f"{home_dir}/.buzz")

    prefix_map = {
        "memory_obsidian": Path(obsidian_root),
        "appdata_agents": agents_dir,
        "dot_buzz": dot_buzz_dir,
        "secrets_and_tools": Path(buzz_root),
        "gcp_deploy": Path(buzz_root) / "deploy/gcp-e2-micro",
    }

    for p in prefix_map.values():
        p.mkdir(parents=True, exist_ok=True)

    print(f"📦 正在解壓遷移包: {bundle_path}")
    restored = 0
    with tarfile.open(bundle_path, "r:gz") as tf:
        for member in tf.getmembers():
            if not member.isfile():
                continue
            parts = member.name.split("/", 1)
            if len(parts) != 2 or parts[0] not in prefix_map:
                continue
            top, sub = parts[0], parts[1]
            # 防止路徑穿越
            dest = (prefix_map[top] / sub).resolve()
            if not str(dest).startswith(str(prefix_map[top].resolve())):
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tf.extractfile(member) as src_f, open(dest, "wb") as dst_f:
                shutil.copyfileobj(src_f, dst_f)
            if dest.suffix in (".sh", ".py", ".mjs"):
                os.chmod(dest, 0o755)
            restored += 1

    print(f"✅ 已成功還原 {restored} 個檔案至雲端目錄。")
    normalize_agent_configs(agents_dir, home_dir, buzz_root, obsidian_root)
    normalize_markdown_docs(home_dir, buzz_root, obsidian_root)
    setup_obsidian_git_remote(buzz_root, obsidian_root, home_dir)
    print("🎉 雲端記憶庫、金鑰與特工配置還原完畢！")


def setup_obsidian_git_remote(buzz_root: str, obsidian_root: str, home_dir: str):
    """設定 GCP 端 /opt/buzz-obsidian 的 GitHub 遠端倉庫與免密碼 Push 憑證，實現 GCP -> GitHub 自動備份"""
    cred_json_path = Path(buzz_root) / ".git_github_credentials.json"
    obsidian_path = Path(obsidian_root)
    remote_url = "https://github.com/presentyourlove/buzz-obsidian.git"

    if cred_json_path.exists():
        try:
            cred = json.loads(cred_json_path.read_text(encoding="utf-8"))
            remote_url = cred.get("obsidian_remote_url") or remote_url
            username = cred.get("username", "").strip()
            password = cred.get("password", "").strip()
            if username and password:
                enc_user = urllib.parse.quote(username, safe="")
                enc_pass = urllib.parse.quote(password, safe="")
                git_creds_file = Path(home_dir) / ".git-credentials"
                cred_line = f"https://{enc_user}:{enc_pass}@github.com"
                existing_lines = []
                if git_creds_file.exists():
                    existing_lines = [
                        l for l in git_creds_file.read_text(encoding="utf-8", errors="ignore").splitlines()
                        if l.strip() and "@github.com" not in l
                    ]
                existing_lines.append(cred_line)
                git_creds_file.write_text("\n".join(existing_lines) + "\n", encoding="utf-8")
                os.chmod(git_creds_file, 0o600)
                subprocess.run(["git", "config", "--global", "credential.helper", "store"], check=False)
                print("✅ 已安全寫入 GCP GitHub 備份憑證至 ~/.git-credentials (權限 600)")
        except Exception as e:
            print(f"⚠️ 設定 GitHub 憑證時發生異常: {e}")
        finally:
            try:
                cred_json_path.unlink()
            except Exception:
                pass

    if obsidian_path.exists():
        git_dir = obsidian_path / ".git"
        if not git_dir.exists():
            subprocess.run(["git", "-C", str(obsidian_path), "init", "-b", "main"], check=False)
        subprocess.run(["git", "-C", str(obsidian_path), "config", "user.name", "Buzz GCP Wax Agent"], check=False)
        subprocess.run(["git", "-C", str(obsidian_path), "config", "user.email", "wax-gcp@buzz.local"], check=False)
        remotes = subprocess.run(["git", "-C", str(obsidian_path), "remote"], capture_output=True, text=True).stdout.splitlines()
        if "origin" in remotes:
            subprocess.run(["git", "-C", str(obsidian_path), "remote", "set-url", "origin", remote_url], check=False)
        else:
            subprocess.run(["git", "-C", str(obsidian_path), "remote", "add", "origin", remote_url], check=False)

        # 嘗試拉取遠端歷史游標並對齊，使後續 GCP sync_obsidian 可直接 fast-forward push
        fetch_res = subprocess.run(["git", "-C", str(obsidian_path), "fetch", "origin", "main"], capture_output=True, text=True)
        if fetch_res.returncode == 0:
            subprocess.run(["git", "-C", str(obsidian_path), "reset", "--mixed", "origin/main"], check=False)
            subprocess.run(["git", "-C", str(obsidian_path), "branch", "--set-upstream-to=origin/main", "main"], check=False)
            print(f"✅ 已將 {obsidian_root} 歷史游標對齊 GitHub ({remote_url})，後續每 5 分鐘將自動推送記憶！")
        else:
            print(f"ℹ️ 暫無法 fetch 遠端 ({fetch_res.stderr.strip()})，已保留本機 Git 遠端設定。")


def normalize_markdown_docs(home_dir: str, buzz_root: str, obsidian_root: str):
    """將雲端 docs/ 與 agent.md 憲章檔案內的 Windows 絕對路徑同步正規化為 Linux 路徑"""
    targets = [
        Path(buzz_root) / "docs" / "GLOBAL_AGENT_PROMPT.md",
        Path(obsidian_root) / "agent.md",
    ]
    personas_dir = Path(buzz_root) / "docs" / "agent_personas"
    if personas_dir.exists():
        targets.extend(personas_dir.glob("*.persona.md"))

    updated = 0
    for fp in targets:
        if not fp.exists() or not fp.is_file():
            continue
        raw = fp.read_text(encoding="utf-8", errors="ignore")
        cleaned = replace_win_paths(raw, home_dir, buzz_root, obsidian_root)
        # 把殘留之 Linux 路徑中反斜線改回正斜線
        cleaned = re.sub(rf"({re.escape(obsidian_root)}|{re.escape(buzz_root)}|{re.escape(home_dir)}/\.buzz)([^\s`\"'\)\]]*)", lambda m: m.group(0).replace("\\", "/"), cleaned)
        if cleaned != raw:
            fp.write_text(cleaned, encoding="utf-8")
            updated += 1
    if updated > 0:
        print(f"✅ 已同步正規化 {updated} 份雲端憲章/規則檔路徑")


if __name__ == "__main__":
    main()
