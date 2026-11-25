---
title: "B5 - obsidian-digest-sync 容錯與冪等增強規格"
tags: [B5, obsidian-digest-sync, resilience, idempotency, sync, spec]
status: READY_FOR_SENTRY_REVIEW
created: 2026-11-25
version: "1.0"
---

# B5 - obsidian-digest-sync 容錯與冪等增強規格

## 📋 任務概述
強化 `obsidian-digest-sync` 容錯與冪等能力——實作重試機制、斷點續傳、衝突合併，確保雙向同步可靠性。

## 🎯 核心目標
- **重試機制**：指數退避 + 抖動，可配置最大重試次數
- **斷點續傳**：大檔案分塊上傳，斷點記錄持久化
- **衝突合併**：三方合併策略，自動解決非衝突變更，衝突標記需人工介入
- **冪等性**：同一內容重複同步不產生重複條目

## 🔧 技術規格

### 1. 重試機制
```javascript
// skills/obsidian-digest-sync/retry_manager.mjs (新建)
export class RetryManager {
    constructor(options = {}) {
        this.maxRetries = options.maxRetries ?? 5;
        this.baseDelayMs = options.baseDelayMs ?? 1000;
        this.maxDelayMs = options.maxDelayMs ?? 30000;
        this.jitterFactor = options.jitterFactor ?? 0.2;
    }

    async executeWithRetry(operation, context = {}) {
        let lastError;
        for (let attempt = 0; attempt <= this.maxRetries; attempt++) {
            try {
                return await operation();
            } catch (error) {
                lastError = error;
                
                // 判斷是否可重試
                if (!this.isRetryableError(error)) {
                    throw error;
                }
                
                if (attempt === this.maxRetries) {
                    break;
                }
                
                // 指數退避 + 抖動
                const delay = Math.min(
                    this.baseDelayMs * Math.pow(2, attempt),
                    this.maxDelayMs
                );
                const jitter = delay * this.jitterFactor * Math.random();
                await this.sleep(delay + jitter);
                
                console.log(`[Retry] Attempt ${attempt + 1}/${this.maxRetries} failed: ${error.message}, retrying in ${Math.round(delay + jitter)}ms`);
            }
        }
        throw lastError;
    }

    isRetryableError(error) {
        // 網路錯誤、5xx、超時、限流 等可重試
        const retryableCodes = ['ECONNRESET', 'ETIMEDOUT', 'ENOTFOUND', 'EAI_AGAIN'];
        if (error.code && retryableCodes.includes(error.code)) return true;
        if (error.response?.status >= 500 && error.response?.status < 600) return true;
        if (error.response?.status === 429) return true; // 限流
        return false;
    }

    sleep(ms) {
        return new Promise(resolve => setTimeout(resolve, ms));
    }
}
```

### 2. 斷點續傳
```javascript
// skills/obsidian-digest-sync/resumable_upload.mjs (新建)
export class ResumableUploader {
    constructor(options = {}) {
        this.chunkSize = options.chunkSize ?? 1024 * 1024; // 1MB
        this.checkpointDir = options.checkpointDir ?? '.obsidian-sync-checkpoints';
        this.maxConcurrentChunks = options.maxConcurrentChunks ?? 3;
    }

    async uploadFile(filePath, remotePath, uploadFn) {
        const fileStat = await fs.stat(filePath);
        const fileHash = await this.computeHash(filePath);
        const checkpointPath = path.join(this.checkpointDir, `${fileHash}.json`);
        
        // 恢復檢查點
        let checkpoint = await this.loadCheckpoint(checkpointPath);
        if (checkpoint && checkpoint.fileHash === fileHash && checkpoint.fileSize === fileStat.size) {
            console.log(`[Resume] Resuming upload from chunk ${checkpoint.uploadedChunks.length}/${checkpoint.totalChunks}`);
        } else {
            checkpoint = {
                fileHash,
                fileSize: fileStat.size,
                totalChunks: Math.ceil(fileStat.size / this.chunkSize),
                uploadedChunks: [],
                remotePath,
                createdAt: Date.now(),
            };
        }

        const fileHandle = await fs.open(filePath, 'r');
        try {
            // 分塊上傳
            const semaphore = new Semaphore(this.maxConcurrentChunks);
            const uploadPromises = [];
            
            for (let chunkIndex = 0; chunkIndex < checkpoint.totalChunks; chunkIndex++) {
                if (checkpoint.uploadedChunks.includes(chunkIndex)) continue;
                
                uploadPromises.push(this.uploadChunk(
                    fileHandle, chunkIndex, checkpoint, semaphore, uploadFn
                ));
            }
            
            await Promise.all(uploadPromises);
            
            // 完成上傳，清理檢查點
            await this.completeUpload(remotePath, fileHash);
            await fs.unlink(checkpointPath).catch(() => {});
            
            return { success: true, chunksUploaded: checkpoint.totalChunks };
        } finally {
            await fileHandle.close();
        }
    }

    async uploadChunk(fileHandle, chunkIndex, checkpoint, semaphore, uploadFn) {
        await semaphore.acquire();
        try {
            const start = chunkIndex * this.chunkSize;
            const end = Math.min(start + this.chunkSize, checkpoint.fileSize);
            const buffer = Buffer.alloc(end - start);
            await fileHandle.read(buffer, 0, buffer.length, start);
            
            await uploadFn({
                chunkIndex,
                totalChunks: checkpoint.totalChunks,
                data: buffer,
                fileHash: checkpoint.fileHash,
                remotePath: checkpoint.remotePath,
            });
            
            checkpoint.uploadedChunks.push(chunkIndex);
            await this.saveCheckpoint(checkpoint);
        } finally {
            semaphore.release();
        }
    }
}
```

