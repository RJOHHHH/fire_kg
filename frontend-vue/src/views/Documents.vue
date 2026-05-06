<template>
  <div class="page-shell docs">
    <section class="panel upload-panel">
      <div class="panel-inner upload-panel-inner">
        <div class="panel-header">
            <div>
              <div class="panel-title">上传文档</div>
              <div class="panel-subtitle">支持 PDF、DOCX、TXT。可先预览解析文本并纠错，再触发入库任务。</div>
            </div>
          <div class="docs-actions">
            <span :class="['status-pill', hasProcessing ? 'warn' : 'ok']">
              {{ hasProcessing ? '处理中' : '空闲' }}
            </span>
            <el-button plain @click="loadDocs" :loading="loading">刷新列表</el-button>
          </div>
        </div>

        <el-upload drag multiple :auto-upload="false" accept=".pdf,.docx,.txt" :on-change="onFile" :show-file-list="false">
          <div class="upload-dropzone">
            <UploadFilled class="upload-icon" />
            <h3>拖拽文件或点击选择</h3>
            <p>建议单次上传同一案件或同一批规范资料</p>
          </div>
        </el-upload>

        <div class="upload-options">
          <div>
            <strong>上传后自动入库</strong>
            <span>上传成功后自动创建 {{ ingestProfileLabel(ingestProfile) }} 任务。</span>
          </div>
          <el-switch v-model="autoProcess" />
        </div>

        <div class="mode-panel">
          <div>
            <strong>入库模式</strong>
            <span>{{ ingestProfileDescription(ingestProfile) }}</span>
          </div>
          <div class="mode-controls">
            <el-radio-group v-model="ingestProfile" size="small">
              <el-radio-button label="standard">标准资料</el-radio-button>
              <el-radio-button label="book">专业书籍</el-radio-button>
            </el-radio-group>
            <label v-if="ingestProfile === 'book'" class="check-option">
              <input v-model="bookBuildGraph" type="checkbox" />
              <span>生成知识图谱</span>
            </label>
          </div>
        </div>

        <div v-if="pending.length" class="pending-panel">
          <div class="pending-header">
            <div>
              <div class="panel-title">待上传队列</div>
              <div class="panel-subtitle">当前已暂存 {{ pending.length }} 个文件。</div>
            </div>
            <el-button type="primary" @click="uploadAll" :loading="uploading">{{ autoProcess ? '上传并入库' : '上传' }}</el-button>
          </div>
          <div class="pending-list">
            <el-tag v-for="file in pending" :key="file.name" closable @close="removeFile(file)" size="small">{{ file.name }}</el-tag>
          </div>
        </div>
      </div>
    </section>

    <section class="panel">
      <div class="panel-inner">
        <div class="panel-header">
            <div>
              <div class="panel-title">文档列表</div>
              <div class="panel-subtitle">处理完成后，文档会进入向量检索和图谱抽取链路。</div>
            </div>
          <div class="status-summary">
            <span class="status-pill ok">完成 {{ completedCount }}</span>
            <span class="status-pill warn">处理中 {{ processingCount }}</span>
            <span class="status-pill off">失败 {{ failedCount }}</span>
          </div>
        </div>

        <el-table :data="docs" v-loading="loading" empty-text="暂无文档">
          <el-table-column label="文件名" min-width="260">
            <template #default="{ row }">
              <div class="doc-main">
                <div class="doc-title-line">
                  <strong>{{ row.original_filename || row.filename }}</strong>
                  <el-tag v-if="isBookDoc(row)" size="small" type="warning">书籍</el-tag>
                </div>
                <small>{{ row.doc_id }}</small>
                <em v-if="row.status === 'failed'">{{ readableError(row) }}</em>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="140">
            <template #default="{ row }">
              <div class="status-cell">
                <span class="status-dot" :class="statusClass(row.status)" />
                {{ statusLabel(row.status) }}
              </div>
            </template>
          </el-table-column>
          <el-table-column label="进度" width="160">
            <template #default="{ row }">
              <el-progress
                v-if="row.progress > 0 && !['completed', 'failed', 'deleted'].includes(row.status)"
                :percentage="Math.round(row.progress * 100)"
                :stroke-width="7"
              />
              <span v-else class="dim">—</span>
            </template>
          </el-table-column>
          <el-table-column label="Chunks" width="100" align="center">
            <template #default="{ row }"><span v-if="row.status === 'completed'">{{ row.chunk_count }}</span><span v-else class="dim">—</span></template>
          </el-table-column>
          <el-table-column label="实体" width="100" align="center">
            <template #default="{ row }"><span v-if="row.status === 'completed'">{{ row.entity_count }}</span><span v-else class="dim">—</span></template>
          </el-table-column>
          <el-table-column label="操作" width="520" fixed="right">
            <template #default="{ row }">
              <div class="ops">
                <el-button size="small" @click="showStatus(row)">详情</el-button>
                <el-button v-if="row.status !== 'deleted' && !isProcessingStatus(row.status)" size="small" @click="showParsePreview(row)">解析预览</el-button>
                <el-button v-if="row.status === 'uploaded'" type="primary" size="small" @click="processDoc(row.doc_id)">处理</el-button>
                <el-button v-if="row.status === 'uploaded'" size="small" plain @click="processDoc(row.doc_id, 'book')">书籍入库</el-button>
                <el-button v-if="row.status === 'failed'" type="warning" plain size="small" @click="reprocessDoc(row.doc_id)">重试</el-button>
                <el-button v-if="['completed', 'failed'].includes(row.status)" size="small" plain @click="reprocessDoc(row.doc_id, 'book')">书籍重跑</el-button>
                <el-button v-if="row.status === 'completed'" size="small" @click="showChunks(row)">查看切片</el-button>
                <el-button v-if="row.status !== 'deleted'" type="danger" plain size="small" @click="deleteDoc(row.doc_id)">删除</el-button>
              </div>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </section>

    <el-dialog v-model="chunkVisible" title="文档切分详情" width="860px" top="4vh">
      <div class="chunk-list">
        <div v-for="(chunk, index) in currentChunks" :key="index" class="chunk-item">
          <div class="chunk-meta">
            <el-tag size="small" round>#{{ chunk.chunk_index }}</el-tag>
            <span v-if="chunk.page_num">第 {{ chunk.page_num }} 页</span>
            <span v-if="chunk.section_title">{{ chunk.section_title }}</span>
          </div>
          <pre class="chunk-text">{{ chunk.text }}</pre>
        </div>
      </div>
    </el-dialog>

    <el-dialog v-model="parseVisible" title="解析预览与纠错" width="1180px" top="3vh">
      <div class="parse-preview" v-loading="parseLoading">
        <div class="preview-head">
          <div>
            <strong>{{ currentParseDoc?.original_filename || currentParseDoc?.filename || '—' }}</strong>
            <small>{{ currentParseDoc?.doc_id || '—' }}</small>
          </div>
          <div class="preview-actions">
            <el-tag :type="parsePreview?.manual ? 'success' : 'info'" size="small">
              {{ parsePreview?.manual ? '人工修正文' : '自动解析文本' }}
            </el-tag>
            <el-button size="small" plain :disabled="parseLoading || savingCorrection" @click="forceReloadParsePreview">重新解析原文</el-button>
          </div>
        </div>

        <div class="preview-stats">
          <div class="detail-card">
            <span>文本字符</span>
            <strong>{{ parseText.length }}</strong>
          </div>
          <div class="detail-card">
            <span>预计 Chunks</span>
            <strong>{{ parsePreview?.chunk_count || 0 }}</strong>
          </div>
          <div class="detail-card">
            <span>解析来源</span>
            <strong>{{ parseSourceLabel(parsePreview?.source) }}</strong>
          </div>
          <div class="detail-card">
            <span>更新时间</span>
            <strong>{{ shortTime(parsePreview?.updated_at) }}</strong>
          </div>
        </div>

        <div v-if="parseWarnings.length" class="readable-warning">
          <strong>解析提示</strong>
          <p>{{ parseWarnings.map(readableWarning).join('；') }}</p>
        </div>

        <div class="parse-layout">
          <section class="parse-editor">
            <div class="parse-section-head">
              <div>
                <strong>解析文本</strong>
                <small>可直接修改页眉页脚、OCR 错字、段落顺序和缺失文字。</small>
              </div>
            </div>
            <el-input v-model="parseText" type="textarea" :rows="20" resize="none" />
          </section>

          <section class="chunk-preview">
            <div class="parse-section-head">
              <div>
                <strong>切片预览</strong>
                <small>保存后入库会以左侧修正文重新切分。</small>
              </div>
            </div>
            <div v-if="parsePreview?.chunks_preview?.length" class="chunk-preview-list">
              <div v-for="chunk in parsePreview.chunks_preview" :key="chunk.chunk_index" class="chunk-preview-item">
                <div class="chunk-meta">
                  <el-tag size="small">#{{ chunk.chunk_index }}</el-tag>
                  <span v-if="chunk.page_num">第 {{ chunk.page_num }} 页</span>
                  <span v-if="chunk.section_title">{{ chunk.section_title }}</span>
                  <span>{{ chunk.token_count || 0 }} tokens</span>
                </div>
                <p>{{ chunk.text }}</p>
              </div>
            </div>
            <el-empty v-else description="暂无切片预览" :image-size="72" />
          </section>
        </div>

        <div class="correction-bar">
          <el-input v-model="correctionNote" placeholder="纠错说明，可空，例如：删除页眉、修正 OCR 错字" />
          <el-button plain :loading="savingCorrection" :disabled="!parseText.trim()" @click="saveCorrection(false)">保存修正</el-button>
          <el-button type="primary" :loading="savingCorrection" :disabled="!parseText.trim()" @click="saveCorrection(true)">保存并重新入库</el-button>
        </div>
      </div>
    </el-dialog>

    <el-dialog v-model="statusVisible" title="处理详情" width="880px" top="4vh" @closed="stopDetailTimer">
      <div v-if="currentStatus" class="status-detail" v-loading="statusLoading">
        <div class="detail-head">
          <div>
            <strong>{{ currentStatus.original_filename || currentStatus.filename }}</strong>
            <small>{{ currentStatus.doc_id }}</small>
          </div>
          <el-tag :type="statusTagType(currentStatus.status)" size="small">{{ statusLabel(currentStatus.status) }}</el-tag>
        </div>

        <div class="detail-grid">
          <div class="detail-card">
            <span>进度</span>
            <strong>{{ Math.round((currentStatus.progress || 0) * 100) }}%</strong>
          </div>
          <div class="detail-card">
            <span>Chunks</span>
            <strong>{{ currentStatus.chunk_count || 0 }}</strong>
          </div>
          <div class="detail-card">
            <span>实体</span>
            <strong>{{ currentStatus.entity_count || 0 }}</strong>
          </div>
          <div class="detail-card">
            <span>关系</span>
            <strong>{{ currentStatus.relation_count || 0 }}</strong>
          </div>
          <div class="detail-card">
            <span>模式</span>
            <strong>{{ ingestProfileLabel(currentStatus.metadata?.ingest_profile) }}</strong>
          </div>
          <div class="detail-card">
            <span>图谱</span>
            <strong>{{ graphOptionLabel(currentStatus) }}</strong>
          </div>
        </div>

        <div v-if="readableError(currentStatus)" class="readable-error">
          <strong>失败原因</strong>
          <p>{{ readableError(currentStatus) }}</p>
          <small v-if="currentStatus.error_message">原始信息：{{ currentStatus.error_message }}</small>
        </div>

        <div v-if="currentStatus.warning" class="readable-warning">
          <strong>处理提示</strong>
          <p>{{ readableWarning(currentStatus.warning) }}</p>
        </div>

        <div class="stage-list">
          <div v-for="step in visibleIngestSteps" :key="step.status" :class="['stage-item', stepClass(step.status)]">
            <span class="stage-dot" />
            <div>
              <strong>{{ step.label }}</strong>
              <small>{{ step.description }}</small>
            </div>
          </div>
        </div>

        <section class="log-panel">
          <div class="log-header">
            <strong>任务日志</strong>
            <small v-if="currentStatus.latest_task">Task {{ currentStatus.latest_task.task_id }}</small>
          </div>
          <div v-if="taskLogs.length" class="log-list">
            <div v-for="(log, index) in taskLogs" :key="index" class="log-item">
              <el-tag size="small" :type="logType(log.level)">{{ log.level || 'INFO' }}</el-tag>
              <span>{{ log.message }}</span>
            </div>
          </div>
          <el-empty v-else description="暂无任务日志" />
        </section>
      </div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  docApi,
  type ChunkItem,
  type DocItem,
  type DocStatus,
  type IngestProfile,
  type ParsePreview,
  type TaskLogItem,
} from '@/api/client'

