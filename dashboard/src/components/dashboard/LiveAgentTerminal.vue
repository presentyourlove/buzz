<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, watch, nextTick } from 'vue'
import { useApi, type AgentLogsResponse } from '@/composables/useApi'
import {
  Terminal,
  RefreshCw,
  Play,
  Pause,
  RotateCcw,
  AlertTriangle,
  CheckCircle2,
} from 'lucide-vue-next'

const { fetchAgentLogs, resetAgent } = useApi()

// 特工清單
const availableAgents = [
  { id: 'honey2', name: 'Honey2 (架構與技能專家)', defaultModel: 'claude-3.7-sonnet' },
  { id: 'pollen', name: 'Pollen (前端總監)', defaultModel: 'gemini-2.5-pro' },
  { id: 'honey', name: 'Honey (蜂王總管)', defaultModel: 'claude-3.5-sonnet' },
  { id: 'fizz', name: 'Fizz (Rust 核心專家)', defaultModel: 'claude-3.7-sonnet' },
  { id: 'sentry', name: 'Sentry (資安審計員)', defaultModel: 'gpt-4o' },
  { id: 'wax', name: 'Wax (文檔與知識庫管理員)', defaultModel: 'minimax-01' },
]

const selectedAgentId = ref('honey2')
const logData = ref<AgentLogsResponse | null>(null)
const isLoading = ref(false)
const isAutoPolling = ref(true)
const autoScroll = ref(true)
const terminalBodyRef = ref<HTMLElement | null>(null)
const lastRefreshedAt = ref<Date | null>(null)

