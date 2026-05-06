<template>
  <div class="page-shell plan-shell">
    <section class="panel">
      <div class="panel-inner plan-inner">
        <div class="panel-header plan-header">
          <div>
            <div class="panel-title">目标规划</div>
            <div class="panel-subtitle">先把问题拆成目标、证据、步骤和停止条件，再进入检索和判断。</div>
          </div>
          <div class="plan-actions">
            <el-button plain :disabled="loadingPlan || runningAnswer" @click="reset">重置</el-button>
            <el-button plain :disabled="loadingPlan || runningAnswer || !question.trim()" @click="generatePlan">
              {{ loadingPlan ? '规划中' : '生成规划' }}
            </el-button>
            <el-button type="primary" :disabled="runningAnswer || loadingPlan || !question.trim()" @click="runAnswer">
              {{ runningAnswer ? '判断中' : '执行判断' }}
            </el-button>
          </div>
        </div>

        <div class="control-grid">
          <div class="control-card">
            <label>问题</label>
            <el-input
              v-model="question"
              type="textarea"
              :rows="4"
              resize="none"
              placeholder="例如：请判断这起火灾的起火点在哪里？"
            />
          </div>

          <div class="control-card">
            <label>案件事实</label>
            <el-input
              v-model="caseFacts"
              type="textarea"
              :rows="4"
              resize="none"
              placeholder="例如：配电箱附近发现烧损，现场有监控和证人笔录。"
            />
          </div>
        </div>

        <div class="control-row">
          <div class="side-control compact">
            <label>图谱增强</label>
            <el-switch v-model="useGraph" size="small" />
          </div>
          <div class="topk-control">
            <span>TopK {{ topK }}</span>
            <el-slider v-model="topK" :min="1" :max="20" size="small" />
          </div>
          <span class="control-hint">{{ plan?.route ? `当前规划路由：${plan.route}` : '先生成规划，再查看路由' }}</span>
        </div>

        <div class="example-row">
          <button v-for="item in examples" :key="item" type="button" @click="question = item">{{ item }}</button>
        </div>
      </div>
    </section>

    <div class="plan-layout">
      <section class="panel plan-main">
        <div class="panel-inner plan-section">
          <div class="panel-header">
            <div>
              <div class="panel-title">规划结果</div>
              <div class="panel-subtitle">显示目标、步骤、证据清单和停止条件。</div>
            </div>
            <div class="result-tags" v-if="plan">
              <el-tag :type="routeTagType(plan.route)" size="small">{{ plan.task_type }}</el-tag>
              <el-tag size="small">{{ plan.route }}</el-tag>
              <el-tag size="small">Confidence {{ plan.confidence.toFixed(2) }}</el-tag>
            </div>
          </div>

          <el-empty v-if="!plan" description="先生成规划，再查看步骤和证据清单" :image-size="88" />

          <div v-else class="plan-body">
            <div class="plan-summary">
              <div class="summary-card">
                <span>目标</span>
                <strong>{{ plan.objective }}</strong>
              </div>
              <div class="summary-card">
                <span>摘要</span>
                <p>{{ plan.summary }}</p>
              </div>
            </div>

            <section class="list-block">
              <div class="block-title">优先来源</div>
              <div class="tag-row">
                <el-tag v-for="item in plan.priority_sources" :key="item" size="small">{{ item }}</el-tag>
              </div>
            </section>

            <section class="list-block">
              <div class="block-title">检索查询</div>
              <div class="query-list">
                <button v-for="item in plan.search_queries" :key="item" type="button" @click="question = item">
                  {{ item }}
                </button>
              </div>
            </section>

            <section class="list-block">
              <div class="block-title">流程步骤</div>
              <div class="step-list">
                <article v-for="step in plan.steps" :key="step.id" class="step-item">
                  <div class="step-head">
                    <strong>{{ step.title }}</strong>
                    <span>{{ step.decision_gate }}</span>
                  </div>
                  <p>{{ step.purpose }}</p>
                  <div class="step-meta">
                    <span v-if="step.inputs.length">输入：{{ step.inputs.join('、') }}</span>
                    <span v-if="step.outputs.length">输出：{{ step.outputs.join('、') }}</span>
                  </div>
                </article>
              </div>
            </section>

            <section class="list-block">
              <div class="block-title">证据清单</div>
              <div class="check-list">
                <article v-for="item in plan.evidence_checks" :key="item.category" class="check-item">
                  <div class="check-head">
                    <strong>{{ item.category }}</strong>
                    <el-tag size="small">{{ item.status }}</el-tag>
                  </div>
                  <p>{{ item.why }}</p>
                  <div class="tag-row">
                    <el-tag v-for="entry in item.items" :key="entry" size="small">{{ entry }}</el-tag>
                  </div>
                </article>
              </div>
            </section>

            <div class="dual-list">
              <section class="list-block">
                <div class="block-title">需要追问</div>
                <div v-if="plan.clarifying_questions.length" class="bullet-list">
                  <div v-for="item in plan.clarifying_questions" :key="item" class="bullet-item">{{ item }}</div>
                </div>
                <el-empty v-else description="暂无追问项" :image-size="64" />
              </section>

              <section class="list-block">
                <div class="block-title">停止条件</div>
                <div v-if="plan.stop_conditions.length" class="bullet-list">
                  <div v-for="item in plan.stop_conditions" :key="item" class="bullet-item">{{ item }}</div>
                </div>
                <el-empty v-else description="暂无停止条件" :image-size="64" />
              </section>
            </div>
          </div>
        </div>
      </section>

      <aside class="plan-side">
        <section class="panel answer-panel">
          <div class="panel-inner side-inner">
            <div class="panel-header">
              <div>
                <div class="panel-title">判断结果</div>
                <div class="panel-subtitle">点击“执行判断”后显示结论、引用和辅助说明。</div>
              </div>
              <el-tag v-if="answerPlan" size="small">{{ answerPlan.task_type }}</el-tag>
            </div>

            <div v-if="answerText" class="answer-body">
              <div class="answer-markdown" v-html="renderMarkdown(answerText)" />

              <div v-if="sources.length" class="answer-sources">
                <el-collapse>
                  <el-collapse-item :title="`引用证据 · ${sources.length} 条`">
                    <div v-for="source in sources" :key="source.citation_id || source.chunk_index" class="source-item">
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

            <el-empty v-else description="尚未执行判断" :image-size="88" />
          </div>
        </section>
      </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import DOMPurify from 'dompurify'
