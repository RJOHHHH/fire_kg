<template>
  <div class="page-shell dash">
    <section class="metric-grid dash-metrics">
      <article v-for="item in kpis" :key="item.label" class="metric-card" :class="item.tone">
        <div>
          <div class="metric-label">{{ item.label }}</div>
          <div class="metric-value">{{ item.value }}</div>
        </div>
        <div class="metric-meta">
          <span>{{ item.note }}</span>
          <span>{{ item.meta }}</span>
        </div>
      </article>
    </section>

    <div class="dash-body">
      <div class="dash-main">
        <section class="panel command-panel">
          <div class="panel-inner command-inner">
            <div class="command-copy">
              <span>当前流程</span>
              <strong>文档入库 → 检索调试 → 智能问答 → 质量评测 → 图谱审核。</strong>
              <p>先确认资料完成建库，再检查召回质量，最后用评测集量化答案稳定性。</p>
            </div>
            <div class="command-actions">
              <router-link to="/documents"><el-button type="primary">文档入库</el-button></router-link>
              <router-link to="/search"><el-button plain>检索调试</el-button></router-link>
              <router-link to="/qa"><el-button plain>智能问答</el-button></router-link>
              <router-link to="/planning"><el-button plain>目标规划</el-button></router-link>
              <router-link to="/evaluation"><el-button plain>质量评测</el-button></router-link>
              <router-link to="/review"><el-button plain>图谱审核</el-button></router-link>
            </div>
          </div>
        </section>

        <section class="panel docs-panel">
          <div class="panel-inner docs-panel-inner">
            <div class="panel-header">
              <div>
                <div class="panel-title">最近文档</div>
                <div class="panel-subtitle">按最近上传排序，优先关注失败和处理中任务。</div>
              </div>
              <router-link to="/documents"><el-button plain>查看全部</el-button></router-link>
            </div>

            <el-table :data="recentDocs" v-loading="loading" empty-text="暂无文档，请先上传资料并完成处理">
              <el-table-column label="文件名" min-width="260">
                <template #default="{ row }">
                  <div class="doc-main">
                    <strong>{{ row.original_filename || row.filename }}</strong>
                    <small>{{ row.doc_id }}</small>
                  </div>
                </template>
              </el-table-column>
              <el-table-column label="状态" width="130">
                <template #default="{ row }"><el-tag :type="statusType(row.status)" size="small">{{ statusLabel(row.status) }}</el-tag></template>
              </el-table-column>
              <el-table-column label="Chunks" width="100" align="center">
                <template #default="{ row }">{{ row.status === 'completed' ? row.chunk_count : '—' }}</template>
              </el-table-column>
              <el-table-column label="上传时间" width="160">
                <template #default="{ row }">{{ formatTime(row.uploaded_at) }}</template>
              </el-table-column>
            </el-table>
          </div>
        </section>

        <section class="panel">
          <div class="panel-inner signal-panel">
            <div class="panel-header">
              <div>
                <div class="panel-title">接入质量</div>
                <div class="panel-subtitle">查看文档完成率和图谱结构化产出。</div>
              </div>
              <span class="signal-badge">{{ docTotal }} Docs</span>
            </div>

            <div class="signal-grid">
              <article class="signal-card">
                <span>已接入</span>
                <strong>{{ docTotal }}</strong>
                <small>当前知识库文档总数</small>
              </article>

              <article class="signal-card">
                <span>最近完成</span>
                <strong>{{ recentCompleted }}</strong>
                <small>最近样本中已完成处理</small>
              </article>

              <article class="signal-card">
                <span>图谱关系</span>
                <strong>{{ store.graphStats?.relationship_count || 0 }}</strong>
                <small>结构化知识链接数量</small>
              </article>
            </div>

            <div v-if="latestDoc" class="signal-focus">
              <div class="signal-focus-copy">
                <span>最新接入</span>
                <strong>{{ latestDoc.original_filename || latestDoc.filename }}</strong>
                <p>{{ formatTime(latestDoc.uploaded_at) }} 上传。处理完成后可先做检索验证，再进入问答和审核。</p>
              </div>
              <router-link to="/search"><el-button plain>检索验证</el-button></router-link>
            </div>
          </div>
        </section>
      </div>

      <div class="dash-side">
        <aside class="panel">
          <div class="panel-inner overview-panel">
            <div>
              <div class="panel-title">系统概览</div>
              <div class="panel-subtitle">后端、模型和图谱规模的实时状态。</div>
            </div>

            <div class="overview-grid">
              <article class="overview-card">
                <span>服务状态</span>
                <strong>{{ store.backendOnline ? '系统在线' : '后端离线' }}</strong>
                <small>{{ store.backendOnline ? '问答、入库与检索链路已就绪' : '请先检查后端服务连接' }}</small>
              </article>

              <article class="overview-card">
                <span>当前模型</span>
                <strong>{{ store.configData?.llm?.model || '未读取' }}</strong>
                <small>{{ store.configData?.llm?.provider || '未连接模型服务' }}</small>
              </article>

              <article class="overview-card">
                <span>图谱规模</span>
                <strong>{{ store.graphStats?.node_count || 0 }} 节点</strong>
                <small>{{ store.graphStats?.relationship_count || 0 }} 条关系</small>
              </article>
            </div>

            <div class="overview-actions">
              <router-link to="/settings"><el-button plain>系统配置</el-button></router-link>
              <router-link to="/graph"><el-button plain>知识图谱</el-button></router-link>
            </div>
          </div>
        </aside>

        <section class="panel">
          <div class="panel-inner flow-panel">
            <div>
              <div class="panel-title">核心入口</div>
              <div class="panel-subtitle">按案件资料处理顺序进入对应页面。</div>
            </div>

            <div class="flow-list">
              <router-link v-for="item in quickLinks" :key="item.title" :to="item.to" class="flow-link">
                <div class="flow-copy">
                  <strong>{{ item.title }}</strong>
                  <p>{{ item.description }}</p>
                </div>
                <span class="flow-tag">{{ item.tag }}</span>
              </router-link>
            </div>
          </div>
        </section>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import dayjs from 'dayjs'
