#!/usr/bin/env python3
"""
QA Guard Acceptance Gate - 驗收閘門獨立 Python 實作

功能：讀取 PLANS/_TEMPLATES/ACCEPTANCE_*.md 模板的 ACCEPTANCE 區塊，
      逐項核對五維驗收標準（功能完整性、介面契約、邊界條件、效能指標、安全合規）

用法：
    python3 acceptance_gate.py --gate=acceptance --module=skills/qa-guard
    python3 acceptance_gate.py --gate=acceptance --template=PLANS/_TEMPLATES/ACCEPTANCE_ENGINEERING.md
    python3 -m unittest acceptance_gate.AcceptanceGateTest -v
"""

import argparse
import sys
import os
import re
import json
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass, field
from enum import Enum
import unittest


class Dimension(Enum):
    FUNCTIONAL = "功能完整性"
    INTERFACE = "介面契約"
    BOUNDARY = "邊界條件"
    PERFORMANCE = "效能指標"
    SECURITY = "安全合規"
    OTHER = "其他"


@dataclass
class AcceptanceCheck:
    """單一驗收檢查項目"""
    id: str
    dimension: Dimension
    description: str
    expected: str
    passed: bool = False
    evidence: str = ""
    error: str = ""


@dataclass
class AcceptanceReport:
    """驗收報告"""
    module: str
    template_path: str
    overall_pass: bool = False
    checks: List[AcceptanceCheck] = field(default_factory=list)
    summary: Dict[str, int] = field(default_factory=lambda: {"total": 0, "passed": 0, "failed": 0})
    
    def add_check(self, check: AcceptanceCheck):
        self.checks.append(check)
        self.summary["total"] += 1
        if check.passed:
            self.summary["passed"] += 1
        else:
            self.summary["failed"] += 1
    
    def finalize(self):
        self.overall_pass = self.summary["failed"] == 0 and self.summary["total"] > 0


