<template>
  <div class="page-shell search-shell">
    <section class="panel">
      <div class="panel-inner search-inner">
        <div class="panel-header search-header">
          <div>
            <div class="panel-title">检索调试对比</div>
            <div class="panel-subtitle">用同一个问题并行比较向量、图谱和混合检索的召回差异。</div>
          </div>
          <el-button plain :disabled="loading" @click="reset">重置</el-button>
        </div>

        <div class="query-box">
          <el-input
            v-model="query"
            type="textarea"
            :rows="4"
            resize="none"
            placeholder="输入检索问题，例如：液化石油气爆炸的常见引火源有哪些？"
            @keyup.enter.exact.prevent="runCompare"
          />

          <div class="query-actions">
            <el-radio-group v-model="comparePreset" size="small">
              <el-radio-button value="core">三路对比</el-radio-button>
              <el-radio-button value="hybrid">混合消融</el-radio-button>
            </el-radio-group>

            <div class="topk-control">
              <span>TopK {{ topK }}</span>
              <el-slider v-model="topK" :min="1" :max="20" size="small" />
            </div>

            <el-button type="primary" :disabled="loading || !query.trim()" @click="runCompare">
              {{ loading ? '对比中' : '开始对比' }}
            </el-button>
          </div>

          <div class="toggle-row">
            <div class="side-switch compact">
              <label>混合查询改写</label>
              <el-switch
                v-model="hybridRewriteEnabled"
                size="small"
                :disabled="comparePreset !== 'core' || loading"
              />
            </div>
            <div class="side-switch compact">
              <label>混合重排序</label>
              <el-switch
                v-model="hybridRerankEnabled"
                size="small"
                :disabled="comparePreset !== 'core' || loading"
              />
            </div>
            <span class="toggle-hint">
              {{ comparePreset === 'core' ? '控制三路对比中的混合检索增强项' : '混合消融会固定比较无增强、仅改写、改写+重排' }}
            </span>
          </div>
        </div>
      </div>
    </section>

    <div class="search-layout">
      <section class="panel search-main">
        <div class="panel-inner search-inner">
          <div class="result-head">
            <div>
              <div class="panel-title">策略概览</div>
              <div class="panel-subtitle">{{ resultLabel }}</div>
            </div>
            <div class="result-tags">
              <el-tag>{{ presetLabel }}</el-tag>
              <el-tag>{{ topK }} 条</el-tag>
            </div>
          </div>

          <div class="strategy-strip">
            <button
              v-for="run in displayRuns"
              :key="run.key"
              :class="['strategy-tab', run.tone, { active: activeKey === run.key, loading: run.loading, error: run.error }]"
              type="button"
              @click="activeKey = run.key"
            >
              <span>{{ run.label }}</span>
              <strong>{{ run.loading ? '...' : run.error ? '失败' : run.total }}</strong>
              <small>{{ run.elapsedMs === null ? '未运行' : `${run.elapsedMs} ms` }}</small>
            </button>
          </div>

          <el-table :data="summaryRows" row-key="key" empty-text="暂无对比数据，请输入问题后开始对比">
            <el-table-column label="策略" width="150">
              <template #default="{ row }">
                <div class="strategy-name">
                  <strong>{{ row.label }}</strong>
                  <small>{{ row.desc }}</small>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="92" align="center">
              <template #default="{ row }">
                <el-tag :type="summaryStatusType(row.run)" size="small">{{ row.status }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="耗时" width="90" align="center">
              <template #default="{ row }">{{ row.elapsed }}</template>
            </el-table-column>
            <el-table-column label="召回" width="90" align="center">
              <template #default="{ row }">{{ row.total }}</template>
            </el-table-column>
            <el-table-column label="重合" width="90" align="center">
              <template #default="{ row }">{{ row.overlap }}</template>
            </el-table-column>
            <el-table-column label="平均分" width="96" align="center">
              <template #default="{ row }">{{ row.avgScore }}</template>
            </el-table-column>
            <el-table-column label="来源构成" min-width="160">
              <template #default="{ row }">{{ row.sourceMix }}</template>
            </el-table-column>
            <el-table-column label="Top1 命中" min-width="280">
              <template #default="{ row }">
                <div class="top-text">{{ row.topText }}</div>
              </template>
            </el-table-column>
          </el-table>

          <div class="compare-grid">
            <article
              v-for="run in displayRuns"
              :key="run.key"
              :class="['compare-card', run.tone, { active: activeKey === run.key }]"
            >
              <div class="compare-card-head">
                <div>
                  <h3>{{ run.label }}</h3>
                  <p>{{ run.desc }}</p>
                </div>
                <el-tag :type="summaryStatusType(run)" size="small">{{ runStatusLabel(run) }}</el-tag>
              </div>

              <div class="compare-meta">
                <span>{{ run.total }} 条</span>
                <span>{{ run.elapsedMs === null ? '未运行' : `${run.elapsedMs} ms` }}</span>
                <span>{{ sourceMix(run) }}</span>
              </div>

              <div v-if="run.loading" class="state-box">正在检索...</div>
              <div v-else-if="run.error" class="state-box error">{{ run.error }}</div>
              <el-empty v-else-if="!run.results.length" description="暂无召回结果" :image-size="72" />

              <div v-else class="result-list">
                <button
                  v-for="(row, index) in run.results.slice(0, topK)"
                  :key="`${run.key}-${row.id}-${index}`"
                  :class="['result-row', { repeated: repeatedIds.has(row.id) }]"
                  type="button"
                  @click="activeKey = run.key"
                >
                  <div class="rank-badge">#{{ index + 1 }}</div>
                  <div class="result-body">
                    <div class="result-line">
                      <strong>{{ metadataValue(row, ['filename', 'doc_name', 'source_file', 'name']) }}</strong>
                      <span>{{ formatScore(row.score) }}</span>
                    </div>
                    <p>{{ row.text }}</p>
                    <div class="result-foot">
                      <el-tag :type="sourceType(row.source)" size="small">{{ sourceLabel(row.source) }}</el-tag>
                      <span>{{ metadataValue(row, ['doc_id', 'document_id']) }}</span>
                      <span v-if="metadataValue(row, ['chunk_index']) !== '—'">
                        Chunk #{{ metadataValue(row, ['chunk_index']) }}
                      </span>
                      <span v-if="repeatedIds.has(row.id)" class="repeat-mark">跨策略命中</span>
                    </div>
                  </div>
                </button>
              </div>
            </article>
          </div>
        </div>
      </section>

      <aside class="search-side">
        <section class="panel">
          <div class="panel-inner side-inner">
            <div>
              <div class="panel-title">当前策略</div>
              <div class="panel-subtitle">点击左侧策略卡切换查看。</div>
            </div>

            <div class="kv-list">
              <div class="kv-row">
                <div class="kv-label">Strategy</div>
                <div class="kv-value">{{ activeRun?.label || '—' }}</div>
              </div>
              <div class="kv-row">
                <div class="kv-label">Trace</div>
                <div class="kv-value">{{ activeRun?.traceId || '—' }}</div>
              </div>
              <div class="kv-row">
                <div class="kv-label">Rewrite</div>
                <div class="kv-value">{{ activeRun?.useRewrite ? '开启' : '关闭' }}</div>
              </div>
              <div class="kv-row">
                <div class="kv-label">Rerank</div>
                <div class="kv-value">{{ activeRun?.useRerank ? '开启' : '关闭' }}</div>
              </div>
            </div>
          </div>
        </section>

        <section class="panel">
          <div class="panel-inner side-inner">
            <div>
              <div class="panel-title">重合命中</div>
              <div class="panel-subtitle">同一 ID 被多个策略召回时会出现在这里。</div>
            </div>
            <div v-if="overlapItems.length" class="overlap-list">
              <div v-for="item in overlapItems" :key="item.id" class="overlap-row">
                <strong>{{ item.title }}</strong>
                <span>{{ item.count }} 个策略命中</span>
              </div>
            </div>
            <el-empty v-else description="暂无跨策略重合" :image-size="72" />
          </div>
        </section>

        <section class="panel">
          <div class="panel-inner side-inner">
            <div>
              <div class="panel-title">改写问题</div>
              <div class="panel-subtitle">显示当前策略返回的 Query Rewrite。</div>
            </div>
            <div v-if="activeRun?.rewrittenQueries.length" class="rewrite-list">
              <button v-for="item in activeRun.rewrittenQueries" :key="item" type="button" @click="query = item">
                {{ item }}
              </button>
            </div>
            <el-empty v-else description="暂无改写结果" :image-size="72" />
          </div>
        </section>

        <section class="panel">
          <div class="panel-inner side-inner">
            <div>
              <div class="panel-title">常用样例</div>
              <div class="panel-subtitle">用于快速检查召回质量。</div>
            </div>
            <div class="example-list">
              <button v-for="item in examples" :key="item" type="button" @click="query = item">{{ item }}</button>
            </div>
          </div>
        </section>
      </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { searchApi, type SearchMode, type SearchResultItem } from '@/api/client'

type ComparePreset = 'core' | 'hybrid'
type StrategyTone = 'vector' | 'graph' | 'hybrid'

interface SearchStrategy {
  key: string
  label: string
  desc: string
  mode: SearchMode
  useRewrite: boolean
  useRerank: boolean
  tone: StrategyTone
}

interface CompareRun extends SearchStrategy {
  loading: boolean
  elapsedMs: number | null
  total: number
  traceId: string
  rewrittenQueries: string[]
  results: SearchResultItem[]
  error: string
}

const query = ref('')
const comparePreset = ref<ComparePreset>('core')
const topK = ref(10)
const hybridRewriteEnabled = ref(true)
const hybridRerankEnabled = ref(true)
const loading = ref(false)
const runs = ref<Record<string, CompareRun>>({})
const activeKey = ref('')

const examples = [
  '仓库起火原因认定需要关注哪些现场痕迹？',
  '电气线路短路引发火灾通常有哪些证据？',
  '液化石油气爆炸的常见引火源有哪些？',
  '违规动火作业可能构成哪些事故原因？',
]

const strategies = computed<SearchStrategy[]>(() => {
  if (comparePreset.value === 'hybrid') {
    return [
      {
        key: 'hybrid_plain',
        label: '混合无增强',
        desc: '向量+图谱+RRF',
        mode: 'hybrid',
        useRewrite: false,
        useRerank: false,
        tone: 'hybrid',
      },
      {
        key: 'hybrid_rewrite',
        label: '混合+改写',
        desc: '增加 Query Rewrite',
        mode: 'hybrid',
        useRewrite: true,
        useRerank: false,
        tone: 'hybrid',
      },
      {
        key: 'hybrid_full',
        label: '混合+改写+重排',
        desc: '完整增强链路',
        mode: 'hybrid',
        useRewrite: true,
        useRerank: true,
        tone: 'hybrid',
      },
    ]
  }

  return [
    {
      key: 'vector',
      label: '向量检索',
      desc: '语义相似片段召回',
      mode: 'vector',
      useRewrite: false,
      useRerank: false,
      tone: 'vector',
    },
    {
      key: 'graph',
      label: '图谱检索',
      desc: '实体与关系召回',
      mode: 'graph',
      useRewrite: false,
      useRerank: false,
      tone: 'graph',
    },
    {
      key: 'hybrid',
      label: '混合检索',
      desc: hybridDesc(),
      mode: 'hybrid',
      useRewrite: hybridRewriteEnabled.value,
      useRerank: hybridRerankEnabled.value,
      tone: 'hybrid',
    },
  ]
})

const displayRuns = computed(() =>
  strategies.value.map((strategy) => {
    const existing = runs.value[strategy.key]
    if (
      existing &&
      existing.mode === strategy.mode &&
      existing.useRewrite === strategy.useRewrite &&
      existing.useRerank === strategy.useRerank
    ) {
      return existing
    }
    return emptyRun(strategy)
  }),
)

const activeRun = computed(() => displayRuns.value.find((run) => run.key === activeKey.value) || displayRuns.value[0] || null)
const presetLabel = computed(() => (comparePreset.value === 'core' ? '三路对比' : '混合消融'))
const hasAnyResult = computed(() => displayRuns.value.some((run) => run.results.length || run.error || run.loading))
const resultLabel = computed(() => {
  if (loading.value) return '正在并行执行多个检索策略'
  if (!hasAnyResult.value) return '结果会展示耗时、召回数量、重合命中和 Top1 差异'
  const finished = displayRuns.value.filter((run) => !run.loading && !run.error && run.elapsedMs !== null).length
  return `已完成 ${finished}/${displayRuns.value.length} 个策略`
})

const completedRuns = computed(() => displayRuns.value.filter((run) => !run.loading && !run.error && run.results.length))
const resultCountById = computed(() => {
  const counts = new Map<string, number>()
  for (const run of completedRuns.value) {
    const ids = new Set(run.results.map((item) => item.id).filter(Boolean))
    ids.forEach((id) => counts.set(id, (counts.get(id) || 0) + 1))
  }
  return counts
})
const repeatedIds = computed(() => new Set(Array.from(resultCountById.value).filter(([, count]) => count > 1).map(([id]) => id)))
const overlapItems = computed(() => {
  const firstResult = new Map<string, SearchResultItem>()
  for (const run of completedRuns.value) {
    for (const item of run.results) {
      if (!firstResult.has(item.id)) firstResult.set(item.id, item)
    }
  }
  return Array.from(resultCountById.value)
    .filter(([, count]) => count > 1)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 8)
    .map(([id, count]) => {
      const item = firstResult.get(id)
      return {
        id,
        count,
        title: item ? metadataValue(item, ['filename', 'doc_name', 'source_file', 'name']) : id,
      }
    })
})

