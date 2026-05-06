<template>
  <div class="page-shell settings-page">
    <section class="panel">
      <div class="panel-inner">
        <div class="panel-header">
          <div>
            <div class="panel-title">服务状态</div>
            <div class="panel-subtitle">核对后端、图数据库和向量库是否可用。</div>
          </div>
          <el-button plain @click="refresh">刷新状态</el-button>
        </div>

        <div class="status-grid">
          <div :class="['status-item', store.backendOnline ? 'ok' : 'off']">
            <strong>{{ store.backendOnline ? '后端服务正常' : '后端离线' }}</strong>
            <small>FastAPI</small>
          </div>
          <div :class="['status-item', store.graphStats ? 'ok' : 'off']">
            <strong>{{ store.graphStats ? `Neo4j 已连接 · ${store.graphStats.node_count} 节点` : 'Neo4j 离线' }}</strong>
            <small>Graph Database</small>
          </div>
          <div :class="['status-item', store.backendOnline ? 'ok' : 'off']">
            <strong>{{ store.backendOnline ? 'ChromaDB 运行中' : 'ChromaDB 离线' }}</strong>
            <small>Vector Store</small>
          </div>
        </div>
      </div>
    </section>

    <section class="config-grid" v-if="config">
      <div class="panel">
        <div class="panel-inner">
          <div class="panel-title">语言模型</div>
          <div class="kv-list">
            <div class="kv-row">
              <span class="kv-label">Provider</span>
              <span class="kv-value">{{ config.llm?.provider || '—' }}</span>
            </div>
            <div class="kv-row">
              <span class="kv-label">Model</span>
              <span class="kv-value">{{ config.llm?.model || '—' }}</span>
            </div>
            <div class="kv-row">
              <span class="kv-label">Base URL</span>
              <span class="kv-value">{{ config.llm?.base_url || '—' }}</span>
            </div>
            <div class="kv-row">
              <span class="kv-label">Embedding</span>
              <span class="kv-value">{{ config.llm?.embedding_model || '—' }}</span>
            </div>
          </div>
        </div>
      </div>

      <div class="panel">
        <div class="panel-inner">
          <div class="panel-title">存储配置</div>
          <div class="kv-list">
            <div class="kv-row">
              <span class="kv-label">Neo4j</span>
              <span class="kv-value">{{ config.neo4j?.uri || '—' }}</span>
            </div>
            <div class="kv-row">
              <span class="kv-label">Chroma Host</span>
              <span class="kv-value">{{ config.chroma?.host || '—' }}</span>
            </div>
            <div class="kv-row">
              <span class="kv-label">Chroma Port</span>
              <span class="kv-value">{{ config.chroma?.port || '—' }}</span>
            </div>
            <div class="kv-row">
              <span class="kv-label">Persist Dir</span>
              <span class="kv-value">{{ config.chroma?.persist_dir || '—' }}</span>
            </div>
          </div>
        </div>
      </div>

      <div class="panel">
        <div class="panel-inner">
          <div class="panel-title">切分参数</div>
          <div class="kv-list">
            <div class="kv-row">
              <span class="kv-label">Chunk Size</span>
              <span class="kv-value">{{ config.chunking?.chunk_size || '—' }}</span>
            </div>
            <div class="kv-row">
              <span class="kv-label">Overlap</span>
              <span class="kv-value">{{ config.chunking?.overlap || '—' }}</span>
            </div>
          </div>
        </div>
      </div>

      <div class="panel">
        <div class="panel-inner">
          <div class="panel-title">RAG 质量层</div>
          <div class="kv-list">
            <div class="kv-row">
              <span class="kv-label">Query Rewrite</span>
              <span class="kv-value">{{ config.rag?.query_rewrite_enabled ? '已启用' : '未启用' }}</span>
            </div>
            <div class="kv-row">
              <span class="kv-label">Rewrite Count</span>
              <span class="kv-value">{{ config.rag?.query_rewrite_max_queries || '—' }}</span>
            </div>
            <div class="kv-row">
              <span class="kv-label">Rerank</span>
              <span class="kv-value">{{ config.rag?.rerank_enabled ? config.rag?.rerank_model : '未启用' }}</span>
            </div>
            <div class="kv-row">
              <span class="kv-label">Trace</span>
              <span class="kv-value">{{ config.rag?.trace_enabled ? '已启用' : '未启用' }}</span>
            </div>
          </div>
        </div>
      </div>

      <div class="panel">
        <div class="panel-inner">
          <div class="panel-title">安全配置</div>
          <div class="kv-list">
            <div class="kv-row">
              <span class="kv-label">API Token</span>
              <span class="kv-value">{{ config.security?.auth_enabled ? '已启用' : '未启用' }}</span>
            </div>
            <div class="kv-row">
              <span class="kv-label">Max Upload</span>
              <span class="kv-value">{{ config.security?.max_upload_size_mb || '—' }} MB</span>
            </div>
          </div>
          <div v-if="config.security?.warnings?.length" class="warning-list">
            <div v-for="item in config.security.warnings" :key="item" class="warning-item">
              {{ item }}
            </div>
          </div>
          <div v-else class="security-ok">当前未发现基础安全配置风险。</div>
        </div>
      </div>
    </section>

    <el-empty v-else description="无法获取配置信息" />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useAppStore } from '@/stores/app'

const store = useAppStore()
const config = computed(() => store.configData)

async function refresh() {
  await store.init()
}

onMounted(refresh)
</script>

<style scoped>
.settings-page {
  gap: 12px;
}

.status-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}

.status-item {
  display: grid;
  gap: 6px;
  padding: 14px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: var(--bg-soft);
}

.status-item.ok {
  border-color: rgba(47, 140, 109, 0.16);
  background: rgba(47, 140, 109, 0.05);
}

.status-item.off {
  border-color: rgba(204, 89, 89, 0.16);
  background: rgba(204, 89, 89, 0.05);
}

.status-item strong {
  color: var(--text-title);
  font-size: 0.94rem;
  font-weight: 800;
  line-height: 1.5;
}

.status-item small {
  color: var(--text-muted);
  font-size: 0.76rem;
}

.config-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.config-grid > :nth-last-child(-n + 2) {
  grid-column: 1 / -1;
}

.warning-list {
  display: grid;
  gap: 8px;
  margin-top: 12px;
}

.warning-item {
  padding: 10px 12px;
  border: 1px solid rgba(191, 107, 43, 0.22);
  border-radius: var(--radius-md);
  background: #fff7ed;
  color: #8a4b19;
  font-size: 0.82rem;
  line-height: 1.6;
}

.security-ok {
  margin-top: 12px;
  color: var(--color-success);
  font-size: 0.84rem;
}

@media (max-width: 1080px) {
  .status-grid,
  .config-grid {
    grid-template-columns: 1fr;
  }

  .config-grid > :nth-last-child(-n + 2) {
    grid-column: auto;
  }
}
</style>