const docs = ref<DocItem[]>([])
const docTotal = ref(0)
const loading = ref(false)
const pending = ref<File[]>([])
const uploading = ref(false)
const autoProcess = ref(false)
const ingestProfile = ref<IngestProfile>('standard')
const bookBuildGraph = ref(false)
const chunkVisible = ref(false)
const currentChunks = ref<ChunkItem[]>([])
const parseVisible = ref(false)
const parseLoading = ref(false)
const savingCorrection = ref(false)
const currentParseDoc = ref<DocItem | null>(null)
const parsePreview = ref<ParsePreview | null>(null)
const parseText = ref('')
const correctionNote = ref('')
const statusVisible = ref(false)
const statusLoading = ref(false)
const currentStatus = ref<DocStatus | null>(null)
let timer: ReturnType<typeof setInterval> | null = null
let detailTimer: ReturnType<typeof setInterval> | null = null

const hasProcessing = computed(() => docs.value.some((doc) => !['completed', 'failed', 'deleted', 'uploaded'].includes(doc.status)))
const completedCount = computed(() => docs.value.filter((doc) => doc.status === 'completed').length)
const failedCount = computed(() => docs.value.filter((doc) => doc.status === 'failed').length)
const processingCount = computed(() => docs.value.filter((doc) => !['completed', 'failed', 'deleted', 'uploaded'].includes(doc.status)).length)
const taskLogs = computed<TaskLogItem[]>(() => currentStatus.value?.latest_task?.logs || [])
const parseWarnings = computed(() => parsePreview.value?.warnings || [])

