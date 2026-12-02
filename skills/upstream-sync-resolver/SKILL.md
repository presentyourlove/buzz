# upstream-sync-resolver 技能清單

## 基本信息
- **技能名稱**: `upstream-sync-resolver`
- **版本**: `1.0.0`
- **類型**: `python`
- **描述**: Buzz 官方雙軌無損同步與版本升級技能 —— Git 歷程提煉、衝突自癒、版本語義化
- **作者**: Pollen
- **許可證**: MIT

## 入口點
- **CLI**: `src/main.py` (提供 `sync`、`resolve`、`status`、`history`、`version` 子命令)
- **Python API**: `from src.sync_resolver import UpstreamSyncResolver`

## 依賴
- `gitpython>=3.1.0`
- `semver>=3.0.0`
- `pyyaml>=6.0`
- `packaging>=23.0`

## 配置
```yaml
upstream_repo: "https://github.com/block/buzz.git"
local_repo: "/opt/buzz"
sync_branches:
  - "main"
  - "release/*"
conflict_strategy: "semantic_merge"  # semantic_merge | manual | upstream_wins | local_wins
version_policy: "semver"  # semver | calver
auto_tag: true
backup_before_sync: true
```

## 功能特性
1. **雙軌同步** - 同時追蹤官方上游與本地客製化分支
2. **Git 歷程無損提煉** - 完整保留提交歷史、簽名、標籤
3. **語義化版本衝突自癒** - 基於 SemVer 的智能合併策略
4. **衝突檢測與分類** - 自動識別語義衝突 vs 文本衝突
5. **版本升級路徑規劃** - 自動生成升級遷移計劃

## 驗收條件
1. `buzz skill install upstream-sync-resolver` 成功安裝
2. 支援雙軌同步（官方上游 + 本地客製化）、Git 歷程無損提煉、語義化版本衝突自癒
3. 產出規格文檔至 `PLANS/` 並標註 `READY_FOR_SENTRY_REVIEW`

## 測試
```bash
cd /opt/buzz/skills/upstream-sync-resolver && python tests/test_upstream_sync_resolver.py
```
