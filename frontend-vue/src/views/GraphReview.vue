<template>
  <div class="page-shell review-page">
    <section class="panel">
      <div class="panel-inner quality-metrics">
        <article class="quality-card">
          <span>待审核</span>
          <strong>{{ qualityOverview?.pending_total ?? pendingCount }}</strong>
          <small>节点与关系合计</small>
        </article>
        <article class="quality-card danger">
          <span>低质量</span>
          <strong>{{ qualityOverview?.low_quality_total ?? lowQualityCount }}</strong>
          <small>优先人工核查</small>
        </article>
        <article class="quality-card">
          <span>中质量</span>
          <strong>{{ qualityCount('medium') }}</strong>
          <small>建议抽查确认</small>
        </article>
        <article class="quality-card">
          <span>主要问题</span>
          <strong>{{ topIssueLabel }}</strong>
          <small>{{ topIssueCount }} 条记录</small>
        </article>
      </div>
    </section>

    <section class="panel">
      <div class="panel-inner review-toolbar">
        <div class="review-tabs">
          <el-radio-group v-model="itemType" size="small" @change="loadItems">
            <el-radio-button label="entity">节点</el-radio-button>
            <el-radio-button label="relation">关系</el-radio-button>
          </el-radio-group>
          <el-select v-model="status" class="status-select" clearable placeholder="全部状态" @change="loadItems">
            <el-option label="待审核" value="pending" />
            <el-option label="已通过" value="approved" />
            <el-option label="已驳回" value="rejected" />
          </el-select>
          <el-select v-model="qualityLevel" class="status-select" clearable placeholder="全部质量" @change="loadItems">
            <el-option label="低质量" value="low" />
            <el-option label="中质量" value="medium" />
            <el-option label="高质量" value="high" />
            <el-option label="未评分" value="unrated" />
          </el-select>
          <el-select v-model="issueFilter" class="issue-select" clearable placeholder="全部问题">
            <el-option v-for="issue in issueOptions" :key="issue" :label="issueLabel(issue)" :value="issue" />
          </el-select>
        </div>
        <div class="review-actions">
          <span class="status-pill warn">{{ visibleItems.length }} 条结果</span>
          <el-button plain @click="refreshAll" :loading="loading || qualityLoading">刷新</el-button>
        </div>
      </div>
    </section>

    <section class="panel">
      <div class="panel-inner">
        <el-table :data="visibleItems" v-loading="loading" empty-text="暂无审核数据">
          <el-table-column label="对象" min-width="220">
            <template #default="{ row }">
              <div class="item-main">
                <strong>{{ itemTitle(row) }}</strong>
                <small>{{ row.id }}</small>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="类型" width="150">
            <template #default="{ row }">
              <el-tag size="small">{{ itemKind(row) }}</el-tag>
            </template>
          </el-table-column>

          <el-table-column label="置信度" width="110" align="center">
            <template #default="{ row }">
              <span :class="['confidence', confidenceTone(row)]">{{ formatConfidence(row.properties?.confidence) }}</span>
            </template>
          </el-table-column>

          <el-table-column label="质量" width="120" align="center">
            <template #default="{ row }">
              <span :class="['quality-pill', qualityTone(row)]">
                {{ qualityLabel(row.properties?.quality_level) }}
              </span>
            </template>
          </el-table-column>

          <el-table-column label="状态" width="110" align="center">
            <template #default="{ row }">
              <el-tag :type="statusType(row.properties?.review_status)" size="small">
                {{ statusLabel(row.properties?.review_status) }}
              </el-tag>
            </template>
          </el-table-column>

          <el-table-column label="问题" min-width="220">
            <template #default="{ row }">
              <div v-if="qualityIssues(row).length" class="issue-list">
                <el-tag v-for="issue in qualityIssues(row).slice(0, 3)" :key="issue" size="small" type="warning">
                  {{ issueLabel(issue) }}
                </el-tag>
                <span v-if="qualityIssues(row).length > 3" class="more-issues">+{{ qualityIssues(row).length - 3 }}</span>
              </div>
              <span v-else class="muted">无明显问题</span>
            </template>
          </el-table-column>

          <el-table-column label="证据" min-width="280">
            <template #default="{ row }">
              <div class="evidence">
                <p>{{ row.properties?.evidence_text || row.properties?.description || '—' }}</p>
                <small v-if="row.properties?.source_doc_id">
                  {{ row.properties.source_doc_id }}
                  <span v-if="row.properties?.source_chunk_id"> · {{ row.properties.source_chunk_id }}</span>
                  <span v-if="row.properties?.page_num"> · 第 {{ row.properties.page_num }} 页</span>
                </small>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="操作" width="260" fixed="right">
            <template #default="{ row }">
              <div class="ops">
                <el-button size="small" plain @click="openEdit(row)">编辑</el-button>
                <el-button v-if="row.item_type === 'entity'" size="small" plain @click="openMerge(row)">合并</el-button>
                <el-button size="small" type="primary" plain @click="setReview(row, 'approved')">通过</el-button>
                <el-button size="small" type="danger" plain @click="reject(row)">驳回</el-button>
              </div>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </section>

    <el-dialog v-model="editDialogVisible" :title="editingItem?.item_type === 'relation' ? '编辑关系' : '编辑节点'" width="760px">
      <div v-if="editingItem?.item_type === 'entity'" class="edit-form">
        <label>
          <span>节点名称</span>
          <el-input v-model="entityForm.name" />
        </label>
        <label>
          <span>节点类型</span>
          <el-select v-model="entityForm.type" filterable>
            <el-option v-for="type in entityTypes" :key="type" :label="type" :value="type" />
          </el-select>
        </label>
        <label class="wide">
          <span>描述</span>
          <el-input v-model="entityForm.description" type="textarea" :rows="2" resize="none" />
        </label>
        <label class="wide">
          <span>证据原文</span>
          <el-input v-model="entityForm.evidence_text" type="textarea" :rows="3" resize="none" />
        </label>
        <label>
          <span>Chunk ID</span>
          <el-input v-model="entityForm.source_chunk_id" />
        </label>
        <label>
          <span>页码</span>
          <el-input v-model="entityForm.page_num" placeholder="可空" />
        </label>
        <label>
          <span>置信度</span>
          <el-input v-model="entityForm.confidence" />
        </label>
      </div>

      <div v-else class="edit-form">
        <label>
          <span>起点实体 ID / 名称</span>
          <el-input v-model="relationForm.from_entity" />
        </label>
        <label>
          <span>终点实体 ID / 名称</span>
          <el-input v-model="relationForm.to_entity" />
        </label>
        <label>
          <span>关系类型</span>
          <el-select v-model="relationForm.relation" filterable>
            <el-option v-for="type in relationTypes" :key="type" :label="type" :value="type" />
          </el-select>
        </label>
        <label>
          <span>置信度</span>
          <el-input v-model="relationForm.confidence" />
        </label>
        <label class="wide">
          <span>描述</span>
          <el-input v-model="relationForm.description" type="textarea" :rows="2" resize="none" />
        </label>
        <label class="wide">
          <span>证据原文</span>
          <el-input v-model="relationForm.evidence_text" type="textarea" :rows="3" resize="none" />
        </label>
        <label>
          <span>Chunk ID</span>
          <el-input v-model="relationForm.source_chunk_id" />
        </label>
        <label>
          <span>页码</span>
          <el-input v-model="relationForm.page_num" placeholder="可空" />
        </label>
      </div>
      <template #footer>
        <el-button plain @click="editDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="savingEdit" @click="saveEdit">保存修改</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="mergeDialogVisible" title="合并重复节点" width="680px">
      <div class="edit-form">
        <label class="wide">
          <span>来源节点</span>
          <el-input :model-value="mergeForm.source_id" disabled />
        </label>
        <label class="wide">
          <span>目标节点 ID / 名称</span>
          <el-input v-model="mergeForm.target_id" placeholder="输入要合并到的目标节点 id 或名称" />
        </label>
        <label>
          <span>合并后名称</span>
          <el-input v-model="mergeForm.name" placeholder="可空，默认保留目标节点名称" />
        </label>
        <label>
          <span>合并后类型</span>
          <el-select v-model="mergeForm.type" clearable filterable placeholder="可空">
            <el-option v-for="type in entityTypes" :key="type" :label="type" :value="type" />
          </el-select>
        </label>
        <label class="wide">
          <span>合并后描述</span>
          <el-input v-model="mergeForm.description" type="textarea" :rows="2" resize="none" placeholder="可空" />
        </label>
        <label class="wide">
          <span>合并后证据</span>
          <el-input v-model="mergeForm.evidence_text" type="textarea" :rows="2" resize="none" placeholder="可空" />
        </label>
      </div>
      <template #footer>
        <el-button plain @click="mergeDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="savingMerge" @click="saveMerge">确认合并</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  graphApi,
  type EntityEditPayload,
  type EntityMergePayload,
  type GraphQualityOverview,
  type RelationEditPayload,
  type ReviewItem,
} from '@/api/client'