import { docApi, type DocItem } from '@/api/client'
import { useAppStore } from '@/stores/app'

const store = useAppStore()
const recentDocs = ref<DocItem[]>([])
const loading = ref(false)
const docTotal = ref(0)

const kpis = computed(() => [
  { value: docTotal.value, label: 'Documents', note: '登记文档总数', meta: 'Ingest', tone: 'warm' },
  { value: store.graphStats?.node_count || 0, label: 'Nodes', note: '实体节点总量', meta: 'Extract', tone: 'cool' },
  { value: store.graphStats?.relationship_count || 0, label: 'Relations', note: '关系边总量', meta: 'Review', tone: 'success' },
])

const quickLinks = [
  { title: '文档入库', description: '上传资料并创建解析、切分、向量化和图谱抽取任务。', to: '/documents', tag: 'Ingest' },
  { title: '检索调试', description: '检查查询改写、召回结果、来源和排序分数。', to: '/search', tag: 'Debug' },
  { title: '智能问答', description: '基于审核后的资料组织可追溯答案。', to: '/qa', tag: 'Ask' },
  { title: '目标规划', description: '先拆任务、定步骤、列证据，再执行判断。', to: '/planning', tag: 'Plan' },
  { title: '质量评测', description: '用内置问题集评估检索命中、答案关键点和引用覆盖。', to: '/evaluation', tag: 'Eval' },
  { title: '图谱审核', description: '确认模型抽取的节点、关系和证据。', to: '/review', tag: 'Review' },
]

const recentCompleted = computed(() => recentDocs.value.filter((item) => item.status === 'completed').length)
const latestDoc = computed(() => recentDocs.value[0] || null)

async function load() {
  loading.value = true
  try {
    const response = await docApi.list(1, 5)
    const data = response.data?.data || response.data
    recentDocs.value = data?.items || []
    docTotal.value = data?.total || 0
  } catch {
    // ignore
  } finally {
    loading.value = false
  }
}

const statusType = (status: string) => ({ completed: 'success', failed: 'danger', deleted: 'info' } as any)[status] || 'warning'
const statusLabel = (status: string) => ({ uploaded: '待处理', completed: '已完成', failed: '失败', deleted: '已删除' } as any)[status] || '处理中'
const formatTime = (value: string) => (value ? dayjs(value).format('MM-DD HH:mm') : '—')

onMounted(async () => {
  await store.init()
  if (store.backendOnline) {
    await load()
  }
})
</script>

<style scoped>
.dash {
  min-height: 100%;
  display: grid;
  grid-template-rows: auto minmax(0, 1fr);
  gap: 12px;
}

