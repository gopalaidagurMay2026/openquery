const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

export async function apiRequest<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const url = `${API_URL}${endpoint}`;

  const response = await fetch(url, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...options.headers,
    },
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Request failed' }));
    throw new Error(error.detail || error.message || `HTTP error! status: ${response.status}`);
  }

  return response.json();
}

export interface QueryRequest {
  query: string;
  provider?: string;
  synthesis?: boolean;
  conversation_id?: string;
  workspace?: string;
}

export interface QueryResponse {
  id: string;
  response: string;
  provider: string;
  model: string;
  cost: number;
  latency: number;
  tokens_used: number;
  quality_score?: number | null;
  cached?: boolean;
  user_id?: string | null;
  synthesis_used?: boolean;
  synthesis_confidence?: number | null;
  providers_used?: string[] | null;
  optimized?: boolean;
  complexity_tier?: string;
  failover_used?: boolean;
  conversation_id?: string;
  workspace?: string;
  cached_memory?: boolean;
  memory_context_used?: boolean;
  intercepted_script?: string | null;
}

export interface AgentStep {
  step_num: number;
  thought: string;
  tool_name: string;
  arguments: Record<string, unknown>;
  output_preview: string;
  success: boolean;
  duration_ms: number;
}

export interface AgentRunResponse {
  answer: string;
  steps: AgentStep[];
  files_modified: string[];
  provider: string;
  model: string;
  complexity_tier: string;
  failover_used: boolean;
  latency_ms: number;
  cost: number;
  tokens_used: number;
}

export type KeyStatusValue =
  | 'ACTIVE_FREE'
  | 'RATE_LIMITED_TEMP'
  | 'EXPIRED_OR_PAID_ONLY'
  | 'INVALID_KEY'
  | 'UNCONFIGURED';

export interface QuotaSummary {
  tokens_left?: number | null;
  tokens_limit?: number | null;
  requests_left?: number | null;
  requests_limit?: number | null;
  percent_left: number;
  reset_at?: string;
  source: 'live_header' | 'api_balance' | 'estimated_daily' | 'unlimited' | 'quarantined' | string;
  display_text: string;
}

export interface ProviderKeyReport {
  provider: string;
  display_name: string;
  env_var: string;
  masked_key: string;
  status: KeyStatusValue;
  http_code?: number | null;
  model?: string;
  latency_ms?: number;
  error?: string;
  last_checked?: string | null;
  disabled_by_spend_lock: boolean;
  signup_url: string;
  billing_unsubscribe_url: string;
  auth_type?: string;
  project_id?: string;
  quota_summary?: QuotaSummary;
}

export interface KeysStatusResponse {
  spend_lock_enabled: boolean;
  last_full_probe?: string | null;
  summary: {
    active_free: number;
    rate_limited_temp: number;
    expired_or_paid_only: number;
    invalid_key: number;
    unconfigured: number;
    total: number;
  };
  providers: ProviderKeyReport[];
}

export interface ConversationMessage {
  role: 'user' | 'assistant';
  content: string;
  provider?: string;
  model?: string;
}

export interface Conversation {
  id: string;
  title: string;
  messages: ConversationMessage[];
  total_messages: number;
  summary?: string;
}

export async function submitQuery(
  query: string,
  conversationId?: string,
  synthesis = false,
  workspace = 'general'
): Promise<QueryResponse> {
  return apiRequest<QueryResponse>('/api/query', {
    method: 'POST',
    body: JSON.stringify({ query, conversation_id: conversationId, synthesis, workspace }),
  });
}

export async function runWorkspaceAgent(params: {
  prompt: string;
  workspace_dir: string;
  auto_approve_safe?: boolean;
  max_steps?: number;
}): Promise<AgentRunResponse> {
  return apiRequest<AgentRunResponse>('/api/agent/run', {
    method: 'POST',
    body: JSON.stringify({
      auto_approve_safe: true,
      max_steps: 120,
      ...params,
    }),
  });
}

export async function getKeysStatus(): Promise<KeysStatusResponse> {
  return apiRequest<KeysStatusResponse>('/api/keys/status');
}

export async function probeAllKeys(provider?: string): Promise<KeysStatusResponse> {
  return apiRequest<KeysStatusResponse>('/api/keys/probe', {
    method: 'POST',
    body: JSON.stringify(provider ? { provider } : {}),
  });
}

export async function updateProviderKey(
  provider: string,
  api_key: string
): Promise<{ updated: string; report: ProviderKeyReport; status: KeysStatusResponse }> {
  return apiRequest('/api/keys/update', {
    method: 'POST',
    body: JSON.stringify({ provider, api_key }),
  });
}

export async function listConversations(): Promise<{ conversations: Conversation[]; total: number }> {
  return apiRequest('/api/conversations');
}

export async function createConversation(title?: string): Promise<Conversation> {
  return apiRequest<Conversation>('/api/conversations', {
    method: 'POST',
    body: JSON.stringify({ title }),
  });
}

export async function getConversation(id: string): Promise<Conversation> {
  return apiRequest<Conversation>(`/api/conversations/${id}`);
}

export type JobStatusValue =
  | 'RUNNING'
  | 'PROGRESSING'
  | 'STALLED'
  | 'COMPLETED'
  | 'FAILED'
  | 'STOPPED';

export interface JobRecord {
  job_id: string;
  name: string;
  kind: string;
  status: JobStatusValue;
  started_at: string;
  last_heartbeat_at: string;
  last_checked_at?: string | null;
  last_progress_note: string;
  progress_counter: number;
  log_path?: string;
  last_log_bytes?: number;
  health_url?: string;
  pid?: number | null;
  stall_threshold_seconds: number;
  stall_reason: string;
  cancellable: boolean;
  elapsed_seconds: number;
  elapsed_human: string;
  idle_seconds: number;
  idle_human: string;
}

