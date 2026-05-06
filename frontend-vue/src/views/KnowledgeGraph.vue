<template>
  <div class="page-shell graph-page">
    <section class="panel summary-panel">
      <div class="panel-inner summary-inner">
        <div class="summary-item">
          <span>知识节点</span>
          <strong>{{ stats?.node_count || 0 }}</strong>
        </div>
        <div class="summary-item">
          <span>关系数量</span>
          <strong>{{ stats?.relationship_count || 0 }}</strong>
        </div>
        <div class="summary-item">
          <span>实体类型</span>
          <strong>{{ stats?.labels?.length || 0 }}</strong>
        </div>
        <div class="summary-item">
          <span>低质量</span>
          <strong>{{ qualityCount('low') }}</strong>
        </div>
        <el-button plain @click="loadStats" :loading="statsLoading">刷新统计</el-button>
      </div>
    </section>

    <section class="panel">
      <div class="panel-inner">
        <div class="panel-header">
          <div>
            <div class="panel-title">图谱检索</div>
            <div class="panel-subtitle">在子图、实体和统计之间切换，查看结构化知识结果。</div>
          </div>
        </div>

        <el-tabs v-model="tab" class="graph-tabs">
          <el-tab-pane label="子图检索" name="subgraph">
            <div class="query-row">
              <el-input v-model="subgraphQuery" placeholder="实体名称，例如：液化石油气" clearable @keyup.enter="searchSubgraph" />
              <el-select v-model="subgraphHops" class="hops-select">
                <el-option :value="1" label="1 跳" />
                <el-option :value="2" label="2 跳" />
                <el-option :value="3" label="3 跳" />
              </el-select>
              <el-button type="primary" @click="searchSubgraph" :loading="subgraphLoading">检索</el-button>
            </div>

            <div v-if="subgraph" class="result-grid">
              <section class="result-block">
                <div class="result-block-inner">
                  <div class="panel-header compact">
                    <div>
                      <div class="panel-title">节点</div>
                      <div class="panel-subtitle">{{ subgraph.nodes?.length || 0 }} 个结果</div>
                    </div>
                  </div>
                  <el-table :data="subgraph.nodes" size="small" max-height="360" empty-text="暂无节点结果">
                    <el-table-column prop="name" label="名称" min-width="140" />
                    <el-table-column prop="label" label="类型" width="160" />
                    <el-table-column label="描述" min-width="180">
                      <template #default="{ row }">{{ row.properties?.description?.slice(0, 100) || '—' }}</template>
                    </el-table-column>
                  </el-table>
                </div>
              </section>

              <section class="result-block">
                <div class="result-block-inner">
                  <div class="panel-header compact">
                    <div>
                      <div class="panel-title">关系</div>
                      <div class="panel-subtitle">{{ subgraph.edges?.length || 0 }} 条边</div>
                    </div>
                  </div>
                  <el-table :data="subgraph.edges" size="small" max-height="360" empty-text="暂无关系结果">
                    <el-table-column prop="from" label="起点" width="120" />
                    <el-table-column label="关系" width="120">
                      <template #default="{ row }"><el-tag size="small">{{ row.label }}</el-tag></template>
                    </el-table-column>
                    <el-table-column prop="to" label="终点" width="120" />
                    <el-table-column label="描述" min-width="160">
                      <template #default="{ row }">{{ row.properties?.description?.slice(0, 80) || '—' }}</template>
                    </el-table-column>
                  </el-table>
                </div>
              </section>
            </div>
          </el-tab-pane>

          <el-tab-pane label="实体搜索" name="entity">
            <div class="query-row">
              <el-input v-model="entityKeyword" placeholder="关键词，例如：起火源" clearable @keyup.enter="searchEntities" />
              <el-select v-model="entityType" clearable placeholder="全部类型" class="type-select">
                <el-option v-for="type in entityTypes" :key="type.v" :label="type.l" :value="type.v" />
              </el-select>
              <el-button type="primary" @click="searchEntities" :loading="entityLoading">搜索</el-button>
            </div>

            <el-table v-if="entityResults.length" :data="entityResults" size="small" max-height="420" empty-text="暂无实体结果">
              <el-table-column prop="name" label="名称" min-width="160" />
              <el-table-column prop="label" label="类型" width="180" />
              <el-table-column label="描述" min-width="240">
                <template #default="{ row }">{{ row.properties?.description?.slice(0, 120) || '—' }}</template>
              </el-table-column>
            </el-table>
            <el-empty v-else-if="!entityLoading && entityKeyword" description="暂无匹配实体" />
          </el-tab-pane>

          <el-tab-pane label="统计概览" name="stats">
            <el-table :data="stats?.labels || []" size="small" max-height="420" empty-text="暂无统计数据">
              <el-table-column prop="label" label="实体类型" width="220" />
              <el-table-column prop="count" label="数量" width="120" align="center" />
              <el-table-column label="说明">
                <template #default="{ row }">{{ typeDescriptions[row.label] || '—' }}</template>
              </el-table-column>
            </el-table>
          </el-tab-pane>
        </el-tabs>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { graphApi, type GraphStats, type SubGraphData } from '@/api/client'

