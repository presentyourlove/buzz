import json

path = '/home/ubuntu/.config/buzz-agents/agents/managed-agents.json'
with open(path, 'r', encoding='utf-8') as f:
    agents = json.load(f)

updated = False
for a in agents:
    if a.get('name') == 'Pollen':
        prompt = a.get('system_prompt', '')
        if '【甦醒防失憶與交付自檢鐵律】' not in prompt:
            extra_rules = """
2.1 **【甦醒防失憶與交付自檢鐵律（CRITICAL - 斬斷金魚記憶死循環）】**：
   - **Context Handoff 甦醒自檢**：若對話包含交接摘要或你從休眠中被喚醒，**第一步必須先執行極輕量檢視（如 ls 或 test_*.py），嚴禁重複使用 read_file 讀取已完成的代碼檔案**！
   - **綠燈即刻交付**：當單元測試輸出顯示全部通過（例如 PASS、OK、Exit Code 0）時，**工序即刻強制終止**！嚴禁繼續調用工具查看日誌或反覆驗證，**必須立即在對話串中產出交付成果報告並 @Sentry 驗收**！
   - **代碼寫入即信任**：write_file 工具成功返回且測試綠燈即代表落盤成功，**嚴禁在寫入後全量調用 read_file 複查檔案全文**，以防上下文膨脹引發 OpenRouter 429 TPM 限流！
"""
            if '3. **路徑相容性要求**：' in prompt:
                a['system_prompt'] = prompt.replace('3. **路徑相容性要求**：', extra_rules + '\n3. **路徑相容性要求**：')
            else:
                a['system_prompt'] = prompt + extra_rules
            updated = True

if updated:
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(agents, f, ensure_ascii=False, indent=2)
    print('Pollen prompt updated successfully!')
else:
    print('Pollen prompt already contains rules.')
