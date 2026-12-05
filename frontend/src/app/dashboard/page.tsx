'use client';

import { useState, useEffect, useRef, useCallback } from 'react';
import {
  Send,
  Loader2,
  Zap,
  ShieldCheck,
  AlertTriangle,
  MessageSquare,
  Terminal,
  KeyRound,
  RefreshCw,
  ExternalLink,
  Plus,
  Trash2,
  CheckCircle2,
  XCircle,
  Clock,
  FolderCode,
  Sparkles,
  FileEdit,
  Bell,
  Database,
  Wrench,
  HardDrive,
  Pin,
  Radar,
  Activity,
  FileText,
  X,
  BookOpen,
  Copy,
  Check,
} from 'lucide-react';
import { HelpTooltip } from '@/components/HelpTooltip';
import { UsageGuideModal } from '@/components/UsageGuideModal';
import {
  submitQuery,
  runWorkspaceAgent,
  getKeysStatus,
  probeAllKeys,
  updateProviderKey,
  getJobsStatus,
  checkAllJobs,
  cancelJob,
  getRecentMemory,
  searchMemory,
  triggerMemorySummarize,
  getNotifications,
  markNotificationsRead,
  getScriptsAndStorage,
  toggleAutoScript,
  updateStudioSettings,
  runStorageCleanup,
  convertDocToMd,
  exportMarkdownFile,
  runRepoDigest,
  getDiscoveredModels,
  runDiscoveryRadar,
  listConversations,
  createConversation,
  getConversation,
  type AgentRunResponse,
  type AutoScriptItem,
  type Conversation,
  type JobsStatusResponse,
  type JobStatusValue,
  type KeysStatusResponse,
  type KeyStatusValue,
  type MemoryItem,
  type NotificationItem,
  type StorageStats,
  type StudioSettings,
} from '@/lib/api';

type StudioTab = 'ask' | 'agent' | 'scripts' | 'keys';

interface ChatItem {
  id?: string;
  role: 'user' | 'assistant';
  content: string;
  provider?: string;
  model?: string;
  complexity_tier?: string;
  latency?: number;
  cost?: number;
  failover_used?: boolean;
  cached_memory?: boolean;
  memory_context_used?: boolean;
  intercepted_script?: string | null;
}

const STATUS_BADGE_MAP: Record<KeyStatusValue, { label: string; cls: string }> = {
  ACTIVE_FREE: {
    label: 'ACTIVE FREE',
    cls: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40',
  },
  RATE_LIMITED_TEMP: {
    label: 'RATE LIMITED',
    cls: 'bg-amber-500/15 text-amber-300 border-amber-500/40',
  },
  EXPIRED_OR_PAID_ONLY: {
    label: 'EXPIRED / PAID',
    cls: 'bg-rose-500/15 text-rose-300 border-rose-500/40',
  },
  INVALID_KEY: {
    label: 'INVALID KEY',
    cls: 'bg-red-500/15 text-red-300 border-red-500/40',
  },
  UNCONFIGURED: {
    label: 'UNCONFIGURED',
    cls: 'bg-slate-700/40 text-slate-400 border-slate-600/40',
  },
};

const JOB_BADGE_MAP: Record<JobStatusValue, string> = {
  RUNNING: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/40',
  PROGRESSING: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40',
  STALLED: 'bg-rose-500/15 text-rose-300 border-rose-500/40',
  COMPLETED: 'bg-slate-700/40 text-slate-300 border-slate-600/40',
  FAILED: 'bg-red-500/15 text-red-300 border-red-500/40',
  STOPPED: 'bg-amber-500/15 text-amber-300 border-amber-500/40',
};

type AutomationTemplateId = 'log' | 'batch' | 'cron' | 'openai';

const AUTOMATION_TEMPLATES: Record<
  AutomationTemplateId,
  {
    label: string;
    description: string;
    buildSnippets: (ws: string) => { python: string; cli: string; curl: string };
  }
> = {
  log: {
    label: 'Log / File Analyzer',
    description: 'Pipe build failures, RTL logs, or files into OpenQuery for fast root-cause triage.',
    buildSnippets: (ws) => ({
      python: `from openquery import OpenQueryClient\n\nclient = OpenQueryClient(workspace="${ws}")\nwith open("app.log") as f:\n    report = client.text(f"Diagnose root cause:\\n{f.read()[:6000]}", complexity="COMPLEX")\nprint(report)`,
      cli: `cat app.log | oq --workspace ${ws} --complexity COMPLEX "Summarize root cause errors"\n# Or directly from file:\noq --file app.log --workspace ${ws} --json "Find failing assertions"`,
      curl: `curl -s http://localhost:8000/v1/chat/completions \\\n  -H "Content-Type: application/json" \\\n  -H "Authorization: Bearer local" \\\n  -d '{"model":"openquery-complex","workspace":"${ws}","messages":[{"role":"user","content":"Analyze this crash log and suggest a fix"}]}'`,
    }),
  },
  batch: {
    label: 'Batch CSV / Text Processor',
    description: 'Loop over tickets, test cases, or CSV rows using automatic retries & SQLite memory cache.',
    buildSnippets: (ws) => ({
      python: `from openquery import OpenQueryClient\n\nclient = OpenQueryClient(workspace="${ws}")\nitems = ["Classify: timeout on reset", "Classify: lint warning unused wire"]\nresults = client.batch(items, complexity="SIMPLE")\nfor r in results:\n    print(r["provider"], "->", r["response"])`,
      cli: `for row in "case A" "case B"; do\n  oq --workspace ${ws} --complexity SIMPLE "Classify item: $row"\ndone`,
      curl: `curl -s http://localhost:8000/v1/chat/completions \\\n  -H "Content-Type: application/json" \\\n  -d '{"model":"openquery-fast","workspace":"${ws}","messages":[{"role":"user","content":"Classify severity as P0/P1/P2"}]}'`,
    }),
  },
  cron: {
    label: 'Scheduled Cron Summarizer',
    description: 'Daily zero-cost status digest script suitable for systemd timers or crontab.',
    buildSnippets: (ws) => ({
      python: `from openquery import OpenQueryClient\n\nclient = OpenQueryClient(workspace="${ws}")\ndigest = client.ask("Summarize today's failing tests in 5 bullets", complexity="SIMPLE")\nprint(f"[{digest['provider']}/{digest['model']}] {digest['response']}")`,
      cli: `# Crontab example (0 8 * * *):\ntail -n 200 /var/log/syslog | oq --workspace ${ws} --complexity SIMPLE "Daily health summary" > ~/daily_digest.txt`,
      curl: `curl -s http://localhost:8000/api/query \\\n  -H "Content-Type: application/json" \\\n  -d '{"query":"Daily system health checklist","workspace":"${ws}","complexity":"SIMPLE"}'`,
    }),
  },
  openai: {
    label: 'OpenAI SDK Drop-in',
    description: 'Point existing openai Python SDK, LangChain, or CrewAI agents to localhost:8000/v1.',
    buildSnippets: (ws) => ({
      python: `from openai import OpenAI\n\nclient = OpenAI(base_url="http://localhost:8000/v1", api_key="openquery-local")\nresp = client.chat.completions.create(\n    model="openquery-auto",  # or openquery-complex / openquery-fast\n    messages=[{"role": "user", "content": "Refactor parser for O(1) lookup"}],\n)\nprint(resp.choices[0].message.content)`,
      cli: `export OPENAI_BASE_URL="http://localhost:8000/v1"\nexport OPENAI_API_KEY="openquery-local"\noq --workspace ${ws} "Verify environment routing"`,
      curl: `curl -s http://localhost:8000/v1/models | python3 -m json.tool`,
    }),
  },
};