const summaryRows = computed(() =>
  displayRuns.value.map((run) => ({
    key: run.key,
    label: run.label,
    desc: run.desc,
    run,
    status: runStatusLabel(run),
    elapsed: run.elapsedMs === null ? '—' : `${run.elapsedMs} ms`,
    total: run.loading ? '—' : String(run.total),
    overlap: run.results.length ? String(overlapCount(run)) : '—',
    avgScore: averageScore(run),
    sourceMix: sourceMix(run),
    topText: run.results[0]?.text || run.error || '—',
  })),
)

watch(
  strategies,
  (next) => {
    if (!next.some((item) => item.key === activeKey.value)) {
      activeKey.value = next[0]?.key || ''
    }
  },
  { immediate: true },
)

function hybridDesc() {
  const enabled = [
    hybridRewriteEnabled.value ? '改写' : '',
    hybridRerankEnabled.value ? '重排' : '',
  ].filter(Boolean)
  return enabled.length ? `RRF + ${enabled.join('+')}` : '向量+图谱+RRF'
}

function emptyRun(strategy: SearchStrategy): CompareRun {
  return {
    ...strategy,
    loading: false,
    elapsedMs: null,
    total: 0,
    traceId: '',
    rewrittenQueries: [],
    results: [],
    error: '',
  }
}