.dash-metrics .metric-card {
  grid-column: span 4;
  min-height: 98px;
}

.dash-body {
  display: grid;
  grid-template-columns: minmax(0, 1.85fr) minmax(360px, 0.9fr);
  gap: 12px;
  align-items: start;
}

.dash-main,
.dash-side {
  display: grid;
  gap: 12px;
  align-content: start;
}

.command-inner {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 18px;
  align-items: center;
}

.command-copy {
  display: grid;
  gap: 4px;
}

.command-copy span {
  color: var(--brand-fire-deep);
  font-size: 0.72rem;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.command-copy strong {
  color: var(--text-title);
  font-size: 1rem;
  font-weight: 800;
}

.command-copy p {
  max-width: 680px;
  color: var(--text-muted);
  font-size: 0.84rem;
}

.command-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px;
}

.overview-panel {
  display: grid;
  align-content: start;
  gap: 14px;
}

.overview-grid {
  display: grid;
  gap: 10px;
}

.overview-card {
  display: grid;
  gap: 4px;
  padding: 14px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: var(--bg-soft);
}

.overview-card span {
  color: var(--text-soft);
  font-size: 0.72rem;
  font-weight: 700;
  letter-spacing: 0.1em;
  text-transform: uppercase;
}

.overview-card strong {
  color: var(--text-title);
  font-size: 1rem;
  font-weight: 700;
  line-height: 1.35;
}

.overview-card small {
  color: var(--text-muted);
  font-size: 0.79rem;
  line-height: 1.6;
}

.overview-actions {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.overview-actions a,
.overview-actions :deep(.el-button) {
  display: block;
  width: 100%;
}

.signal-panel {
  display: grid;
  gap: 14px;
}

.signal-badge {
  display: inline-flex;
  align-items: center;
  padding: 6px 10px;
  border-radius: 999px;
  background: rgba(245, 121, 54, 0.08);
  color: var(--brand-fire-deep);
  font-size: 0.74rem;
  font-weight: 700;
}

.signal-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.signal-card {
  display: grid;
  gap: 4px;
  padding: 14px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: var(--bg-soft);
}

.signal-card span,
.signal-focus-copy span {
  color: var(--text-soft);
  font-size: 0.72rem;
  font-weight: 700;
  letter-spacing: 0.1em;
  text-transform: uppercase;
}

.signal-card strong,
.signal-focus-copy strong {
  color: var(--text-title);
  font-size: 1.05rem;
  font-weight: 700;
  line-height: 1.3;
}

.signal-card small,
.signal-focus-copy p {
  color: var(--text-muted);
  font-size: 0.8rem;
  line-height: 1.6;
}

.signal-focus {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 14px;
  padding: 14px 16px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: #fffaf7;
}

.signal-focus-copy {
  display: grid;
  gap: 4px;
}

.flow-panel {
  display: grid;
  gap: 12px;
}

.flow-list {
  display: grid;
  gap: 10px;
}

.flow-link {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 14px;
  padding: 14px 15px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: var(--bg-soft);
  transition:
    transform var(--duration-fast) var(--ease-smooth),
    border-color var(--duration-fast) var(--ease-out),
    background var(--duration-fast) var(--ease-out);
}

.flow-link:hover {
  transform: translateX(2px);
  border-color: var(--border-strong);
  background: #ffffff;
}

.flow-copy {
  display: grid;
  gap: 4px;
}

.flow-copy strong {
  color: var(--text-title);
  font-size: 0.92rem;
  font-weight: 700;
}

.flow-copy p {
  color: var(--text-muted);
  font-size: 0.8rem;
  line-height: 1.6;
}

.flow-tag {
  color: var(--brand-fire-deep);
  font-size: 0.72rem;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.doc-main {
  display: grid;
  gap: 4px;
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

@media (max-width: 1080px) {
  .dash {
    min-height: auto;
  }

  .dash-body {
    grid-template-columns: 1fr;
  }

  .command-inner {
    grid-template-columns: 1fr;
  }

  .command-actions {
    justify-content: flex-start;
  }

  .signal-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 720px) {
  .signal-focus {
    flex-direction: column;
    align-items: stretch;
  }

  .signal-focus a,
  .signal-focus :deep(.el-button) {
    width: 100%;
  }

  .overview-actions {
    grid-template-columns: 1fr;
  }

  .flow-link {
    align-items: flex-start;
    flex-direction: column;
  }
}
</style>