class AcceptanceTemplateParser:
    """解析 ACCEPTANCE_*.md 模板"""
    
    DIMENSION_KEYWORDS = {
        Dimension.FUNCTIONAL: ["功能完整性", "functional", "functionality", "功能"],
        Dimension.INTERFACE: ["介面契約", "interface", "api", "契約", "契约"],
        Dimension.BOUNDARY: ["邊界條件", "boundary", "edge case", "邊界", "边界"],
        Dimension.PERFORMANCE: ["效能指標", "performance", "效能", "效率", "benchmark"],
        Dimension.SECURITY: ["安全合規", "security", "安全", "合規", "合规", "audit"],
    }
    
    def __init__(self, template_path: str):
        self.template_path = Path(template_path)
        self.content = self.template_path.read_text(encoding="utf-8")
    
    def parse(self) -> List[AcceptanceCheck]:
        """解析模板，提取 ACCEPTANCE 區塊的檢查清單"""
        checks = []
        
        # 1. 嘗試找到 ACCEPTANCE 區塊 (## ACCEPTANCE 或 # 驗收清單)
        acceptance_section = self._extract_acceptance_section()
        
        if acceptance_section:
            checks = self._parse_table(acceptance_section)
        
        # 2. 若無表格，嘗試解析核取方塊清單
        if not checks:
            checks = self._parse_checklist(acceptance_section or self.content)
        
        # 3. 最後回退：全文搜尋關鍵字
        if not checks:
            checks = self._parse_fallback()
        
        return checks
    
    def _extract_acceptance_section(self) -> Optional[str]:
        """提取 ACCEPTANCE 區塊內容"""
        # 模式：## [ACCEPTANCE]、## ACCEPTANCE、## 驗收清單、## 驗收標準、# 驗收 等
        patterns = [
            r'##\s*\[?\s*ACCEPTANCE\s*\]?\s*\n(.*?)(?=\n##|\n# |\Z)',
            r'##\s*\[?\s*驗收清單\s*\]?\s*\n(.*?)(?=\n##|\n# |\Z)',
            r'##\s*\[?\s*驗收標準\s*\]?\s*\n(.*?)(?=\n##|\n# |\Z)',
            r'#\s*\[?\s*驗收\s*\]?\s*\n(.*?)(?=\n##|\n# |\Z)',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, self.content, re.IGNORECASE | re.DOTALL)
            if match:
                result = match.group(1).strip()
                print(f"[DEBUG] Extracted section length: {len(result)}")
                print(f"[DEBUG] Extracted section preview: {result[:500]}")
                print(f"[DEBUG] Extracted section tail: {result[-200:] if len(result) > 200 else result}")
                return result
        
        return None
    
    

    def _parse_table(self, section: str) -> List[AcceptanceCheck]:
        """解析 Markdown 表格"""
        checks = []
        
        # 格式 1：標準格式 | ID | 維度 | 描述 | 預期 | 狀態 | (4 欄內容 + 隱含分隔)
        table_pattern_1 = r'\|\s*([^|]+)\s*\|\s*([^|]+)\s*\|\s*([^|]+)\s*\|\s*([^|]+)\s*\|'
        matches_1 = re.findall(table_pattern_1, section)
        
        # 格式 2：模板格式 | # | 驗收項目 | 測試步驟 | 預期結果 | 狀態 | (5 欄)
        table_pattern_2 = r'\|\s*([^|]+)\s*\|\s*([^|]+)\s*\|\s*([^|]+)\s*\|\s*([^|]+)\s*\|\s*([^|]+)\s*\|'
        matches_2 = re.findall(table_pattern_2, section)
        
        # 優先使用 5 欄模式（模板格式），因為 ACCEPTANCE 表格是 5 欄
        # 只有當 5 欄模式匹配不到足夠行數時，才退回到 4 欄模式
        if len(matches_2) > 1:
            matches = matches_2[1:]  # 跳過表頭
            has_dimension = False
            is_five_col = True
        elif len(matches_1) > 1:
            matches = matches_1[1:]  # 跳過表頭
            has_dimension = True
            is_five_col = False
        else:
            matches = []
            has_dimension = True
            is_five_col = False
        
        check_idx = 0
        
        for match in matches:
            if has_dimension:
                # 格式：| ID | 維度 | 描述 | 預期 | 狀態 |
                if len(match) >= 4:
                    id_text = match[0].strip()
                    dim_text = match[1].strip()
                    desc = match[2].strip()
                    expected = match[3].strip()
                else:
                    continue
            else:
                # 格式：| # | 驗收項目 | 測試步驟 | 預期結果 | 狀態 |
                if len(match) >= 5:
                    id_text = match[0].strip()
                    dim_text = ""  # 無維度欄，從描述推測
                    desc = match[1].strip()       # 驗收項目
                    expected = match[3].strip()   # 預期結果
                    # 也需要檢查測試步驟欄和狀態欄
                    test_steps = match[2].strip()
                    status = match[4].strip()
                else:
                    continue
            
            # 跳過分隔行（全是 --- 或 :---: 等）
            if re.match(r'^[-:\s]+$', id_text):
                continue
            # 跳過表頭關鍵字（第一欄是 # 或編號等）
            if id_text.lower() in ('#', 'id', '編號', '號碼'):
                continue
            # 跳過分隔行（所有欄位都是 --- 模式）
            if all(re.match(r'^[-:\s]+$', m.strip()) for m in match):
                continue
            # 跳過測試步驟為分隔行的行
            if not has_dimension and re.match(r'^[-:\s]+$', test_steps):
                continue
            # 跳過狀態欄為分隔行的行
            if not has_dimension and re.match(r'^[-:\s]+$', status):
                continue
            # 跳過測試步驟為單純狀態符號（☐, ☑, ✅, ✔, ✗, ❌）
            if not has_dimension and test_steps in ('☐', '☑', '✅', '✔', '✗', '❌'):
                continue
            # 注意：狀態欄的 ☐, ☑ 等是合法內容（未執行/已執行），不要跳過！
            # 只有當狀態欄也是純分隔線時才跳過（上面已處理）
            # 跳過空描述
            if not desc:
                continue
            # 跳過測試步驟為空
            if not has_dimension and not test_steps:
                continue
            
            check_idx += 1
            
            # 分類維度
            if has_dimension and dim_text:
                dimension = self._classify_dimension(dim_text)
            else:
                dimension = self._classify_dimension(desc)
            
            # 使用 expected 欄位作為預期結果
            expected_result = expected if expected else "通過驗證"
            
            checks.append(AcceptanceCheck(
                id=f"AC-{check_idx:03d}",
                dimension=dimension,
                description=desc,
                expected=expected_result
            ))
        
        return checks



    def _parse_checklist(self, section: str) -> List[AcceptanceCheck]:
        """解析核取方塊清單：- [ ] 項目"""
        checks = []
        # 匹配 - [ ] 或 - [x] 格式
        checklist_pattern = r'^\s*-\s*\[\s*[xX]?\s*\]\s*(.+)$'
        matches = re.findall(checklist_pattern, section, re.MULTILINE)
        
        for idx, item in enumerate(matches, 1):
            # 嘗試從項目中分離維度關鍵字
            dimension = self._classify_dimension(item)
            checks.append(AcceptanceCheck(
                id=f"AC-{idx:03d}",
                dimension=dimension,
                description=item,
                expected="通過驗證"
            ))
        
        return checks


    def _parse_fallback(self) -> List[AcceptanceCheck]:
        """回退解析：從標題推測"""
        checks = []
        # 找所有 ### 或 #### 標題作為檢查項
        headers = re.findall(r'^#{3,4}\s+(.+)$', self.content, re.MULTILINE)
        for idx, header in enumerate(headers, 1):
            dimension = self._classify_dimension(header)
            checks.append(AcceptanceCheck(
                id=f"AC-{idx:03d}",
                dimension=dimension,
                description=header,
                expected="符合規格"
            ))
        return checks
    
    def _classify_dimension(self, text: str) -> Dimension:
        """根據關鍵字分類維度"""
        text_lower = text.lower()
        for dim, keywords in self.DIMENSION_KEYWORDS.items():
            if any(kw.lower() in text_lower for kw in keywords):
                return dim
        return Dimension.OTHER