async function runCompare() {
  const value = query.value.trim()
  if (!value || loading.value) return

  loading.value = true
  const selected = strategies.value
  runs.value = Object.fromEntries(selected.map((strategy) => [strategy.key, { ...emptyRun(strategy), loading: true }]))
  activeKey.value = selected[0]?.key || ''

  await Promise.all(
    selected.map(async (strategy) => {
      const startedAt = performance.now()
      try {
        const response = await searchApi.search(value, strategy.mode, topK.value, {
          useRewrite: strategy.useRewrite,
          useRerank: strategy.useRerank,
        })
        const results = response.data.results || []
        setRun(strategy.key, {
          ...strategy,
          loading: false,
          elapsedMs: Math.round(performance.now() - startedAt),
          total: response.data.total ?? results.length,
          traceId: response.data.trace_id || '',
          rewrittenQueries: response.data.rewritten_queries || [],
          results,
          error: '',
        })
      } catch (error: any) {
        setRun(strategy.key, {
          ...strategy,
          loading: false,
          elapsedMs: Math.round(performance.now() - startedAt),
          total: 0,
          traceId: '',
          rewrittenQueries: [],
          results: [],
          error: error?.response?.data?.detail || '检索失败',
        })
      }
    }),
  )

  loading.value = false
  if (displayRuns.value.every((run) => run.error)) {
    ElMessage.error('所有检索策略都失败，请检查后端服务或数据源')
  }
}

