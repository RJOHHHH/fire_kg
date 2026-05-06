import { createRouter, createWebHistory } from 'vue-router'
import NProgress from 'nprogress'
import 'nprogress/nprogress.css'

NProgress.configure({ showSpinner: false, speed: 300, minimum: 0.2 })

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/',
      component: () => import('@/layouts/MainLayout.vue'),
      redirect: '/dashboard',
      children: [
        {
          path: 'dashboard', name: 'Dashboard',
          component: () => import('@/views/Dashboard.vue'),
          meta: { title: '工作台' },
        },
        {
          path: 'documents', name: 'Documents',
          component: () => import('@/views/Documents.vue'),
          meta: { title: '文档入库' },
        },
        {
          path: 'search', name: 'SearchDebug',
          component: () => import('@/views/SearchDebug.vue'),
          meta: { title: '检索调试对比' },
        },
        {
          path: 'qa', name: 'QAChat',
          component: () => import('@/views/QAChat.vue'),
          meta: { title: '智能问答' },
        },
        {
          path: 'planning', name: 'GoalPlanning',
          component: () => import('@/views/Planning.vue'),
          meta: { title: '目标规划' },
        },
        {
          path: 'transcripts', name: 'TranscriptCompare',
          component: () => import('@/views/TranscriptCompare.vue'),
          meta: { title: '笔录对比' },
        },
        {
          path: 'evaluation', name: 'RAGEvaluation',
          component: () => import('@/views/Evaluation.vue'),
          meta: { title: '质量评测' },
        },
        {
          path: 'graph', name: 'KnowledgeGraph',
          component: () => import('@/views/KnowledgeGraph.vue'),
          meta: { title: '知识图谱' },
        },
        {
          path: 'review', name: 'GraphReview',
          component: () => import('@/views/GraphReview.vue'),
          meta: { title: '图谱审核' },
        },
        {
          path: 'settings', name: 'Settings',
          component: () => import('@/views/Settings.vue'),
          meta: { title: '系统配置' },
        },
        {
          path: ':pathMatch(.*)*', name: 'NotFound',
          component: () => import('@/views/NotFound.vue'),
          meta: { title: '页面不存在' },
        },
      ],
    },
  ],
})

router.beforeEach((_to, _from, next) => {
  NProgress.start()
  next()
})

router.afterEach(() => {
  NProgress.done()
})

export default router
