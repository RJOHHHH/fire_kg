<template>
  <div class="page-shell transcript-page">
    <section class="panel">
      <div class="panel-inner transcript-form">
        <div class="panel-header compact">
          <div>
            <div class="panel-title">笔录录入</div>
            <div class="panel-subtitle">录入询问笔录后，系统会自动抽取时间、地点、人物、行为、物品和否认陈述。</div>
          </div>
          <el-button plain :loading="loading" @click="loadTranscripts">刷新</el-button>
        </div>

        <div class="form-grid">
          <label>
            <span>标题</span>
            <el-input v-model="form.title" placeholder="张某第一次询问笔录" />
          </label>
          <label>
            <span>被询问人</span>
            <el-input v-model="form.person_name" placeholder="张某" />
          </label>
          <label>
            <span>身份</span>
            <el-input v-model="form.role" placeholder="仓库管理员 / 目击人" />
          </label>
          <label>
            <span>笔录时间</span>
            <el-input v-model="form.transcript_time" placeholder="2026-05-05 10:30" />
          </label>
          <label>
            <span>案件编号</span>
            <el-input v-model="form.case_id" placeholder="可空" />
          </label>
        </div>

        <el-input
          v-model="form.text"
          type="textarea"
          :rows="7"
          resize="none"
          placeholder="粘贴笔录正文，例如：我19点30分从仓库东门离开。爆炸前我没有动过液化气瓶阀门。"
        />

        <div class="form-actions">
          <span>建议先用文档解析预览校正 OCR 文本，再粘贴关键笔录内容。</span>
          <el-button type="primary" :loading="saving" :disabled="!form.title.trim() || !form.text.trim()" @click="saveTranscript">
            保存并抽取陈述
          </el-button>
        </div>
      </div>
    </section>

    <div class="compare-layout">
      <aside class="panel transcript-side">
        <div class="panel-inner side-inner">
          <div>
            <div class="panel-title">笔录列表</div>
            <div class="panel-subtitle">选择至少两份进行智能对比。</div>
          </div>

          <div v-if="transcripts.length" class="transcript-list">
            <article
              v-for="item in transcripts"
              :key="item.id"
              :class="['transcript-card', { selected: selectedIds.includes(item.id) }]"
            >
              <button type="button" @click="toggleSelect(item.id)">
                <strong>{{ item.title }}</strong>
                <span>{{ item.person_name || '未填姓名' }} · {{ item.role || '未填身份' }}</span>
                <small>{{ item.statement_count }} 条陈述 · {{ shortTime(item.created_at) }}</small>
              </button>
              <div class="card-actions">
                <button type="button" @click="showStatements(item)">陈述</button>
                <button type="button" @click="deleteTranscript(item.id)">删除</button>
              </div>
            </article>
          </div>
          <el-empty v-else description="暂无笔录" :image-size="72" />

          <el-button type="primary" :disabled="selectedIds.length < 2" :loading="comparing" @click="compareSelected">
            对比已选 {{ selectedIds.length }} 份
          </el-button>
        </div>
      </aside>

      <section class="panel compare-main">
        <div class="panel-inner compare-inner">
          <div class="summary-grid">
            <article class="summary-card danger">
              <span>冲突点</span>
              <strong>{{ compareResult?.conflict_count || 0 }}</strong>
              <small>高风险优先核查</small>
            </article>
            <article class="summary-card">
              <span>陈述单元</span>
              <strong>{{ compareResult?.statement_count || 0 }}</strong>
              <small>从已选笔录抽取</small>
            </article>
            <article class="summary-card">
              <span>时间线</span>
              <strong>{{ compareResult?.timeline.length || 0 }}</strong>
              <small>含时间表达的陈述</small>
            </article>
            <article class="summary-card">
              <span>人物</span>
              <strong>{{ compareResult?.matrix.length || 0 }}</strong>
              <small>行为矩阵覆盖人数</small>
            </article>
          </div>

          <el-tabs v-model="activeTab">
            <el-tab-pane label="冲突点" name="conflicts">
              <div v-if="compareResult?.conflicts.length" class="conflict-list">
                <article v-for="conflict in compareResult.conflicts" :key="conflict.id" class="conflict-card">
                  <div class="conflict-head">
                    <div>
                      <strong>{{ conflict.conflict_type }}</strong>
                      <small>{{ conflict.explanation }}</small>
                    </div>
                    <el-tag :type="severityType(conflict.severity)" size="small">{{ severityLabel(conflict.severity) }}</el-tag>
                  </div>
                  <div class="statement-pair">
                    <div>
                      <span>陈述 A</span>
                      <p>{{ conflict.statement_a.evidence_text }}</p>
                    </div>
                    <div>
                      <span>陈述 B</span>
                      <p>{{ conflict.statement_b.evidence_text }}</p>
                    </div>
                  </div>
                  <div class="follow-ups">
                    <strong>建议追问</strong>
                    <ul>
                      <li v-for="question in conflict.follow_up_questions" :key="question">{{ question }}</li>
                    </ul>
                  </div>
                </article>
              </div>
              <el-empty v-else description="暂无对比结果或未发现明确冲突" />
            </el-tab-pane>

            <el-tab-pane label="时间线" name="timeline">
              <el-table :data="compareResult?.timeline || []" empty-text="暂无时间线">
                <el-table-column prop="time_text" label="时间" width="110" />
                <el-table-column prop="speaker" label="陈述人" width="110" />
                <el-table-column label="行为" width="150">
                  <template #default="{ row }">{{ [row.action, row.object].filter(Boolean).join(' / ') || '—' }}</template>
                </el-table-column>
                <el-table-column prop="location" label="地点" width="130" />
                <el-table-column prop="evidence_text" label="原文" min-width="320" />
              </el-table>
            </el-tab-pane>

            <el-tab-pane label="人物行为矩阵" name="matrix">
              <el-table :data="compareResult?.matrix || []" empty-text="暂无矩阵">
                <el-table-column prop="speaker" label="人物" width="130" />
                <el-table-column label="行为统计" min-width="260">
                  <template #default="{ row }">
                    <div class="tag-list">
                      <el-tag v-for="(count, name) in row.actions" :key="name" size="small">{{ name }} {{ count }}</el-tag>
                    </div>
                  </template>
                </el-table-column>
                <el-table-column label="风险对象" min-width="220">
                  <template #default="{ row }">
                    <div class="tag-list">
                      <el-tag v-for="item in row.risky_objects" :key="item" type="warning" size="small">{{ item }}</el-tag>
                      <span v-if="!row.risky_objects.length" class="muted">—</span>
                    </div>
                  </template>
                </el-table-column>
              </el-table>
            </el-tab-pane>

            <el-tab-pane label="报告" name="report">
              <div class="report-box">
                <el-input :model-value="compareResult?.report_markdown || ''" type="textarea" :rows="18" resize="none" readonly />
                <el-button plain :disabled="!compareResult?.report_markdown" @click="downloadReport">导出 Markdown</el-button>
              </div>
            </el-tab-pane>
          </el-tabs>
        </div>
      </section>
    </div>

    <el-dialog v-model="statementVisible" title="陈述单元" width="960px" top="4vh">
      <el-table :data="currentStatements" empty-text="暂无陈述">
        <el-table-column prop="sequence" label="#" width="64" />
        <el-table-column prop="speaker" label="陈述人" width="100" />
        <el-table-column prop="time_text" label="时间" width="110" />
        <el-table-column prop="location" label="地点" width="120" />
        <el-table-column label="行为/对象" width="160">
          <template #default="{ row }">{{ [row.action, row.object].filter(Boolean).join(' / ') || '—' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <el-tag :type="row.polarity === 'negated' ? 'warning' : 'success'" size="small">
              {{ row.polarity === 'negated' ? '否认' : '肯定' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="evidence_text" label="原文" min-width="280" />
      </el-table>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  transcriptApi,
  type TranscriptCompareResponse,
  type TranscriptItem,
  type TranscriptStatement,
} from '@/api/client'

const form = reactive({
  title: '',
  person_name: '',
  role: '',
  transcript_time: '',
  case_id: '',
  text: '',
})
const transcripts = ref<TranscriptItem[]>([])
const selectedIds = ref<string[]>([])
const compareResult = ref<TranscriptCompareResponse | null>(null)
const currentStatements = ref<TranscriptStatement[]>([])
const activeTab = ref('conflicts')
const statementVisible = ref(false)
const loading = ref(false)
const saving = ref(false)
const comparing = ref(false)

async function loadTranscripts() {
  loading.value = true
  try {
    const response = await transcriptApi.list(100)
    transcripts.value = response.data.items || []
    selectedIds.value = selectedIds.value.filter((id) => transcripts.value.some((item) => item.id === id))
  } catch {
    ElMessage.error('笔录列表加载失败')
  } finally {
    loading.value = false
  }
}

async function saveTranscript() {
  saving.value = true
  try {
    await transcriptApi.create({
      title: form.title.trim(),
      person_name: form.person_name.trim(),
      role: form.role.trim(),
      transcript_time: form.transcript_time.trim(),
      case_id: form.case_id.trim(),
      text: form.text.trim(),
    })
    Object.assign(form, { title: '', person_name: '', role: '', transcript_time: '', case_id: '', text: '' })
    ElMessage.success('笔录已保存并完成陈述抽取')
    await loadTranscripts()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '保存失败')
  } finally {
    saving.value = false
  }
}