function setRun(key: string, run: CompareRun) {
  runs.value = { ...runs.value, [key]: run }
}

function reset() {
  query.value = ''
  runs.value = {}
  activeKey.value = strategies.value[0]?.key || ''
}

function metadataValue(row: SearchResultItem, keys: string[]) {
  const metadata = row.metadata || {}
  const value = keys.map((key) => metadata[key]).find((item) => item !== undefined && item !== null && item !== '')
  return value === undefined || value === null || value === '' ? '—' : String(value)
}

function formatScore(value: number) {
  return Number.isFinite(value) ? value.toFixed(3) : '—'
}

function averageScore(run: CompareRun) {
  if (!run.results.length) return '—'
  const total = run.results.reduce((sum, item) => sum + (Number.isFinite(item.score) ? item.score : 0), 0)
  return (total / run.results.length).toFixed(3)
}

function sourceMix(run: CompareRun) {
  if (!run.results.length) return '—'
  const counts = run.results.reduce<Record<string, number>>((acc, item) => {
    const source = item.source || 'unknown'
    acc[source] = (acc[source] || 0) + 1
    return acc
  }, {})
  return Object.entries(counts)
    .map(([source, count]) => `${sourceLabel(source)} ${count}`)
    .join(' / ')
}

function overlapCount(run: CompareRun) {
  return run.results.filter((item) => repeatedIds.value.has(item.id)).length
}

