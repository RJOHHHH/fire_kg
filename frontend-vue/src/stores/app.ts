import { defineStore } from 'pinia'
import { ref, onMounted } from 'vue'
import { healthApi, graphApi, configApi } from '@/api/client'
import type { GraphStats, ConfigData } from '@/api/client'

export const useAppStore = defineStore('app', () => {
  const backendOnline = ref(false)
  const graphStats = ref<GraphStats | null>(null)
  const configData = ref<ConfigData | null>(null)
  const sidebarCollapsed = ref(false)

  async function refreshHealth() {
    try {
      const r = await healthApi.check()
      backendOnline.value = r.status === 200
    } catch {
      backendOnline.value = false
    }
  }

  async function refreshStats() {
    try {
      const r = await graphApi.stats()
      graphStats.value = r.data
    } catch { /* ignore */ }
  }

  async function refreshConfig() {
    try {
      const r = await configApi.get()
      configData.value = r.data
    } catch { /* ignore */ }
  }

  async function init() {
    await refreshHealth()
    if (backendOnline.value) {
      await Promise.all([refreshStats(), refreshConfig()])
    }
  }

  return { backendOnline, graphStats, configData, sidebarCollapsed, init, refreshHealth, refreshStats, refreshConfig }
})