const itemType = ref<'entity' | 'relation'>('entity')
const status = ref('pending')
const qualityLevel = ref('')
const issueFilter = ref('')
const items = ref<ReviewItem[]>([])
const loading = ref(false)
const qualityLoading = ref(false)
const qualityOverview = ref<GraphQualityOverview | null>(null)
const editDialogVisible = ref(false)
const mergeDialogVisible = ref(false)
const savingEdit = ref(false)
const savingMerge = ref(false)
const editingItem = ref<ReviewItem | null>(null)

const entityTypes = [
  'ACCIDENT',
  'SITE',
  'FIRE_ORIGIN',
  'IGNITION_SOURCE',
  'EXPLOSIVE',
  'COMBUSTIBLE',
  'PHYSICAL_EVIDENCE',
  'PERSON_ACTION',
  'VIOLATION',
  'CHARGE',
  'DISPOSAL',
  'REGULATION',
  'TECH_STANDARD',
  'HAZARDOUS_CHEM',
]

const relationTypes = [
  'IGNITES',
  'PRODUCES',
  'VIOLATES',
  'INVOLVES',
  'LOCATED_AT',
  'CAUSES',
  'CONSTITUTES',
  'CITES',
  'CONTAINS',
  'DISPOSES',
  'RELATED_TO',
]

