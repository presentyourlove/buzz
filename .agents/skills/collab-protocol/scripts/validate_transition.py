#!/usr/bin/env python3
"""
状态转移验证脚本 - 用于验证协作协议状态机转移的有效性
"""

import sys
import yaml

def validate_transition_config():
    """验证 protocol.yaml 配置的有效性"""
    try:
        with open('protocol.yaml', 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
        
        # 验证基本结构
        required_fields = ['version', 'initial_state', 'states']
        for field in required_fields:
            if field not in config:
                print(f"❌ 缺少必需字段: {field}")
                return False
        
        # 验证状态定义
        states = {state['id'] for state in config['states']}
        
        # 验证初始状态存在
        if config['initial_state'] not in states:
            print(f"❌ 初始状态 {config['initial_state']} 不存在于状态定义中")
            return False
        
        # 验证所有转移目标状态存在
        for state in config['states']:
            for transition in state.get('transitions', []):
                if transition['target'] not in states:
                    print(f"❌ 状态 {state['id']} 的转移目标 {transition['target']} 不存在")
                    return False
        
        print("✅ 协议配置验证通过")
        return True
        
    except yaml.YAMLError as e:
        print(f"❌ YAML 解析错误: {e}")
        return False
    except FileNotFoundError:
        print("❌ 未找到 protocol.yaml 文件")
        return False
    except Exception as e:
        print(f"❌ 验证过程中出现错误: {e}")
        return False

if __name__ == "__main__":
    print("🔍 正在验证协作协议状态机配置...")
    success = validate_transition_config()
    sys.exit(0 if success else 1)
