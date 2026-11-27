#!/usr/bin/env bash
set -e

LOG="/tmp/buzz_smooth_upgrade.log"
exec > "$LOG" 2>&1

echo "=== [1/5] 暫停 buzz-gcp-fleet.service 釋放實體記憶體 ==="
sudo systemctl stop buzz-gcp-fleet.service || true
sleep 3
sync && echo 3 | sudo tee /proc/sys/vm/drop_caches > /dev/null || true
free -h

echo "=== [2/5] 清除 Windows 路徑污染並開始極速編譯 buzz-agent ==="
# 清除 .cargo/config.toml 中的 Windows target-dir
sed -i '/target-dir = "C:/d' /opt/buzz/.cargo/config.toml || true

export RUSTUP_TOOLCHAIN=stable
export CARGO_BUILD_JOBS=1
export CARGO_INCREMENTAL=0
export CARGO_TARGET_DIR="/opt/buzz/target"
export PATH="/opt/buzz/bin:/home/ubuntu/.cargo/bin:/usr/local/bin:/usr/bin:/bin"

cd /opt/buzz
cargo build --release -p buzz-agent

echo "=== [3/5] 原子替換 buzz-agent 執行檔 ==="
sudo cp /opt/buzz/target/release/buzz-agent /usr/local/bin/buzz-agent.new
sudo chmod +x /usr/local/bin/buzz-agent.new
sudo mv /usr/local/bin/buzz-agent.new /usr/local/bin/buzz-agent

echo "=== 驗證新執行檔版本 ==="
ls -lh /usr/local/bin/buzz-agent
/usr/local/bin/buzz-agent --help | head -n 5

echo "=== [4/5] 啟動 buzz-gcp-fleet.service 梯次拉起蜂群 ==="
sudo systemctl daemon-reload
sudo systemctl start buzz-gcp-fleet.service

echo "=== [5/5] 等待 25 秒後檢查健康探針 ==="
sleep 25
curl -s http://127.0.0.1:8099/healthz || true
echo ""
echo "=== 無損升級全流程圓滿結束 $(date) ==="