const ingestSteps = [
  { status: 'uploaded', label: '已登记', description: '文件已保存并写入文档记录。' },
  { status: 'parsing', label: '解析文本', description: '读取 PDF、DOCX 或 TXT 内容。' },
  { status: 'chunking', label: '文本切分', description: '按章节、页码或滑动窗口生成 Chunk。' },
  { status: 'embedding', label: '向量化', description: '生成 Embedding 并写入 Chroma。' },
  { status: 'extracting_entities', label: '抽取实体', description: '识别事故、场所、引火源、痕迹物证等节点。' },
  { status: 'extracting_relations', label: '抽取关系', description: '识别引燃、导致、位于、产生等关系。' },
  { status: 'completed', label: '入库完成', description: '文档可用于检索、问答和图谱审核。' },
]

const statusOrder = ['uploaded', 'parsing', 'parsed', 'chunking', 'embedding', 'extracting_entities', 'extracting_relations', 'indexing_graph', 'completed']

const visibleIngestSteps = computed(() => {
  if (
    currentStatus.value?.metadata?.ingest_profile === 'book'
    && currentStatus.value?.metadata?.graph_extraction_skipped !== false
  ) {
    return ingestSteps.filter((step) => !['extracting_entities', 'extracting_relations'].includes(step.status))
  }
  return ingestSteps
})