import { marked } from 'marked'
import { ElMessage } from 'element-plus'
import { agentApi, qaApi, type GoalPlan, type SourceItem } from '@/api/client'

const question = ref('')
const caseFacts = ref('')
const useGraph = ref(true)
const topK = ref(6)
const loadingPlan = ref(false)
const runningAnswer = ref(false)
const plan = ref<GoalPlan | null>(null)
const answerPlan = ref<GoalPlan | null>(null)
const answerText = ref('')
const sources = ref<SourceItem[]>([])

const examples = [
  '请判断这起火灾的起火点在哪里？',
  '现有资料能否进一步缩小到起火点？',
  '这份火灾调查材料里有哪些证据支持起火区域判断？',
]

function renderMarkdown(content: string) {
  const html = marked(content, { breaks: true }) as string
  return DOMPurify.sanitize(html)
}

async function generatePlan() {
  if (!question.value.trim() || loadingPlan.value) return
  loadingPlan.value = true
  try {
    const response = await agentApi.plan(question.value, caseFacts.value)
    plan.value = response.data
  } catch {
    ElMessage.error('规划生成失败')
  } finally {
    loadingPlan.value = false
  }
}

async function runAnswer() {
  if (!question.value.trim() || runningAnswer.value) return
  runningAnswer.value = true
  try {
    const response = await qaApi.ask(question.value, useGraph.value, topK.value, caseFacts.value)
    answerText.value = response.data.answer
    sources.value = response.data.sources || []
    answerPlan.value = response.data.plan || plan.value
    if (response.data.plan) {
      plan.value = response.data.plan
    }
  } catch {
    ElMessage.error('判断失败，请稍后重试')
  } finally {
    runningAnswer.value = false
  }
}

function reset() {
  question.value = ''
  caseFacts.value = ''
  plan.value = null
  answerPlan.value = null
  answerText.value = ''
  sources.value = []
}

function routeTagType(route: string) {
  return ({
    fire_origin: 'danger',
    transcript_compare: 'warning',
    general_qa: 'success',
  } as Record<string, string>)[route] || 'info'
}
</script>

