# ==============================================================================
# Buzz GCP 零成本反向代理與日誌橋接一鍵啟動腳本 (start_zero_cost_fleet.ps1)
# ==============================================================================
# 用途：
# 1. 啟動 GCP 零成本反向代理閘道器 (IAP 隧道 + 本地代理 + SSH 反向轉發)
# 2. 啟動本機特工日誌即時同步橋接器 (同步至 Buzz Desktop UI)
# 3. 確保 GCP VM 即使無外部 IPv4 ($0/月)，也能正常接收任務並呼叫外網
# ==============================================================================

$ErrorActionPreference = "Continue"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
Set-Location $ScriptDir

Write-Host "=================================================================" -ForegroundColor Cyan
Write-Host "🚀 正在啟動 Buzz GCP 零成本反向代理與日誌同步服務..." -ForegroundColor Green
Write-Host "=================================================================" -ForegroundColor Cyan

# 啟動零成本反向代理閘道器 (背景視窗)
Start-Process -FilePath "python" -ArgumentList "scripts/gcp_zero_cost_gateway.py" -WindowStyle Hidden

Start-Sleep -Seconds 5

# 啟動日誌同步橋接器 (背景視窗)
Start-Process -FilePath "python" -ArgumentList "scripts/gcp_agent_log_bridge.py --daemon --interval 15" -WindowStyle Hidden

Write-Host "✅ 服務已在背景成功啟動！" -ForegroundColor Green
Write-Host "   - 雲端特工已透過免費 Google IAP 借用本機寬頻連線外網 ($0/月)" -ForegroundColor Gray
Write-Host "   - 本機 Buzz Desktop UI 日誌同步已常駐運行" -ForegroundColor Gray
Write-Host "=================================================================" -ForegroundColor Cyan