function runStatusLabel(run: CompareRun) {
  if (run.loading) return '运行中'
  if (run.error) return '失败'
  if (run.elapsedMs !== null) return '完成'
  return '未运行'
}

function summaryStatusType(run: CompareRun) {
  if (run.error) return 'danger'
  if (run.loading) return 'warning'
  if (run.elapsedMs !== null) return 'success'
  return 'info'
}

function sourceLabel(source: string) {
  return ({ vector: '向量', graph: '图谱', hybrid: '混合', unknown: '未知' } as Record<string, string>)[source] || source || '未知'
}

function sourceType(source: string) {
  return ({ vector: 'success', graph: 'warning', hybrid: 'info' } as Record<string, string>)[source] || 'info'
}
</script>

<style scoped>
.search-shell {
  gap: 12px;
}

.search-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 320px;
  gap: 12px;
  align-items: start;
}

.search-inner {
  display: grid;
  gap: 14px;
}

.search-header {
  margin-bottom: 0;
}

.query-box {
  display: grid;
  gap: 12px;
  padding: 12px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: var(--bg-soft);
}

.query-actions {
  display: grid;
  grid-template-columns: auto minmax(180px, 1fr) auto;
  gap: 14px;
  align-items: center;
}

.topk-control {
  display: grid;
  grid-template-columns: 72px minmax(0, 1fr);
  gap: 10px;
  align-items: center;
  color: var(--text-secondary);
  font-size: 0.82rem;
  font-weight: 700;
}

.toggle-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 16px;
}

.side-switch {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  color: var(--text-primary);
  font-weight: 700;
}

.side-switch.compact {
  min-width: 142px;
  justify-content: flex-start;
}

.toggle-hint {
  color: var(--text-muted);
  font-size: 0.78rem;
}

.result-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-end;
  gap: 12px;
}

.result-tags {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px;
}

.strategy-strip {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.strategy-tab {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 4px 10px;
  min-height: 76px;
  padding: 12px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: #ffffff;
  color: var(--text-secondary);
  cursor: pointer;
  text-align: left;
}

.strategy-tab:hover,
.strategy-tab.active {
  border-color: rgba(217, 95, 43, 0.45);
  box-shadow: 0 0 0 3px rgba(217, 95, 43, 0.08);
}

.strategy-tab span {
  color: var(--text-title);
  font-size: 0.86rem;
  font-weight: 800;
}

.strategy-tab strong {
  color: var(--text-title);
  font-size: 1.18rem;
  font-weight: 800;
  line-height: 1;
}

.strategy-tab small {
  grid-column: 1 / -1;
  color: var(--text-muted);
  font-family: var(--font-mono);
  font-size: 0.72rem;
}

.strategy-tab.vector {
  border-left: 4px solid var(--brand-teal);
}

.strategy-tab.graph {
  border-left: 4px solid var(--color-warning);
}

.strategy-tab.hybrid {
  border-left: 4px solid var(--brand-fire);
}

.strategy-tab.error {
  border-left-color: var(--color-danger);
}

.strategy-name {
  display: grid;
  gap: 2px;
}

.strategy-name strong {
  color: var(--text-title);
  font-size: 0.84rem;
}

.strategy-name small {
  color: var(--text-muted);
  font-size: 0.72rem;
}

.top-text {
  display: -webkit-box;
  max-height: 44px;
  overflow: hidden;
  color: var(--text-primary);
  font-size: 0.82rem;
  line-height: 1.55;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.compare-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  align-items: start;
}

.compare-card {
  display: grid;
  gap: 12px;
  min-width: 0;
  padding: 12px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: #ffffff;
}

.compare-card.active {
  border-color: rgba(217, 95, 43, 0.44);
  box-shadow: 0 0 0 3px rgba(217, 95, 43, 0.08);
}

.compare-card-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 10px;
}

