<template>
  <div class="page-shell eval-page">
    <section class="panel">
      <div class="panel-inner eval-controls">
        <div class="control-main">
          <el-radio-group v-model="mode" size="small">
            <el-radio-button label="retrieval">检索评测</el-radio-button>
            <el-radio-button label="qa">问答评测</el-radio-button>
          </el-radio-group>

          <div class="topk-control">
            <span>TopK {{ topK }}</span>
            <el-slider v-model="topK" :min="1" :max="20" size="small" />
          </div>

          <div class="switch-list">
            <label>图谱增强 <el-switch v-model="useGraph" size="small" /></label>
            <label>查询改写 <el-switch v-model="useRewrite" size="small" /></label>
            <label>重排序 <el-switch v-model="useRerank" size="small" /></label>
          </div>
        </div>

        <el-button type="primary" :loading="running" @click="runEval">运行评测</el-button>
      </div>
    </section>

    <section class="metric-grid">
      <article v-for="card in summaryCards" :key="card.label" class="metric-card" :class="card.tone">
        <div>
          <div class="metric-label">{{ card.label }}</div>
          <div class="metric-value">{{ card.value }}</div>
        </div>
        <div class="metric-meta">
          <span>{{ card.note }}</span>
          <span>{{ card.meta }}</span>
        </div>
      </article>
    </section>

    <section class="panel">
      <div class="panel-inner">
        <div class="panel-header">
          <div>
            <div class="panel-title">评测集管理</div>
            <div class="panel-subtitle">维护问题、期望关键词、期望引用文档和答案要点。</div>
          </div>
          <div class="header-actions">
            <el-button plain @click="openImport">导入</el-button>
            <el-button plain @click="exportCases">导出</el-button>
            <el-button plain :loading="caseLoading" @click="loadCases">刷新</el-button>
            <el-button type="primary" @click="openCreate">新增用例</el-button>
          </div>
        </div>

        <el-table :data="cases" v-loading="caseLoading" empty-text="暂无评测问题">
          <el-table-column label="编号" width="170">
            <template #default="{ row }"><span class="mono">{{ row.id }}</span></template>
          </el-table-column>
          <el-table-column prop="category" label="类别" width="120" />
          <el-table-column prop="question" label="问题" min-width="280" />
          <el-table-column label="期望命中" min-width="240">
            <template #default="{ row }">
              <div class="term-list">
                <el-tag v-for="term in row.expected_terms.slice(0, 5)" :key="term" size="small">{{ term }}</el-tag>
                <span v-if="!row.expected_terms.length" class="muted">未配置</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="答案要点" min-width="220">
            <template #default="{ row }">
              <div class="term-list">
                <el-tag v-for="term in row.expected_answer_terms.slice(0, 4)" :key="term" size="small" type="success">{{ term }}</el-tag>
                <span v-if="!row.expected_answer_terms.length" class="muted">沿用期望命中</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="90" align="center">
            <template #default="{ row }">
              <el-tag :type="row.enabled ? 'success' : 'info'" size="small">{{ row.enabled ? '启用' : '停用' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="160" fixed="right">
            <template #default="{ row }">
              <div class="ops">
                <el-button size="small" plain @click="openEdit(row)">编辑</el-button>
                <el-button size="small" type="danger" plain @click="deleteCase(row)">删除</el-button>
              </div>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </section>

    <section class="panel">
      <div class="panel-inner">
        <div class="panel-header">
          <div>
            <div class="panel-title">评测结果</div>
            <div class="panel-subtitle">{{ resultHint }}</div>
          </div>
        </div>

        <el-table :data="details" v-loading="running" empty-text="尚未运行评测">
          <el-table-column label="结果" width="86" align="center">
            <template #default="{ row }">
              <el-tag :type="row.passed ? 'success' : 'danger'" size="small">
                {{ row.passed ? '通过' : '未过' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="问题" min-width="260">
            <template #default="{ row }">
              <div class="case-cell">
                <strong>{{ row.question }}</strong>
                <small>{{ row.case_id }} · {{ row.category }}</small>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="关键指标" min-width="280">
            <template #default="{ row }">
              <div class="score-list">
                <span>Terms {{ percent(row.answer_term_recall ?? row.term_recall) }}</span>
                <span>Sources {{ percent(row.source_term_recall ?? row.doc_recall) }}</span>
                <span v-if="row.citation_coverage !== undefined">Cite {{ percent(row.citation_coverage) }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="命中 / 来源" min-width="280">
            <template #default="{ row }">
              <div class="hit-cell">
                <div class="term-list">
                  <el-tag v-for="term in hitTerms(row).slice(0, 5)" :key="term" size="small" type="success">{{ term }}</el-tag>
                  <span v-if="!hitTerms(row).length" class="muted">无关键命中</span>
                </div>
                <small>{{ sourceText(row) }}</small>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="输出预览" min-width="340">
            <template #default="{ row }">
              <div class="preview-text">{{ row.answer_preview || firstResultText(row) || '—' }}</div>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </section>

    <el-dialog v-model="caseDialogVisible" :title="editingOriginalId ? '编辑评测用例' : '新增评测用例'" width="720px">
      <div class="case-form">
        <label>
          <span>编号</span>
          <el-input v-model="caseForm.id" placeholder="例如：lpg-ignition" :disabled="Boolean(editingOriginalId)" />
        </label>
        <label>
          <span>类别</span>
          <el-input v-model="caseForm.category" placeholder="例如：起火原因" />
        </label>
        <label class="wide">
          <span>问题</span>
          <el-input v-model="caseForm.question" type="textarea" :rows="3" resize="none" placeholder="输入评测问题" />
        </label>
        <label class="wide">
          <span>期望关键词</span>
          <el-input v-model="expectedTermsText" type="textarea" :rows="2" resize="none" placeholder="用逗号、顿号或换行分隔" />
        </label>
        <label class="wide">
          <span>答案要点</span>
          <el-input v-model="expectedAnswerTermsText" type="textarea" :rows="2" resize="none" placeholder="为空时沿用期望关键词" />
        </label>
        <label class="wide">
          <span>期望文档 ID</span>
          <el-input v-model="expectedDocIdsText" type="textarea" :rows="2" resize="none" placeholder="可选，用逗号、顿号或换行分隔" />
        </label>
        <div class="form-switch">
          <span>启用</span>
          <el-switch v-model="caseForm.enabled" />
        </div>
      </div>
      <template #footer>
        <el-button plain @click="caseDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="savingCase" @click="saveCase">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="importDialogVisible" title="导入评测集" width="760px">
      <div class="import-box">
        <div class="form-switch">
          <span>覆盖同编号用例</span>
          <el-switch v-model="importOverwrite" />
        </div>
        <el-input
          v-model="importText"
          type="textarea"
          :rows="12"
          resize="none"
          placeholder='每行一个 JSON，例如 {"id":"case-1","question":"...","expected_terms":["明火"],"category":"起火原因","enabled":true}'
        />
      </div>
      <template #footer>
        <el-button plain @click="importDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="importing" @click="importCases">导入</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { evalApi, type EvalCaseItem, type EvalRunResponse } from '@/api/client'

const cases = ref<EvalCaseItem[]>([])
const result = ref<EvalRunResponse | null>(null)
const caseLoading = ref(false)
const running = ref(false)
const savingCase = ref(false)
const importing = ref(false)
const mode = ref<'retrieval' | 'qa'>('retrieval')
const topK = ref(5)
const useGraph = ref(true)
const useRewrite = ref(true)
const useRerank = ref(true)
const caseDialogVisible = ref(false)
const importDialogVisible = ref(false)
const importText = ref('')
const importOverwrite = ref(true)
const editingOriginalId = ref('')
const expectedTermsText = ref('')
const expectedAnswerTermsText = ref('')
const expectedDocIdsText = ref('')

const caseForm = reactive<EvalCaseItem>({
  id: '',
  question: '',
  category: 'general',
  expected_terms: [],
  expected_doc_ids: [],
  expected_answer_terms: [],
  enabled: true,
})

const details = computed(() => result.value?.details || [])
const resultHint = computed(() => {
  if (!result.value) return '运行后展示每个问题的通过情况、关键命中和输出预览。'
  return `${mode.value === 'qa' ? '问答' : '检索'}模式，共 ${details.value.length} 条评测明细。`
})

const summaryCards = computed(() => {
  const summary = result.value?.summary || {}
  return [
    { label: 'Case Count', value: String(summary.case_count || cases.value.length || 0), note: '评测问题数量', meta: 'Cases', tone: 'warm' },
    { label: 'Pass Rate', value: percent(summary.pass_rate), note: '整体通过率', meta: 'Quality', tone: passTone(summary.pass_rate) },
    { label: 'Term Recall', value: percent(summary.avg_answer_term_recall ?? summary.avg_term_recall), note: '关键术语命中', meta: 'Terms', tone: 'cool' },
    { label: 'Citation', value: percent(summary.avg_citation_coverage), note: '引用覆盖率', meta: mode.value === 'qa' ? 'Cite' : 'N/A', tone: 'success' },
  ]
})

async function loadCases() {
  caseLoading.value = true
  try {
    const response = await evalApi.cases()
    cases.value = response.data.items || []
  } catch {
    ElMessage.error('评测集加载失败')
  } finally {
    caseLoading.value = false
  }
}

async function runEval() {
  running.value = true
  try {
    const response = await evalApi.run({
      mode: mode.value,
      top_k: topK.value,
      use_graph: useGraph.value,
      use_rewrite: useRewrite.value,
      use_rerank: useRerank.value,
    })
    result.value = response.data
  } catch {
    ElMessage.error('质量评测运行失败，请检查后端服务和模型连接')
  } finally {
    running.value = false
  }
}

function openCreate() {
  editingOriginalId.value = ''
  fillForm({
    id: '',
    question: '',
    category: 'general',
    expected_terms: [],
    expected_doc_ids: [],
    expected_answer_terms: [],
    enabled: true,
  })
  caseDialogVisible.value = true
}

function openEdit(row: EvalCaseItem) {
  editingOriginalId.value = row.id
  fillForm(row)
  caseDialogVisible.value = true
}

function fillForm(row: EvalCaseItem) {
  caseForm.id = row.id
  caseForm.question = row.question
  caseForm.category = row.category || 'general'
  caseForm.expected_terms = [...(row.expected_terms || [])]
  caseForm.expected_doc_ids = [...(row.expected_doc_ids || [])]
  caseForm.expected_answer_terms = [...(row.expected_answer_terms || [])]
  caseForm.enabled = row.enabled !== false
  expectedTermsText.value = caseForm.expected_terms.join('，')
  expectedAnswerTermsText.value = caseForm.expected_answer_terms.join('，')
  expectedDocIdsText.value = caseForm.expected_doc_ids.join('，')
}

async function saveCase() {
  const payload: EvalCaseItem = {
    id: caseForm.id.trim(),
    question: caseForm.question.trim(),
    category: caseForm.category.trim() || 'general',
    expected_terms: splitList(expectedTermsText.value),
    expected_doc_ids: splitList(expectedDocIdsText.value),
    expected_answer_terms: splitList(expectedAnswerTermsText.value),
    enabled: caseForm.enabled,
  }
  if (!payload.id || !payload.question) {
    ElMessage.error('编号和问题不能为空')
    return
  }
  savingCase.value = true
  try {
    await evalApi.saveCase(payload)
    ElMessage.success('评测用例已保存')
    caseDialogVisible.value = false
    await loadCases()
  } catch {
    ElMessage.error('评测用例保存失败')
  } finally {
    savingCase.value = false
  }
}

async function deleteCase(row: EvalCaseItem) {
  try {
    await ElMessageBox.confirm(`确定删除评测用例「${row.id}」吗？`, '删除评测用例', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
    await evalApi.deleteCase(row.id)
    ElMessage.success('评测用例已删除')
    await loadCases()
  } catch {
    // cancelled
  }
}

function openImport() {
  importText.value = ''
  importOverwrite.value = true
  importDialogVisible.value = true
}

async function importCases() {
  if (!importText.value.trim()) {
    ElMessage.error('导入内容不能为空')
    return
  }
  importing.value = true
  try {
    const response = await evalApi.importCases(importText.value, importOverwrite.value)
    ElMessage.success(`已导入 ${response.data.imported || 0} 条，跳过 ${response.data.skipped || 0} 条`)
    importDialogVisible.value = false
    await loadCases()
  } catch {
    ElMessage.error('评测集导入失败，请检查 JSONL 格式')
  } finally {
    importing.value = false
  }
}

async function exportCases() {
  try {
    const response = await evalApi.exportCases()
    const blob = new Blob([response.data], { type: 'application/x-ndjson;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = 'rag_eval_cases.jsonl'
    link.click()
    URL.revokeObjectURL(url)
  } catch {
    ElMessage.error('评测集导出失败')
  }
}

function splitList(value: string) {
  return value
    .split(/[\n,，、;；]+/)
    .map((item) => item.trim())
    .filter(Boolean)
}

function percent(value: any) {
  const n = Number(value || 0)
  return `${Math.round(n * 100)}%`
}

function passTone(value: any) {
  const n = Number(value || 0)
  if (n >= 0.8) return 'success'
  if (n >= 0.5) return 'cool'
  return 'warm'
}

function hitTerms(row: any) {
  return row.answer_term_hits || row.term_hits || row.source_term_hits || []
}

function sourceText(row: any) {
  if (row.source_count !== undefined) return `${row.source_count} 个引用来源`
  return `${row.result_count || 0} 条召回结果`
}

function firstResultText(row: any) {
  return row.top_results?.[0]?.text_preview || ''
}

onMounted(loadCases)
</script>

<style scoped>
.eval-page {
  gap: 12px;
}

.eval-controls,
.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
}

.control-main {
  display: grid;
  grid-template-columns: auto minmax(220px, 1fr) auto;
  gap: 16px;
  align-items: center;
  width: 100%;
}

.topk-control {
  display: grid;
  grid-template-columns: 76px minmax(0, 1fr);
  gap: 10px;
  align-items: center;
  color: var(--text-secondary);
  font-size: 0.82rem;
  font-weight: 700;
}

.switch-list,
.header-actions,
.ops {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}

.switch-list {
  gap: 12px;
  color: var(--text-secondary);
  font-size: 0.82rem;
  font-weight: 700;
}

.switch-list label {
  display: inline-flex;
  align-items: center;
  gap: 7px;
}

.mono {
  color: var(--text-secondary);
  font-family: var(--font-mono);
  font-size: 0.75rem;
}

.term-list {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.case-cell,
.hit-cell {
  display: grid;
  gap: 5px;
}

.case-cell strong {
  color: var(--text-title);
  font-size: 0.88rem;
  line-height: 1.55;
}

.case-cell small,
.hit-cell small,
.muted {
  color: var(--text-muted);
  font-size: 0.76rem;
}

.score-list {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
}

.score-list span {
  display: inline-flex;
  min-width: 76px;
  justify-content: center;
  padding: 4px 8px;
  border-radius: 999px;
  background: var(--bg-soft);
  color: var(--text-secondary);
  font-family: var(--font-mono);
  font-size: 0.72rem;
  font-weight: 700;
}

.preview-text {
  display: -webkit-box;
  max-height: 82px;
  overflow: hidden;
  color: var(--text-primary);
  font-size: 0.82rem;
  line-height: 1.65;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
}

.case-form {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.case-form label,
.import-box {
  display: grid;
  gap: 6px;
}

.case-form label.wide {
  grid-column: 1 / -1;
}

.case-form span,
.form-switch span {
  color: var(--text-secondary);
  font-size: 0.78rem;
  font-weight: 800;
}

.form-switch {
  display: flex;
  align-items: center;
  gap: 10px;
}

.import-box {
  gap: 12px;
}

@media (max-width: 1080px) {
  .eval-controls,
  .panel-header,
  .control-main {
    align-items: stretch;
    grid-template-columns: 1fr;
  }

  .eval-controls,
  .panel-header {
    flex-direction: column;
  }
}

@media (max-width: 720px) {
  .case-form {
    grid-template-columns: 1fr;
  }
}
</style>