function toggleSelect(id: string) {
  selectedIds.value = selectedIds.value.includes(id)
    ? selectedIds.value.filter((item) => item !== id)
    : [...selectedIds.value, id]
}

async function compareSelected() {
  if (selectedIds.value.length < 2) return
  comparing.value = true
  try {
    const response = await transcriptApi.compare(selectedIds.value)
    compareResult.value = response.data
    activeTab.value = 'conflicts'
    ElMessage.success('笔录对比完成')
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '对比失败')
  } finally {
    comparing.value = false
  }
}

async function showStatements(item: TranscriptItem) {
  try {
    const response = await transcriptApi.statements(item.id)
    currentStatements.value = response.data.items || []
    statementVisible.value = true
  } catch {
    ElMessage.error('陈述单元加载失败')
  }
}

async function deleteTranscript(id: string) {
  try {
    await ElMessageBox.confirm('确认删除该份笔录及其陈述单元？', '删除笔录', { type: 'warning' })
    await transcriptApi.delete(id)
    selectedIds.value = selectedIds.value.filter((item) => item !== id)
    ElMessage.success('已删除')
    await loadTranscripts()
  } catch (error) {
    if (error === 'cancel' || error === 'close') return
    ElMessage.error('删除失败')
  }
}

function downloadReport() {
  const content = compareResult.value?.report_markdown
  if (!content) return
  const blob = new Blob([content], { type: 'text/markdown;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `transcript-compare-${Date.now()}.md`
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}

function severityLabel(value: string) {
  return ({ high: '高风险', medium: '中风险', low: '一般差异' } as Record<string, string>)[value] || value
}

function severityType(value: string) {
  return ({ high: 'danger', medium: 'warning', low: 'info' } as Record<string, string>)[value] || 'info'
}

function shortTime(value: string) {
  if (!value) return '—'
  return value.replace('T', ' ').slice(0, 16)
}

onMounted(loadTranscripts)
</script>

<style scoped>
.transcript-page {
  gap: 12px;
}

.transcript-form,
.compare-inner,
.side-inner {
  display: grid;
  gap: 14px;
}

.panel-header.compact {
  margin-bottom: 0;
}

.form-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 12px;
}

.form-grid label {
  display: grid;
  gap: 6px;
  min-width: 0;
}

.form-grid span {
  color: var(--text-secondary);
  font-size: 0.76rem;
  font-weight: 800;
}

.form-actions {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}

.form-actions span,
.muted {
  color: var(--text-muted);
  font-size: 0.78rem;
}

.compare-layout {
  display: grid;
  grid-template-columns: 330px minmax(0, 1fr);
  gap: 12px;
  align-items: start;
}

.transcript-list {
  display: grid;
  gap: 9px;
  max-height: 520px;
  overflow-y: auto;
}

.transcript-card {
  display: grid;
  gap: 8px;
  padding: 10px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: var(--bg-soft);
}

.transcript-card.selected {
  border-color: rgba(217, 95, 43, 0.44);
  background: rgba(217, 95, 43, 0.06);
}

.transcript-card > button {
  display: grid;
  gap: 4px;
  width: 100%;
  border: none;
  background: transparent;
  cursor: pointer;
  text-align: left;
}

.transcript-card strong {
  color: var(--text-title);
  font-size: 0.86rem;
  font-weight: 800;
}

.transcript-card span,
.transcript-card small {
  color: var(--text-muted);
  font-size: 0.74rem;
}

.card-actions {
  display: flex;
  justify-content: flex-end;
  gap: 6px;
}

.card-actions button {
  padding: 3px 8px;
  border: 1px solid var(--border-default);
  border-radius: 999px;
  background: #ffffff;
  color: var(--text-secondary);
  cursor: pointer;
  font-size: 0.7rem;
  font-weight: 800;
}

.summary-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
}