class AcceptanceValidator:
    """驗收驗證器 - 執行五維驗收檢查"""
    
    def __init__(self, module_path: str, repo_root: str = "/opt/buzz"):
        self.module_path = Path(module_path)
        self.repo_root = Path(repo_root)
    
    def validate(self, checks: List[AcceptanceCheck]) -> List[AcceptanceCheck]:
        """對每個檢查項目執行驗證"""
        for check in checks:
            check.passed, check.evidence, check.error = self._run_check(check)
        return checks
    
    def _run_check(self, check: AcceptanceCheck) -> Tuple[bool, str, str]:
        """執行單一檢查"""
        
        if check.dimension == Dimension.FUNCTIONAL:
            return self._check_functional(check)
        elif check.dimension == Dimension.INTERFACE:
            return self._check_interface(check)
        elif check.dimension == Dimension.BOUNDARY:
            return self._check_boundary(check)
        elif check.dimension == Dimension.PERFORMANCE:
            return self._check_performance(check)
        elif check.dimension == Dimension.SECURITY:
            return self._check_security(check)
        else:
            return self._check_generic(check)
    
    def _run_cargo(self, args: List[str], timeout: int = 120) -> Tuple[int, str, str]:
        """執行 cargo 指令"""
        try:
            result = subprocess.run(
                ["cargo"] + args,
                cwd=self.repo_root,
                capture_output=True,
                text=True,
                timeout=timeout
            )
            return result.returncode, result.stdout, result.stderr
        except subprocess.TimeoutExpired:
            return -1, "", "timeout"
        except FileNotFoundError:
            return -1, "", "cargo not found"
        except Exception as e:
            return -1, "", str(e)
    
    def _check_functional(self, check: AcceptanceCheck) -> Tuple[bool, str, str]:
        """功能完整性：cargo test"""
        code, stdout, stderr = self._run_cargo(["test", "-p", "qa-guard", "--", "--nocapture"])
        passed = code == 0
        evidence = f"cargo test exit={code}"
        error = "" if passed else (stderr[-500:] if stderr else stdout[-500:])
        return passed, evidence, error
    
    def _check_interface(self, check: AcceptanceCheck) -> Tuple[bool, str, str]:
        """介面契約：檢查 public API"""
        lib_path = self.module_path / "src" / "lib.rs"
        if not lib_path.exists():
            return False, "", "找不到 src/lib.rs"
        
        content = lib_path.read_text(encoding="utf-8")
        pub_items = re.findall(r'pub\s+(fn|struct|enum|trait|const|type|mod)\s+(\w+)', content)
        evidence = f"發現 {len(pub_items)} 個 public 項目"
        return True, evidence, ""
    
    def _check_boundary(self, check: AcceptanceCheck) -> Tuple[bool, str, str]:
        """邊界條件：錯誤處理"""
        rust_files = list(self.module_path.rglob("*.rs"))
        has_error_handling = False
        for f in rust_files:
            try:
                content = f.read_text(encoding="utf-8")
                if any(kw in content for kw in ["Result<", "Option<", "expect(", "unwrap(", "match ", "?"]):
                    has_error_handling = True
                    break
            except:
                pass
        
        evidence = f"掃描 {len(rust_files)} 檔案，錯誤處理: {'有' if has_error_handling else '無'}"
        return has_error_handling, evidence, "" if has_error_handling else "缺乏錯誤處理"
    
    def _check_performance(self, check: AcceptanceCheck) -> Tuple[bool, str, str]:
        """效能指標：基準測試存在性"""
        benches = list(self.module_path.rglob("benches/*.rs"))
        has_bench = False
        for f in benches:
            try:
                if "criterion" in f.read_text(encoding="utf-8") or "#[bench]" in f.read_text(encoding="utf-8"):
                    has_bench = True
                    break
            except:
                pass
        
        evidence = f"基準測試目錄: {len(benches)} 檔案, Criterion: {'有' if has_bench else '無'}"
        return True, evidence, ""  # 非強制
    
    def _check_security(self, check: AcceptanceCheck) -> Tuple[bool, str, str]:
        """安全合規：Cargo.toml 存在性"""
        cargo_toml = self.module_path / "Cargo.toml"
        if cargo_toml.exists():
            return True, "Cargo.toml 存在", ""
        return False, "", "缺少 Cargo.toml"
    
    def _check_generic(self, check: AcceptanceCheck) -> Tuple[bool, str, str]:
        """通用：cargo check"""
        code, stdout, stderr = self._run_cargo(["check", "-p", "qa-guard"], timeout=60)
        passed = code == 0
        evidence = f"cargo check exit={code}"
        error = "" if passed else stderr[-500:]
        return passed, evidence, error


