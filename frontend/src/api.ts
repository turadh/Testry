const TOKEN_KEY = 'testry_token'

export type User = {
  id: number
  email: string
  display_name: string
}

export type Project = {
  id: number
  name: string
  slug: string
  description: string
  system_type: string
  base_url: string
  status: string
}

export type Environment = {
  id: number
  project_id: number
  name: string
  base_url: string
  timeout_seconds: number
  default_headers: Record<string, string>
  is_default: boolean
}

export type Variable = {
  id: number
  key: string
  is_secret: boolean
  value: string | null
}

export type Spec = {
  id: number
  project_id: number
  name: string
  source_type: string
  source_url: string | null
  error_message: string
  endpoint_count: number
}

export type ApiParameter = {
  id: number
  location: string
  name: string
  required: boolean
  schema_type: string
  description: string
}

export type Endpoint = {
  id: number
  project_id: number
  name: string
  method: string
  path: string
  description: string
  tags: string[]
  request_body: Record<string, unknown>
  responses: Array<{ status: string; description: string; type: string }>
  enabled: boolean
  parameters: ApiParameter[]
}

export type DebugResult = {
  url: string
  status_code: number | null
  elapsed_ms: number
  body: string
  error: string | null
}

export type CaseItem = {
  id: number
  code: string
  title: string
  test_type: string
  method: string
  path: string
  request: Record<string, unknown>
  expected_status: number
  steps: string
  assertion: string
  priority: string
  created_by: string
  basis: string
  status: string
}

export type Point = {
  id: number
  source: string
  category: string
  title: string
  detail: string
  confirmed: boolean
}

export type AiConfig = {
  base_url: string
  model_name: string
  timeout_seconds: number
  max_tokens: number
  temperature: number
  has_key: boolean
}

export type ScriptItem = {
  id: number
  project_id?: number
  name: string
  source?: string
  status: string
  version: number
  case_ids?: number[]
  updated_at: string
}

export type RunResult = {
  id: number
  case_code: string
  title: string
  status: string
  request_text: string
  response_text: string
  error_text: string
  duration_ms: number
}

export type TestRun = {
  id: number
  environment_id: number
  environment_name: string
  script_id: number
  script_name: string
  status: string
  log: string
  passed_count: number
  failed_count: number
  error_count: number
  skipped_count: number
  results: RunResult[]
}

export type Analysis = {
  id: number
  result_id: number
  facts: string[]
  inferences: string[]
  confirmations: string[]
  source: string
}

export type DefectDraft = {
  title: string
  description: string
  steps: string
  endpoint_path: string
  case_code: string
  request_text: string
  actual_result: string
  expected_result: string
  error_log: string
  similar: Array<{ code: string; title: string; status: string }>
}

export type DefectItem = {
  id: number
  code: string
  title: string
  endpoint_path: string
  case_code: string
  description: string
  steps: string
  request_text: string
  actual_result: string
  expected_result: string
  error_log: string
  severity: string
  priority: string
  creator_name: string
  assignee: string
  status: string
}

export type ReportItem = {
  id: number
  run_id: number
  title: string
  environment_name: string
  created_by: string
  created_at: string
  snapshot?: {
    total: number
    passed: number
    failed: number
    errors: number
    skipped: number
    pass_rate: number
    endpoint_hit: number
    endpoint_total: number
    open_defects: number
    failures: Array<{ code: string; title: string; response: string; error: string }>
    analyses: Array<{ code: string; facts: string[]; inferences: string[]; confirmations: string[] }>
  }
  html?: string
}

export type Summary = {
  project_count: number
  environment_count: number
  endpoint_count: number
  case_count: number
  automated_case_count: number
  run_count: number
  passed_count: number
  failed_count: number
  open_defect_count: number
}

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token)
}

export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY)
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers)
  if (options.body && !(options.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json')
  }
  const token = getToken()
  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  }
  const response = await fetch(`/api${path}`, { ...options, headers })
  if (response.status === 204) {
    return undefined as T
  }
  const body = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(readError(body))
  }
  return body as T
}

function readError(body: { detail?: unknown }): string {
  const detail = body.detail
  if (typeof detail === 'string') {
    return detail
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string }
    return first.msg || '输入不正确'
  }
  return '请求失败'
}