async function loadDocs() {
  loading.value = true
  try {
    const response = await docApi.list(1, 100)
    const data = response.data?.data || response.data
    docs.value = data?.items || []
    docTotal.value = data?.total || 0

    if (hasProcessing.value && !timer) {
      timer = setInterval(loadDocs, 3000)
    } else if (!hasProcessing.value && timer) {
      clearInterval(timer)
      timer = null
    }
  } catch {
    // ignore
  } finally {
    loading.value = false
  }
}

function onFile(file: any) {
  const raw = file?.raw
  if (raw instanceof File) {
    pending.value.push(raw)
  }
}

function removeFile(file: File) {
  pending.value = pending.value.filter((item) => item !== file)
}

async function uploadAll() {
  if (!pending.value.length) return
  uploading.value = true
  for (const file of pending.value) {
    try {
      const response = await docApi.upload(file)
      const doc = response.data?.data || response.data
      if (autoProcess.value && doc?.doc_id && doc.status === 'uploaded') {
        await docApi.process(doc.doc_id, processPayload(ingestProfile.value))
        ElMessage.success(`${file.name} 已上传并创建${ingestProfileLabel(ingestProfile.value)}任务`)
      } else if (autoProcess.value && doc?.status === 'completed') {
        ElMessage.success(`${file.name} 已存在且已完成入库`)
      } else {
        ElMessage.success(`${file.name} 已保存`)
      }
    } catch (err: any) {
      ElMessage.error(`${file.name} 上传失败：${formatApiError(err)}`)
    }
  }
  pending.value = []
  uploading.value = false
  await loadDocs()
}

async function processDoc(id: string, profile: IngestProfile = ingestProfile.value) {
  try {
    await docApi.process(id, processPayload(profile))
    ElMessage.success(`已创建${ingestProfileLabel(profile)}任务`)
    await loadDocs()
  } catch {
    ElMessage.error('操作失败')
  }
}