const entityForm = reactive({
  name: '',
  type: '',
  description: '',
  evidence_text: '',
  source_chunk_id: '',
  page_num: '',
  confidence: '',
})

const relationForm = reactive({
  from_entity: '',
  to_entity: '',
  relation: '',
  description: '',
  evidence_text: '',
  source_chunk_id: '',
  page_num: '',
  confidence: '',
})

const mergeForm = reactive({
  source_id: '',
  target_id: '',
  name: '',
  type: '',
  description: '',
  evidence_text: '',
})

const visibleItems = computed(() => {
  if (!issueFilter.value) return items.value
  return items.value.filter((item) => qualityIssues(item).includes(issueFilter.value))
})
const pendingCount = computed(() => visibleItems.value.filter((item) => (item.properties?.review_status || 'pending') === 'pending').length)
const lowQualityCount = computed(() => visibleItems.value.filter((item) => (item.properties?.quality_level || 'unrated') === 'low').length)
const issueOptions = computed(() => {
  const fromOverview = qualityOverview.value?.issue_counts?.map((item) => item.issue) || []
  const fromRows = items.value.flatMap((item) => qualityIssues(item))
  return Array.from(new Set([...fromOverview, ...fromRows])).filter(Boolean)
})
const topIssue = computed(() => qualityOverview.value?.issue_counts?.[0] || null)
const topIssueLabel = computed(() => (topIssue.value ? issueLabel(topIssue.value.issue) : '—'))
const topIssueCount = computed(() => topIssue.value?.count || 0)

async function loadItems() {
  loading.value = true
  try {
    const response = await graphApi.reviewItems(
      itemType.value,
      status.value || undefined,
      200,
      qualityLevel.value || undefined,
    )
    items.value = response.data?.items || []
  } catch {
    ElMessage.error('审核数据加载失败')
  } finally {
    loading.value = false
  }
}

