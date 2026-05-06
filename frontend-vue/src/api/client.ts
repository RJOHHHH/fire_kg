import axios from 'axios'

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE || '/api/v1',
  timeout: 120000
})

api.interceptors.request.use(config => {
  const token = import.meta.env.VITE_API_TOKEN?.trim()
  if (token) {
    config.headers = config.headers || {}
    ;(config.headers as any)['X-API-Key'] = token
  }
  return config
})

api.interceptors.response.use(
  res => res,
  err => {
    const msg = err.response?.data?.detail || err.message || '请求失败'
    console.error(`[API Error] ${msg}`)
    return Promise.reject(err)
  }
)

export interface DocItem {
  doc_id: string
  filename: string
  original_filename: string
  file_type: string
  file_size: number
  status: string
  progress: number
  current_step: string
  error_message?: string
  warning?: string
  chunk_count: number
  entity_count: number
  relation_count: number
  uploaded_at: string
  processed_at?: string
  metadata?: Record<string, any>
}

export interface TaskLogItem {
  level: string
  message: string
  created_at?: string
  timestamp?: string
}

export interface DocStatus extends DocItem {
  latest_task?: {
    task_id: string
    status: string
    progress: number
    logs: TaskLogItem[]
  } | null
}

export interface ChunkItem {
  chunk_id?: string
  chunk_index: number
  text: string
  page_num?: number
  section_title?: string
  token_count: number
  metadata: Record<string, any>
}

export interface ParsePreview {
  doc_id: string
  filename: string
  source: string
  manual: boolean
  text: string
  char_count: number
  metadata: Record<string, any>
  warnings: string[]
  updated_at?: string
  chunk_count: number
  chunks_preview: ChunkItem[]
}

export interface ParseCorrectionPayload {
  text: string
  note?: string
  reprocess?: boolean
}

export type IngestProfile = 'standard' | 'book'

export interface ProcessDocumentPayload {
  ingest_profile?: IngestProfile
  build_graph?: boolean
}

export interface SourceItem {
  citation_id: number
  doc_id: string
  filename: string
  chunk_text: string
  chunk_index: number
  page_num?: number
  score: number
  source_type: string
  query_variant: string
}

export interface AnswerResult {
  answer: string
  sources: SourceItem[]
  entities: string[]
  model: string
  trace_id?: string
  rewritten_queries?: string[]
  plan?: GoalPlan | null
}

export interface PlanStep {
  id: string
  title: string
  purpose: string
  inputs: string[]
  outputs: string[]
  decision_gate: string
}

export interface EvidenceCheck {
  category: string
  items: string[]
  why: string
  status: string
}

export interface GoalPlan {
  route: string
  task_type: string
  objective: string
  summary: string
  priority_sources: string[]
  search_queries: string[]
  steps: PlanStep[]
  evidence_checks: EvidenceCheck[]
  clarifying_questions: string[]
  stop_conditions: string[]
  assumptions: string[]
  confidence: number
}

export interface PlannerResponse extends GoalPlan {
  trace_id: string
}

export interface QAHistoryItem extends AnswerResult {
  id: string
  question: string
  use_graph: boolean
  top_k: number
  created_at: string
}

export interface TranscriptCreatePayload {
  title: string
  person_name: string
  role: string
  transcript_time: string
  case_id: string
  text: string
}

export interface TranscriptItem extends TranscriptCreatePayload {
  id: string
  statement_count: number
  created_at: string
}

export interface TranscriptStatement {
  id: string
  transcript_id: string
  sequence: number
  speaker: string
  statement_type: string
  time_text: string
  normalized_time?: number | null
  location: string
  subject: string
  action: string
  object: string
  polarity: string
  certainty: string
  evidence_text: string
}

export interface TranscriptConflict {
  id: string
  conflict_type: string
  severity: string
  statement_a: TranscriptStatement
  statement_b: TranscriptStatement
  explanation: string
  follow_up_questions: string[]
}

export interface TranscriptTimelineItem {
  transcript_id: string
  speaker: string
  time_text: string
  normalized_time?: number | null
  action: string
  object: string
  location: string
  evidence_text: string
}

export interface TranscriptMatrixRow {
  speaker: string
  transcript_id: string
  actions: Record<string, number>
  risky_objects: string[]
}