### 3. 衝突合併策略
```javascript
// skills/obsidian-digest-sync/conflict_resolver.mjs (新建)
export class ConflictResolver {
    constructor(options = {}) {
        this.autoMergeThreshold = options.autoMergeThreshold ?? 0.8; // 相似度閾值
    }

    async resolve(localContent, remoteContent, baseContent, filePath) {
        // 1. 嘗試三方合併
        const mergeResult = this.threeWayMerge(localContent, remoteContent, baseContent);
        
        if (mergeResult.conflicts.length === 0) {
            return {
                strategy: 'auto_merged',
                content: mergeResult.content,
                conflicts: [],
            };
        }

        // 2. 衝突區塊分析
        const conflictBlocks = this.analyzeConflicts(mergeResult.conflicts, localContent, remoteContent);
        
        // 3. 嘗試語義級自動合併（針對 Markdown 結構）
        const semanticMerge = await this.attemptSemanticMerge(conflictBlocks, filePath);
        if (semanticMerge.success) {
            return {
                strategy: 'semantic_merged',
                content: semanticMerge.content,
                conflicts: semanticMerge.remainingConflicts,
            };
        }

        // 4. 生成衝突標記檔案，需人工介入
        const conflictContent = this.generateConflictMarkers(localContent, remoteContent, baseContent);
        await this.saveConflictFile(filePath, conflictContent);
        
        return {
            strategy: 'manual_required',
            content: conflictContent,
            conflicts: mergeResult.conflicts,
            conflictFile: `${filePath}.conflict.${Date.now()}.md`,
        };
    }

    threeWayMerge(local, remote, base) {
        // 使用 diff3 算法實現三方合併
        const diff3 = require('diff3');
        return diff3.merge(local, base, remote);
    }

    analyzeConflicts(conflicts, local, remote) {
        return conflicts.map(conflict => ({
            localLines: this.extractLines(local, conflict.localStart, conflict.localEnd),
            remoteLines: this.extractLines(remote, conflict.remoteStart, conflict.remoteEnd),
            baseLines: this.extractLines(base, conflict.baseStart, conflict.baseEnd),
        }));
    }

    async attemptSemanticMerge(conflictBlocks, filePath) {
        // 針對 Markdown 結構（標題、列表、代碼塊）嘗試合併
        // 此處簡化：若衝突僅在不同段落且無語義重疊，嘗試合併
        const canAutoMerge = conflictBlocks.every(block => 
            this.isNonOverlappingSection(block.localLines, block.remoteLines)
        );
        
        if (canAutoMerge) {
            // 合併邏輯...
            return { success: true, content: mergedContent, remainingConflicts: [] };
        }
        return { success: false };
    }

    generateConflictMarkers(local, remote, base) {
        return `<<<<<<< LOCAL\n${local}\n=======\n${remote}\n>>>>>>> REMOTE`;
    }
}
```