async function loadQuality() {
  qualityLoading.value = true
  try {
    const response = await graphApi.quality()
    qualityOverview.value = response.data
  } catch {
    qualityOverview.value = null
  } finally {
    qualityLoading.value = false
  }
}

async function refreshAll() {
  await Promise.all([loadQuality(), loadItems()])
}

function itemTitle(row: ReviewItem) {
  if (row.item_type === 'relation') {
    return `${row.from?.name || '?'} → ${row.to?.name || '?'}`
  }
  return row.properties?.name || row.id
}

function itemKind(row: ReviewItem) {
  return row.item_type === 'relation' ? row.relation : row.label
}

function statusLabel(value?: string) {
  return ({ pending: '待审核', approved: '已通过', rejected: '已驳回' } as any)[value || 'pending'] || '待审核'
}

function statusType(value?: string) {
  return ({ approved: 'success', rejected: 'danger', pending: 'warning' } as any)[value || 'pending'] || 'warning'
}

function formatConfidence(value: any) {
  if (value === undefined || value === null || value === '') return '—'
  const n = Number(value)
  return `${Math.round(n * 100)}%`
}

function confidenceTone(row: ReviewItem) {
  const n = Number(row.properties?.confidence || 0)
  if (n >= 0.85) return 'high'
  if (n >= 0.6) return 'mid'
  return 'low'
}

function qualityIssues(row: ReviewItem) {
  const issues = row.properties?.quality_issues
  return Array.isArray(issues) ? issues.filter(Boolean).map(String) : []
}

function qualityTone(row: ReviewItem) {
  return row.properties?.quality_level || 'unrated'
}

function qualityLabel(value?: string) {
  return ({ high: '高质量', medium: '中质量', low: '低质量', unrated: '未评分' } as any)[value || 'unrated'] || '未评分'
}

function qualityCount(level: string) {
  return qualityOverview.value?.quality_levels?.find((item) => item.level === level)?.count || 0
}

function issueLabel(issue: string) {
  return ({
    unknown_entity_type: '未知实体类型',
    unknown_relation_type: '未知关系类型',
    generic_relation_type: '关系过泛',
    invalid_schema_relation: '不符合Schema',
    auto_reversed_relation: '方向自动修正',
    self_loop_relation: '自环关系',
    low_confidence: '低置信度',
    medium_confidence: '中等置信度',
    missing_evidence: '缺少证据',
    evidence_not_mentions_entity: '证据未命中实体',
    evidence_missing_relation_endpoint: '证据缺少端点',
    missing_chunk_source: '缺少片段来源',
    too_short_entity_name: '名称过短',
    missing_description: '缺少描述',
  } as Record<string, string>)[issue] || issue
}

function stringValue(value: any, fallback = '') {
  if (value === undefined || value === null) return fallback
  return String(value)
}

function resetEntityForm() {
  Object.assign(entityForm, {
    name: '',
    type: '',
    description: '',
    evidence_text: '',
    source_chunk_id: '',
    page_num: '',
    confidence: '',
  })
}

function resetRelationForm() {
  Object.assign(relationForm, {
    from_entity: '',
    to_entity: '',
    relation: '',
    description: '',
    evidence_text: '',
    source_chunk_id: '',
    page_num: '',
    confidence: '',
  })
}

function resetMergeForm() {
  Object.assign(mergeForm, {
    source_id: '',
    target_id: '',
    name: '',
    type: '',
    description: '',
    evidence_text: '',
  })
}

