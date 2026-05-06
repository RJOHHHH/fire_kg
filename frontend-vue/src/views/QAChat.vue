<template>
  <div class="page-shell qa-shell">
    <div class="qa-layout">
      <section class="panel qa-main">
        <div class="panel-inner qa-main-inner">
          <div class="panel-header qa-header">
            <div>
              <div class="panel-title">问答工作区</div>
              <div class="panel-subtitle">围绕火灾事故调查文档进行检索、融合与带证据回答。</div>
            </div>
            <div class="qa-actions">
              <el-button v-if="lastHistoryId" plain @click="exportCurrent">导出报告</el-button>
              <el-button v-if="messages.length" plain @click="messages = []">清空对话</el-button>
            </div>
          </div>

          <div class="chat" ref="chatEl">
            <div v-if="!messages.length && !thinking" class="chat-empty">
              <div class="empty-copy">
                <div class="empty-eyebrow">快速开始</div>
                <h2>输入一个需要证据支撑的问题</h2>
                <p>建议先问起火原因、痕迹物证、时间线和处置依据，系统会自动保留引用编号。</p>
              </div>
              <div class="example-list">
                <button v-for="item in examples" :key="item" type="button" @click="send(item)">{{ item }}</button>
              </div>
            </div>

            <div v-for="(message, index) in messages" :key="index" :class="['message', message.role]">
              <div class="message-label">{{ message.role === 'user' ? '提问' : '回答' }}</div>
              <div class="message-body">
                <div v-if="message.role === 'assistant'" class="message-markdown" v-html="renderMarkdown(message.content)" />
                <div v-else class="message-text">{{ message.content }}</div>

                <div v-if="message.sources?.length" class="message-sources">
                  <el-collapse>
                    <el-collapse-item :title="`引用证据 · ${message.sources.length} 条`">
                      <div v-for="source in message.sources" :key="source.citation_id || source.chunk_index" class="source-item">
                        <div class="source-head">
                          <span class="citation-badge">[{{ source.citation_id }}]</span>
                          <strong>{{ source.filename || source.doc_id || '未知来源' }}</strong>
                          <span>{{ source.source_type || 'vector' }}</span>
                          <span>Chunk #{{ source.chunk_index }}</span>
                          <span v-if="source.page_num">Page {{ source.page_num }}</span>
                          <el-tag size="small">{{ (source.score || 0).toFixed(3) }}</el-tag>
                        </div>
                        <p>{{ source.chunk_text || '—' }}</p>
                        <div class="source-meta">
                          <span v-if="source.doc_id">{{ source.doc_id }}</span>
                          <span v-if="source.query_variant">Query: {{ source.query_variant }}</span>
                        </div>
                      </div>
                    </el-collapse-item>
                  </el-collapse>
                </div>
              </div>
            </div>

            <div v-if="thinking" class="message assistant">
              <div class="message-label">回答</div>
              <div class="message-body">
                <div class="message-text">正在进行检索、融合与生成<span class="dots">...</span></div>
              </div>
            </div>
          </div>

          <div class="composer">
            <el-input
              v-model="question"
              type="textarea"
              :rows="3"
              resize="none"
              placeholder="输入问题，例如：液化石油气爆炸常见的引火源和现场痕迹有哪些？"
              @keyup.enter.exact.prevent="send(question)"
              :disabled="thinking"
            />
            <div class="composer-footer">
              <span>回答将优先引用现有资料；证据不足时会明确提示。</span>
              <el-button type="primary" :disabled="thinking || !question.trim()" @click="send(question)">
                {{ thinking ? '分析中' : '发送' }}
              </el-button>
            </div>
          </div>
        </div>
      </section>

      <aside class="panel qa-sidebar">
        <div class="panel-inner side-inner">
          <section class="side-section">
            <div>
              <div class="panel-title">检索设置</div>
              <div class="panel-subtitle">控制召回范围和图谱增强。</div>
            </div>
            <div class="side-control">
              <label>图谱增强</label>
              <el-switch v-model="useGraph" size="small" />
            </div>

            <div class="side-control side-slider">
              <label>召回数量 <b>{{ topK }}</b></label>
              <el-slider v-model="topK" :min="1" :max="20" size="small" />
            </div>
          </section>

          <section class="side-section history-section">
            <div class="history-head">
              <div>
                <div class="panel-title">问答历史</div>
                <div class="panel-subtitle">{{ historyItems.length }} 条记录，可快速回看并导出。</div>
              </div>
              <el-button size="small" plain :loading="historyLoading" @click="loadHistory">刷新</el-button>
            </div>

            <div v-if="historyItems.length" class="history-list">
              <div v-for="item in historyItems" :key="item.id" class="history-row">
                <button type="button" @click="openHistory(item.id)">
                  <strong>{{ item.question }}</strong>
                  <span>{{ formatTime(item.created_at) }} · {{ item.sources?.length || 0 }} 条证据</span>
                </button>
                <div class="history-row-actions">
                  <button type="button" @click="exportHistory(item.id)">导出</button>
                  <button type="button" @click="deleteHistory(item.id)">删除</button>
                </div>
              </div>
            </div>
            <el-empty v-else description="暂无问答历史" :image-size="72" />
          </section>
        </div>
      </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