async function reprocessDoc(id: string, profile: IngestProfile = ingestProfile.value) {
  try {
    await docApi.reprocess(id, processPayload(profile))
    ElMessage.success(`已创建${ingestProfileLabel(profile)}任务`)
    await loadDocs()
  } catch {
    ElMessage.error('操作失败')
  }
}

async function deleteDoc(id: string) {
  try {
    await ElMessageBox.confirm('确认删除？向量和图谱数据将被清理。', '删除', { type: 'warning' })
    await docApi.delete(id)
    ElMessage.success('已删除')
    await loadDocs()
  } catch {
    // ignore
  }
}

async function showChunks(row: DocItem) {
  try {
    const response = await docApi.getChunks(row.doc_id)
    const data = response.data?.data || response.data
    currentChunks.value = (data?.chunks || []).sort((a: any, b: any) => a.chunk_index - b.chunk_index)
    chunkVisible.value = true
  } catch {
    ElMessage.error('加载失败')
  }
}

async function showParsePreview(row: DocItem) {
  currentParseDoc.value = row
  parseVisible.value = true
  correctionNote.value = ''
  await reloadParsePreview(false)
}

async function reloadParsePreview(force = false) {
  if (!currentParseDoc.value) return
  parseLoading.value = true
  try {
    const response = await docApi.getParsePreview(currentParseDoc.value.doc_id, force)
    const data = response.data?.data || response.data
    parsePreview.value = data
    parseText.value = data?.text || ''
    if (force) {
      ElMessage.success('已重新解析原文件')
    }
  } catch (err: any) {
    ElMessage.error(`解析预览加载失败：${formatApiError(err)}`)
  } finally {
    parseLoading.value = false
  }
}

async function forceReloadParsePreview() {
  if (parsePreview.value?.manual) {
    try {
      await ElMessageBox.confirm(
        '重新解析原文件会用自动解析文本覆盖当前人工修正文。确认继续？',
        '重新解析原文',
        { type: 'warning' },
      )
    } catch {
      return
    }
  }
  await reloadParsePreview(true)
}

async function saveCorrection(reprocess: boolean) {
  if (!currentParseDoc.value || !parseText.value.trim()) return
  if (reprocess) {
    try {
      await ElMessageBox.confirm(
        '保存后会清理该文档已有向量和图谱索引，并用修正文重新入库。确认继续？',
        '保存并重新入库',
        { type: 'warning' },
      )
    } catch {
      return
    }
  }
  savingCorrection.value = true
  try {
    await docApi.saveParseCorrection(currentParseDoc.value.doc_id, {
      text: parseText.value,
      note: correctionNote.value,
      reprocess,
    })
    ElMessage.success(reprocess ? '修正文已保存，并已创建重新入库任务' : '修正文已保存，后续入库将优先使用该文本')
    parseVisible.value = false
    await loadDocs()
  } catch (err: any) {
    ElMessage.error(`保存失败：${formatApiError(err)}`)
  } finally {
    savingCorrection.value = false
  }
}

async function showStatus(row: DocItem) {
  statusVisible.value = true
  await refreshStatus(row.doc_id, true)
  if (currentStatus.value && isProcessingStatus(currentStatus.value.status)) {
    startDetailTimer(row.doc_id)
  }
}

async function refreshStatus(docId: string, showLoading = false) {
  if (showLoading) statusLoading.value = true
  try {
    const response = await docApi.getStatus(docId)
    currentStatus.value = response.data?.data || response.data
    if (currentStatus.value && !isProcessingStatus(currentStatus.value.status)) {
      stopDetailTimer()
    }
  } catch {
    ElMessage.error('处理详情加载失败')
  } finally {
    statusLoading.value = false
  }
}

function startDetailTimer(docId: string) {
  stopDetailTimer()
  detailTimer = setInterval(() => refreshStatus(docId), 2500)
}

function stopDetailTimer() {
  if (detailTimer) {
    clearInterval(detailTimer)
    detailTimer = null
  }
}

function statusClass(status: string) {
  return ({ completed: 'ok', failed: 'err' } as any)[status] || 'busy'
}

function statusLabel(status: string) {
  return ({ uploaded: '待处理', completed: '已完成', failed: '失败', deleted: '已删除' } as any)[status] || '处理中'
}

function statusTagType(status: string) {
  return ({ completed: 'success', failed: 'danger', deleted: 'info', uploaded: 'warning' } as any)[status] || 'warning'
}