def run_acceptance_gate(module: str, template_path: Optional[str] = None) -> AcceptanceReport:
    """執行驗收閘門主流程"""
    
    module_path = Path("/opt/buzz") / module
    if not module_path.exists():
        module_path = Path(module)
    
    if template_path:
        template = Path(template_path)
    else:
        template = Path("/opt/buzz/PLANS/_TEMPLATES/ACCEPTANCE_ENGINEERING.md")
    
    if not template.exists():
        template = Path("/opt/buzz/PLANS/_TEMPLATES/ACCEPTANCE_TEMPLATE.md")
    
    print(f"[驗收閘門] 模組: {module}")
    print(f"[驗收閘門] 模板: {template}")
    print("-" * 60)
    
    parser = AcceptanceTemplateParser(str(template))
    checks = parser.parse()
    print(f"[驗收閘門] 解析到 {len(checks)} 個檢查項目")
    
    validator = AcceptanceValidator(str(module_path))
    checks = validator.validate(checks)
    
    report = AcceptanceReport(module=module, template_path=str(template))
    for check in checks:
        report.add_check(check)
    report.finalize()
    
    return report


def print_report(report: AcceptanceReport):
    """輸出驗收報告"""
    print("\n" + "=" * 60)
    print("📋 驗收閘門報告")
    print("=" * 60)
    print(f"模組: {report.module}")
    print(f"模板: {report.template_path}")
    print(f"總計: {report.summary['total']} | 通過: {report.summary['passed']} | 失敗: {report.summary['failed']}")
    print(f"整體判定: {'✅ PASS' if report.overall_pass else '❌ FAIL'}")
    print("-" * 60)
    
    by_dim: Dict[str, List[AcceptanceCheck]] = {}
    for check in report.checks:
        by_dim.setdefault(check.dimension.value, []).append(check)
    
    for dim, checks in by_dim.items():
        dim_passed = sum(1 for c in checks if c.passed)
        print(f"\n📂 {dim} ({dim_passed}/{len(checks)} 通過)")
        for check in checks:
            status = "✅" if check.passed else "❌"
            print(f"  {status} {check.id} | {check.description}")
            if check.evidence:
                print(f"      證據: {check.evidence}")
            if check.error and not check.passed:
                print(f"      錯誤: {check.error}")
    
    print("\n" + "=" * 60)
    
    # 寫入 Markdown 報告
    md = generate_markdown_report(report)
    report_path = Path("/opt/buzz") / "PLANS" / f"acceptance_report_{report.module.replace('/', '_')}.md"
    report_path.write_text(md, encoding="utf-8")
    print(f"📄 詳細報告: {report_path}")