export interface TranscriptCompareResponse {
  transcript_ids: string[]
  statement_count: number
  conflict_count: number
  conflicts: TranscriptConflict[]
  timeline: TranscriptTimelineItem[]
  matrix: TranscriptMatrixRow[]
  report_markdown: string
}

export interface SearchResultItem {
  id: string
  text: string
  score: number
  source: string
  metadata: Record<string, any>
}

export interface SearchResponse {
  results: SearchResultItem[]
  total: number
  trace_id?: string
  rewritten_queries?: string[]
}

export type SearchMode = 'hybrid' | 'vector' | 'graph'

export interface SearchOptions {
  useRewrite?: boolean
  useRerank?: boolean
}

export interface GraphStats {
  node_count: number
  relationship_count: number
  labels: { label: string; count: number }[]
  quality_levels?: { level: string; count: number }[]
  review_statuses?: { status: string; count: number }[]
}

export interface GraphQualityOverview {
  entity_total: number
  relation_total: number
  pending_total: number
  low_quality_total: number
  quality_levels: { level: string; count: number }[]
  review_statuses: { status: string; count: number }[]
  issue_counts: { issue: string; count: number }[]
}

export interface SubGraphData {
  nodes: { id: string; label: string; name: string; type: string; properties: Record<string, any> }[]
  edges: { from: string; to: string; label: string; properties: Record<string, any> }[]
}

export interface ReviewItem {
  id: string
  item_type: 'entity' | 'relation'
  label?: string
  relation?: string
  properties: Record<string, any>
  from?: { id: string; name: string; label: string }
  to?: { id: string; name: string; label: string }
}

export interface EntityEditPayload {
  name: string
  type: string
  description: string
  evidence_text: string
  source_chunk_id: string
  page_num?: number | null
  confidence: number
}

export interface RelationEditPayload {
  from_entity: string
  to_entity: string
  relation: string
  description: string
  evidence_text: string
  source_chunk_id: string
  page_num?: number | null
  confidence: number
}

export interface EntityMergePayload {
  source_id: string
  target_id: string
  name?: string
  type?: string
  description?: string
  evidence_text?: string
}

export interface ConfigData {
  llm: { provider: string; base_url: string; model: string; embedding_model: string }
  neo4j: { uri: string }
  chroma: { host: string; port: number; persist_dir: string }
  chunking: { chunk_size: number; overlap: number }
  server: { port: number; debug: boolean }
  rag: {
    query_rewrite_enabled: boolean
    query_rewrite_max_queries: number
    rerank_enabled: boolean
    rerank_model: string
    rerank_top_n: number
    trace_enabled: boolean
  }
  security: { auth_enabled: boolean; max_upload_size_mb: number; warnings: string[] }
}

export interface EvalCaseItem {
  id: string
  question: string
  expected_terms: string[]
  expected_doc_ids: string[]
  expected_answer_terms: string[]
  category: string
  enabled: boolean
}

export interface EvalRunRequest {
  mode: 'retrieval' | 'qa'
  case_ids?: string[]
  cases?: EvalCaseItem[]
  top_k: number
  use_graph: boolean
  use_rewrite: boolean
  use_rerank: boolean
}

export interface EvalRunResponse {
  mode: string
  summary: Record<string, number>
  details: any[]
}

export const docApi = {
  upload: (file: File, force = false) => {
    const fd = new FormData()
    fd.append('file', file)
    fd.append('force', String(force))
    return api.post('/documents/upload', fd, { timeout: 120000 })
  },
  list: (page = 1, size = 20) => api.get('/documents', { params: { page, size } }),
  getStatus: (docId: string) => api.get(`/documents/${docId}/status`),
  getParsePreview: (docId: string, force = false) =>
    api.get(`/documents/${docId}/parse-preview`, { params: { force } }),
  saveParseCorrection: (docId: string, payload: ParseCorrectionPayload) =>
    api.post(`/documents/${docId}/parse-correction`, payload),
  getChunks: (docId: string) => api.get(`/documents/${docId}/chunks`),
  process: (docId: string, payload: ProcessDocumentPayload = {}) =>
    api.post(`/documents/${docId}/process`, payload),
  reprocess: (docId: string, payload: ProcessDocumentPayload = {}) =>
    api.post(`/documents/${docId}/reprocess`, payload),
  delete: (docId: string) => api.delete(`/documents/${docId}`),
}