function ingestProfileLabel(value?: string) {
  return value === 'book' ? '书籍入库' : '标准入库'
}

function ingestProfileDescription(value?: string) {
  return value === 'book'
    ? bookBuildGraph.value
      ? '适合教材、规范、专著；将完成向量入库并继续抽取图谱，耗时和模型调用量会明显增加。'
      : '适合教材、规范、专著；完成解析、结构切分和向量入库，跳过逐 Chunk 图谱抽取。'
    : '适合报告、案例、规范片段，完成向量入库并抽取图谱节点与关系。'
}

function processPayload(profile: IngestProfile) {
  return {
    ingest_profile: profile,
    build_graph: profile === 'book' ? bookBuildGraph.value : true,
  }
}

function isBookDoc(row: DocItem) {
  return row.metadata?.ingest_profile === 'book' || row.metadata?.document_kind === 'book'
}

function graphOptionLabel(row: DocItem | DocStatus | null) {
  if (!row) return '—'
  if (row.metadata?.ingest_profile === 'book') {
    return row.metadata?.graph_extraction_skipped === false ? '开启' : '关闭'
  }
  return '开启'
}

function isProcessingStatus(status: string) {
  return !['uploaded', 'completed', 'failed', 'deleted'].includes(status)
}

function stepClass(stepStatus: string) {
  const status = currentStatus.value?.status || 'uploaded'
  if (status === 'failed') {
    return currentStatus.value?.current_step === stepStatus ? 'error' : 'pending'
  }
  const currentIndex = statusOrder.indexOf(status)
  const stepIndex = statusOrder.indexOf(stepStatus)
  if (currentIndex === -1 || stepIndex === -1) return 'pending'
  if (status === 'completed' || currentIndex > stepIndex) return 'done'
  if (currentIndex === stepIndex) return 'active'
  return 'pending'
}

function logType(level: string) {
  const normalized = (level || '').toUpperCase()
  if (normalized === 'ERROR') return 'danger'
  if (normalized === 'WARNING' || normalized === 'WARN') return 'warning'
  return 'info'
}

function readableError(item: { error_message?: string | null } | null) {
  const raw = item?.error_message || ''
  if (!raw) return ''
  if (/suspected_scanned_pdf|扫描/i.test(raw)) return '该 PDF 可能是扫描件，当前系统未启用 OCR，无法提取有效文本。'
  if (/api[_ -]?key|unauthorized|401|鉴权|token/i.test(raw)) return '模型服务鉴权失败，请检查 LLM_API_KEY 或 API Token 配置。'
  if (/neo4j|bolt/i.test(raw)) return 'Neo4j 图数据库连接失败，请确认 Docker 服务、账号和密码配置。'
  if (/chroma|chromadb/i.test(raw)) return 'ChromaDB 向量库连接失败，请确认 Chroma 服务已启动。'
  if (/connection|connect|econnrefused|连接/i.test(raw)) return '外部服务连接失败，请检查后端依赖服务是否全部启动。'
  if (/timeout|timed out|超时/i.test(raw)) return '处理超时，通常是模型服务响应慢或文档内容过大。'
  if (/mime|扩展名|文件类型/i.test(raw)) return '文件类型校验失败，请上传真实的 PDF、DOCX 或 TXT 文件。'
  if (/文件过大|too large/i.test(raw)) return '文件超过上传大小限制，请拆分文档或调整 MAX_UPLOAD_SIZE_MB。'
  if (/PDF 文件头|DOCX 文件结构|文件损坏/i.test(raw)) return '文件结构校验失败，文件可能损坏或扩展名与实际格式不一致。'
  return raw
}

function readableWarning(warning: string) {
  if (warning.includes('suspected_scanned_pdf')) return '检测到疑似扫描版 PDF。若文本抽取结果为空，需要先进行 OCR。'
  return warning
}

function parseSourceLabel(source?: string) {
  return ({ manual: '人工', parser: '解析器' } as Record<string, string>)[source || ''] || '缓存'
}

function shortTime(value?: string) {
  if (!value) return '—'
  return value.replace('T', ' ').slice(0, 16)
}

function formatApiError(err: any) {
  return err?.response?.data?.detail || err?.message || '请求失败'
}

onMounted(loadDocs)
onUnmounted(() => {
  if (timer) clearInterval(timer)
  stopDetailTimer()
})
</script>

