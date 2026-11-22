# 技能使用說明文件樣板 (Skill README Template)

本文件為所有 Buzz 特工技能之標準 `README.md` 規範與樣板。新技能開發必須以此為基礎建立。

---

## 📖 技能簡介 (Overview)
- **技能名稱**：`example-skill-name`
- **所屬階層**：`Core` / `Analytical` / `Operational` / `Collaboration`
- **版本**：v1.0.0
- **主要維護特工**：Honey2 / Pollen / Sentry
- **一語說明**：簡述此技能的主要職責與解決的痛點。

---

## 🛠️ 環境需求與相依性 (Prerequisites & Dependencies)
- Python 3.10+ / Rust 1.75+
- 必備工具權限：`read_file`, `write_file`, `edit_file`, `shell`
- 必要環境變數：無特殊要求（禁止要求硬編碼金鑰）

---

## 🚀 使用指南 (Usage Guide)

### 1. 特工動態載入方式 (pstack 延遲載入)
由於本技能已標記 `disable-model-invocation: true`，在特工開場對話時不會預先載入，以節約 Tokens。
若需在對話或腳本中調用：
```python
from skills.resolver import SkillResolver

resolver = SkillResolver()
skill_info = resolver.get_skill("example-skill-name")
skill_content = resolver.load_skill_content("example-skill-name")
```

### 2. 使用者手動觸發
於 Buzz ACP 或特工終端機直接輸入：
```bash
/example-skill-name --target_path "docs/sample.md" --mode standard
```

---

## 📂 檔案清冊與結構 (Directory Structure)
```
example-skill-name/
├── SKILL.md       # 技能元資料、啟動條件與 SOP 規範
├── README.md      # 使用說明與調試指南（本文件）
├── handoff.md     # 產出移交契約與驗收協議
└── scripts/       # 相關腳本工具（如有）
```

---

## 🧪 測試與驗證 (Testing & Validation)
- 語法測試：`python -m py_compile scripts/*.py`
- 門禁檢驗：`buzz pack triple-gate --path . --timeout 60`
