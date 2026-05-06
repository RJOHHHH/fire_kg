<template>
  <div class="shell">
    <aside class="sidebar">
      <router-link to="/dashboard" class="brand">
        <div class="brand-mark">FE</div>
        <div class="brand-copy">
          <strong>涉火涉爆案件知识库</strong>
          <small>Investigation RAG</small>
        </div>
      </router-link>

      <nav class="nav">
        <router-link to="/dashboard" class="nav-link" exact-active-class="active">
          <span class="nav-icon"><Odometer /></span>
          <span>工作台</span>
        </router-link>
        <router-link to="/documents" class="nav-link" active-class="active">
          <span class="nav-icon"><Document /></span>
          <span>文档入库</span>
        </router-link>
        <router-link to="/search" class="nav-link" active-class="active">
          <span class="nav-icon"><Connection /></span>
          <span>检索对比</span>
        </router-link>
        <router-link to="/qa" class="nav-link" active-class="active">
          <span class="nav-icon"><ChatDotRound /></span>
          <span>智能问答</span>
        </router-link>
        <router-link to="/planning" class="nav-link" active-class="active">
          <span class="nav-icon"><Cpu /></span>
          <span>目标规划</span>
        </router-link>
        <router-link to="/transcripts" class="nav-link" active-class="active">
          <span class="nav-icon"><Tickets /></span>
          <span>笔录对比</span>
        </router-link>
        <router-link to="/evaluation" class="nav-link" active-class="active">
          <span class="nav-icon"><DataBoard /></span>
          <span>质量评测</span>
        </router-link>
        <router-link to="/graph" class="nav-link" active-class="active">
          <span class="nav-icon"><Share /></span>
          <span>知识图谱</span>
        </router-link>
        <router-link to="/review" class="nav-link" active-class="active">
          <span class="nav-icon"><Tickets /></span>
          <span>图谱审核</span>
        </router-link>
        <router-link to="/settings" class="nav-link" active-class="active">
          <span class="nav-icon"><Setting /></span>
          <span>系统配置</span>
        </router-link>
      </nav>

      <div class="sidebar-footer">
        <div class="side-status">
          <span :class="['status-dot', store.backendOnline ? 'ok' : 'off']" />
          <div>
            <strong>{{ store.backendOnline ? '服务可用' : '后端离线' }}</strong>
            <small>{{ store.configData?.llm?.model || '模型未读取' }}</small>
          </div>
        </div>
      </div>
    </aside>

    <div class="main">
      <section class="workspace">
        <header class="topbar">
          <div class="topbar-copy">
            <span class="topbar-kicker">{{ pageMeta.kicker }}</span>
            <h1>{{ pageMeta.title }}</h1>
            <p>{{ pageMeta.summary }}</p>
          </div>
          <div class="topbar-actions">
            <router-link to="/documents"><el-button type="primary">文档入库</el-button></router-link>
            <router-link to="/search"><el-button plain>检索对比</el-button></router-link>
            <router-link to="/planning"><el-button plain>目标规划</el-button></router-link>
          </div>
        </header>

        <main class="content">
          <router-view v-slot="{ Component }">
            <transition name="page" mode="out-in">
              <component :is="Component" />
            </transition>
          </router-view>
        </main>
      </section>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useAppStore } from '@/stores/app'

const route = useRoute()
const store = useAppStore()

const pageCopy: Record<string, { kicker: string; summary: string }> = {
  Dashboard: {
    kicker: 'Workspace',
    summary: '按文档入库、检索调试、智能问答和图谱审核推进案件知识库工作。',
  },
  Documents: {
    kicker: 'Ingestion',
    summary: '上传并处理案件资料，完成解析、切分、向量化和图谱抽取。',
  },
  SearchDebug: {
    kicker: 'Retrieval Debug',
    summary: '并行比较向量、图谱、混合检索和增强策略的召回差异。',
  },
  QAChat: {
    kicker: 'Question Answering',
    summary: '围绕具体问题做证据召回与答案组织，优先给出可追溯结果。',
  },
  GoalPlanning: {
    kicker: 'Planning',
    summary: '先把问题拆成目标、步骤、证据和停止条件，再进入检索与判断。',
  },
  TranscriptCompare: {
    kicker: 'Interview Assist',
    summary: '对多份询问笔录做陈述抽取、冲突对比、时间线梳理和追问建议。',
  },
  RAGEvaluation: {
    kicker: 'Quality Evaluation',
    summary: '运行内置评测集，量化检索命中、答案关键点和引用覆盖情况。',
  },
  KnowledgeGraph: {
    kicker: 'Knowledge Graph',
    summary: '检索实体、关系和子图，观察案件知识之间的结构化联系。',
  },
  GraphReview: {
    kicker: 'Review',
    summary: '审核抽取出的节点、关系和证据来源。',
  },
  Settings: {
    kicker: 'Settings',
    summary: '核对服务状态与运行参数，确保系统稳定可用。',
  },
}

const pageMeta = computed(() => {
  const title = String(route.meta.title || '工作台')
  const key = String(route.name || '')
  const copy = pageCopy[key] || {
    kicker: 'Workspace',
    summary: '查看当前页面内容。',
  }
  return {
    title,
    kicker: copy.kicker,
    summary: copy.summary,
  }
})
</script>