function openEdit(row: ReviewItem) {
  editingItem.value = row
  if (row.item_type === 'entity') {
    resetEntityForm()
    Object.assign(entityForm, {
      name: stringValue(row.properties?.name),
      type: stringValue(row.label || row.properties?.type).toUpperCase(),
      description: stringValue(row.properties?.description),
      evidence_text: stringValue(row.properties?.evidence_text),
      source_chunk_id: stringValue(row.properties?.source_chunk_id),
      page_num: stringValue(row.properties?.page_num),
      confidence: stringValue(row.properties?.confidence, '0.75'),
    })
  } else {
    resetRelationForm()
    Object.assign(relationForm, {
      from_entity: stringValue(row.from?.id || row.from?.name),
      to_entity: stringValue(row.to?.id || row.to?.name),
      relation: stringValue(row.relation).toUpperCase(),
      description: stringValue(row.properties?.description),
      evidence_text: stringValue(row.properties?.evidence_text),
      source_chunk_id: stringValue(row.properties?.source_chunk_id),
      page_num: stringValue(row.properties?.page_num),
      confidence: stringValue(row.properties?.confidence, '0.7'),
    })
  }
  editDialogVisible.value = true
}

function openMerge(row: ReviewItem) {
  if (row.item_type !== 'entity') return
  resetMergeForm()
  Object.assign(mergeForm, {
    source_id: row.id,
    name: stringValue(row.properties?.name),
    type: stringValue(row.label || row.properties?.type).toUpperCase(),
    description: stringValue(row.properties?.description),
    evidence_text: stringValue(row.properties?.evidence_text),
  })
  mergeDialogVisible.value = true
}

function toPageNumber(value: string) {
  const clean = value.trim()
  if (!clean) return null
  const parsed = Number(clean)
  if (!Number.isFinite(parsed) || parsed < 1) {
    throw new Error('页码必须是大于 0 的数字')
  }
  return Math.trunc(parsed)
}

function toConfidence(value: string, fallback: number) {
  const clean = value.trim()
  if (!clean) return fallback
  const parsed = Number(clean)
  if (!Number.isFinite(parsed) || parsed < 0) {
    throw new Error('置信度必须是 0-1 或 0-100 的数字')
  }
  const normalized = parsed > 1 ? parsed / 100 : parsed
  if (normalized > 1) {
    throw new Error('置信度不能超过 100%')
  }
  return normalized
}

async function saveEdit() {
  const item = editingItem.value
  if (!item) return
  savingEdit.value = true
  try {
    if (item.item_type === 'entity') {
      const payload: EntityEditPayload = {
        name: entityForm.name.trim(),
        type: entityForm.type.trim().toUpperCase(),
        description: entityForm.description.trim(),
        evidence_text: entityForm.evidence_text.trim(),
        source_chunk_id: entityForm.source_chunk_id.trim(),
        page_num: toPageNumber(entityForm.page_num),
        confidence: toConfidence(entityForm.confidence, 0.75),
      }
      if (!payload.name) throw new Error('节点名称不能为空')
      if (!payload.type) throw new Error('节点类型不能为空')
      await graphApi.editEntity(item.id, payload)
    } else {
      const payload: RelationEditPayload = {
        from_entity: relationForm.from_entity.trim(),
        to_entity: relationForm.to_entity.trim(),
        relation: relationForm.relation.trim().toUpperCase(),
        description: relationForm.description.trim(),
        evidence_text: relationForm.evidence_text.trim(),
        source_chunk_id: relationForm.source_chunk_id.trim(),
        page_num: toPageNumber(relationForm.page_num),
        confidence: toConfidence(relationForm.confidence, 0.7),
      }
      if (!payload.from_entity || !payload.to_entity) throw new Error('关系起点和终点不能为空')
      if (!payload.relation) throw new Error('关系类型不能为空')
      await graphApi.editRelation(item.id, payload)
    }
    ElMessage.success('已保存修改，质量评分已重新计算')
    editDialogVisible.value = false
    await refreshAll()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || error?.message || '保存失败')
  } finally {
    savingEdit.value = false
  }
}

async function saveMerge() {
  const sourceId = mergeForm.source_id.trim()
  const targetId = mergeForm.target_id.trim()
  if (!sourceId || !targetId) {
    ElMessage.warning('来源节点和目标节点不能为空')
    return
  }
  if (sourceId === targetId) {
    ElMessage.warning('不能合并到自身')
    return
  }
  savingMerge.value = true
  try {
    const payload: EntityMergePayload = {
      source_id: sourceId,
      target_id: targetId,
      name: mergeForm.name.trim(),
      type: mergeForm.type.trim().toUpperCase(),
      description: mergeForm.description.trim(),
      evidence_text: mergeForm.evidence_text.trim(),
    }
    await graphApi.mergeEntity(payload)
    ElMessage.success('节点已合并，来源节点已标记为已合并')
    mergeDialogVisible.value = false
    await refreshAll()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || error?.message || '合并失败')
  } finally {
    savingMerge.value = false
  }
}