<style scoped>
.plan-shell {
  gap: 12px;
}

.plan-inner {
  display: grid;
  gap: 14px;
}

.plan-header {
  margin-bottom: 0;
}

.plan-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px;
}

.control-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.control-card {
  display: grid;
  gap: 8px;
  padding: 12px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: var(--bg-soft);
}

.control-card label,
.side-control label {
  color: var(--text-secondary);
  font-size: 0.82rem;
  font-weight: 800;
}

.control-row {
  display: grid;
  grid-template-columns: auto minmax(180px, 1fr) auto;
  gap: 14px;
  align-items: center;
}

.side-control {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}

.side-control.compact {
  min-width: 144px;
  justify-content: flex-start;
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

.control-hint {
  color: var(--text-muted);
  font-size: 0.78rem;
}

.example-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.example-row button,
.query-list button {
  padding: 8px 10px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-sm);
  background: #ffffff;
  color: var(--text-secondary);
  cursor: pointer;
  font-size: 0.82rem;
  font-weight: 700;
}

.example-row button:hover,
.query-list button:hover {
  border-color: var(--border-strong);
  background: #ffffff;
  color: var(--text-title);
}

.plan-layout {
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) minmax(360px, 0.85fr);
  gap: 12px;
  align-items: start;
}

.plan-section,
.side-inner {
  display: grid;
  gap: 14px;
}

.plan-body {
  display: grid;
  gap: 14px;
}

.plan-summary {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.summary-card {
  display: grid;
  gap: 4px;
  padding: 12px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: var(--bg-soft);
}

.summary-card span,
.block-title {
  color: var(--text-muted);
  font-size: 0.72rem;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.summary-card strong {
  color: var(--text-title);
  font-size: 0.98rem;
  line-height: 1.5;
}

.summary-card p {
  color: var(--text-primary);
  font-size: 0.86rem;
  line-height: 1.7;
}

.list-block {
  display: grid;
  gap: 8px;
}

.tag-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.query-list,
.step-list,
.check-list,
.bullet-list {
  display: grid;
  gap: 8px;
}

.step-item,
.check-item {
  display: grid;
  gap: 6px;
  padding: 11px 12px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: #ffffff;
}

.step-head,
.check-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
}

.step-head strong,
.check-head strong {
  color: var(--text-title);
  font-size: 0.88rem;
  font-weight: 800;
}

.step-head span {
  color: var(--text-muted);
  font-size: 0.72rem;
}

.step-item p,
.check-item p,
.bullet-item {
  color: var(--text-primary);
  font-size: 0.84rem;
  line-height: 1.65;
}

.step-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  color: var(--text-muted);
  font-size: 0.72rem;
}

.dual-list {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.bullet-item {
  padding: 10px 11px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-sm);
  background: var(--bg-soft);
}

.result-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.answer-body {
  display: grid;
  gap: 14px;
}

.answer-markdown {
  color: var(--text-primary);
  line-height: 1.85;
}

.answer-markdown:deep(h1),
.answer-markdown:deep(h2),
.answer-markdown:deep(h3) {
  color: var(--text-title);
  margin: 0.5rem 0 0.4rem;
  line-height: 1.15;
}

.answer-markdown:deep(p) {
  margin: 0.35rem 0;
}

.answer-markdown:deep(ul),
.answer-markdown:deep(ol) {
  display: grid;
  gap: 6px;
  margin: 0.45rem 0 0.6rem 1.1rem;
}

.answer-markdown:deep(code) {
  padding: 2px 6px;
  border-radius: 8px;
  background: rgba(245, 247, 250, 0.95);
  color: var(--text-title);
}

.answer-markdown:deep(pre) {
  padding: 14px;
  border-radius: 12px;
  background: rgba(245, 247, 250, 0.95);
  overflow-x: auto;
  margin: 10px 0;
}

.answer-sources {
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

@media (max-width: 1220px) {
  .plan-layout {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 980px) {
  .control-grid,
  .plan-summary,
  .dual-list {
    grid-template-columns: 1fr;
  }

  .control-row {
    grid-template-columns: 1fr;
  }

  .plan-actions {
    justify-content: flex-start;
  }
}

@media (max-width: 720px) {
  .plan-header {
    flex-direction: column;
    align-items: stretch;
  }
}
</style>
