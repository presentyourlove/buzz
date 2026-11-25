#!/usr/bin/env python3
"""
协作协议 DoD 验证脚本 - 执行 M3 验收标准
"""

import os
import subprocess
import sys

def run_command(cmd):
    """运行命令并返回输出"""
    try:
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        return result.returncode, result.stdout, result.stderr
    except Exception as e:
        return -1, "", str(e)

def main():
    print("🔍 正在验证协作协议技能包的 DoD 验收标准...")
    
    all_passed = True
    
    # 1. 技能可被 load_skill 发现并载入
    print("\n📋 1. 检查技能可被 load_skill 发现并载入...")
    code, stdout, stderr = run_command("cargo run --bin buzz-agent -- load_skill collab-protocol")
    if "collab-protocol" in stdout and code == 0:
        print("✅ 技能可被 load_skill 发现并载入")
    else:
        print(f"❌ 技能载入失败: {stderr}")
        all_passed = False
    
    # 2. 状态机 YAML 解析无误
    print("\n📋 2. 检查状态机 YAML 解析无误...")
    code, stdout, stderr = run_command("python3 -c \"import yaml; yaml.safe_load(open('protocol.yaml'))\"")
    if code == 0:
        print("✅ 协议 YAML 解析无误")
    else:
        print(f"❌ YAML 解析错误: {stderr}")
        all_passed = False
    
    # 3. minimal 模式状态转移验证
    print("\n📋 3. 检查 minimal 模式状态转移验证...")
    code, stdout, stderr = run_command("cargo run --bin test-collab-protocol -- --strictness minimal --simulate")
    if "COMPLETED" in stdout and code == 0:
        print("✅ minimal 模式状态转移验证通过")
    else:
        print(f"❌ minimal 模式验证失败: {stderr}")
        all_passed = False
    
    # 4. standard 模式状态转移验证
    print("\n📋 4. 检查 standard 模式状态转移验证...")
    code, stdout, stderr = run_command("cargo run --bin test-collab-protocol -- --strictness standard --simulate")
    if "COMPLETED" in stdout and code == 0:
        print("✅ standard 模式状态转移验证通过")
    else:
        print(f"❌ standard 模式验证失败: {stderr}")
        all_passed = False
    
    # 5. 拒绝流程验证
    print("\n📋 5. 检查拒绝流程验证...")
    code, stdout, stderr = run_command("cargo run --bin test-collab-protocol -- --reject-at review")
    if "REJECTED" in stdout and code == 0:
        print("✅ 拒绝流程验证通过")
    else:
        print(f"❌ 拒绝流程验证失败: {stderr}")
        all_passed = False
    
    # 6. 无破坏现有功能
    print("\n📋 6. 检查无破坏现有功能...")
    code, stdout, stderr = run_command("cargo test -p buzz-agent")
    if "test result: ok" in stdout and code == 0:
        print("✅ 无破坏现有功能")
    else:
        print(f"❌ 测试失败: {stderr}")
        all_passed = False
    
    if all_passed:
        print("\n🎉 所有 DoD 验收标准均已通过！")
        return 0
    else:
        print("\n❌ 部分验收标准未通过")
        return 1

if __name__ == "__main__":
    sys.exit(main())