export const qaApi = {
  ask: (question: string, useGraph = true, topK = 5, caseFacts = '') =>
    api.post<AnswerResult>('/qa/ask', {
      question,
      case_facts: caseFacts,
      use_graph: useGraph,
      top_k: topK,
    }),
  history: (limit = 50) => api.get<{ items: QAHistoryItem[]; total: number }>('/qa/history', { params: { limit } }),
  getHistory: (recordId: string) => api.get<QAHistoryItem>(`/qa/history/${encodeURIComponent(recordId)}`),
  exportHistory: (recordId: string) =>
    api.get<string>(`/qa/history/${encodeURIComponent(recordId)}/export`, { responseType: 'text' }),
  deleteHistory: (recordId: string) => api.delete(`/qa/history/${encodeURIComponent(recordId)}`),
}

export const agentApi = {
  plan: (question: string, caseFacts = '') =>
    api.post<PlannerResponse>('/agent/plan', { question, case_facts: caseFacts }),
}

export const transcriptApi = {
  create: (payload: TranscriptCreatePayload) => api.post<TranscriptItem>('/transcripts', payload),
  list: (limit = 100) => api.get<{ items: TranscriptItem[]; total: number }>('/transcripts', { params: { limit } }),
  statements: (transcriptId: string) =>
    api.get<{ items: TranscriptStatement[]; total: number }>(`/transcripts/${encodeURIComponent(transcriptId)}/statements`),
  compare: (transcriptIds: string[]) =>
    api.post<TranscriptCompareResponse>('/transcripts/compare', { transcript_ids: transcriptIds }),
  delete: (transcriptId: string) => api.delete(`/transcripts/${encodeURIComponent(transcriptId)}`),
}

export const searchApi = {
  search: (query: string, mode: SearchMode = 'hybrid', topK = 10, options: SearchOptions = {}) =>
    api.post<SearchResponse>('/search', {
      query,
      mode,
      top_k: topK,
      use_rewrite: options.useRewrite ?? true,
      use_rerank: options.useRerank ?? true,
    })
}

export const graphApi = {
  stats: () => api.get('/kg/stats'),
  quality: () => api.get<GraphQualityOverview>('/kg/quality'),
  subgraph: (query: string, hops = 2) =>
    api.get('/kg/subgraph', { params: { query, hops } }),
  searchEntities: (keyword: string, entityType?: string) =>
    api.get('/kg/entities', { params: { keyword, type: entityType } }),
  reviewItems: (itemType: 'entity' | 'relation', status?: string, limit = 100, qualityLevel?: string) =>
    api.get('/kg/review', {
      params: {
        item_type: itemType,
        status: status || undefined,
        quality_level: qualityLevel || undefined,
        limit,
      },
    }),
  updateReview: (itemType: 'entity' | 'relation', itemId: string, status: string, note = '') =>
    api.patch(`/kg/review/${itemType}/${encodeURIComponent(itemId)}`, { status, note }),
  editEntity: (itemId: string, payload: EntityEditPayload) =>
    api.patch(`/kg/review/entity/${encodeURIComponent(itemId)}/edit`, payload),
  editRelation: (itemId: string, payload: RelationEditPayload) =>
    api.patch(`/kg/review/relation/${encodeURIComponent(itemId)}/edit`, payload),
  mergeEntity: (payload: EntityMergePayload) =>
    api.post('/kg/review/entity/merge', payload),
}

export const evalApi = {
  cases: () => api.get<{ items: EvalCaseItem[]; total: number }>('/evaluation/cases'),
  saveCase: (payload: EvalCaseItem) => api.post('/evaluation/cases', payload),
  deleteCase: (caseId: string) => api.delete(`/evaluation/cases/${encodeURIComponent(caseId)}`),
  importCases: (text: string, overwrite = true) => api.post('/evaluation/cases/import', { text, overwrite }),
  exportCases: () => api.get<string>('/evaluation/cases/export', { responseType: 'text' }),
  run: (payload: EvalRunRequest) => api.post<EvalRunResponse>('/evaluation/run', payload, { timeout: 240000 }),
}

export const configApi = {
  get: () => api.get('/config'),
}

export const healthApi = {
  check: () => api.get('/health', { timeout: 5000 }),
}

export default api