<style scoped>
.docs {
  gap: 12px;
}

.docs :deep(.el-table) {
  width: 100%;
}

.upload-panel-inner {
  display: grid;
  gap: 12px;
}

.docs-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.upload-dropzone {
  min-height: 116px;
  padding: 20px 18px;
  display: grid;
  place-items: center;
  gap: 6px;
  text-align: center;
  border: 1px dashed var(--border-default);
  border-radius: var(--radius-md);
  background: #fbfcfd;
}

.upload-icon {
  width: 28px;
  height: 28px;
  color: var(--text-muted);
}

.upload-icon :deep(svg) {
  width: 28px !important;
  height: 28px !important;
}

.upload-dropzone h3 {
  color: var(--text-title);
  font-size: 0.88rem;
  font-weight: 600;
}

.upload-dropzone p {
  color: var(--text-muted);
  font-size: 0.78rem;
}

.upload-options,
.mode-panel {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 14px;
  padding: 12px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: var(--bg-soft);
}

.upload-options div,
.mode-panel div {
  display: grid;
  gap: 3px;
}

.upload-options strong,
.mode-panel strong {
  color: var(--text-title);
  font-size: 0.88rem;
  font-weight: 800;
}

.upload-options span,
.mode-panel span {
  color: var(--text-muted);
  font-size: 0.78rem;
  line-height: 1.55;
}

.mode-controls {
  display: flex !important;
  flex-wrap: wrap;
  justify-content: flex-end;
  align-items: center;
  gap: 10px !important;
}

.check-option {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  min-height: 32px;
  padding: 0 10px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-sm);
  background: #ffffff;
  color: var(--text-secondary);
  cursor: pointer;
  font-size: 0.78rem;
  font-weight: 800;
  user-select: none;
}

.check-option input {
  width: 14px;
  height: 14px;
  accent-color: var(--brand-fire);
}

.check-option span {
  color: inherit;
  font-size: inherit;
  line-height: 1;
}

.pending-panel {
  display: grid;
  gap: 10px;
  padding: 12px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: var(--bg-soft);
}

.pending-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
}

.pending-list,
.ops,
.status-summary {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.doc-main {
  display: grid;
  gap: 4px;
}

.doc-title-line {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}

.doc-main strong {
  color: var(--text-title);
  font-size: 0.94rem;
  font-weight: 600;
}

.doc-main small {
  color: var(--text-soft);
  font-size: 0.72rem;
  font-family: var(--font-mono);
}

.doc-main em {
  color: var(--color-danger);
  font-size: 0.76rem;
  font-style: normal;
  line-height: 1.45;
}

.status-cell {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: var(--text-secondary);
}

.status-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
}

.status-dot.ok {
  background: var(--color-success);
}

.status-dot.err {
  background: var(--color-danger);
}

.status-dot.busy {
  background: var(--color-warning);
}

.dim {
  color: var(--text-soft);
}

.chunk-list {
  display: grid;
  gap: 14px;
}

.chunk-item {
  display: grid;
  gap: 12px;
}

.chunk-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  color: var(--text-muted);
  font-size: 0.82rem;
}

.chunk-text {
  white-space: pre-wrap;
  padding: 14px;
  border-radius: var(--radius-md);
  background: var(--bg-soft);
  color: var(--text-primary);
  line-height: 1.85;
  max-height: 220px;
  overflow-y: auto;
}

.parse-preview {
  display: grid;
  gap: 14px;
}

.preview-head,
.parse-section-head,
.correction-bar {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
}

.preview-head div,
.parse-section-head div {
  display: grid;
  gap: 4px;
}

.preview-head strong,
.parse-section-head strong {
  color: var(--text-title);
  font-size: 0.94rem;
  font-weight: 800;
}

.preview-head small,
.parse-section-head small {
  color: var(--text-muted);
  font-size: 0.76rem;
}

.preview-actions {
  display: flex !important;
  grid-template-columns: none !important;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
}

.preview-stats {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
}

.preview-stats .detail-card strong {
  font-size: 0.98rem;
  overflow-wrap: anywhere;
}

.parse-layout {
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) minmax(320px, 0.85fr);
  gap: 12px;
  align-items: start;
}

.parse-editor,
.chunk-preview {
  display: grid;
  gap: 10px;
  min-width: 0;
  padding: 12px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: var(--bg-soft);
}

.parse-editor :deep(.el-textarea__inner) {
  min-height: 520px !important;
  font-family: var(--font-mono);
  font-size: 0.82rem;
  line-height: 1.75;
}