import { nextTick, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import DOMPurify from 'dompurify'
import { marked } from 'marked'
import { qaApi, type QAHistoryItem, type SourceItem } from '@/api/client'

interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
  sources?: SourceItem[]
}

const question = ref('')
const messages = ref<ChatMessage[]>([])
const thinking = ref(false)
const useGraph = ref(true)
const topK = ref(5)
const chatEl = ref<HTMLElement>()
const historyItems = ref<QAHistoryItem[]>([])
const historyLoading = ref(false)
const lastHistoryId = ref('')
const examples = ['花生油的燃烧残留物有哪些特征？', '火灾事故调查的基本步骤是什么？', '液化石油气爆炸的常见引火源有哪些？']

function renderMarkdown(content: string) {
  const html = marked(content, { breaks: true }) as string
  return DOMPurify.sanitize(html)
}

async function send(prompt: string) {
  if (!prompt.trim() || thinking.value) return

  const value = prompt.trim()
  question.value = ''
  messages.value.push({ role: 'user', content: value })
  thinking.value = true
  await nextTick()
  scrollToBottom()

  try {
    const response = await qaApi.ask(value, useGraph.value, topK.value)
    messages.value.push({
      role: 'assistant',
      content: response.data.answer,
      sources: response.data.sources || [],
    })
    await loadHistory()
    lastHistoryId.value = historyItems.value[0]?.id || ''
  } catch {
    ElMessage.error('问答失败，请稍后重试')
    messages.value.push({ role: 'assistant', content: '抱歉，服务暂时不可用。' })
  } finally {
    thinking.value = false
    await nextTick()
    scrollToBottom()
  }
}

async function loadHistory() {
  historyLoading.value = true
  try {
    const response = await qaApi.history(50)
    historyItems.value = response.data.items || []
  } catch {
    historyItems.value = []
  } finally {
    historyLoading.value = false
  }
}

async function openHistory(recordId: string) {
  try {
    const response = await qaApi.getHistory(recordId)
    const item = response.data
    messages.value = [
      { role: 'user', content: item.question },
      { role: 'assistant', content: item.answer, sources: item.sources || [] },
    ]
    useGraph.value = item.use_graph
    topK.value = item.top_k || topK.value
    lastHistoryId.value = item.id
    await nextTick()
    scrollToBottom()
  } catch {
    ElMessage.error('历史记录加载失败')
  }
}

async function exportCurrent() {
  if (!lastHistoryId.value) return
  await exportHistory(lastHistoryId.value)
}

async function exportHistory(recordId: string) {
  try {
    const response = await qaApi.exportHistory(recordId)
    downloadMarkdown(response.data, `qa-report-${recordId}.md`)
  } catch {
    ElMessage.error('报告导出失败')
  }
}

async function deleteHistory(recordId: string) {
  try {
    await ElMessageBox.confirm('确认删除该条问答历史？删除后无法从历史列表恢复。', '删除问答历史', { type: 'warning' })
    await qaApi.deleteHistory(recordId)
    if (lastHistoryId.value === recordId) lastHistoryId.value = ''
    await loadHistory()
    ElMessage.success('已删除')
  } catch (error) {
    if (error === 'cancel' || error === 'close') return
    ElMessage.error('删除失败')
  }
}