export default function OpenQueryStudioPage() {
  const [activeTab, setActiveTab] = useState<StudioTab>('ask');

  // Persistent bar & notifications
  const [keysStatus, setKeysStatus] = useState<KeysStatusResponse | null>(null);
  const [jobsStatus, setJobsStatus] = useState<JobsStatusResponse | null>(null);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [bellOpen, setBellOpen] = useState(false);
  const [studioSettings, setStudioSettings] = useState<StudioSettings>({
    disk_cap_gb: 50,
    auto_approve_scripts: true,
    tokens_saved_total: 0,
  });

  // Tab 1: Ask & Memory
  const [workspace, setWorkspace] = useState('esun');
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | undefined>();
  const [messages, setMessages] = useState<ChatItem[]>([]);
  const [chatInput, setChatInput] = useState('');
  const [useSynthesis, setUseSynthesis] = useState(false);
  const [chatLoading, setChatLoading] = useState(false);
  const [memoryItems, setMemoryItems] = useState<MemoryItem[]>([]);
  const [memorySearchQuery, setMemorySearchQuery] = useState('');
  const [summarizing, setSummarizing] = useState(false);
  const chatBottomRef = useRef<HTMLDivElement>(null);

  // Tab 2: Code Agent
  const [workspaceDir, setWorkspaceDir] = useState('.');
  const [agentPrompt, setAgentPrompt] = useState('');
  const [autoApproveSafe, setAutoApproveSafe] = useState(true);
  const [agentLoading, setAgentLoading] = useState(false);
  const [agentResult, setAgentResult] = useState<AgentRunResponse | null>(null);
  const [agentError, setAgentError] = useState<string | null>(null);

  // Tab 3: Scripts & Doc Tools
  const [scripts, setScripts] = useState<AutoScriptItem[]>([]);
  const [storageStats, setStorageStats] = useState<StorageStats | null>(null);
  const [docInputPath, setDocInputPath] = useState('');
  const [docConvertResult, setDocConvertResult] = useState<string | null>(null);
  const [mdExportPath, setMdExportPath] = useState('');
  const [mdExportFmt, setMdExportFmt] = useState<'pdf' | 'docx' | 'html'>('html');
  const [digestPath, setDigestPath] = useState('.');
  const [digestOutput, setDigestOutput] = useState<string | null>(null);
  const [toolBusy, setToolBusy] = useState(false);

  // Tab 4: Keys, New Models & Jobs
  const [probing, setProbing] = useState(false);
  const [keyDrafts, setKeyDrafts] = useState<Record<string, string>>({});
  const [updatingProvider, setUpdatingProvider] = useState<string | null>(null);
  const [discoveredModels, setDiscoveredModels] = useState<
    Array<{ provider: string; model_id: string; name: string; context_length: number; is_validated: boolean }>
  >([]);
  const [radarBusy, setRadarBusy] = useState(false);
  const [checkingJobs, setCheckingJobs] = useState(false);
  const [statusNotice, setStatusNotice] = useState<string | null>(null);

  // Usage Guide & SDK Builder UI
  const [guideOpen, setGuideOpen] = useState(false);
  const [snippetTemplate, setSnippetTemplate] = useState<AutomationTemplateId>('log');
  const [snippetWorkspace, setSnippetWorkspace] = useState('automation');
  const [copiedSnippet, setCopiedSnippet] = useState<string | null>(null);

  const handleCopySnippet = async (key: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedSnippet(key);
      setTimeout(() => setCopiedSnippet((prev) => (prev === key ? null : prev)), 1800);
    } catch {
      setCopiedSnippet(null);
    }
  };

  const loadAllState = useCallback(async () => {
    await Promise.allSettled([
      getKeysStatus().then(setKeysStatus),
      getJobsStatus().then(setJobsStatus),
      getNotifications().then((n) => {
        setNotifications(n.items || []);
        setUnreadCount(n.unread_count || 0);
      }),
      getRecentMemory(workspace).then((m) => {
        setMemoryItems(m.items || []);
        if (m.settings) setStudioSettings(m.settings);
      }),
      getScriptsAndStorage().then((s) => {
        setScripts(s.scripts || []);
        setStorageStats(s.storage);
        if (s.settings) setStudioSettings(s.settings);
      }),
      getDiscoveredModels().then((d) => setDiscoveredModels(d.models || [])),
    ]);
  }, [workspace]);

  useEffect(() => {
    loadAllState();
    listConversations()
      .then((res) => setConversations(res.conversations || []))
      .catch(() => {});
  }, [loadAllState]);

  useEffect(() => {
    chatBottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const [chatHistoryIdx, setChatHistoryIdx] = useState<number | null>(null);
  const [agentHistoryIdx, setAgentHistoryIdx] = useState<number | null>(null);
  const [promptHistory, setPromptHistory] = useState<string[]>([]);

  useEffect(() => {
    try {
      const raw = localStorage.getItem('openquery_prompt_history');
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed)) {
          setPromptHistory(parsed.filter((x): x is string => typeof x === 'string').slice(-50));
        }
      }
    } catch {}
  }, []);

  const pushPromptHistory = useCallback((prompt: string) => {
    const clean = prompt.trim();
    if (!clean) return;
    setPromptHistory((prev) => {
      const next = [...prev.filter((item) => item !== clean), clean].slice(-50);
      try {
        localStorage.setItem('openquery_prompt_history', JSON.stringify(next));
      } catch {}
      return next;
    });
    setChatHistoryIdx(null);
    setAgentHistoryIdx(null);
  }, []);

  const navigatePromptHistory = useCallback(
    (target: 'ask' | 'agent', direction: 'prev' | 'next') => {
      if (promptHistory.length === 0) return;
      const idx = target === 'ask' ? chatHistoryIdx : agentHistoryIdx;
      const setIdx = target === 'ask' ? setChatHistoryIdx : setAgentHistoryIdx;
      const setVal = target === 'ask' ? setChatInput : setAgentPrompt;
      if (direction === 'prev') {
        const nextIdx = idx === null ? promptHistory.length - 1 : Math.max(0, idx - 1);
        setIdx(nextIdx);
        setVal(promptHistory[nextIdx]);
      } else {
        if (idx === null) return;
        const nextIdx = idx + 1;
        if (nextIdx >= promptHistory.length) {
          setIdx(null);
          setVal('');
        } else {
          setIdx(nextIdx);
          setVal(promptHistory[nextIdx]);
        }
      }
    },
    [promptHistory, chatHistoryIdx, agentHistoryIdx]
  );

  const handlePromptHistoryKeyDown = (
    e: React.KeyboardEvent<HTMLTextAreaElement>,
    target: 'ask' | 'agent'
  ) => {
    if (e.altKey && e.key === 'ArrowUp') {
      e.preventDefault();
      navigatePromptHistory(target, 'prev');
    } else if (e.altKey && e.key === 'ArrowDown') {
      e.preventDefault();
      navigatePromptHistory(target, 'next');
    }
  };

  const handleSearchMemory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!memorySearchQuery.trim()) {
      const m = await getRecentMemory(workspace);
      setMemoryItems(m.items || []);
      return;
    }
    const res = await searchMemory(memorySearchQuery.trim(), workspace);
    setMemoryItems(res.items || []);
  };

  const handleSendChat = async (e: React.FormEvent) => {
    e.preventDefault();
    const prompt = chatInput.trim();
    if (!prompt || chatLoading) return;
    pushPromptHistory(prompt);
    setChatInput('');
    setMessages((prev) => [...prev, { role: 'user', content: prompt }]);
    setChatLoading(true);
    try {
      const res = await submitQuery(prompt, activeConvId, useSynthesis, workspace);
      if (res.conversation_id && !activeConvId) setActiveConvId(res.conversation_id);
      setMessages((prev) => [
        ...prev,
        {
          id: res.id,
          role: 'assistant',
          content: res.response,
          provider: res.provider,
          model: res.model,
          complexity_tier: res.complexity_tier,
          latency: res.latency,
          cost: res.cost,
          failover_used: res.failover_used,
          cached_memory: res.cached_memory,
          memory_context_used: res.memory_context_used,
          intercepted_script: res.intercepted_script,
        },
      ]);
      getRecentMemory(workspace).then((m) => {
        setMemoryItems(m.items || []);
        if (m.settings) setStudioSettings(m.settings);
      });
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', content: `Error: ${err instanceof Error ? err.message : 'Query failed'}` },
      ]);
    } finally {
      setChatLoading(false);
    }
  };

  const handleRunAgent = async (e: React.FormEvent) => {
    e.preventDefault();
    const prompt = agentPrompt.trim();
    if (!prompt || agentLoading) return;
    pushPromptHistory(prompt);
    setAgentPrompt('');
    setAgentResult(null);
    setAgentError(null);
    setAgentLoading(true);
    try {
      const res = await runWorkspaceAgent({
        prompt,
        workspace_dir: workspaceDir.trim() || '.',
        auto_approve_safe: autoApproveSafe,
        max_steps: 120,
      });
      setAgentResult(res);
      loadAllState();
    } catch (err) {
      setAgentError(err instanceof Error ? err.message : 'Agent failed');
    } finally {
      setAgentLoading(false);
    }
  };

  const handleConvertDoc = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!docInputPath.trim()) return;
    setToolBusy(true);
    try {
      const r = await convertDocToMd(docInputPath.trim(), workspace);
      setDocConvertResult(
        `${r.cache_hit ? 'CACHE HIT' : 'CONVERTED'} -> ${r.md_path} (${r.byte_size} B, sha256=${r.sha256.slice(0, 12)})\n\n${r.preview}`
      );
      setMdExportPath(r.md_path);
      getScriptsAndStorage().then((s) => setStorageStats(s.storage));
    } catch (err) {
      setDocConvertResult(`Error: ${err instanceof Error ? err.message : 'Convert failed'}`);
    } finally {
      setToolBusy(false);
    }
  };

  const handleExportMd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!mdExportPath.trim()) return;
    setToolBusy(true);
    try {
      const r = await exportMarkdownFile(mdExportPath.trim(), mdExportFmt);
      setDocConvertResult(`Exported ${r.format.toUpperCase()} -> ${r.output_path} (${r.byte_size} B)`);
    } catch (err) {
      setDocConvertResult(`Error: ${err instanceof Error ? err.message : 'Export failed'}`);
    } finally {
      setToolBusy(false);
    }
  };

  const handleDigest = async () => {
    if (!digestPath.trim()) return;
    setToolBusy(true);
    try {
      const r = await runRepoDigest(digestPath.trim());
      setDigestOutput(r.digest);
    } catch (err) {
      setDigestOutput(`Error: ${err instanceof Error ? err.message : 'Digest failed'}`);
    } finally {
      setToolBusy(false);
    }
  };

  const handleProbeAll = async () => {
    setProbing(true);
    try {
      const data = await probeAllKeys();
      setKeysStatus(data);
      const n = await getNotifications();
      setNotifications(n.items || []);
      setUnreadCount(n.unread_count || 0);
    } finally {
      setProbing(false);
    }
  };

  const handleUpdateKey = async (provider: string, value: string) => {
    setUpdatingProvider(provider);
    try {
      const res = await updateProviderKey(provider, value);
      setKeysStatus(res.status);
      setKeyDrafts((prev) => ({ ...prev, [provider]: '' }));
      setStatusNotice(`Updated ${provider} -> ${res.report.status}`);
    } catch (err) {
      setStatusNotice(err instanceof Error ? err.message : 'Key update failed');
    } finally {
      setUpdatingProvider(null);
    }
  };

  const activeProviders = keysStatus?.providers.filter((p) => p.status === 'ACTIVE_FREE') || [];
  const attentionProviders =
    keysStatus?.providers.filter((p) => p.status === 'EXPIRED_OR_PAID_ONLY' || p.status === 'INVALID_KEY') || [];
  const stalledJobs = jobsStatus?.jobs.filter((j) => j.status === 'STALLED') || [];
  const activeJobsCount = (jobsStatus?.summary.running || 0) + (jobsStatus?.summary.progressing || 0);

  return (
    <div className="h-screen max-h-screen bg-slate-950 text-slate-100 flex flex-col overflow-hidden relative">
      {/* Persistent Top Bar */}
      <header className="shrink-0 border-b border-slate-800 bg-slate-900/95 backdrop-blur px-5 py-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="h-9 w-9 rounded-lg bg-gradient-to-br from-emerald-500 to-cyan-500 flex items-center justify-center text-slate-950">
            <Zap className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-base font-semibold tracking-tight text-white">OpenQuery Studio</h1>
            <p className="text-xs text-slate-400">
              SQLite Memory-First Router • Local Scripts &amp; Skill Forge • RTX 5090 Fallback
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <HelpTooltip
            title="Zero-Dollar Spend Lock"
            description="Paid endpoints, billing-enabled routes, and HTTP 402 providers are strictly blocked or quarantined automatically. All queries stay $0.00."
            position="bottom"
          >
            <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/40 bg-emerald-500/10 px-3 py-1 text-emerald-300">
              <ShieldCheck className="h-3.5 w-3.5" />
              Spend Lock: $0.00 ONLY
            </span>
          </HelpTooltip>

          <HelpTooltip
            title="Live Free Providers"
            description="Number of free-tier cloud providers + Vertex ADC + local RTX 5090 Ollama currently verified healthy by the 6-hour Key Watchdog."
            position="bottom"
          >
            <span className="inline-flex items-center gap-1.5 rounded-full border border-cyan-500/40 bg-cyan-500/10 px-3 py-1 text-cyan-300">
              <CheckCircle2 className="h-3.5 w-3.5" />
              {activeProviders.length} Live Free
            </span>
          </HelpTooltip>

          <HelpTooltip
            title="Tokens Saved Counter"
            description="Cumulative tokens saved by SQLite FTS5 memory hits, doc-to-Markdown deduplication, and Skill Forge local scripts."
            position="bottom"
          >
            <span className="inline-flex items-center gap-1.5 rounded-full border border-purple-500/40 bg-purple-500/10 px-3 py-1 text-purple-300">
              <Database className="h-3.5 w-3.5" />
              Saved: {studioSettings.tokens_saved_total.toLocaleString()} tok
            </span>
          </HelpTooltip>

          <HelpTooltip
            title="Background Job Stall Monitor"
            description="Polls active jobs every 5 minutes to distinguish progressing work from stalled processes. Click to inspect jobs in Tab 4."
            position="bottom"
          >
            <button
              onClick={() => setActiveTab('keys')}
              className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 ${
                stalledJobs.length > 0
                  ? 'border-rose-500/50 bg-rose-500/15 text-rose-300'
                  : 'border-slate-700 bg-slate-800 text-slate-200'
              }`}
            >
              <Activity className="h-3.5 w-3.5" />
              Jobs: {activeJobsCount} OK{stalledJobs.length > 0 ? ` (${stalledJobs.length} STALLED)` : ''}
            </button>
          </HelpTooltip>

          <HelpTooltip
            title="OpenQuery Usage Guide"
            description="Open interactive examples for the Python SDK, oq terminal CLI, OpenAI drop-in /v1 endpoint, and Complexity Tier routing."
            position="bottom"
          >
            <button
              onClick={() => setGuideOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/40 bg-cyan-500/10 hover:bg-cyan-500/20 px-2.5 py-1.5 font-medium text-cyan-200 transition"
            >
              <BookOpen className="h-3.5 w-3.5" />
              ? Usage Guide
            </button>
          </HelpTooltip>

          <HelpTooltip
            title="Notifications Drawer"
            description="Alerts from the 6-hour Key Watchdog (expired/401/402 keys with unsubscribe links) and 12-hour New Free Models Radar."
            position="left"
          >
            <button
              onClick={() => setBellOpen((v) => !v)}
              className="relative rounded-lg border border-slate-700 bg-slate-800 hover:bg-slate-700 p-2 text-slate-200"
              aria-label="Notifications"
            >
              <Bell className="h-4 w-4" />
              {unreadCount > 0 && (
                <span className="absolute -top-1 -right-1 rounded-full bg-rose-500 px-1.5 text-[10px] font-bold text-white">
                  {unreadCount}
                </span>
              )}
            </button>
          </HelpTooltip>
        </div>
      </header>

      {/* Notification Bell Drawer */}
      {bellOpen && (
        <div className="absolute right-4 top-16 z-50 w-96 max-w-[95vw] rounded-xl border border-slate-700 bg-slate-900 shadow-2xl p-4 space-y-3">
          <div className="flex items-center justify-between border-b border-slate-800 pb-2">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-300">
              Watchdog &amp; Radar Notifications ({unreadCount} unread)
            </span>
            <div className="flex items-center gap-2">
              <button
                onClick={async () => {
                  const res = await markNotificationsRead();
                  setNotifications(res.items || []);
                  setUnreadCount(res.unread_count || 0);
                }}
                className="text-[11px] text-cyan-400 hover:text-cyan-300"
              >
                Mark all read
              </button>
              <button onClick={() => setBellOpen(false)} className="text-slate-400 hover:text-white">
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>
          <div className="max-h-80 overflow-y-auto space-y-2 text-xs">
            {notifications.length === 0 && (
              <p className="text-slate-500 text-center py-4">No notifications yet.</p>
            )}
            {notifications.map((n) => (
              <div
                key={n.id}
                className={`rounded-lg border p-2.5 space-y-1 ${
                  n.read ? 'border-slate-800 bg-slate-950/50 text-slate-400' : 'border-amber-500/30 bg-amber-950/20 text-slate-200'
                }`}
              >
                <div className="font-semibold flex items-center justify-between gap-2">
                  <span>{n.title}</span>
                  <span className="text-[10px] uppercase text-slate-500">{n.category}</span>
                </div>
                <p className="text-[11px]">{n.message}</p>
                {n.action_url && (
                  <a
                    href={n.action_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-[11px] text-cyan-400 hover:underline"
                  >
                    Open console / unsubscribe <ExternalLink className="h-3 w-3" />
                  </a>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Expired Key Alert Banner */}
      {attentionProviders.length > 0 && (
        <div className="shrink-0 border-b border-rose-500/30 bg-rose-950/50 px-5 py-2 flex flex-wrap items-center justify-between gap-2 text-xs text-rose-200">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 text-rose-400 shrink-0" />
            <span>
              <strong>{attentionProviders.length} provider(s) spend-locked ($0):</strong>{' '}
              {attentionProviders.map((p) => `${p.display_name} (${p.status})`).join(', ')}
            </span>
          </div>
          <button
            onClick={() => setActiveTab('keys')}
            className="rounded bg-rose-500/20 hover:bg-rose-500/30 border border-rose-400/40 px-2.5 py-1 text-rose-100"
          >
            Manage Keys &amp; Unsubscribe
          </button>
        </div>
      )}

      {/* 4 Primary Tabs */}
      <nav className="shrink-0 border-b border-slate-800 bg-slate-900/60 px-5 flex flex-wrap gap-2">
        <HelpTooltip
          title="Ask & Memory Workspace"
          description="Chat with automatic complexity classification (Vertex ADC / Gemini Pro for complex tasks, Groq for fast tasks), FTS5 context recall, and 0-token cached hits."
          position="bottom"
        >
          <button
            onClick={() => setActiveTab('ask')}
            className={`flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 transition ${
              activeTab === 'ask' ? 'border-cyan-400 text-cyan-300' : 'border-transparent text-slate-400 hover:text-slate-200'
            }`}
          >
            <MessageSquare className="h-4 w-4" />
            Ask &amp; Memory
          </button>
        </HelpTooltip>
        <HelpTooltip
          title="Autonomous Workspace Code Agent"
          description="Multi-step file & shell tool agent grounded on high-reasoning models with automatic non-Markdown doc conversion via doc_to_md.py."
          position="bottom"
        >
          <button
            onClick={() => setActiveTab('agent')}
            className={`flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 transition ${
              activeTab === 'agent' ? 'border-emerald-400 text-emerald-300' : 'border-transparent text-slate-400 hover:text-slate-200'
            }`}
          >
            <Terminal className="h-4 w-4" />
            Code Agent
          </button>
        </HelpTooltip>
        <HelpTooltip
          title="Scripts, Doc Tools & SDK Builder"
          description="Manage Skill Forge auto-scripts, convert docs/export Markdown, run zero-token repo digests, and copy Python SDK / oq CLI / curl snippets."
          position="bottom"
        >
          <button
            onClick={() => setActiveTab('scripts')}
            className={`flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 transition ${
              activeTab === 'scripts' ? 'border-purple-400 text-purple-300' : 'border-transparent text-slate-400 hover:text-slate-200'
            }`}
          >
            <Wrench className="h-4 w-4" />
            Scripts &amp; Doc Tools
          </button>
        </HelpTooltip>
        <HelpTooltip
          title="Keys, Quota & New Free Models"
          description="Inspect remaining token/request quotas across all 19 providers, probe health, hot-swap free keys, scan newly released free models, and monitor stalled jobs."
          position="bottom"
        >
          <button
            onClick={() => setActiveTab('keys')}
            className={`flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 transition ${
              activeTab === 'keys' ? 'border-amber-400 text-amber-300' : 'border-transparent text-slate-400 hover:text-slate-200'
            }`}
          >
            <KeyRound className="h-4 w-4" />
            Keys, Quota &amp; New Models
          </button>
        </HelpTooltip>
      </nav>

      {/* Main Content */}
      <main className="flex-1 flex min-h-0 overflow-hidden">
        {/* TAB 1: ASK & MEMORY */}
        {activeTab === 'ask' && (
          <div className="flex-1 flex min-h-0 overflow-hidden">
            <aside className="w-72 border-r border-slate-800 bg-slate-900/40 p-3 hidden lg:flex flex-col min-h-0 overflow-hidden space-y-3">
              <div>
                <HelpTooltip
                  title="Workspace Partition"
                  description="Isolates SQLite FTS5 summaries and Skill Forge scripts per project (`esun`, `ai_query_router`, or `general`) while still allowing global recall."
                  position="right"
                  className="w-full"
                >
                  <div className="w-full">
                    <label className="block text-[11px] uppercase tracking-wider text-slate-400 mb-1">
                      Workspace Partition
                    </label>
                    <select
                      value={workspace}
                      onChange={(e) => setWorkspace(e.target.value)}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
                    >
                      <option value="general">esun</option>
                      <option value="ai_query_router">ai_query_router</option>
                      <option value="general">general</option>
                    </select>
                  </div>
                </HelpTooltip>
              </div>

              <HelpTooltip
                title="Start Fresh Conversation"
                description="Creates a new conversation session under the selected workspace partition without losing past SQLite FTS5 memory."
                position="right"
                className="w-full"
              >
                <button
                  onClick={async () => {
                    setActiveConvId(undefined);
                    setMessages([]);
                    try {
                      const c = await createConversation(`${workspace} session`);
                      setActiveConvId(c.id);
                      setConversations((p) => [c, ...p]);
                    } catch {}
                  }}
                  className="w-full flex items-center justify-center gap-2 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white py-1.5 text-xs font-medium"
                >
                  <Plus className="h-3.5 w-3.5" /> New Chat
                </button>
              </HelpTooltip>

              <HelpTooltip
                title="Multi-Model Synthesis"
                description="Queries multiple free models and merges their answers for higher confidence on nuanced architecture or trade-off decisions."
                position="right"
              >
                <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={useSynthesis}
                    onChange={(e) => setUseSynthesis(e.target.checked)}
                  />
                  <Sparkles className="h-3.5 w-3.5 text-amber-400" />
                  Multi-Model Synthesis
                </label>
              </HelpTooltip>

              <div className="border-t border-slate-800 pt-2 flex-1 flex flex-col min-h-0">
                <div className="flex items-center justify-between mb-1.5">
                  <HelpTooltip
                    title="SQLite FTS5 Memory"
                    description="Indexed 3-bullet summaries stored locally. Matching prior queries save 100% of cloud tokens; related topics inject compact context."
                    position="right"
                  >
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                      SQLite FTS5 Memory ({memoryItems.length})
                    </span>
                  </HelpTooltip>
                  <HelpTooltip
                    title="Run 0-Token Memory Summarizer"
                    description="Triggers local RTX 5090 Ollama summarization immediately to compress recent turns into reusable 3-bullet memory items."
                    position="right"
                  >
                    <button
                      onClick={async () => {
                        setSummarizing(true);
                        try {
                          await triggerMemorySummarize();
                          const m = await getRecentMemory(workspace);
                          setMemoryItems(m.items || []);
                        } finally {
                          setSummarizing(false);
                        }
                      }}
                      className="text-[11px] text-cyan-400 hover:text-cyan-300"
                    >
                      {summarizing ? 'Summarizing...' : 'Summarize'}
                    </button>
                  </HelpTooltip>
                </div>
                <form onSubmit={handleSearchMemory} className="flex gap-1 mb-2">
                  <HelpTooltip
                    title="Full-Text Memory Search"
                    description="Searches indexed FTS5 query summaries across the workspace using keyword matching. Press Enter to filter."
                    position="right"
                    className="w-full"
                  >
                    <input
                      type="text"
                      value={memorySearchQuery}
                      onChange={(e) => setMemorySearchQuery(e.target.value)}
                      placeholder="Search FTS5 memory..."
                      className="w-full flex-1 rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
                    />
                  </HelpTooltip>
                </form>
                <div className="flex-1 min-h-0 overflow-y-auto space-y-2">
                  {memoryItems.map((m) => (
                    <div
                      key={m.id}
                      onClick={() => setChatInput(m.raw_query)}
                      className="cursor-pointer rounded-lg border border-slate-800 bg-slate-950/70 hover:border-slate-700 p-2 text-[11px] space-y-1"
                    >
                      <div className="font-medium text-slate-200 truncate">{m.raw_query}</div>
                      <div className="text-slate-400 line-clamp-2">{m.summary_3_bullets}</div>
                      <div className="flex items-center justify-between text-[10px] text-slate-500">
                        <span>{m.workspace}</span>
                        <span className={m.status === 'STALE' ? 'text-amber-400' : 'text-emerald-400'}>
                          {m.status}
                        </span>
                      </div>
                    </div>
                  ))}
                  {conversations.slice(0, 5).map((c) => (
                    <button
                      key={c.id}
                      onClick={async () => {
                        setActiveConvId(c.id);
                        try {
                          const conv = await getConversation(c.id);
                          setMessages(conv.messages || []);
                        } catch {}
                      }}
                      className="w-full text-left px-2 py-1 rounded text-[11px] text-slate-500 hover:bg-slate-800/40 truncate"
                    >
                      Session: {c.title}
                    </button>
                  ))}
                </div>
              </div>
            </aside>

            <section className="flex-1 flex flex-col min-h-0 overflow-hidden">
              <div className="flex-1 min-h-0 overflow-y-auto p-5 space-y-4">
                {messages.length === 0 && (
                  <div className="max-w-xl mx-auto mt-10 text-center space-y-4">
                    <div className="space-y-2">
                      <p className="text-lg font-medium text-slate-200">
                        Memory-First Auto-Complexity Workspace ({workspace})
                      </p>
                      <p className="text-sm text-slate-400">
                        Checks local Skill Forge scripts &amp; SQLite FTS5 memory before touching any cloud API.
                        Repeat matches cost 0 tokens; related matches inject compact context automatically.
                      </p>
                    </div>
                    <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 text-left text-xs space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-cyan-300 uppercase tracking-wider text-[11px]">
                          Quick-Start &amp; Automation Channels
                        </span>
                        <div className="flex items-center gap-2">
                          <HelpTooltip
                            title="Open Automation Builder"
                            description="Jump to Tab 3 to copy ready-to-run Python SDK, oq CLI, and curl automation snippets."
                            position="top"
                          >
                            <button
                              type="button"
                              onClick={() => setActiveTab('scripts')}
                              className="text-purple-300 hover:underline"
                            >
                              SDK Builder
                            </button>
                          </HelpTooltip>
                          <HelpTooltip
                            title="Open Complete Usage Guide"
                            description="View Python SDK, terminal oq CLI, OpenAI /v1 drop-in, and complexity routing examples."
                            position="top"
                          >
                            <button
                              type="button"
                              onClick={() => setGuideOpen(true)}
                              className="rounded border border-cyan-500/40 bg-cyan-500/10 px-2 py-0.5 text-cyan-200 hover:bg-cyan-500/20"
                            >
                              ? Usage Guide
                            </button>
                          </HelpTooltip>
                        </div>
                      </div>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-[11px] text-slate-300">
                        <div className="rounded bg-slate-950/80 border border-slate-800 p-2 font-mono">
                          oq &quot;Summarize errors&quot;
                        </div>
                        <div className="rounded bg-slate-950/80 border border-slate-800 p-2 font-mono">
                          OpenQueryClient().text(...)
                        </div>
                      </div>
                    </div>
                  </div>
                )}

                {messages.map((m, idx) => (
                  <div key={idx} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                    <div
                      className={`max-w-3xl rounded-xl px-4 py-3 text-sm whitespace-pre-wrap ${
                        m.role === 'user'
                          ? 'bg-cyan-600 text-white'
                          : 'bg-slate-900 border border-slate-800 text-slate-100'
                      }`}
                    >
                      {m.content}
                      {m.role === 'assistant' && m.provider && (
                        <div className="mt-2 pt-2 border-t border-slate-800 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
                          <span
                            className={`rounded px-1.5 py-0.5 font-semibold ${
                              m.complexity_tier === 'COMPLEX'
                                ? 'bg-purple-500/20 text-purple-300'
                                : 'bg-sky-500/20 text-sky-300'
                            }`}
                          >
                            {m.complexity_tier || 'SIMPLE'}
                          </span>
                          <span className="text-slate-200 font-mono">
                            {m.provider}/{m.model}
                          </span>
                          {m.cached_memory && (
                            <span className="rounded bg-emerald-500/20 text-emerald-300 px-1.5 py-0.5">
                              Cached Memory Hit (0 tok)
                            </span>
                          )}
                          {m.intercepted_script && (
                            <span className="rounded bg-purple-500/20 text-purple-300 px-1.5 py-0.5">
                              Skill Forge: {m.intercepted_script}
                            </span>
                          )}
                          {m.memory_context_used && !m.cached_memory && (
                            <span className="rounded bg-cyan-500/20 text-cyan-300 px-1.5 py-0.5">
                              FTS5 Context
                            </span>
                          )}
                          <span>• {((m.latency || 0) * 1000).toFixed(0)}ms</span>
                          <span>• ${(m.cost ?? 0).toFixed(4)}</span>
                          {m.failover_used && (
                            <span className="rounded bg-amber-500/20 text-amber-300 px-1.5 py-0.5">
                              Auto-Failover
                            </span>
                          )}
                        </div>
                      )}
                    </div>
                  </div>
                ))}
                <div ref={chatBottomRef} />
              </div>

              <form onSubmit={handleSendChat} className="shrink-0 border-t border-slate-800 p-4 bg-slate-900/60 w-full flex items-stretch gap-3">
                <div className="flex-1 min-w-0">
                  <HelpTooltip
                    title="Auto-Complexity Chat Prompt"
                    description="Simple prompts route to fast free tiers (Groq); complex coding/architecture prompts automatically route to Vertex ADC -> Gemini Pro -> NVIDIA NIM. Press Enter to send or Shift+Enter for newline."
                    position="top"
                    className="w-full flex-1 min-w-0"
                  >
                    <textarea
                      rows={3}
                      value={chatInput}
                      onChange={(e) => {
                        setChatInput(e.target.value);
                        setChatHistoryIdx(null);
                      }}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' && !e.shiftKey) {
                          e.preventDefault();
                          if (chatInput.trim() && !chatLoading) {
                            e.currentTarget.form?.requestSubmit();
                          }
                          return;
                        }
                        handlePromptHistoryKeyDown(e, 'ask');
                      }}
                      placeholder={`Ask in workspace '${workspace}'... (Enter to send, Shift+Enter for newline, Alt+Up/Down for history)`}
                      className="w-full resize-y min-h-[110px] rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
                    />
                  </HelpTooltip>
                </div>
                <div className="flex flex-col justify-end gap-2 shrink-0">
                  <div className="flex items-center gap-1.5">
                    <HelpTooltip
                      title="Previous Prompt (Alt+Up)"
                      description="Load previous submitted prompt from localStorage history (up to 50 prompts)."
                      position="top"
                    >
                      <button
                        type="button"
                        onClick={() => navigatePromptHistory('ask', 'prev')}
                        disabled={promptHistory.length === 0}
                        className="rounded border border-slate-700 bg-slate-950 hover:bg-slate-800 px-2 py-1 text-xs text-slate-300 disabled:opacity-40"
                      >
                        ← Prev
                      </button>
                    </HelpTooltip>
                    <HelpTooltip
                      title="Next Prompt (Alt+Down)"
                      description="Step forward toward newer prompts in history."
                      position="top"
                    >
                      <button
                        type="button"
                        onClick={() => navigatePromptHistory('ask', 'next')}
                        disabled={chatHistoryIdx === null}
                        className="rounded border border-slate-700 bg-slate-950 hover:bg-slate-800 px-2 py-1 text-xs text-slate-300 disabled:opacity-40"
                      >
                        Next →
                      </button>
                    </HelpTooltip>
                    <HelpTooltip
                      title="Clear Prompt"
                      description="Clear the prompt box and reset prompt history index."
                      position="top"
                    >
                      <button
                        type="button"
                        onClick={() => {
                          setChatInput('');
                          setChatHistoryIdx(null);
                        }}
                        disabled={!chatInput && chatHistoryIdx === null}
                        className="rounded border border-slate-700 bg-slate-950 hover:bg-slate-800 px-2 py-1 text-xs text-slate-300 disabled:opacity-40"
                      >
                        Clear
                      </button>
                    </HelpTooltip>
                  </div>
                  <HelpTooltip
                    title="Submit Prompt"
                    description="Checks Skill Forge scripts & SQLite FTS5 cache first, then routes cleanly across zero-cost providers."
                    position="top"
                  >
                    <button
                      type="submit"
                      disabled={chatLoading || !chatInput.trim()}
                      className="w-full justify-center rounded-lg bg-cyan-600 hover:bg-cyan-500 px-5 py-2.5 text-sm font-medium text-white flex items-center gap-2 disabled:opacity-50"
                    >
                      {chatLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
                      Ask
                    </button>
                  </HelpTooltip>
                </div>
              </form>
            </section>
          </div>
        )}

        {/* TAB 2: CODE AGENT */}
        {activeTab === 'agent' && (
          <div className="flex-1 min-h-0 overflow-y-auto p-5 max-w-6xl mx-auto w-full space-y-5">
            <form onSubmit={handleRunAgent} className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-3">
              <div className="w-full flex flex-wrap items-end gap-3">
                <div className="flex-1 min-w-[320px] max-w-2xl">
                  <HelpTooltip
                    title="Workspace Path"
                    description="Approved local directory (e.g. . or ./workspace) where the Code Agent runs list_dir, read_file, write_file, search_files, and verification commands (pytest, npm, git, ruff)."
                    position="bottom"
                    className="w-full"
                  >
                    <div className="w-full min-w-0">
                      <label className="block text-xs text-slate-400 mb-1">Workspace Path</label>
                      <div className="flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 w-full">
                        <FolderCode className="h-4 w-4 text-emerald-400 shrink-0" />
                        <input
                          type="text"
                          value={workspaceDir}
                          onChange={(e) => setWorkspaceDir(e.target.value)}
                          placeholder="."
                          className="w-full flex-1 min-w-[320px] max-w-2xl bg-transparent text-sm text-white font-mono focus:outline-none"
                        />
                      </div>
                    </div>
                  </HelpTooltip>
                </div>
                <div className="flex items-end shrink-0">
                  <HelpTooltip
                    title="Allow Local File Edits & Verification Commands"
                    description="When enabled, allows bounded file creates/edits inside approved workspace roots and execution of local verification tools (pytest, npm, git, ruff). Uncheck for read-only inspection."
                    position="bottom"
                  >
                    <label className="flex items-center gap-2 text-xs text-slate-300 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2.5 cursor-pointer whitespace-nowrap">
                      <input
                        type="checkbox"
                        checked={autoApproveSafe}
                        onChange={(e) => setAutoApproveSafe(e.target.checked)}
                      />
                      Allow Local File Edits &amp; Verification Commands
                    </label>
                  </HelpTooltip>
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                <span className="text-slate-400 mr-1">Quick select:</span>
                {[
                  { label: 'Current Repo (.)', path: '.' },
                  { label: 'Workspace (./workspace)', path: './workspace' },
                  { label: 'Backend (./backend)', path: './backend' },
                  { label: 'Frontend (./frontend)', path: './frontend' },
                ].map((chip) => {
                  const active = workspaceDir.trim() === chip.path;
                  return (
                    <button
                      key={chip.path}
                      type="button"
                      onClick={() => setWorkspaceDir(chip.path)}
                      className={`rounded-md border px-2 py-0.5 font-mono transition ${
                        active
                          ? 'border-emerald-400 bg-emerald-500/20 text-emerald-200'
                          : 'border-slate-700 bg-slate-950 text-slate-300 hover:border-slate-500 hover:text-white'
                      }`}
                    >
                      {chip.label}
                    </button>
                  );
                })}
              </div>
              <div className="w-full flex items-stretch gap-3">
                <div className="flex-1 min-w-0">
                  <HelpTooltip
                    title="Code Agent Task Prompt"
                    description="Describe multi-step debugging, RTL verification, or test tasks. Runs up to 16 tool steps automatically."
                    position="top"
                    className="w-full flex-1 min-w-0"
                  >
                    <textarea
                      rows={4}
                      value={agentPrompt}
                      onChange={(e) => {
                        setAgentPrompt(e.target.value);
                        setAgentHistoryIdx(null);
                      }}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' && e.shiftKey) {
                          e.preventDefault();
                          if (agentPrompt.trim() && !agentLoading) {
                            e.currentTarget.form?.requestSubmit();
                          }
                          return;
                        }
                        handlePromptHistoryKeyDown(e, 'agent');
                      }}
                      placeholder="Describe coding, RTL, or test verification task (Shift+Enter to run, Enter for newline, Alt+Up/Down for history)..."
                      className="w-full resize-y min-h-[110px] rounded-lg border border-slate-700 bg-slate-950 p-3 text-sm text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
                    />
                  </HelpTooltip>
                </div>
                <div className="flex flex-col justify-end gap-2 shrink-0">
                  <div className="flex items-center gap-1.5">
                    <HelpTooltip
                      title="Previous Prompt (Alt+Up)"
                      description="Load previous submitted prompt from localStorage history (up to 50 prompts)."
                      position="top"
                    >
                      <button
                        type="button"
                        onClick={() => navigatePromptHistory('agent', 'prev')}
                        disabled={promptHistory.length === 0}
                        className="rounded border border-slate-700 bg-slate-950 hover:bg-slate-800 px-2 py-1 text-xs text-slate-300 disabled:opacity-40"
                      >
                        ← Prev
                      </button>
                    </HelpTooltip>
                    <HelpTooltip
                      title="Next Prompt (Alt+Down)"
                      description="Step forward toward newer prompts in history."
                      position="top"
                    >
                      <button
                        type="button"
                        onClick={() => navigatePromptHistory('agent', 'next')}
                        disabled={agentHistoryIdx === null}
                        className="rounded border border-slate-700 bg-slate-950 hover:bg-slate-800 px-2 py-1 text-xs text-slate-300 disabled:opacity-40"
                      >
                        Next →
                      </button>
                    </HelpTooltip>
                    <HelpTooltip
                      title="Clear Prompt"
                      description="Clear the Code Agent prompt box and reset prompt history index."
                      position="top"
                    >
                      <button
                        type="button"
                        onClick={() => {
                          setAgentPrompt('');
                          setAgentHistoryIdx(null);
                        }}
                        disabled={!agentPrompt && agentHistoryIdx === null}
                        className="rounded border border-slate-700 bg-slate-950 hover:bg-slate-800 px-2 py-1 text-xs text-slate-300 disabled:opacity-40"
                      >
                        Clear
                      </button>
                    </HelpTooltip>
                  </div>
                  <HelpTooltip
                    title="Execute Autonomous Code Agent"
                    description="Starts the bounded 16-step tool loop inside Workspace Path using top available complex reasoning provider."
                    position="left"
                  >
                    <button
                      type="submit"
                      disabled={agentLoading || !agentPrompt.trim()}
                      className="w-full justify-center rounded-lg bg-emerald-600 hover:bg-emerald-500 px-4 py-2.5 text-sm font-medium text-white flex items-center gap-2 disabled:opacity-50"
                    >
                      {agentLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Terminal className="h-4 w-4" />}
                      {agentLoading ? 'Running Agent...' : 'Run Code Agent'}
                    </button>
                  </HelpTooltip>
                </div>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-xs text-slate-400">
                  Tools: <code className="text-slate-300">list_dir, read_file (auto doc_to_md), edit_file, write_file, search_files, run_command</code>
                </span>
              </div>
            </form>

            {agentLoading && (
              <div className="rounded-xl border border-emerald-500/40 bg-emerald-950/30 p-4 flex items-center gap-3 text-sm text-emerald-200">
                <Loader2 className="h-4 w-4 animate-spin shrink-0" />
                <span>Running Code Agent in <code className="font-mono text-emerald-100">{workspaceDir.trim() || '.'}</code>...</span>
              </div>
            )}

            {agentError && (
              <div className="rounded-lg border border-rose-500/40 bg-rose-950/40 p-3 text-sm text-rose-200">{agentError}</div>
            )}

            {agentResult && (
              <div className="space-y-4">
                <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400 border-b border-slate-800 pb-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="rounded bg-purple-500/20 text-purple-300 px-2 py-0.5 font-semibold">
                        {agentResult.complexity_tier}
                      </span>
                      <span className="font-mono text-slate-200">
                        {agentResult.provider}/{agentResult.model}
                      </span>
                      <span>• {agentResult.latency_ms.toFixed(0)}ms</span>
                      <span>• {agentResult.tokens_used} tok</span>
                      <span className="text-emerald-300 font-semibold">• $0.00</span>
                    </div>
                    {agentResult.files_modified.length > 0 && (
                      <div className="flex items-center gap-1.5 text-emerald-300">
                        <FileEdit className="h-3.5 w-3.5" />
                        Modified: {agentResult.files_modified.join(', ')}
                      </div>
                    )}
                  </div>
                  <div className="text-sm text-slate-100 whitespace-pre-wrap">{agentResult.answer}</div>
                </div>
                {agentResult.steps.map((st) => (
                  <div key={st.step_num} className="rounded-lg border border-slate-800 bg-slate-900/50 p-3 text-xs space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="font-mono text-emerald-300 font-semibold">
                        #{st.step_num} {st.tool_name}({JSON.stringify(st.arguments)})
                      </span>
                      <span className="text-slate-400 flex items-center gap-1">
                        {st.success ? <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" /> : <XCircle className="h-3.5 w-3.5 text-rose-400" />}
                        {st.duration_ms}ms
                      </span>
                    </div>
                    <pre className="bg-slate-950 rounded p-2 text-slate-300 overflow-x-auto max-h-40 whitespace-pre-wrap">
                      {st.output_preview}
                    </pre>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* TAB 3: SCRIPTS & DOC TOOLS */}
        {activeTab === 'scripts' && (
          <div className="flex-1 min-h-0 overflow-y-auto p-5 max-w-7xl mx-auto w-full space-y-5">
            {/* Storage Governance Card */}
            <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 flex flex-wrap items-center justify-between gap-4">
              <div className="space-y-1">
                <div className="flex items-center gap-2 text-sm font-semibold text-white">
                  <HardDrive className="h-4 w-4 text-purple-400" />
                  Cache &amp; Auto-Scripts Storage Governance
                </div>
                <p className="text-xs text-slate-400">
                  Using <strong className="text-slate-200">{storageStats?.total_mb ?? 0} MB</strong> /{' '}
                  <strong className="text-slate-200">{studioSettings.disk_cap_gb} GB</strong> cap (
                  {storageStats?.usage_pct ?? 0}% — LRU auto-cleanup at 80%).
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-3 text-xs">
                <HelpTooltip
                  title="Storage Disk Cap (GB)"
                  description="Maximum disk budget for doc_cache Markdown files and Skill Forge scripts before automatic LRU eviction triggers at 80%."
                  position="left"
                >
                  <label className="flex items-center gap-2">
                    Cap (GB):
                    <input
                      type="number"
                      min={1}
                      max={100}
                      value={studioSettings.disk_cap_gb}
                      onChange={async (e) => {
                        const val = Number(e.target.value) || 50;
                        const res = await updateStudioSettings({ disk_cap_gb: val });
                        setStudioSettings(res.settings);
                        setStorageStats(res.storage);
                      }}
                      className="w-16 rounded border border-slate-700 bg-slate-950 px-2 py-1 text-white"
                    />
                  </label>
                </HelpTooltip>
                <HelpTooltip
                  title="Run LRU Cleanup Immediately"
                  description="Prunes oldest unpinned cached docs and inactive scripts down to target free space while leaving pinned scripts untouched."
                  position="left"
                >
                  <button
                    onClick={async () => {
                      const res = await runStorageCleanup(true);
                      setStorageStats(res.stats);
                      setStatusNotice(`LRU cleanup freed ${res.freed_bytes} bytes`);
                      getScriptsAndStorage().then((s) => setScripts(s.scripts || []));
                    }}
                    className="rounded-lg bg-purple-600 hover:bg-purple-500 px-3 py-1.5 font-medium text-white"
                  >
                    Run Cleanup Now
                  </button>
                </HelpTooltip>
              </div>
            </div>

            {/* Doc Converter + Exporter + Repo Digest */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 space-y-3">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300 flex items-center gap-2">
                  <FileText className="h-4 w-4 text-cyan-400" /> File ↔ .md Converter &amp; Exporter
                </h3>
                <form onSubmit={handleConvertDoc} className="flex gap-2">
                  <HelpTooltip
                    title="Source File Path for .md Cache"
                    description="Converts PDF, DOCX, PPTX, XLSX, CSV, HTML, or images locally via doc_to_md.py with SHA-256 deduplication."
                    position="top"
                    className="flex-1"
                  >
                    <input
                      type="text"
                      value={docInputPath}
                      onChange={(e) => setDocInputPath(e.target.value)}
                      placeholder="Path to .pdf, .docx, .pptx, .xlsx, .csv, .html, or image"
                      className="w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
                    />
                  </HelpTooltip>
                  <HelpTooltip
                    title="Convert to Compact Markdown"
                    description="Extracts clean Markdown at zero LLM tokens and stores SHA-256 fingerprint in SQLite doc_cache."
                    position="top"
                  >
                    <button
                      type="submit"
                      disabled={toolBusy}
                      className="rounded bg-cyan-600 hover:bg-cyan-500 px-3 py-1.5 text-xs font-medium text-white"
                    >
                      To .md
                    </button>
                  </HelpTooltip>
                </form>
                <form onSubmit={handleExportMd} className="flex gap-2">
                  <input
                    type="text"
                    value={mdExportPath}
                    onChange={(e) => setMdExportPath(e.target.value)}
                    placeholder="Path to .md file to export"
                    className="flex-1 rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
                  />
                  <select
                    value={mdExportFmt}
                    onChange={(e) => setMdExportFmt(e.target.value as 'pdf' | 'docx' | 'html')}
                    className="rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-xs text-white"
                  >
                    <option value="html">HTML</option>
                    <option value="docx">DOCX</option>
                    <option value="pdf">PDF</option>
                  </select>
                  <HelpTooltip
                    title="Export Markdown Document"
                    description="Renders a local Markdown file into styled HTML, DOCX, or PDF without sending document contents to any cloud API."
                    position="top"
                  >
                    <button
                      type="submit"
                      disabled={toolBusy}
                      className="rounded bg-emerald-600 hover:bg-emerald-500 px-3 py-1.5 text-xs font-medium text-white"
                    >
                      Export
                    </button>
                  </HelpTooltip>
                </form>
                {docConvertResult && (
                  <pre className="bg-slate-950 rounded p-2.5 text-[11px] text-slate-300 max-h-44 overflow-auto whitespace-pre-wrap">
                    {docConvertResult}
                  </pre>
                )}
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 space-y-3">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                  Zero-Token Repo Digest (repo_digest.py)
                </h3>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={digestPath}
                    onChange={(e) => setDigestPath(e.target.value)}
                    className="flex-1 rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white font-mono"
                  />
                  <HelpTooltip
                    title="Generate Repo Signature Digest"
                    description="Uses local Python AST/symbol extraction to build a tiny codebase map at 0 tokens before prompting any model."
                    position="top"
                  >
                    <button
                      onClick={handleDigest}
                      disabled={toolBusy}
                      className="rounded bg-slate-700 hover:bg-slate-600 px-3 py-1.5 text-xs font-medium text-white"
                    >
                      Digest Repo
                    </button>
                  </HelpTooltip>
                </div>
                {digestOutput && (
                  <pre className="bg-slate-950 rounded p-2.5 text-[11px] text-slate-300 max-h-44 overflow-auto whitespace-pre-wrap">
                    {digestOutput}
                  </pre>
                )}
              </div>
            </div>

            {/* Skill Forge Auto-Scripts Table */}
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h3 className="text-sm font-semibold text-white">
                    Skill Forge Auto-Scripts ({scripts.length})
                  </h3>
                  <p className="text-xs text-slate-400">
                    Repeating task patterns (count &gt;= 2) compile into local self-tested scripts running at 0 tokens.
                  </p>
                </div>
                <HelpTooltip
                  title="Auto-Approve Safe Scripts"
                  description="Automatically enables newly compiled Skill Forge scripts once they pass self-test verification."
                  position="left"
                >
                  <label className="flex items-center gap-2 text-xs text-slate-200 cursor-pointer bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5">
                    <input
                      type="checkbox"
                      checked={studioSettings.auto_approve_scripts}
                      onChange={async (e) => {
                        const res = await updateStudioSettings({ auto_approve_scripts: e.target.checked });
                        setStudioSettings(res.settings);
                      }}
                    />
                    Auto-Approve New Scripts
                  </label>
                </HelpTooltip>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-800 text-slate-400 uppercase">
                    <tr>
                      <th className="px-3 py-2">Script</th>
                      <th className="px-3 py-2">Workspace</th>
                      <th className="px-3 py-2">Self-Test</th>
                      <th className="px-3 py-2">Runs</th>
                      <th className="px-3 py-2">Enabled / Pinned</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/80">
                    {scripts.length === 0 && (
                      <tr>
                        <td colSpan={5} className="px-3 py-4 text-center text-slate-500">
                          No auto-forged scripts yet. Repeat any query/agent pattern twice to forge one automatically.
                        </td>
                      </tr>
                    )}
                    {scripts.map((s) => (
                      <tr key={s.id}>
                        <td className="px-3 py-2">
                          <div className="font-mono text-white">{s.script_name}</div>
                          <div className="text-[11px] text-slate-400 truncate max-w-md">{s.description}</div>
                        </td>
                        <td className="px-3 py-2 text-slate-300">{s.workspace}</td>
                        <td className="px-3 py-2">
                          <span
                            className={`rounded px-2 py-0.5 text-[10px] font-semibold ${
                              s.self_test_status === 'PASSED'
                                ? 'bg-emerald-500/20 text-emerald-300'
                                : 'bg-rose-500/20 text-rose-300'
                            }`}
                          >
                            {s.self_test_status}
                          </span>
                        </td>
                        <td className="px-3 py-2 font-mono">{s.execution_count}</td>
                        <td className="px-3 py-2 flex items-center gap-2">
                          <HelpTooltip
                            title="Toggle Auto-Script Interception"
                            description="Enable or pause local zero-token interception for this Skill Forge script."
                            position="top"
                          >
                            <button
                              onClick={async () => {
                                await toggleAutoScript(s.id, { approved: !s.approved });
                                getScriptsAndStorage().then((d) => setScripts(d.scripts || []));
                              }}
                              className={`rounded px-2.5 py-1 text-[11px] font-medium ${
                                s.approved ? 'bg-emerald-600 text-white' : 'bg-slate-800 text-slate-400'
                              }`}
                            >
                              {s.approved ? 'Enabled' : 'Disabled'}
                            </button>
                          </HelpTooltip>
                          <HelpTooltip
                            title="Pin Script (Exempt from LRU)"
                            description="Pinned scripts are never removed by automatic storage governance cleanup."
                            position="top"
                          >
                            <button
                              onClick={async () => {
                                await toggleAutoScript(s.id, { pinned: !s.pinned });
                                getScriptsAndStorage().then((d) => setScripts(d.scripts || []));
                              }}
                              className={`rounded border p-1 ${
                                s.pinned ? 'border-amber-400 text-amber-300' : 'border-slate-700 text-slate-500'
                              }`}
                            >
                              <Pin className="h-3.5 w-3.5" />
                            </button>
                          </HelpTooltip>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Interactive Automation & SDK Builder */}
            {(() => {
              const activeTpl = AUTOMATION_TEMPLATES[snippetTemplate];
              const cleanWs = snippetWorkspace.trim() || 'automation';
              const snippets = activeTpl.buildSnippets(cleanWs);
              return (
                <div className="rounded-xl border border-cyan-500/30 bg-slate-900/70 p-4 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                        <Terminal className="h-4 w-4 text-cyan-400" />
                        Automation &amp; SDK Builder (Python SDK • oq CLI • OpenAI /v1)
                      </h3>
                      <p className="text-xs text-slate-400">{activeTpl.description}</p>
                    </div>
                    <div className="flex items-center gap-2">
                      <HelpTooltip
                        title="Target SDK Workspace Partition"
                        description="All generated snippets bind their queries and FTS5 memory cache to this workspace name."
                        position="left"
                      >
                        <label className="flex items-center gap-2 text-xs text-slate-300">
                          Workspace:
                          <input
                            type="text"
                            value={snippetWorkspace}
                            onChange={(e) => setSnippetWorkspace(e.target.value)}
                            placeholder="automation"
                            className="w-32 rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs font-mono text-white"
                          />
                        </label>
                      </HelpTooltip>
                      <HelpTooltip
                        title="Open Full Usage Guide"
                        description="Opens the full 5-tab reference modal with install commands and model alias details."
                        position="left"
                      >
                        <button
                          type="button"
                          onClick={() => setGuideOpen(true)}
                          className="rounded border border-cyan-500/40 bg-cyan-500/10 hover:bg-cyan-500/20 px-2.5 py-1 text-xs text-cyan-200"
                        >
                          ? Full Guide
                        </button>
                      </HelpTooltip>
                    </div>
                  </div>

                  <div className="flex flex-wrap gap-2">
                    {(Object.keys(AUTOMATION_TEMPLATES) as AutomationTemplateId[]).map((tplId) => (
                      <HelpTooltip
                        key={tplId}
                        title={AUTOMATION_TEMPLATES[tplId].label}
                        description={AUTOMATION_TEMPLATES[tplId].description}
                        position="top"
                      >
                        <button
                          type="button"
                          onClick={() => setSnippetTemplate(tplId)}
                          className={`rounded-lg px-3 py-1.5 text-xs font-medium border transition ${
                            snippetTemplate === tplId
                              ? 'border-cyan-400 bg-cyan-500/20 text-cyan-200'
                              : 'border-slate-700 bg-slate-950 text-slate-400 hover:text-slate-200'
                          }`}
                        >
                          {AUTOMATION_TEMPLATES[tplId].label}
                        </button>
                      </HelpTooltip>
                    ))}
                  </div>

                  <div className="grid grid-cols-1 lg:grid-cols-3 gap-3">
                    {(
                      [
                        { id: 'python', title: 'Python SDK (openquery.py)', code: snippets.python },
                        { id: 'cli', title: 'Terminal CLI (oq)', code: snippets.cli },
                        { id: 'curl', title: 'curl / OpenAI /v1 API', code: snippets.curl },
                      ] as const
                    ).map((box) => (
                      <div
                        key={box.id}
                        className="rounded-lg border border-slate-800 bg-slate-950/90 p-3 flex flex-col justify-between gap-2"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-300">
                            {box.title}
                          </span>
                          <HelpTooltip
                            title={`Copy ${box.title}`}
                            description="Copies this ready-to-run snippet to your system clipboard."
                            position="top"
                          >
                            <button
                              type="button"
                              onClick={() => handleCopySnippet(box.id, box.code)}
                              className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-900 hover:bg-slate-800 px-2 py-0.5 text-[11px] text-slate-200"
                            >
                              {copiedSnippet === box.id ? (
                                <>
                                  <Check className="h-3 w-3 text-emerald-400" />
                                  Copied
                                </>
                              ) : (
                                <>
                                  <Copy className="h-3 w-3" />
                                  Copy
                                </>
                              )}
                            </button>
                          </HelpTooltip>
                        </div>
                        <pre className="text-[11px] font-mono text-cyan-100/90 overflow-x-auto whitespace-pre-wrap leading-relaxed">
                          {box.code}
                        </pre>
                      </div>
                    ))}
                  </div>
                </div>
              );
            })()}
          </div>
        )}

        {/* TAB 4: KEYS, QUOTA & NEW MODELS */}
        {activeTab === 'keys' && (
          <div className="flex-1 min-h-0 overflow-y-auto p-5 max-w-7xl mx-auto w-full space-y-5">
            {statusNotice && (
              <div className="rounded-lg border border-cyan-500/40 bg-cyan-950/40 px-3 py-2 text-xs text-cyan-200">
                {statusNotice}
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold text-white">
                  19-Provider Free-Tier Watchdog (Every 6h) &amp; $0 Spend Lock
                </h2>
                <p className="text-xs text-slate-400">
                  HTTP 401/402/403/412 keys are auto-quarantined. Last probe: {keysStatus?.last_full_probe || 'pending'}
                </p>
              </div>
              <HelpTooltip
                title="Probe All 19 Providers Now"
                description="Runs a minimal 1-token health & quota check across all registered APIs, GCP Vertex ADC, OpenRouter /auth/key balance, and local Ollama."
                position="left"
              >
                <button
                  onClick={handleProbeAll}
                  disabled={probing}
                  className="rounded-lg bg-amber-600 hover:bg-amber-500 px-4 py-2 text-xs font-semibold text-white flex items-center gap-2 disabled:opacity-50"
                >
                  <RefreshCw className={`h-3.5 w-3.5 ${probing ? 'animate-spin' : ''}`} />
                  {probing ? 'Probing All 19...' : 'Probe Keys Now'}
                </button>
              </HelpTooltip>
            </div>

            <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/60">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 bg-slate-900 text-slate-400 uppercase">
                  <tr>
                    <th className="px-3 py-2">Provider</th>
                    <th className="px-3 py-2">
                      <HelpTooltip
                        title="Watchdog Status"
                        description="ACTIVE FREE = verified working at $0; RATE LIMITED = temporary backoff; EXPIRED/PAID = quarantined; UNCONFIGURED = no key set."
                        position="top"
                      >
                        <span>Status</span>
                      </HelpTooltip>
                    </th>
                    <th className="px-3 py-2">Masked Key</th>
                    <th className="px-3 py-2">Model / Latency</th>
                    <th className="px-3 py-2">
                      <HelpTooltip
                        title="Remaining Free Quota"
                        description="Live rate-limit headers + OpenRouter balance + SQLite daily usage counters. Vertex ADC shows daily safety cap (50 req / 150K tok)."
                        position="top"
                      >
                        <span>Tokens / Quota Left</span>
                      </HelpTooltip>
                    </th>
                    <th className="px-3 py-2">1-Click Key Update</th>
                    <th className="px-3 py-2">Console / Unsub</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/80">
                  {(keysStatus?.providers || []).map((p) => {
                    const badge = STATUS_BADGE_MAP[p.status] || STATUS_BADGE_MAP.UNCONFIGURED;
                    const draft = keyDrafts[p.provider] || '';
                    const isBusy = updatingProvider === p.provider;
                    const q = p.quota_summary;
                    const pct = Math.max(0, Math.min(100, q?.percent_left ?? 0));
                    const barColor =
                      pct > 50 ? 'bg-emerald-500' : pct >= 15 ? 'bg-amber-500' : 'bg-rose-500';
                    const isQuarantined =
                      p.status === 'EXPIRED_OR_PAID_ONLY' || p.status === 'INVALID_KEY';
                    return (
                      <tr key={p.provider} className="hover:bg-slate-800/30">
                        <td className="px-3 py-2">
                          <div className="font-medium text-white">{p.display_name}</div>
                          <div className="text-[11px] font-mono text-slate-500">{p.provider}</div>
                        </td>
                        <td className="px-3 py-2">
                          <span className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-semibold ${badge.cls}`}>
                            {badge.label}
                          </span>
                          {p.disabled_by_spend_lock && (
                            <div className="text-[10px] text-rose-400 mt-0.5">Spend-Locked ($0)</div>
                          )}
                        </td>
                        <td className="px-3 py-2 font-mono text-slate-300">{p.masked_key || '—'}</td>
                        <td className="px-3 py-2 text-slate-300">
                          <div className="font-mono text-[11px]">{p.model || '—'}</div>
                          {p.latency_ms ? <div className="text-[10px] text-slate-500">{p.latency_ms.toFixed(0)}ms</div> : null}
                        </td>
                        <td className="px-3 py-2 min-w-[170px]">
                          {p.provider === 'ollama' ? (
                            <div className="space-y-1">
                              <div className="text-[11px] font-medium text-emerald-300">
                                ∞ Unlimited (RTX 5090)
                              </div>
                              <div className="h-1.5 w-full rounded-full bg-slate-800 overflow-hidden">
                                <div className="h-full w-full bg-emerald-500" />
                              </div>
                            </div>
                          ) : isQuarantined ? (
                            <div className="space-y-1">
                              <div className="text-[11px] font-medium text-rose-300">
                                $0 Locked (0 left)
                              </div>
                              <div className="h-1.5 w-full rounded-full bg-slate-800 overflow-hidden">
                                <div className="h-full w-0 bg-rose-500" />
                              </div>
                            </div>
                          ) : (
                            <div className="space-y-1">
                              <div className="flex items-center justify-between gap-2 text-[11px] text-slate-200">
                                <span className="font-mono truncate">
                                  {q?.display_text || '—'}
                                </span>
                                <span className="text-[10px] text-slate-400 shrink-0">
                                  {pct.toFixed(0)}%
                                </span>
                              </div>
                              <div className="h-1.5 w-full rounded-full bg-slate-800 overflow-hidden">
                                <div
                                  className={`h-full transition-all ${barColor}`}
                                  style={{ width: `${pct}%` }}
                                />
                              </div>
                              <div className="text-[10px] text-slate-500 flex items-center justify-between">
                                <span>{q?.source || 'estimated_daily'}</span>
                                {q?.reset_at ? <span>reset {q.reset_at}</span> : null}
                              </div>
                            </div>
                          )}
                        </td>
                        <td className="px-3 py-2">
                          {p.env_var ? (
                            <div className="flex items-center gap-1.5">
                              <HelpTooltip
                                title={`Paste ${p.env_var}`}
                                description="Saves the new free API key to backend/.env cleanly, clears spend-lock if healthy, and re-probes immediately."
                                position="top"
                              >
                                <input
                                  type="password"
                                  value={draft}
                                  onChange={(e) => setKeyDrafts((prev) => ({ ...prev, [p.provider]: e.target.value }))}
                                  placeholder={`Paste ${p.env_var}`}
                                  className="w-36 rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
                                />
                              </HelpTooltip>
                              <HelpTooltip
                                title="Save & Re-Probe Key"
                                description="Writes key to local .env and verifies free-tier access immediately."
                                position="top"
                              >
                                <button
                                  onClick={() => handleUpdateKey(p.provider, draft)}
                                  disabled={isBusy || !draft.trim()}
                                  className="rounded bg-amber-600 hover:bg-amber-500 px-2 py-1 text-[11px] font-medium text-white disabled:opacity-40"
                                >
                                  {isBusy ? '...' : 'Save'}
                                </button>
                              </HelpTooltip>
                              {p.masked_key && (
                                <HelpTooltip
                                  title="Clear Stored Key"
                                  description="Removes this provider key from backend/.env and marks it UNCONFIGURED."
                                  position="top"
                                >
                                  <button
                                    onClick={() => handleUpdateKey(p.provider, '')}
                                    disabled={isBusy}
                                    className="rounded border border-slate-700 hover:bg-slate-800 p-1 text-slate-400 hover:text-rose-300"
                                  >
                                    <Trash2 className="h-3.5 w-3.5" />
                                  </button>
                                </HelpTooltip>
                              )}
                            </div>
                          ) : p.auth_type === 'adc' || p.provider === 'google_vertex_adc' ? (
                            <HelpTooltip
                              title="GCP Application Default Credentials"
                              description="Authenticated via ~/.config/gcloud/application_default_credentials.json with a 50 req/day & 150K tok/day safety cap."
                              position="top"
                            >
                              <span className="text-cyan-300 font-mono text-[11px]">
                                GCP ADC ({(p.project_id || 'project-8ebc3708').slice(0, 16)}...)
                              </span>
                            </HelpTooltip>
                          ) : (
                            <HelpTooltip
                              title="Local RTX 5090 Inference"
                              description="Runs offline on your local Ollama GPU runtime with zero cloud API cost and unlimited tokens."
                              position="top"
                            >
                              <span className="text-slate-500">Local RTX 5090</span>
                            </HelpTooltip>
                          )}
                        </td>
                        <td className="px-3 py-2">
                          <div className="flex flex-col gap-1">
                            {p.signup_url && (
                              <a href={p.signup_url} target="_blank" rel="noreferrer" className="text-cyan-400 hover:underline inline-flex items-center gap-1">
                                Keys <ExternalLink className="h-3 w-3" />
                              </a>
                            )}
                            {p.billing_unsubscribe_url && (
                              <a href={p.billing_unsubscribe_url} target="_blank" rel="noreferrer" className="text-rose-400 hover:underline inline-flex items-center gap-1">
                                Unsub <ExternalLink className="h-3 w-3" />
                              </a>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {/* New Free Models Radar (Every 12h) & 5m Job Monitor */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300 flex items-center gap-2">
                    <Radar className="h-4 w-4 text-emerald-400" /> New Free Models Radar (Every 12h)
                  </h3>
                  <HelpTooltip
                    title="Scan Free Models Catalog"
                    description="Discovers newly released :free models on OpenRouter, Groq, NVIDIA NIM, and local Ollama."
                    position="left"
                  >
                    <button
                      onClick={async () => {
                        setRadarBusy(true);
                        try {
                          await runDiscoveryRadar();
                          await loadAllState();
                        } finally {
                          setRadarBusy(false);
                        }
                      }}
                      disabled={radarBusy}
                      className="rounded bg-emerald-600 hover:bg-emerald-500 px-3 py-1 text-[11px] font-medium text-white"
                    >
                      {radarBusy ? 'Scanning...' : 'Scan Free Models'}
                    </button>
                  </HelpTooltip>
                </div>
                <div className="max-h-52 overflow-y-auto space-y-1.5 text-xs">
                  {discoveredModels.length === 0 && (
                    <p className="text-slate-500">Click Scan Free Models or wait for 12h radar.</p>
                  )}
                  {discoveredModels.slice(0, 15).map((m, i) => (
                    <div key={i} className="flex items-center justify-between rounded border border-slate-800 bg-slate-950/60 px-2.5 py-1.5">
                      <span className="font-mono text-slate-200 truncate">{m.provider}/{m.model_id}</span>
                      <span className="text-[10px] text-slate-400">{m.context_length ? `${Math.round(m.context_length / 1000)}K` : ''}</span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300 flex items-center gap-2">
                    <Clock className="h-4 w-4 text-sky-400" /> Background Jobs &amp; 5m Stall Monitor
                  </h3>
                  <HelpTooltip
                    title="Inspect Running Jobs Now"
                    description="Polls active agent, probe, and summarization jobs immediately to verify elapsed time and progress."
                    position="left"
                  >
                    <button
                      onClick={async () => {
                        setCheckingJobs(true);
                        try {
                          setJobsStatus(await checkAllJobs());
                        } finally {
                          setCheckingJobs(false);
                        }
                      }}
                      disabled={checkingJobs}
                      className="rounded bg-sky-600 hover:bg-sky-500 px-3 py-1 text-[11px] font-medium text-white"
                    >
                      {checkingJobs ? 'Checking...' : 'Check Jobs Now'}
                    </button>
                  </HelpTooltip>
                </div>
                <div className="max-h-52 overflow-y-auto space-y-1.5 text-xs">
                  {(jobsStatus?.jobs || []).map((j) => (
                    <div key={j.job_id} className="flex items-center justify-between rounded border border-slate-800 bg-slate-950/60 px-2.5 py-1.5 gap-2">
                      <div className="min-w-0">
                        <div className="font-medium text-white truncate">{j.name}</div>
                        <div className="text-[10px] text-slate-400 truncate">
                          {j.elapsed_human} • {j.last_progress_note}
                        </div>
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0">
                        <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${JOB_BADGE_MAP[j.status]}`}>
                          {j.status}
                        </span>
                        {j.cancellable && (
                          <HelpTooltip
                            title="Cancel Running Job"
                            description="Signals cancellation cleanly to stop this background task."
                            position="left"
                          >
                            <button
                              onClick={async () => setJobsStatus((await cancelJob(j.job_id)).status)}
                              className="text-[10px] text-rose-300 hover:underline"
                            >
                              Cancel
                            </button>
                          </HelpTooltip>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}
      </main>
      <UsageGuideModal open={guideOpen} onClose={() => setGuideOpen(false)} />
    </div>
  );
}
