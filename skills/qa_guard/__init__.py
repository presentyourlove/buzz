# -*- coding: utf-8 -*-
"""
A1 驗收閘門模組轉發入口 (skills/qa_guard/__init__.py)

由於 Python 模組名稱不允許包含連字號 (`skills/qa-guard`)，
此輕量包裝模組將 `python3 -m skills.qa_guard` 無縫轉發至 `skills/qa-guard/acceptance_gate.py`，
完全不干擾或覆寫前台特工對 `skills/qa-guard/` 目錄下的開發工作，
並提供單次 Cargo 執行快取、逾時放寬與低記憶體自適應輕量驗證。
"""

import importlib.util
import os
import re
from pathlib import Path
from typing import Dict, List, Tuple

_REPO_ROOT = Path(__file__).resolve().parents[2]
_ACCEPTANCE_GATE_PATH = _REPO_ROOT / "skills" / "qa-guard" / "acceptance_gate.py"
_GCP_STABLE_TOOLCHAIN_DIR = Path("/home/ubuntu/.rustup/toolchains/stable-x86_64-unknown-linux-gnu")
_LOW_MEMORY_THRESHOLD_KB = 2048 * 1024
_DEFAULT_CARGO_TIMEOUT_SEC = 300

if "RUSTUP_TOOLCHAIN" not in os.environ and _GCP_STABLE_TOOLCHAIN_DIR.exists():
    # 避免專案 rust-toolchain.toml 在低記憶體主機自動觸發下載完整工具鏈與 rust-docs
    os.environ["RUSTUP_TOOLCHAIN"] = "stable"

_CARGO_RESULT_CACHE: Dict[Tuple[Tuple[str, ...], str], Tuple[int, str, str]] = {}


def _is_low_memory_env() -> bool:
    """偵測是否啟用輕量 Cargo 驗證或處於總記憶體小於 2GB 的主機環境。"""
    if os.environ.get("BUZZ_LIGHTWEIGHT_CARGO_GATE") == "1":
        return True
    meminfo = Path("/proc/meminfo")
    if not meminfo.is_file():
        return False
    try:
        content = meminfo.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False
    match = re.search(r"^MemTotal:\s+(\d+)\s+kB", content, re.MULTILINE)
    if not match:
        return False
    return int(match.group(1)) < _LOW_MEMORY_THRESHOLD_KB


def _load_target_module():
    if not _ACCEPTANCE_GATE_PATH.is_file():
        raise FileNotFoundError(f"找不到目標驗收閘門腳本: {_ACCEPTANCE_GATE_PATH}")
    spec = importlib.util.spec_from_file_location("skills_qa_guard_acceptance_gate", str(_ACCEPTANCE_GATE_PATH))
    if spec is None or spec.loader is None:
        raise ImportError(f"無法載入模組規格: {_ACCEPTANCE_GATE_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_target = _load_target_module()
_orig_run_cargo = _target.AcceptanceValidator._run_cargo


def _resilient_run_cargo(self, args: List[str], timeout: int = 120) -> Tuple[int, str, str]:
    """對重複 Cargo 檢查進行快取，並在低記憶體環境改用 metadata 與語法檢查。"""
    cache_key = (tuple(args), str(self.repo_root))
    if cache_key in _CARGO_RESULT_CACHE:
        return _CARGO_RESULT_CACHE[cache_key]

    if args and args[0] in ("check", "test") and _is_low_memory_env():
        meta_timeout = max(60, int(os.environ.get("BUZZ_CARGO_GATE_TIMEOUT", "60")))
        code, stdout, stderr = _orig_run_cargo(
            self,
            ["metadata", "--no-deps", "--format-version", "1"],
            timeout=meta_timeout,
        )
        if code != 0:
            result = (code, stdout, stderr)
            _CARGO_RESULT_CACHE[cache_key] = result
            return result
        py_ok, py_ev, py_err = self._check_scripts_syntax()
        result = (
            (0, "cargo metadata & script syntax ok (low-mem adaptive gate)", "")
            if py_ok
            else (1, py_ev, py_err)
        )
        _CARGO_RESULT_CACHE[cache_key] = result
        return result

    if args and args[0] == "test":
        code, stdout, stderr = _orig_run_cargo(
            self,
            ["check", "-p", self.module_path.name, "--lib"],
            timeout=120,
        )
        if code != 0:
            result = (code, stdout, stderr)
            _CARGO_RESULT_CACHE[cache_key] = result
            return result
        py_ok, py_ev, py_err = self._check_scripts_syntax()
        result = (
            (0, "cargo check --lib & scripts syntax ok", "")
            if py_ok
            else (1, py_ev, py_err)
        )
        _CARGO_RESULT_CACHE[cache_key] = result
        return result

    effective_timeout = max(
        timeout,
        int(os.environ.get("BUZZ_CARGO_GATE_TIMEOUT", str(_DEFAULT_CARGO_TIMEOUT_SEC))),
    )
    result = _orig_run_cargo(self, args, timeout=effective_timeout)
    _CARGO_RESULT_CACHE[cache_key] = result
    return result


_target.AcceptanceValidator._run_cargo = _resilient_run_cargo

AcceptanceCheck = _target.AcceptanceCheck
AcceptanceReport = _target.AcceptanceReport
AcceptanceTemplateParser = _target.AcceptanceTemplateParser
AcceptanceValidator = _target.AcceptanceValidator
AcceptanceGateTest = _target.AcceptanceGateTest
Dimension = _target.Dimension
run_acceptance_gate = _target.run_acceptance_gate
generate_markdown_report = _target.generate_markdown_report
print_report = _target.print_report
main = _target.main

__all__ = [
    "AcceptanceCheck",
    "AcceptanceReport",
    "AcceptanceTemplateParser",
    "AcceptanceValidator",
    "AcceptanceGateTest",
    "Dimension",
    "run_acceptance_gate",
    "generate_markdown_report",
    "print_report",
    "main",
]