function downloadMarkdown(content: string, filename: string) {
  const blob = new Blob([content], { type: 'text/markdown;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}

function formatTime(value: string) {
  if (!value) return '—'
  return value.replace('T', ' ').slice(0, 16)
}

function scrollToBottom() {
  nextTick(() => {
    if (chatEl.value) {
      chatEl.value.scrollTop = chatEl.value.scrollHeight
    }
  })
}

onMounted(loadHistory)
</script>

<style scoped>
.qa-shell {
  gap: 16px;
}

.qa-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 360px;
  gap: 14px;
  align-items: start;
}

.qa-main {
  min-width: 0;
}

.qa-main-inner {
  min-height: calc(100vh - 180px);
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.qa-header {
  margin-bottom: 0;
}

.qa-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  align-items: center;
  gap: 8px;
}

.history-head {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}

.chat {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  display: grid;
  align-content: start;
  gap: 12px;
  padding: 2px 4px 2px 0;
}

.chat-empty {
  min-height: 240px;
  display: grid;
  gap: 18px;
  align-content: center;
  justify-items: center;
  padding: 28px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: var(--bg-soft);
  text-align: center;
}

.empty-copy {
  display: grid;
  gap: 10px;
  justify-items: center;
  max-width: 700px;
}

.empty-eyebrow {
  color: var(--text-soft);
  font-size: 0.72rem;
  font-weight: 800;
  letter-spacing: 0.12em;
  text-transform: uppercase;
}

.chat-empty h2 {
  color: var(--text-title);
  font-size: 1.2rem;
  font-weight: 800;
  letter-spacing: 0;
}

.chat-empty p {
  max-width: 560px;
  color: var(--text-secondary);
  line-height: 1.7;
}

.example-list {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 8px;
  max-width: 760px;
}

.example-list button {
  padding: 8px 12px;
  border: 1px solid rgba(217, 95, 43, 0.18);
  border-radius: 999px;
  background: #ffffff;
  color: var(--text-secondary);
  cursor: pointer;
  font-weight: 700;
  transition:
    border-color 0.15s ease,
    color 0.15s ease,
    background-color 0.15s ease,
    transform 0.15s ease;
}

.example-list button:hover {
  border-color: rgba(217, 95, 43, 0.42);
  background: rgba(217, 95, 43, 0.05);
  color: var(--text-title);
  transform: translateY(-1px);
}

.message {
  display: grid;
  gap: 8px;
}

.message.user {
  justify-items: end;
}

.message.user .message-body {
  background: rgba(217, 95, 43, 0.06);
  border-color: rgba(217, 95, 43, 0.18);
}

.message-label {
  color: var(--text-soft);
  font-size: 0.72rem;
  font-weight: 700;
  letter-spacing: 0.08em;
}

.message-body {
  width: min(100%, 860px);
  padding: 13px 14px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: #ffffff;
}

.message.assistant .message-body {
  border-left: 4px solid var(--brand-blue);
}

.message.user .message-body {
  border-left: 4px solid var(--brand-fire);
}

.message-text,
.message-markdown {
  color: var(--text-primary);
  line-height: 1.85;
}

.message-markdown:deep(h1),
.message-markdown:deep(h2),
.message-markdown:deep(h3) {
  color: var(--text-title);
  margin: 0.5rem 0 0.4rem;
  line-height: 1.15;
}

.message-markdown:deep(p) {
  margin: 0.35rem 0;
}

.message-markdown:deep(ul),
.message-markdown:deep(ol) {
  display: grid;
  gap: 6px;
  margin: 0.45rem 0 0.6rem 1.1rem;
}

.message-markdown:deep(li) {
  padding-left: 2px;
}

.message-markdown:deep(h3) {
  padding-top: 8px;
  border-top: 1px solid var(--border-subtle);
}

.message-markdown:deep(h3:first-child) {
  padding-top: 0;
  border-top: none;
}

.message-markdown:deep(code) {
  padding: 2px 6px;
  border-radius: 8px;
  background: rgba(245, 247, 250, 0.95);
  color: var(--text-title);
}

.message-markdown:deep(pre) {
  padding: 14px;
  border-radius: 12px;
  background: rgba(245, 247, 250, 0.95);
  overflow-x: auto;
  margin: 10px 0;
}

.message-sources {
  margin-top: 14px;
  padding-top: 14px;
  border-top: 1px solid var(--border-subtle);
}

.source-item {
  display: grid;
  gap: 8px;
  padding: 12px;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  background: var(--bg-soft);
  margin-bottom: 8px;
}

.source-item:last-child {
  margin-bottom: 0;
}

.source-head {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
}

.source-head strong {
  color: var(--text-title);
  font-size: 0.88rem;
}

.source-head span {
  color: var(--text-soft);
  font-size: 0.76rem;
}

.citation-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 32px;
  height: 24px;
  border-radius: 999px;
  background: rgba(217, 95, 43, 0.1);
  color: var(--brand-fire-deep) !important;
  font-family: var(--font-mono);
  font-weight: 800;
}

.source-item p {
  color: var(--text-secondary);
  font-size: 0.84rem;
  line-height: 1.8;
}

.source-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  color: var(--text-soft);
  font-family: var(--font-mono);
  font-size: 0.72rem;
}