.summary-card {
  display: grid;
  gap: 4px;
  min-height: 86px;
  padding: 12px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: var(--bg-soft);
}

.summary-card.danger {
  border-left: 4px solid var(--color-danger);
}

.summary-card span {
  color: var(--text-muted);
  font-size: 0.7rem;
  font-weight: 800;
}

.summary-card strong {
  color: var(--text-title);
  font-size: 1.35rem;
  font-weight: 800;
}

.summary-card small {
  color: var(--text-soft);
  font-size: 0.74rem;
}

.conflict-list {
  display: grid;
  gap: 12px;
}

.conflict-card {
  display: grid;
  gap: 12px;
  padding: 12px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: #ffffff;
}

.conflict-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
}

.conflict-head div {
  display: grid;
  gap: 4px;
}

.conflict-head strong,
.follow-ups strong {
  color: var(--text-title);
  font-weight: 800;
}

.conflict-head small {
  color: var(--text-muted);
}

.statement-pair {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.statement-pair div,
.follow-ups {
  display: grid;
  gap: 6px;
  padding: 10px;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  background: var(--bg-soft);
}

.statement-pair span {
  color: var(--text-muted);
  font-size: 0.72rem;
  font-weight: 800;
}

.statement-pair p,
.follow-ups li {
  color: var(--text-primary);
  line-height: 1.65;
}

.follow-ups ul {
  display: grid;
  gap: 4px;
  padding-left: 18px;
}

.tag-list {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.report-box {
  display: grid;
  gap: 10px;
}

@media (max-width: 1180px) {
  .compare-layout {
    grid-template-columns: 1fr;
  }

  .form-grid,
  .summary-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 720px) {
  .form-grid,
  .summary-grid,
  .statement-pair {
    grid-template-columns: 1fr;
  }

  .form-actions,
  .conflict-head {
    align-items: stretch;
    flex-direction: column;
  }
}
</style>