// 計算當前特工模型
const currentModel = computed(() => {
  if (logData.value?.model) return logData.value.model
  if (logData.value?.lines) {
    for (const l of logData.value.lines) {
      const match = l.match(/model=([^\s]+)/)
      if (match) return match[1].replace(/["']/g, '')
    }
  }
  const found = availableAgents.find(a => a.id === selectedAgentId.value)
  return found?.defaultModel || 'auto'
})

// 重置確認狀態
const showResetConfirm = ref(false)
const isResetting = ref(false)
const resetMessage = ref<string | null>(null)

let pollTimer: number | null = null

// 讀取日誌
async function loadLogs() {
  if (isLoading.value) return
  isLoading.value = true
  try {
    const res = await fetchAgentLogs(selectedAgentId.value, 80)
    if (res) {
      logData.value = res
      lastRefreshedAt.value = new Date()
      if (autoScroll.value) {
        nextTick(() => {
          scrollToBottom()
        })
      }
    }
  } catch (err) {
    console.error('拉取特工日誌失敗:', err)
  } finally {
    isLoading.value = false
  }
}

function scrollToBottom() {
  if (terminalBodyRef.value) {
    terminalBodyRef.value.scrollTop = terminalBodyRef.value.scrollHeight
  }
}

function toggleAutoPolling() {
  isAutoPolling.value = !isAutoPolling.value
  if (isAutoPolling.value) {
    startPolling()
  } else {
    stopPolling()
  }
}

function startPolling() {
  stopPolling()
  loadLogs()
  pollTimer = window.setInterval(() => {
    if (isAutoPolling.value) {
      loadLogs()
    }
  }, 3500)
}

function stopPolling() {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
}

// 執行平滑重置
async function handleResetAgent() {
  isResetting.value = true
  resetMessage.value = null
  try {
    const res = await resetAgent(selectedAgentId.value)
    if (res) {
      resetMessage.value = `特工已成功重置！${res.message}`
      showResetConfirm.value = false
      setTimeout(() => {
        loadLogs()
      }, 1500)
    }
  } catch (err: unknown) {
    const msg = err instanceof Error ? err.message : '重置過程發生錯誤'
    resetMessage.value = `重置失敗: ${msg}`
  } finally {
    isResetting.value = false
  }
}

// 日誌行格式與高亮輔助
function formatLine(line: string) {
  let colorClass = 'text-gray-300'
  if (line.includes('ERROR') || line.includes('error')) {
    colorClass = 'text-rose-400 font-semibold'
  } else if (line.includes('WARN') || line.includes('warn') || line.includes('handoff cap')) {
    colorClass = 'text-amber-300'
  } else if (line.includes('INFO')) {
    colorClass = 'text-sky-300'
  } else if (line.includes('ToolUse') || line.includes('tool:')) {
    colorClass = 'text-emerald-400'
  } else if (line.includes('thinking') || line.includes('Thinking')) {
    colorClass = 'text-purple-300 italic'
  }
  return colorClass
}

watch(selectedAgentId, () => {
  logData.value = null
  loadLogs()
})

onMounted(() => {
  startPolling()
})

onUnmounted(() => {
  stopPolling()
})
</script>

<template>
  <section class="card p-5 bg-gray-900 border-gray-800 text-gray-100 shadow-2xl rounded-xl">
    <!-- 終端標頭 -->
    <div class="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-gray-800">
      <div class="flex items-center gap-3">
        <div class="p-2 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-400">
          <Terminal class="w-5 h-5" />
        </div>
        <div>
          <div class="flex items-center gap-2">
            <h2 class="text-base font-bold text-gray-100 tracking-wide">
              特工實時思考終端機 (Live Agent Console)
            </h2>
            <span class="inline-flex items-center gap-1.5 px-2 py-0.5 text-[11px] font-medium rounded-full bg-emerald-950 text-emerald-400 border border-emerald-800">
              <span class="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-ping" />
              實時連線中
            </span>
          </div>
          <p class="text-xs text-gray-400 mt-0.5">
            直接捕捉底層實體特工的即時思考 (Thinking)、工具調用與執行日誌
          </p>
        </div>
      </div>

      <!-- 控制欄位 -->
      <div class="flex items-center flex-wrap gap-2">
        <!-- 特工下拉切換 -->
        <select
          v-model="selectedAgentId"
          class="bg-gray-800 border border-gray-700 text-gray-200 text-xs rounded-lg px-2.5 py-1.5 focus:outline-none focus:border-emerald-500 font-mono"
        >
          <option v-for="a in availableAgents" :key="a.id" :value="a.id">
            {{ a.name }}
          </option>
        </select>

        <!-- 自動輪詢切換 -->
        <button
          @click="toggleAutoPolling"
          :class="[
            'btn text-xs py-1.5 px-2.5 flex items-center gap-1 border transition-colors',
            isAutoPolling
              ? 'bg-emerald-950/60 border-emerald-800 text-emerald-400 hover:bg-emerald-900/60'
              : 'bg-gray-800 border-gray-700 text-gray-400 hover:bg-gray-700'
          ]"
          :title="isAutoPolling ? '暫停自動輪詢' : '開啟 3 秒自動輪詢'"
        >
          <component :is="isAutoPolling ? Pause : Play" class="w-3.5 h-3.5" />
          {{ isAutoPolling ? '自動輪詢中' : '已暫停輪詢' }}
        </button>

        <!-- 手動刷新 -->
        <button
          @click="loadLogs"
          :disabled="isLoading"
          class="btn bg-gray-800 hover:bg-gray-700 border border-gray-700 text-gray-200 text-xs py-1.5 px-2.5 flex items-center gap-1 disabled:opacity-50"
        >
          <RefreshCw :class="['w-3.5 h-3.5', isLoading ? 'animate-spin text-emerald-400' : '']" />
          刷新
        </button>

        <!-- 平滑重置按鈕 -->
        <button
          @click="showResetConfirm = true"
          class="btn bg-rose-950/40 hover:bg-rose-900/60 border border-rose-800/80 text-rose-300 text-xs py-1.5 px-2.5 flex items-center gap-1 transition-colors"
          title="終止當前卡住或超長記憶的 Session，守護進程將自動重開乾淨環境（落盤成果完全保留）"
        >
          <RotateCcw class="w-3.5 h-3.5" />
          平滑重置
        </button>
      </div>
    </div>

    <!-- 終端資訊列 (Status bar) -->
    <div class="flex items-center justify-between text-[11px] font-mono text-gray-400 px-3 py-1.5 bg-gray-950 border-x border-t border-gray-800/80 rounded-t-lg mt-3">
      <div class="flex items-center gap-3">
        <span class="flex items-center gap-1 text-emerald-400">
          <span class="w-2 h-2 rounded-full bg-emerald-500" />
          特工：{{ selectedAgentId }}
        </span>
        <span class="text-sky-400">
          模型：{{ currentModel }}
        </span>
        <span v-if="logData?.sessionId" class="text-gray-400 truncate max-w-[200px]" :title="logData.sessionId">
          會話：{{ logData.sessionId.slice(0, 16) }}...
        </span>
      </div>
      <div class="flex items-center gap-3">
        <label class="flex items-center gap-1 cursor-pointer select-none">
          <input type="checkbox" v-model="autoScroll" class="rounded bg-gray-800 border-gray-700 text-emerald-500 focus:ring-0 w-3 h-3" />
          滾動至最新
        </label>
        <span v-if="lastRefreshedAt" class="text-gray-500">
          更新於 {{ lastRefreshedAt.toLocaleTimeString() }}
        </span>
      </div>
    </div>

    <!-- 終端控制台本體 (Console screen) -->
    <div
      ref="terminalBodyRef"
      class="h-72 overflow-y-auto p-3.5 bg-black/90 font-mono text-xs leading-relaxed border border-gray-800 rounded-b-lg select-text space-y-1 shadow-inner scrollbar-thin scrollbar-thumb-gray-800"
    >
      <div v-if="!logData || logData.lines.length === 0" class="flex flex-col items-center justify-center h-full text-gray-500">
        <Terminal class="w-8 h-8 mb-2 opacity-30" />
        <p>目前尚無日誌記錄或特工處於初始待命中...</p>
        <p class="text-[11px] text-gray-600 mt-1">選取的特工：{{ selectedAgentId }}</p>
      </div>

      <template v-else>
        <div
          v-for="(line, idx) in logData.lines"
          :key="idx"
          :class="['whitespace-pre-wrap break-all', formatLine(line)]"
        >
          <span class="text-gray-600 select-none mr-2">{{ String(idx + 1).padStart(2, '0') }}</span>{{ line }}
        </div>
      </template>
    </div>

    <!-- 重置成功提示 -->
    <div v-if="resetMessage" class="mt-2 p-2.5 rounded-lg bg-emerald-950/70 border border-emerald-800/80 text-emerald-300 text-xs flex items-center justify-between">
      <div class="flex items-center gap-2">
        <CheckCircle2 class="w-4 h-4 text-emerald-400 shrink-0" />
        <span>{{ resetMessage }}</span>
      </div>
      <button @click="resetMessage = null" class="text-emerald-400 hover:text-emerald-200 text-xs">
        關閉
      </button>
    </div>

    <!-- 重置二次確認 Modal -->
    <div
      v-if="showResetConfirm"
      class="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4"
    >
      <div class="bg-gray-900 border border-gray-800 rounded-xl p-5 max-w-md w-full shadow-2xl text-gray-100 space-y-4">
        <div class="flex items-center gap-3 text-amber-400">
          <div class="p-2 rounded-lg bg-amber-500/10 border border-amber-500/20">
            <AlertTriangle class="w-6 h-6" />
          </div>
          <div>
            <h3 class="font-bold text-base text-gray-100">確認平滑重置特工 {{ selectedAgentId }}？</h3>
            <p class="text-xs text-amber-400/90 mt-0.5">釋放卡滯 Session 並保持工作成果</p>
          </div>
        </div>

        <div class="text-xs text-gray-300 bg-gray-950 p-3 rounded-lg border border-gray-800 space-y-2 leading-relaxed">
          <p>
            <strong class="text-emerald-400">安全保證：</strong>特工已儲存至磁碟的檔案（如代碼、文檔、規劃藍圖）<strong>100% 完好無損</strong>。
          </p>
          <p>
            <strong class="text-sky-400">執行動作：</strong>系統將中斷其底層超長記憶進程，由守護蜂 (Supervisor) 於 1 秒內自動建立全新的乾淨會話繼續運行。
          </p>
        </div>

        <div class="flex items-center justify-end gap-2 pt-2">
          <button
            @click="showResetConfirm = false"
            class="btn bg-gray-800 hover:bg-gray-700 text-gray-300 text-xs px-3 py-1.5"
            :disabled="isResetting"
          >
            取消
          </button>
          <button
            @click="handleResetAgent"
            :disabled="isResetting"
            class="btn bg-rose-600 hover:bg-rose-500 text-white text-xs px-3.5 py-1.5 flex items-center gap-1.5 font-medium"
          >
            <RotateCcw :class="['w-3.5 h-3.5', isResetting ? 'animate-spin' : '']" />
            {{ isResetting ? '重置中...' : '確認平滑重置' }}
          </button>
        </div>
      </div>
    </div>
  </section>
</template>