.compare-card h3 {
  color: var(--text-title);
  font-size: 0.92rem;
  font-weight: 800;
  line-height: 1.35;
}

.compare-card p {
  color: var(--text-muted);
  font-size: 0.76rem;
  line-height: 1.45;
}

.compare-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.compare-meta span {
  padding: 3px 7px;
  border-radius: 999px;
  background: var(--bg-soft);
  color: var(--text-muted);
  font-size: 0.7rem;
  font-weight: 800;
}

.state-box {
  display: grid;
  place-items: center;
  min-height: 150px;
  border: 1px dashed var(--border-default);
  border-radius: var(--radius-md);
  background: var(--bg-soft);
  color: var(--text-muted);
  font-size: 0.84rem;
  font-weight: 800;
}

.state-box.error {
  border-color: rgba(180, 71, 71, 0.28);
  background: rgba(180, 71, 71, 0.06);
  color: var(--color-danger);
}

.result-list {
  display: grid;
  gap: 8px;
}

.result-row {
  display: grid;
  grid-template-columns: 32px minmax(0, 1fr);
  gap: 10px;
  width: 100%;
  padding: 10px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-sm);
  background: #ffffff;
  cursor: pointer;
  text-align: left;
}

.result-row:hover {
  background: #fbfcfd;
  border-color: var(--border-strong);
}

.result-row.repeated {
  border-color: rgba(35, 118, 95, 0.24);
  background: rgba(35, 118, 95, 0.04);
}

.rank-badge {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: var(--radius-sm);
  background: var(--bg-muted);
  color: var(--text-secondary);
  font-family: var(--font-mono);
  font-size: 0.72rem;
  font-weight: 800;
}

.result-body {
  display: grid;
  gap: 6px;
  min-width: 0;
}

.result-line,
.result-foot {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.result-line strong {
  min-width: 0;
  flex: 1;
  color: var(--text-title);
  font-size: 0.82rem;
  font-weight: 800;
  overflow-wrap: anywhere;
}

.result-line span {
  color: var(--text-muted);
  font-family: var(--font-mono);
  font-size: 0.72rem;
  font-weight: 800;
}

.result-body p {
  display: -webkit-box;
  max-height: 68px;
  overflow: hidden;
  color: var(--text-primary);
  font-size: 0.8rem;
  line-height: 1.55;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
}

.result-foot span {
  color: var(--text-soft);
  font-family: var(--font-mono);
  font-size: 0.68rem;
  overflow-wrap: anywhere;
}

.result-foot .repeat-mark {
  color: var(--color-success);
  font-family: var(--font-sans);
  font-weight: 800;
}

.search-side {
  display: grid;
  gap: 12px;
  align-content: start;
}

.side-inner {
  display: grid;
  gap: 14px;
}

.overlap-list,
.rewrite-list,
.example-list {
  display: grid;
  gap: 8px;
}

.overlap-row {
  display: grid;
  gap: 2px;
  padding: 9px 10px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-sm);
  background: var(--bg-soft);
}

.overlap-row strong {
  color: var(--text-title);
  font-size: 0.82rem;
  overflow-wrap: anywhere;
}

.overlap-row span {
  color: var(--text-muted);
  font-size: 0.72rem;
  font-weight: 800;
}

.rewrite-list button,
.example-list button {
  width: 100%;
  padding: 9px 10px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-sm);
  background: var(--bg-soft);
  color: var(--text-secondary);
  cursor: pointer;
  font-size: 0.82rem;
  font-weight: 700;
  line-height: 1.5;
  text-align: left;
}

.rewrite-list button:hover,
.example-list button:hover {
  border-color: var(--border-strong);
  background: #ffffff;
  color: var(--text-title);
}

@media (max-width: 1220px) {
  .search-layout {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 980px) {
  .strategy-strip,
  .compare-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 720px) {
  .query-actions {
    grid-template-columns: 1fr;
  }

  .result-head {
    align-items: stretch;
    flex-direction: column;
  }

  .result-tags {
    justify-content: flex-start;
  }
}
</style>