const tab = ref('subgraph')
const stats = ref<GraphStats | null>(null)
const statsLoading = ref(false)

const subgraphQuery = ref('')
const subgraphHops = ref(2)
const subgraphLoading = ref(false)
const subgraph = ref<SubGraphData | null>(null)

const entityKeyword = ref('')
const entityType = ref('')
const entityLoading = ref(false)
const entityResults = ref<any[]>([])

const entityTypes = [
  { l: 'ACCIDENT — 事故案件', v: 'ACCIDENT' },
  { l: 'SITE — 事发场所', v: 'SITE' },
  { l: 'FIRE_ORIGIN — 起火源', v: 'FIRE_ORIGIN' },
  { l: 'IGNITION_SOURCE — 引火源', v: 'IGNITION_SOURCE' },
  { l: 'EXPLOSIVE — 爆炸物', v: 'EXPLOSIVE' },
  { l: 'COMBUSTIBLE — 燃烧物', v: 'COMBUSTIBLE' },
  { l: 'PHYSICAL_EVIDENCE — 痕迹物证', v: 'PHYSICAL_EVIDENCE' },
  { l: 'PERSON_ACTION — 人员行为', v: 'PERSON_ACTION' },
  { l: 'VIOLATION — 违法行为', v: 'VIOLATION' },
  { l: 'CHARGE — 罪名', v: 'CHARGE' },
  { l: 'DISPOSAL — 处置措施', v: 'DISPOSAL' },
  { l: 'REGULATION — 法律法规', v: 'REGULATION' },
  { l: 'TECH_STANDARD — 技术标准', v: 'TECH_STANDARD' },
  { l: 'HAZARDOUS_CHEM — 危化品', v: 'HAZARDOUS_CHEM' },
]

const typeDescriptions: Record<string, string> = {
  ACCIDENT: '火灾/爆炸事故案件',
  SITE: '事发场所',
  FIRE_ORIGIN: '起火源/起火点',
  IGNITION_SOURCE: '引火源(明火/电火花等)',
  EXPLOSIVE: '爆炸物/爆炸性物质',
  COMBUSTIBLE: '燃烧物/可燃物',
  PHYSICAL_EVIDENCE: '痕迹物证',
  PERSON_ACTION: '人员行为',
  VIOLATION: '违法行为',
  CHARGE: '罪名',
  DISPOSAL: '处置措施',
  REGULATION: '法律法规',
  TECH_STANDARD: '技术标准',
  HAZARDOUS_CHEM: '危险化学品',
}

async function loadStats() {
  statsLoading.value = true
  try {
    const response = await graphApi.stats()
    stats.value = response.data
  } catch {
    ElMessage.error('统计加载失败')
  } finally {
    statsLoading.value = false
  }
}

async function searchSubgraph() {
  if (!subgraphQuery.value.trim()) return
  subgraphLoading.value = true
  try {
    const response = await graphApi.subgraph(subgraphQuery.value, subgraphHops.value)
    subgraph.value = response.data
  } catch {
    ElMessage.error('检索失败')
  } finally {
    subgraphLoading.value = false
  }
}

async function searchEntities() {
  if (!entityKeyword.value.trim()) return
  entityLoading.value = true
  try {
    const response = await graphApi.searchEntities(entityKeyword.value, entityType.value || undefined)
    entityResults.value = (response.data?.entities || []).map((entity: any) => ({
      name: entity.properties?.name || '?',
      label: entity.label || '?',
      properties: entity.properties,
    }))
  } catch {
    ElMessage.error('搜索失败')
  } finally {
    entityLoading.value = false
  }
}

function qualityCount(level: string) {
  return stats.value?.quality_levels?.find((item) => item.level === level)?.count || 0
}

onMounted(loadStats)
</script>

<style scoped>
.graph-page {
  gap: 12px;
}

.summary-inner {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr)) auto;
  gap: 12px;
  align-items: center;
}

.summary-item {
  display: grid;
  gap: 6px;
  padding: 4px 0;
}

.summary-item span {
  color: var(--text-soft);
  font-size: 0.76rem;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.summary-item strong {
  color: var(--text-title);
  font-size: 1.22rem;
  font-weight: 700;
  letter-spacing: 0;
}

.query-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 160px auto;
  gap: 10px;
  margin-bottom: 14px;
}

.hops-select,
.type-select {
  width: 100%;
}

.result-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 12px;
}

.result-block {
  min-width: 0;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  background: var(--bg-soft);
}

.result-block-inner {
  padding: 12px;
}

@media (max-width: 1080px) {
  .summary-inner,
  .query-row,
  .result-grid {
    grid-template-columns: 1fr;
  }
}
</style>