export interface JobsStatusResponse {
  check_interval_seconds: number;
  last_check_at?: string | null;
  summary: {
    running: number;
    progressing: number;
    stalled: number;
    completed: number;
    failed: number;
    stopped: number;
    total: number;
  };
  jobs: JobRecord[];
  check_history: Array<{
    checked_at: string;
    summary: Record<string, number>;
    stalled_jobs: string[];
  }>;
}

export async function getJobsStatus(): Promise<JobsStatusResponse> {
  return apiRequest<JobsStatusResponse>('/api/jobs/status');
}

export async function checkAllJobs(): Promise<JobsStatusResponse> {
  return apiRequest<JobsStatusResponse>('/api/jobs/check', { method: 'POST' });
}

export async function cancelJob(jobId: string): Promise<{ cancelled: string; status: JobsStatusResponse }> {
  return apiRequest(`/api/jobs/${encodeURIComponent(jobId)}/cancel`, { method: 'POST' });
}

export interface MemoryItem {
  id: number;
  workspace: string;
  raw_query: string;
  summary_3_bullets: string;
  model_used: string;
  status: string;
  summarized_by_local: number;
  updated_at: string;
}

export interface NotificationItem {
  id: number;
  category: string;
  severity: string;
  title: string;
  message: string;
  action_url: string;
  provider: string;
  read: boolean;
  created_at: string;
}

export interface AutoScriptItem {
  id: number;
  workspace: string;
  pattern_signature: string;
  script_name: string;
  script_path: string;
  description: string;
  approved: boolean;
  pinned: boolean;
  execution_count: number;
  byte_size: number;
  self_test_status: string;
}

export interface StorageStats {
  doc_cache_bytes: number;
  auto_scripts_bytes: number;
  total_bytes: number;
  total_mb: number;
  disk_cap_gb: number;
  disk_cap_bytes: number;
  usage_pct: number;
}

export interface StudioSettings {
  disk_cap_gb: number;
  auto_approve_scripts: boolean;
  tokens_saved_total: number;
}

export async function getRecentMemory(workspace?: string): Promise<{ settings: StudioSettings; items: MemoryItem[] }> {
  const qs = workspace ? `?workspace=${encodeURIComponent(workspace)}` : '';
  return apiRequest(`/api/memory/recent${qs}`);
}

export async function searchMemory(q: string, workspace?: string): Promise<{ items: MemoryItem[] }> {
  const qs = `?q=${encodeURIComponent(q)}${workspace ? `&workspace=${encodeURIComponent(workspace)}` : ''}`;
  return apiRequest(`/api/memory/search${qs}`);
}

export async function triggerMemorySummarize(): Promise<{ summarized: number; checked: number }> {
  return apiRequest('/api/memory/summarize', { method: 'POST' });
}

export async function getNotifications(): Promise<{ unread_count: number; items: NotificationItem[] }> {
  return apiRequest('/api/notifications');
}

export async function markNotificationsRead(notificationId?: number): Promise<{ unread_count: number; items: NotificationItem[] }> {
  return apiRequest('/api/notifications/read', {
    method: 'POST',
    body: JSON.stringify(notificationId ? { notification_id: notificationId } : {}),
  });
}

export async function getScriptsAndStorage(): Promise<{
  settings: StudioSettings;
  storage: StorageStats;
  scripts: AutoScriptItem[];
}> {
  return apiRequest('/api/scripts');
}

export async function toggleAutoScript(id: number, flags: { approved?: boolean; pinned?: boolean }) {
  return apiRequest<{ script: AutoScriptItem }>(`/api/scripts/${id}/toggle`, {
    method: 'POST',
    body: JSON.stringify(flags),
  });
}

export async function updateStudioSettings(settings: { disk_cap_gb?: number; auto_approve_scripts?: boolean }) {
  return apiRequest<{ settings: StudioSettings; storage: StorageStats }>('/api/studio/settings', {
    method: 'POST',
    body: JSON.stringify(settings),
  });
}

export async function runStorageCleanup(force = true) {
  return apiRequest<{ cleaned: boolean; freed_bytes: number; removed: string[]; stats: StorageStats }>(
    `/api/storage/cleanup?force=${force}`,
    { method: 'POST' }
  );
}

export async function convertDocToMd(input_path: string, workspace = 'general') {
  return apiRequest<{ source_path: string; md_path: string; sha256: string; cache_hit: boolean; byte_size: number; preview: string }>(
    '/api/tools/doc-to-md',
    { method: 'POST', body: JSON.stringify({ input_path, workspace }) }
  );
}

export async function exportMarkdownFile(input_md: string, format: 'pdf' | 'docx' | 'html') {
  return apiRequest<{ source_md: string; output_path: string; format: string; byte_size: number }>(
    '/api/tools/md-export',
    { method: 'POST', body: JSON.stringify({ input_md, format }) }
  );
}

export async function runRepoDigest(path: string) {
  return apiRequest<{ digest: string }>('/api/tools/repo-digest', {
    method: 'POST',
    body: JSON.stringify({ path }),
  });
}

export async function getDiscoveredModels(): Promise<{ models: Array<{ provider: string; model_id: string; name: string; context_length: number; is_validated: boolean }> }> {
  return apiRequest('/api/discovery/models');
}

export async function runDiscoveryRadar(): Promise<{ total_free_models: number; newly_detected: string[] }> {
  return apiRequest('/api/discovery/radar', { method: 'POST' });
}

export async function submitFeedback(queryId: string, rating: 1 | -1): Promise<void> {
  return apiRequest<void>('/api/feedback', {
    method: 'POST',
    body: JSON.stringify({ query_id: queryId, rating }),
  });
}