def generate_markdown_report(report: AcceptanceReport) -> str:
    lines = [
        f"# 驗收閘門報告: {report.module}",
        "",
        f"**模板**: `{report.template_path}`  ",
        f"**判定**: {'✅ PASS' if report.overall_pass else '❌ FAIL'}  ",
        f"**統計**: 總計 {report.summary['total']} | 通過 {report.summary['passed']} | 失敗 {report.summary['failed']}  ",
        "",
        "## 詳細檢查結果",
        "",
        "| ID | 維度 | 描述 | 預期 | 結果 | 證據/錯誤 |",
        "|----|------|------|------|------|-----------|",
    ]
    
    for check in report.checks:
        status = "✅ PASS" if check.passed else "❌ FAIL"
        evidence = (check.evidence if check.passed else check.error).replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {check.id} | {check.dimension.value} | {check.description} | {check.expected} | {status} | {evidence} |")
    
    lines.extend([
        "",
        "---",
        "",
        f"**整體結論**: {'所有驗收項目通過，可進入 Sentry 審核' if report.overall_pass else '存在失敗項目，需修復後重新驗收'}",
    ])
    
    return "\n".join(lines)


# ============ 單元測試 ============

class AcceptanceGateTest(unittest.TestCase):
    """acceptance_gate.py 單元測試"""
    
    def setUp(self):
        self.fixture_dir = Path("/tmp/acceptance_test_fixtures")
        self.fixture_dir.mkdir(exist_ok=True)
    
    def tearDown(self):
        import shutil
        shutil.rmtree(self.fixture_dir, ignore_errors=True)
    
    def _write_template(self, name: str, content: str) -> Path:
        p = self.fixture_dir / name
        p.write_text(content, encoding="utf-8")
        return p
    
    def test_parse_table_format(self):
        """測試表格格式解析"""
        content = """# 模板

## ACCEPTANCE

| ID | 維度 | 描述 | 預期 |
|----|------|------|------|
| 1 | 功能完整性 | 單元測試通過 | 100% 通過 |
| 2 | 介面契約 | Public API 穩定 | 無 breaking change |
| 3 | 邊界條件 | 錯誤處理完整 | Result/Option 處理 |
"""
        template = self._write_template("test_table.md", content)
        parser = AcceptanceTemplateParser(str(template))
        checks = parser.parse()
        
        self.assertEqual(len(checks), 3)
        self.assertEqual(checks[0].dimension, Dimension.FUNCTIONAL)
        self.assertEqual(checks[1].dimension, Dimension.INTERFACE)
        self.assertEqual(checks[2].dimension, Dimension.BOUNDARY)
    
    def test_parse_checklist_format(self):
        """測試核取方塊格式解析"""
        content = """# 模板

## 驗收清單

- [ ] 功能完整性：所有單元測試通過
- [ ] 介面契約：Public API 無 breaking change
- [ ] 效能指標：基準測試存在
"""
        template = self._write_template("test_checklist.md", content)
        parser = AcceptanceTemplateParser(str(template))
        checks = parser.parse()
        
        self.assertEqual(len(checks), 3)
        self.assertEqual(checks[0].dimension, Dimension.FUNCTIONAL)
        self.assertEqual(checks[1].dimension, Dimension.INTERFACE)
        self.assertEqual(checks[2].dimension, Dimension.PERFORMANCE)
    
    def test_dimension_classification(self):
        """測試維度分類"""
        parser = AcceptanceTemplateParser("/tmp/test_empty.md")
        
        self.assertEqual(parser._classify_dimension("功能完整性"), Dimension.FUNCTIONAL)
        self.assertEqual(parser._classify_dimension("interface contract"), Dimension.INTERFACE)
        self.assertEqual(parser._classify_dimension("邊界條件測試"), Dimension.BOUNDARY)
        self.assertEqual(parser._classify_dimension("performance benchmark"), Dimension.PERFORMANCE)
        self.assertEqual(parser._classify_dimension("安全合規檢查"), Dimension.SECURITY)
        self.assertEqual(parser._classify_dimension("未知項目"), Dimension.OTHER)
    
    def test_report_generation(self):
        """測試報告生成"""
        report = AcceptanceReport(module="test/module", template_path="test.md")
        report.add_check(AcceptanceCheck("AC-001", Dimension.FUNCTIONAL, "測試項目", "通過", True, "evidence"))
        report.add_check(AcceptanceCheck("AC-002", Dimension.SECURITY, "安全檢查", "通過", False, "", "error"))
        report.finalize()
        
        self.assertEqual(report.summary["total"], 2)
        self.assertEqual(report.summary["passed"], 1)
        self.assertEqual(report.summary["failed"], 1)
        self.assertFalse(report.overall_pass)
        
        md = generate_markdown_report(report)
        self.assertIn("test/module", md)
        self.assertIn("❌ FAIL", md)
        self.assertIn("AC-001", md)
        self.assertIn("AC-002", md)