<style scoped>
.shell {
  width: 100%;
  min-height: 100vh;
  display: grid;
  grid-template-columns: 248px minmax(0, 1fr);
  background: var(--bg-canvas);
}

.sidebar {
  position: sticky;
  top: 0;
  min-height: 100vh;
  display: grid;
  grid-template-rows: auto 1fr auto;
  gap: 18px;
  padding: 18px 14px;
  background: var(--bg-sidebar);
  color: var(--text-primary);
  border-right: 1px solid var(--border-default);
}

.brand {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: 12px;
  align-items: center;
  padding: 8px 10px 18px;
  border-bottom: 1px solid var(--border-subtle);
}

.brand-mark {
  width: 38px;
  height: 38px;
  display: grid;
  place-items: center;
  border-radius: 8px;
  background: var(--brand-fire);
  color: #ffffff;
  font-size: 0.72rem;
  font-weight: 800;
  letter-spacing: 0.06em;
}

.brand-copy {
  display: grid;
  gap: 4px;
}

.brand-copy strong {
  color: var(--text-title);
  font-size: 0.9rem;
  font-weight: 800;
  line-height: 1.3;
}

.brand-copy small {
  color: var(--text-muted);
  font-size: 0.72rem;
}

.nav {
  display: grid;
  align-content: start;
  gap: 4px;
}

.nav-link {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 40px;
  padding: 0 11px;
  border-radius: 8px;
  color: var(--text-secondary);
  transition: background var(--duration-fast) var(--ease-out), color var(--duration-fast) var(--ease-out), border-color var(--duration-fast) var(--ease-out);
  border: 1px solid transparent;
  font-weight: 700;
}

.nav-link:hover {
  background: var(--bg-sidebar-soft);
  color: var(--text-title);
}

.nav-link.active {
  background: rgba(217, 95, 43, 0.08);
  border-color: rgba(217, 95, 43, 0.26);
  color: var(--brand-fire-deep);
}

.nav-icon {
  width: 16px;
  height: 16px;
  display: grid;
  place-items: center;
  flex: 0 0 16px;
}

.nav-icon :deep(svg) {
  width: 16px !important;
  height: 16px !important;
}

.sidebar-footer {
  padding: 14px 10px 4px;
  border-top: 1px solid var(--border-subtle);
}

.side-status {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: 10px;
  align-items: center;
}

.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: currentColor;
}

.status-dot.ok {
  color: #5fd0a8;
}

.status-dot.off {
  color: #ee7b7b;
}

.side-status strong {
  display: block;
  color: var(--text-title);
  font-size: 0.82rem;
  font-weight: 800;
  line-height: 1.3;
}

.side-status small {
  display: block;
  max-width: 190px;
  overflow: hidden;
  color: var(--text-muted);
  font-size: 0.72rem;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.main {
  min-width: 0;
  min-height: 100vh;
  padding: 18px;
}

.workspace {
  min-width: 0;
  min-height: calc(100vh - 36px);
  display: grid;
  grid-template-rows: auto minmax(0, 1fr);
  gap: 12px;
  padding: 18px;
  border: 1px solid var(--border-default);
  border-radius: 8px;
  background: var(--bg-app);
  box-shadow: var(--shadow-panel);
}

.topbar {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
  min-height: 76px;
  padding: 2px 2px 14px;
  border-bottom: 1px solid var(--border-subtle);
}

.topbar-copy {
  display: grid;
  gap: 4px;
}

.topbar-kicker {
  color: var(--brand-fire-deep);
  font-size: 0.68rem;
  font-weight: 800;
  letter-spacing: 0.1em;
  text-transform: uppercase;
}

.topbar-copy h1 {
  color: var(--text-title);
  font-size: 1.55rem;
  font-weight: 800;
  letter-spacing: 0;
  line-height: 1.18;
}

.topbar-copy p {
  max-width: 760px;
  color: var(--text-muted);
  font-size: 0.84rem;
}

.topbar-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px;
  padding-top: 6px;
}

.content {
  min-width: 0;
  min-height: 0;
  display: flex;
}

.content :deep(.page-shell) {
  min-height: 100%;
}

.page-enter-active {
  transition: all 0.22s var(--ease-smooth);
}

.page-leave-active {
  transition: all 0.16s var(--ease-in-out);
}

.page-enter-from {
  opacity: 0;
  transform: translateY(10px);
}

.page-leave-to {
  opacity: 0;
  transform: translateY(-6px);
}

@media (max-width: 1080px) {
  .shell {
    grid-template-columns: 1fr;
  }

  .sidebar {
    position: static;
    min-height: auto;
    padding: 14px;
  }

  .nav {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .main {
    padding: 14px;
  }

  .workspace {
    min-height: auto;
    padding: 14px;
  }
}

@media (max-width: 720px) {
  .brand {
    padding-bottom: 12px;
  }

  .brand-mark {
    width: 34px;
    height: 34px;
  }

  .topbar {
    flex-direction: column;
    align-items: stretch;
  }

  .nav {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .nav-link {
    min-height: 36px;
    font-size: 0.86rem;
  }

  .sidebar-footer {
    display: none;
  }

  .topbar-actions,
  .topbar-actions a,
  .topbar-actions :deep(.el-button) {
    width: 100%;
  }
}
</style>