.chunk-preview-list {
  display: grid;
  gap: 10px;
  max-height: 560px;
  overflow-y: auto;
}

.chunk-preview-item {
  display: grid;
  gap: 8px;
  padding: 10px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-sm);
  background: #ffffff;
}

.chunk-preview-item p {
  display: -webkit-box;
  max-height: 96px;
  overflow: hidden;
  color: var(--text-primary);
  font-size: 0.8rem;
  line-height: 1.65;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 4;
}

.correction-bar {
  align-items: center;
  padding-top: 2px;
}

.correction-bar :deep(.el-input) {
  min-width: 0;
  flex: 1;
}

.status-detail {
  display: grid;
  gap: 14px;
}

.detail-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 14px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--border-subtle);
}

.detail-head div {
  display: grid;
  gap: 4px;
}

.detail-head strong {
  color: var(--text-title);
  font-size: 1rem;
  font-weight: 800;
}

.detail-head small {
  color: var(--text-soft);
  font-family: var(--font-mono);
  font-size: 0.74rem;
}

.detail-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 10px;
}

.detail-card {
  display: grid;
  gap: 4px;
  padding: 12px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: var(--bg-soft);
}

.detail-card span {
  color: var(--text-muted);
  font-size: 0.7rem;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.detail-card strong {
  color: var(--text-title);
  font-size: 1.15rem;
  font-weight: 800;
}

.readable-error,
.readable-warning {
  display: grid;
  gap: 4px;
  padding: 12px;
  border-radius: var(--radius-md);
  line-height: 1.55;
}

.readable-error {
  border: 1px solid rgba(180, 71, 71, 0.22);
  background: rgba(180, 71, 71, 0.08);
  color: var(--color-danger);
}

.readable-warning {
  border: 1px solid rgba(185, 107, 24, 0.22);
  background: rgba(185, 107, 24, 0.08);
  color: var(--color-warning);
}

.readable-error strong,
.readable-warning strong {
  font-size: 0.86rem;
  font-weight: 800;
}

.readable-error p,
.readable-warning p,
.readable-error small {
  font-size: 0.82rem;
}

.readable-error small {
  color: var(--text-muted);
}

.stage-list {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(118px, 1fr));
  gap: 8px;
}

.stage-item {
  display: grid;
  gap: 8px;
  align-content: start;
  min-height: 108px;
  padding: 12px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: #ffffff;
}

.stage-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: var(--text-soft);
}

.stage-item strong {
  display: block;
  color: var(--text-title);
  font-size: 0.82rem;
  font-weight: 800;
}

.stage-item small {
  display: block;
  color: var(--text-muted);
  font-size: 0.74rem;
  line-height: 1.45;
}

.stage-item.done {
  background: rgba(35, 118, 95, 0.05);
  border-color: rgba(35, 118, 95, 0.2);
}

.stage-item.done .stage-dot {
  background: var(--color-success);
}

.stage-item.active {
  background: rgba(217, 95, 43, 0.06);
  border-color: rgba(217, 95, 43, 0.24);
}

.stage-item.active .stage-dot {
  background: var(--brand-fire);
}

.stage-item.error {
  background: rgba(180, 71, 71, 0.06);
  border-color: rgba(180, 71, 71, 0.24);
}

.stage-item.error .stage-dot {
  background: var(--color-danger);
}

.log-panel {
  display: grid;
  gap: 10px;
  padding: 12px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: var(--bg-soft);
}

.log-header {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: center;
}

.log-header strong {
  color: var(--text-title);
  font-size: 0.9rem;
  font-weight: 800;
}

.log-header small {
  color: var(--text-soft);
  font-family: var(--font-mono);
  font-size: 0.72rem;
}

.log-list {
  display: grid;
  gap: 8px;
  max-height: 240px;
  overflow-y: auto;
}

.log-item {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 8px;
  align-items: start;
  color: var(--text-secondary);
  font-size: 0.82rem;
}

@media (max-width: 720px) {
  .pending-header {
    flex-direction: column;
    align-items: stretch;
  }

  .upload-options,
  .mode-panel,
  .detail-head,
  .preview-head,
  .parse-section-head,
  .correction-bar {
    align-items: stretch;
    flex-direction: column;
  }

  .detail-grid,
  .stage-list,
  .preview-stats,
  .parse-layout {
    grid-template-columns: 1fr;
  }
}
</style>