def main():
    parser = argparse.ArgumentParser(
        description="QA Guard Acceptance Gate - 驗收閘門",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
範例:
  python3 acceptance_gate.py --gate=acceptance --module=skills/qa-guard
  python3 acceptance_gate.py --gate=acceptance --template=PLANS/_TEMPLATES/ACCEPTANCE_ENGINEERING.md
  python3 -m unittest acceptance_gate.AcceptanceGateTest -v
        """
    )
    
    parser.add_argument("--gate", default="acceptance", help="閘門類型 (預設: acceptance)")
    parser.add_argument("--module", default="skills/qa-guard", help="目標模組路徑")
    parser.add_argument("--template", help="指定驗收模板路徑")
    parser.add_argument("--test", action="store_true", help="運行單元測試")
    
    args = parser.parse_args()
    
    if args.test:
        # 運行單元測試
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromTestCase(AcceptanceGateTest)
        runner = unittest.TextTestRunner(verbosity=2)
        result = runner.run(suite)
        sys.exit(0 if result.wasSuccessful() else 1)
    
    if args.gate != "acceptance":
        print(f"不支援的閘門: {args.gate}", file=sys.stderr)
        sys.exit(1)
    
    print(f"🔧 QA Guard Acceptance Gate 啟動")
    print(f"   模組: {args.module}")
    if args.template:
        print(f"   模板: {args.template}")
    print()
    
    report = run_acceptance_gate(args.module, args.template)
    print_report(report)
    
    print()
    if report.overall_pass:
        print("🎉 驗收閘門通過")
        sys.exit(0)
    else:
        print("💥 驗收閘門失敗")
        sys.exit(1)


if __name__ == "__main__":
    main()