### 4. 冪等性保證
```javascript
// skills/obsidian-digest-sync/idempotency.mjs (新建)
export class IdempotencyManager {
    constructor(options = {}) {
        this.indexPath = options.indexPath ?? '.obsidian-sync-index.json';
        this.index = this.loadIndex();
    }

    loadIndex() {
        try {
            return JSON.parse(fs.readFileSync(this.indexPath, 'utf8'));
        } catch {
            return { entries: {} };
        }
    }

    saveIndex() {
        fs.writeFileSync(this.indexPath, JSON.stringify(this.index, null, 2));
    }

    // 計算內容指紋
    computeFingerprint(content) {
        return crypto.createHash('sha256').update(content).digest('hex');
    }

    // 檢查是否已同步
    isAlreadySynced(remotePath, content) {
        const fingerprint = this.computeFingerprint(content);
        const entry = this.index.entries[remotePath];
        return entry && entry.fingerprint === fingerprint && entry.syncedAt;
    }

    // 記錄同步結果
    recordSync(remotePath, content, metadata = {}) {
        const fingerprint = this.computeFingerprint(content);
        this.index.entries[remotePath] = {
            fingerprint,
            syncedAt: Date.now(),
            size: content.length,
            ...metadata,
        };
        this.saveIndex();
    }

    // 清理過期條目
    cleanup(maxAgeMs = 30 * 24 * 60 * 60 * 1000) { // 30天
        const now = Date.now();
        for (const [path, entry] of Object.entries(this.index.entries)) {
            if (now - entry.syncedAt > maxAgeMs) {
                delete this.index.entries[path];
            }
        }
        this.saveIndex();
    }
}
```

### 5. 主同步流程整合
```javascript
// skills/obsidian-digest-sync/sync_engine.mjs (修改現有)
import { RetryManager } from './retry_manager.mjs';
import { ResumableUploader } from './resumable_upload.mjs';
import { ConflictResolver } from './conflict_resolver.mjs';
import { IdempotencyManager } from './idempotency.mjs';

export class ObsidianSyncEngine {
    constructor(config) {
        this.retryManager = new RetryManager(config.retry);
        this.uploader = new ResumableUploader(config.upload);
        this.conflictResolver = new ConflictResolver(config.conflict);
        this.idempotency = new IdempotencyManager(config.idempotency);
    }

    async syncFile(localPath, remotePath) {
        const localContent = await fs.readFile(localPath, 'utf8');
        
        // 冪等性檢查
        if (this.idempotency.isAlreadySynced(remotePath, localContent)) {
            console.log(`[Idempotent] ${remotePath} already synced, skipping`);
            return { status: 'skipped', reason: 'identical_content' };
        }

        // 獲取遠端內容（用於衝突檢測）
        const remoteContent = await this.retryManager.executeWithRetry(
            () => this.fetchRemote(remotePath)
        );
        
        // 衝突解決
        const baseContent = await this.getBaseVersion(remotePath); // 來自索引
        const resolution = await this.conflictResolver.resolve(
            localContent, remoteContent, baseContent, remotePath
        );

        if (resolution.strategy === 'manual_required') {
            return { status: 'conflict', conflictFile: resolution.conflictFile };
        }

        // 上傳解決後的內容
        await this.uploader.uploadFile(
            resolution.content, // 可能需要先寫入臨時檔
            remotePath,
            (chunk) => this.retryManager.executeWithRetry(
                () => this.uploadChunk(chunk)
            )
        );

        // 記錄冪等性索引
        this.idempotency.recordSync(remotePath, resolution.content);
        
        return { status: 'synced', strategy: resolution.strategy };
    }
}
```

## 📦 交付物
1. `skills/obsidian-digest-sync/retry_manager.mjs` - 重試管理器
2. `skills/obsidian-digest-sync/resumable_upload.mjs` - 斷點續傳上傳器
3. `skills/obsidian-digest-sync/conflict_resolver.mjs` - 衝突解決器
4. `skills/obsidian-digest-sync/idempotency.mjs` - 冪等性管理器
5. `skills/obsidian-digest-sync/sync_engine.mjs` - 整合主引擎（修改現有）
6. 單元測試 `tests/*.test.mjs`

## ✅ 驗收條件
- [ ] 重試機制：指數退避 + 抖動，最大 5 次，可配置
- [ ] 斷點續傳：1MB 分塊，支援並發上傳，檢查點持久化
- [ ] 衝突合併：三方合併 + 語義級嘗試，失敗生成標記檔
- [ ] 冪等性：內容指紋比對，相同內容跳過同步
- [ ] 所有新增模組有單元測試，覆蓋率 ≥ 90%
- [ ] 整合測試：模擬網路斷開、衝突、重複同步場景全通過

---

**規格狀態**：`READY_FOR_SENTRY_REVIEW`  
**待審核人**：@Sentry  
**提交時間**：2026-11-25
