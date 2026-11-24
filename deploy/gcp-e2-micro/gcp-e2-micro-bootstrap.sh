#!/usr/bin/env bash
# ==============================================================================
# GCP Free Tier (e2-micro: 2 vCPU / 1GB RAM / 30GB Disk) Buzz 24/7 一鍵初始化腳本
# 適用系統：Ubuntu 22.04 LTS / Ubuntu 24.04 LTS (x86_64)
# ==============================================================================
set -euo pipefail

BUZZ_ROOT="${BUZZ_ROOT:-/opt/buzz}"
OBSIDIAN_ROOT="${OBSIDIAN_ROOT:-/opt/buzz-obsidian}"
AGENTS_DIR="${HOME}/.config/buzz-agents"
DOT_BUZZ="${HOME}/.buzz"
BUNDLE_PATH="${1:-${HOME}/buzz_gcp_cloud_bundle.tar.gz}"

echo "=================================================================="
echo "   🚀 Buzz AI 9-Agent Fleet — GCP e2-micro (1GB RAM) 初始化啟動"
echo "=================================================================="

# 1. 設定 ZRAM 記憶體壓縮 + 4GB Swap（1GB RAM 必備防 OOM 護城河）
echo "[1/6] 正在配置 ZRAM 與 4GB Swap 虛擬記憶體..."
sudo apt-get update -y
sudo apt-get install -y curl git jq sqlite3 python3 python-is-python3 python3-pip python3-venv zram-config ripgrep unzip || true

if [ ! -f /swapfile ]; then
    sudo fallocate -l 4G /swapfile || sudo dd if=/dev/zero of=/swapfile bs=1M count=4096
    sudo chmod 600 /swapfile
    sudo mkswap /swapfile
    sudo swapon /swapfile
    if ! grep -q "/swapfile" /etc/fstab; then
        echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
    fi
fi

# 調整核心記憶體參數：優先使用 ZRAM 壓縮，減少磁碟換頁延遲
sudo sysctl -w vm.swappiness=100 >/dev/null
sudo sysctl -w vm.vfs_cache_pressure=50 >/dev/null
if ! grep -q "vm.swappiness=100" /etc/sysctl.conf; then
    echo "vm.swappiness=100" | sudo tee -a /etc/sysctl.conf >/dev/null
    echo "vm.vfs_cache_pressure=50" | sudo tee -a /etc/sysctl.conf >/dev/null
fi

# 2. 安裝 Node.js 22 LTS (需支援 node:sqlite) 與 Python 相依套件
echo "[2/6] 正在確認 Node.js 22+ 與 Python 套件..."
if ! command -v node >/dev/null 2>&1 || [ "$(node -v | cut -d. -f1 | tr -d 'v')" -lt 22 ]; then
    curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
    sudo apt-get install -y nodejs
fi

python3 -m pip install --break-system-packages -q pytest pytest-asyncio yfinance requests 2>/dev/null || \
python3 -m pip install -q pytest pytest-asyncio yfinance requests || true

# 3. 建立專案目錄結構與權限
echo "[3/6] 正在建立目錄結構 ($BUZZ_ROOT, $OBSIDIAN_ROOT)..."
sudo mkdir -p "$BUZZ_ROOT" "$OBSIDIAN_ROOT"
sudo chown -R "$USER:$USER" "$BUZZ_ROOT" "$OBSIDIAN_ROOT"
mkdir -p "$AGENTS_DIR/agents/logs" "$DOT_BUZZ"

# 4. 還原記憶與金鑰遷移包 (buzz_gcp_cloud_bundle.tar.gz)
echo "[4/6] 正在檢查並還原雲端遷移全量包..."
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -f "$BUNDLE_PATH" ]; then
    RESTORE_PY=""
    if [ -f "${SCRIPT_DIR}/restore_cloud_migration.py" ]; then
        RESTORE_PY="${SCRIPT_DIR}/restore_cloud_migration.py"
    elif [ -f "${BUZZ_ROOT}/deploy/gcp-e2-micro/restore_cloud_migration.py" ]; then
        RESTORE_PY="${BUZZ_ROOT}/deploy/gcp-e2-micro/restore_cloud_migration.py"
    fi
    if [ -n "$RESTORE_PY" ]; then
        python3 "$RESTORE_PY" "$BUNDLE_PATH"
    else
        echo "⚠️ 找不到 restore_cloud_migration.py，略過自動解壓還原。"
    fi
else
    echo "ℹ️ 未在 $BUNDLE_PATH 找到遷移包；請上傳後執行 restore_cloud_migration.py。"
fi

# 5. 檢查 Linux x86_64 Rust 核心執行檔
echo "[5/6] 正在檢查 Buzz 核心執行檔 (/usr/local/bin/)..."
MISSING_BINS=()
for b in buzz buzz-acp buzz-agent buzz-dev-mcp; do
    if [ ! -x "/usr/local/bin/$b" ]; then
        MISSING_BINS+=("$b")
    fi
done

if [ "${#MISSING_BINS[@]}" -gt 0 ]; then
    echo "⚠️ 尚未找到執行檔: ${MISSING_BINS[*]}"
    echo "💡 請透過以下任一方式安裝（強烈建議使用方式 A，免在 1GB RAM 主機編譯）："
    echo "   方式 A：在 GitHub 私有庫觸發 'Build Linux x86_64 Binaries' Action 後下載解壓至 /usr/local/bin/"
    echo "   方式 B：低記憶體單執行緒編譯 (需約 30~50 分鐘，依賴 4GB Swap)："
    echo "           CARGO_BUILD_JOBS=1 cargo build --release -p buzz-cli -p buzz-acp -p buzz-agent -p buzz-dev-mcp"
else
    echo "✅ 全部 Buzz Linux 執行檔已就緒！"
fi

# 6. 註冊並啟動 systemd 服務 + 設定保活排程
echo "[6/6] 正在安裝 systemd 服務 (buzz-gcp-fleet.service)..."
SERVICE_SRC="${BUZZ_ROOT}/deploy/gcp-e2-micro/buzz-gcp-fleet.service"
if [ -f "$SERVICE_SRC" ]; then
    sed "s/User=ubuntu/User=${USER}/g; s/Group=ubuntu/Group=${USER}/g; s|/home/ubuntu|${HOME}|g" "$SERVICE_SRC" | \
        sudo tee /etc/systemd/system/buzz-gcp-fleet.service >/dev/null
    sudo systemctl daemon-reload
    sudo systemctl enable buzz-gcp-fleet.service
    if [ "${#MISSING_BINS[@]}" -eq 0 ]; then
        sudo systemctl restart buzz-gcp-fleet.service
        echo "🎉 buzz-gcp-fleet.service 已啟動！"
    else
        echo "ℹ️ 服務已註冊開機自啟，待補齊 /usr/local/bin/ 執行檔後執行：sudo systemctl start buzz-gcp-fleet"
    fi
fi

echo "=================================================================="
echo "   ✅ GCP e2-micro 初始化完成！可用記憶體狀態："
free -h
echo "=================================================================="