.dots {
  animation: blink 1.4s infinite;
}

@keyframes blink {
  0%, 100% { opacity: 0.2; }
  50% { opacity: 1; }
}

.composer {
  display: grid;
  gap: 10px;
  padding: 12px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: var(--bg-soft);
}

.composer-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}

.composer-footer span {
  color: var(--text-muted);
  font-size: 0.82rem;
  line-height: 1.5;
}

.side-inner {
  display: grid;
  gap: 14px;
}

.qa-sidebar {
  min-width: 0;
}

.side-section {
  display: grid;
  gap: 12px;
  padding-bottom: 14px;
  border-bottom: 1px solid var(--border-subtle);
}

.side-section:last-child {
  padding-bottom: 0;
  border-bottom: none;
}

.history-section {
  min-width: 0;
}

.side-control {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  color: var(--text-primary);
}

.side-slider {
  display: grid;
  gap: 10px;
}

.side-slider label {
  display: flex;
  justify-content: space-between;
  align-items: center;
  color: var(--text-secondary);
  font-size: 0.86rem;
}

.side-slider b {
  color: var(--text-title);
}

.history-list {
  display: grid;
  gap: 8px;
  max-height: calc(100vh - 360px);
  overflow-y: auto;
  padding-right: 2px;
}

.history-row {
  display: grid;
  gap: 7px;
  padding: 9px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-sm);
  background: #ffffff;
}

.history-row > button {
  display: grid;
  gap: 4px;
  width: 100%;
  border: none;
  background: transparent;
  color: inherit;
  cursor: pointer;
  text-align: left;
}

.history-row strong {
  display: -webkit-box;
  overflow: hidden;
  color: var(--text-title);
  font-size: 0.84rem;
  font-weight: 800;
  line-height: 1.45;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.history-row span {
  color: var(--text-muted);
  font-size: 0.72rem;
}

.history-row-actions {
  display: flex;
  justify-content: flex-end;
  gap: 6px;
}

.history-row-actions button {
  padding: 3px 7px;
  border: 1px solid var(--border-default);
  border-radius: 999px;
  background: #ffffff;
  color: var(--text-secondary);
  cursor: pointer;
  font-size: 0.7rem;
  font-weight: 800;
}

.history-row-actions button:hover {
  border-color: var(--border-strong);
  color: var(--text-title);
}

@media (max-width: 1180px) {
  .qa-layout {
    grid-template-columns: 1fr;
  }

  .qa-main-inner {
    min-height: auto;
  }

  .history-list {
    max-height: 360px;
  }
}

@media (max-width: 720px) {
  .composer-footer {
    flex-direction: column;
    align-items: stretch;
  }

  .message-body {
    width: 100%;
  }

  .example-list {
    justify-content: flex-start;
  }

  .history-row-actions {
    justify-content: flex-start;
  }
}
</style>
