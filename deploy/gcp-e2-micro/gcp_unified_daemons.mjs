#!/usr/bin/env node
/**
 * GCP e2-micro (1GB RAM) 四合一省記憶體守護引擎 (Unified Daemons)
 * 
 * 用途：
 * 在單一 Node.js V8 執行緒內（建議配合 NODE_OPTIONS="--max-old-space-size=96"）合併運行：
 * 1. Gemini Thought Proxy (:8888) - 官方金鑰補齊 + 思考簽名 + 防吞字
 * 2. OpenRouter 三層金鑰輪換守護 (每 60 秒巡檢)
 * 3. Wax Inbox 自動整理守護 (每 45 秒巡檢)
 * 4. Obsidian 第二大腦記憶同步守護 (每 300 秒同步 M1/M2/M3 並推送 GitHub)
 * 
 * 設計目的：將原本 4 個獨立 Node 進程 (~250MB RAM) 壓縮為單一進程 (~55MB RAM)，
 * 徹底適配 GCP Free Tier e2-micro 1GB RAM 限制。
 */

import path from 'node:path';
import os from 'node:os';
import { pathToFileURL } from 'node:url';
import fs from 'node:fs';

// 標記統一守護引擎模式，避免子模組各自搶跑 CLI 分支
globalThis.__GCP_UNIFIED_DAEMON__ = true;

const IS_WIN = process.platform === 'win32';
const BUZZ_ROOT = process.env.BUZZ_ROOT || (IS_WIN ? 'C:/私人/ai agent/buzz' : '/opt/buzz');
const TOOLS_DIR = path.join(BUZZ_ROOT, 'tools');
const SYNC_OBSIDIAN_DIR = process.env.SYNC_OBSIDIAN_DIR || path.join(os.homedir(), '.buzz', 'PLANS', 'sync_obsidian');

function log(tag, msg) {
  const ts = new Date().toISOString();
  console.log(`[${ts}] [UnifiedDaemon:${tag}] ${msg}`);
}

async function startAll() {
  log('INIT', `啟動 GCP e2-micro 四合一省記憶體守護引擎 (BUZZ_ROOT=${BUZZ_ROOT})`);

  // 1. 啟動 Gemini Thought Proxy (:8888)
  try {
    const proxyPath = path.join(TOOLS_DIR, 'gemini-thought-proxy.mjs');
    if (fs.existsSync(proxyPath)) {
      await import(pathToFileURL(proxyPath).href);
      log('PROXY', '已掛載 Gemini Thought Proxy (:8888)');
    } else {
      log('PROXY', `⚠️ 找不到 ${proxyPath}`);
    }
  } catch (err) {
    log('PROXY', `❌ 啟動失敗: ${err.message}`);
  }

  // 2. 啟動 OpenRouter 三層金鑰輪換守護
  try {
    const keyMgrPath = path.join(TOOLS_DIR, 'openrouter_key_manager.mjs');
    if (fs.existsSync(keyMgrPath)) {
      const keyMgr = await import(pathToFileURL(keyMgrPath).href);
      if (typeof keyMgr.runHealthCheckAndRotate === 'function') {
        await keyMgr.runHealthCheckAndRotate().catch(e => log('KEYMGR', `巡檢異常: ${e.message}`));
        setInterval(async () => {
          try {
            await keyMgr.runHealthCheckAndRotate();
          } catch (e) {
            log('KEYMGR', `定時巡檢異常: ${e.message}`);
          }
        }, 60 * 1000);
        log('KEYMGR', '已掛載 OpenRouter 三層金鑰輪換守護 (每 60 秒)');
      }
    }
  } catch (err) {
    log('KEYMGR', `❌ 啟動失敗: ${err.message}`);
  }

  // 3. 啟動 Wax Inbox 自動整理守護
  try {
    const waxPath = path.join(TOOLS_DIR, 'wax_inbox_processor.mjs');
    if (fs.existsSync(waxPath)) {
      const wax = await import(pathToFileURL(waxPath).href);
      if (typeof wax.processInboxFiles === 'function') {
        await wax.processInboxFiles().catch(e => log('WAX_INBOX', `巡檢異常: ${e.message}`));
        setInterval(async () => {
          try {
            await wax.processInboxFiles();
          } catch (e) {
            log('WAX_INBOX', `定時巡檢異常: ${e.message}`);
          }
        }, 45 * 1000);
        log('WAX_INBOX', '已掛載 Wax Inbox 自動整理守護 (每 45 秒)');
      }
    }
  } catch (err) {
    log('WAX_INBOX', `❌ 啟動失敗: ${err.message}`);
  }

  // 4. 啟動 Obsidian 第二大腦記憶同步守護
  try {
    const syncMainPath = path.join(SYNC_OBSIDIAN_DIR, 'main.mjs');
    const syncCfgLoaderPath = path.join(SYNC_OBSIDIAN_DIR, 'config-loader.mjs');
    if (fs.existsSync(syncMainPath) && fs.existsSync(syncCfgLoaderPath)) {
      const { loadConfig } = await import(pathToFileURL(syncCfgLoaderPath).href);
      const { runSyncCycle } = await import(pathToFileURL(syncMainPath).href);
      const cfg = loadConfig();
      const intervalSec = cfg.sync_intervals?.core_memory || 300;

      // 延遲 10 秒再執行首次記憶同步，避免開機瞬間搶佔 CPU/RAM
      setTimeout(async () => {
        try {
          await runSyncCycle(cfg);
        } catch (e) {
          log('OBSIDIAN', `首次同步異常: ${e.message}`);
        }
      }, 10 * 1000);

      setInterval(async () => {
        try {
          await runSyncCycle(cfg);
        } catch (e) {
          log('OBSIDIAN', `定時同步異常: ${e.message}`);
        }
      }, intervalSec * 1000);
      log('OBSIDIAN', `已掛載 Obsidian 第二大腦記憶同步守護 (每 ${intervalSec} 秒)`);
    } else {
      log('OBSIDIAN', `⚠️ 未找到 sync_obsidian 模組於 ${SYNC_OBSIDIAN_DIR}`);
    }
  } catch (err) {
    log('OBSIDIAN', `❌ 啟動失敗: ${err.message}`);
  }
}

startAll().catch((err) => {
  console.error('[UnifiedDaemon] 重大未捕捉異常:', err);
  process.exit(1);
});