async function setReview(row: ReviewItem, nextStatus: 'approved' | 'rejected', note = '') {
  try {
    await graphApi.updateReview(row.item_type, row.id, nextStatus, note)
    ElMessage.success(nextStatus === 'approved' ? '已通过' : '已驳回')
    await loadItems()
  } catch {
    ElMessage.error('审核状态更新失败')
  }
}

async function reject(row: ReviewItem) {
  try {
    const result = await ElMessageBox.prompt('填写驳回原因', '驳回', {
      inputPlaceholder: '可留空',
      confirmButtonText: '驳回',
      cancelButtonText: '取消',
      type: 'warning',
    })
    await setReview(row, 'rejected', result.value || '')
  } catch {
    // cancelled
  }
}

onMounted(refreshAll)
</script>

<style scoped>
.review-page {
  gap: 12px;
}

.quality-metrics {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
}

.quality-card {
  display: grid;
  gap: 4px;
  min-height: 86px;
  padding: 12px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: var(--bg-soft);
}

.quality-card span {
  color: var(--text-soft);
  font-size: 0.72rem;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.quality-card strong {
  color: var(--text-title);
  font-size: 1.2rem;
  font-weight: 800;
  line-height: 1.25;
  overflow-wrap: anywhere;
}

.quality-card small {
  color: var(--text-muted);
  font-size: 0.78rem;
}

.quality-card.danger {
  border-left: 4px solid var(--color-danger);
  background: rgba(180, 71, 71, 0.05);
}

.review-toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 14px;
}

.review-tabs,
.review-actions,
.ops {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.status-select {
  width: 140px;
}

.issue-select {
  width: 180px;
}

.item-main {
  display: grid;
  gap: 4px;
}

.item-main strong {
  color: var(--text-title);
  font-size: 0.9rem;
  font-weight: 700;
  line-height: 1.45;
}

.item-main small,
.evidence small {
  color: var(--text-soft);
  font-family: var(--font-mono);
  font-size: 0.72rem;
}

.confidence {
  font-weight: 800;
}

.confidence.high {
  color: var(--color-success);
}

.confidence.mid {
  color: var(--color-warning);
}

.confidence.low {
  color: var(--color-danger);
}

.quality-pill {
  display: inline-flex;
  justify-content: center;
  min-width: 62px;
  padding: 4px 8px;
  border-radius: 999px;
  background: var(--bg-muted);
  color: var(--text-secondary);
  font-size: 0.74rem;
  font-weight: 800;
}

.quality-pill.high {
  background: rgba(35, 118, 95, 0.1);
  color: var(--color-success);
}

.quality-pill.medium {
  background: rgba(185, 107, 24, 0.1);
  color: var(--color-warning);
}

.quality-pill.low {
  background: rgba(180, 71, 71, 0.1);
  color: var(--color-danger);
}

.issue-list {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.more-issues,
.muted {
  color: var(--text-muted);
  font-size: 0.78rem;
}

.evidence {
  display: grid;
  gap: 6px;
}

.evidence p {
  color: var(--text-primary);
  font-size: 0.84rem;
  line-height: 1.65;
}

.edit-form {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px 16px;
}

.edit-form label {
  display: grid;
  gap: 6px;
  min-width: 0;
}

.edit-form label.wide {
  grid-column: 1 / -1;
}

.edit-form span {
  color: var(--text-secondary);
  font-size: 0.78rem;
  font-weight: 700;
}

@media (max-width: 720px) {
  .quality-metrics {
    grid-template-columns: 1fr;
  }

  .review-toolbar {
    align-items: stretch;
    flex-direction: column;
  }

  .edit-form {
    grid-template-columns: 1fr;
  }
}
</style>
