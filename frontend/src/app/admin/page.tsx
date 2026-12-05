'use client';

import { useState, useEffect, useCallback } from 'react';
import {
  Activity, Server, Database, Zap, RefreshCw, Trash2,
  Clock, DollarSign, Cpu, Globe, ChevronDown, ChevronUp,
  TestTube, CheckCircle, XCircle, AlertTriangle, BarChart3,
  HardDrive, Terminal
} from 'lucide-react';

const API = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

interface ProviderInfo {
  name: string;
  tier: string;
  speed: string;
  quality: string;
  models: string[];
  configured: boolean;
  env_var: string;
  testStatus?: 'idle' | 'testing' | 'ok' | 'error';
  testResult?: string;
  testLatency?: number;
}

interface QueryLog {
  id: string;
  query: string;
  provider: string;
  model: string;
  latency: number;
  cost: number;
  tokens: number;
  quality: number;
  cached: boolean;
  forced: boolean;
}

interface SystemOverview {
  uptime_seconds: number;
  uptime_human: string;
  status: string;
  database: string;
  cache: { entries: number; hits: number; misses: number; hit_rate_pct: number; max_size: number };
  providers: { name: string; configured: boolean; key_preview: string }[];
  providers_configured: number;
  providers_total: number;
  query_log_size: number;
}

export default function AdminDashboard() {
  const [overview, setOverview] = useState<SystemOverview | null>(null);
  const [providers, setProviders] = useState<ProviderInfo[]>([]);
  const [queries, setQueries] = useState<QueryLog[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState<'overview' | 'providers' | 'queries' | 'cache' | 'discovery'>('overview');
  const [discoveryModels, setDiscoveryModels] = useState<any[]>([]);
  const [discoveryScanning, setDiscoveryScanning] = useState(false);
  const [expandedProvider, setExpandedProvider] = useState<string | null>(null);

  const fetchData = useCallback(async () => {
    try {
      const [overviewRes, providersRes, queriesRes] = await Promise.all([
        fetch(`${API}/api/admin/overview`),
        fetch(`${API}/api/admin/providers`),
        fetch(`${API}/api/admin/queries?limit=50`),
      ]);
      const overviewData = await overviewRes.json();
      const providersData = await providersRes.json();
      const queriesData = await queriesRes.json();
      setOverview(overviewData);
      setProviders(providersData.providers);
      setQueries(queriesData.queries);
    } catch (e) {
      console.error('Failed to fetch admin data:', e);
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchDiscovery = useCallback(async () => {
    try {
      const res = await fetch(`${API}/api/discovery/models`);
      const data = await res.json();
      setDiscoveryModels(data.models || []);
    } catch (e) {
      console.error('Failed to fetch discovery:', e);
    }
  }, []);

  const runDiscovery = async () => {
    setDiscoveryScanning(true);
    try {
      await fetch(`${API}/api/discovery/scan`, { method: 'POST' });
      await fetchDiscovery();
    } catch (e) {
      console.error('Discovery scan failed:', e);
    } finally {
      setDiscoveryScanning(false);
    }
  };

  const testProvider = async (name: string) => {
    setProviders(prev => prev.map(p => p.name === name ? { ...p, testStatus: 'testing' } : p));
    try {
      const res = await fetch(`${API}/api/admin/test-provider/${name}`, { method: 'POST' });
      const data = await res.json();
      setProviders(prev => prev.map(p => p.name === name ? {
        ...p,
        testStatus: data.status === 'ok' ? 'ok' : 'error',
        testResult: data.status === 'ok' ? data.response_preview : data.error,
        testLatency: data.latency,
      } : p));
    } catch (e) {
      setProviders(prev => prev.map(p => p.name === name ? { ...p, testStatus: 'error', testResult: String(e) } : p));
    }
  };

  const clearCache = async () => {
    try {
      await fetch(`${API}/api/admin/cache/clear`, { method: 'POST' });
      await fetchData();
    } catch (e) {
      console.error('Failed to clear cache:', e);
    }
  };

  useEffect(() => {
    fetchData();
    fetchDiscovery();
    const interval = setInterval(fetchData, 15000);
    return () => clearInterval(interval);
  }, [fetchData, fetchDiscovery]);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-screen bg-gray-950 text-gray-400">
        <RefreshCw className="w-6 h-6 animate-spin mr-3" />
        Loading admin dashboard...
      </div>
    );
  }

  const tabs = [
    { id: 'overview', label: 'Overview', icon: Activity },
    { id: 'providers', label: 'Providers', icon: Globe },
    { id: 'queries', label: 'Queries', icon: Terminal },
    { id: 'cache', label: 'Cache', icon: HardDrive },
    { id: 'discovery', label: 'Discovery', icon: Cpu },
  ] as const;

  return (
    <div className="min-h-screen bg-gray-950 text-gray-100">
      {/* Header */}
      <header className="border-b border-gray-800 bg-gray-900/50 backdrop-blur sticky top-0 z-10">
        <div className="max-w-7xl mx-auto px-4 py-3 flex justify-between items-center">
          <div className="flex items-center gap-3">
            <Terminal className="w-5 h-5 text-green-400" />
            <h1 className="text-lg font-bold">Admin Dashboard</h1>
            <span className="text-xs px-2 py-0.5 rounded bg-green-500/10 text-green-400 border border-green-500/20">
              {overview?.status || 'unknown'}
            </span>
          </div>
          <div className="flex items-center gap-4 text-sm text-gray-400">
            <span>Uptime: {overview?.uptime_human}</span>
            <span>{overview?.providers_configured}/{overview?.providers_total} providers</span>
            <button onClick={fetchData} className="p-1.5 hover:bg-gray-800 rounded" title="Refresh">
              <RefreshCw className="w-4 h-4" />
            </button>
          </div>
        </div>
      </header>

      {/* Tab Bar */}
      <div className="border-b border-gray-800 bg-gray-900/30">
        <div className="max-w-7xl mx-auto px-4 flex gap-1">
          {tabs.map(tab => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`flex items-center gap-2 px-4 py-3 text-sm font-medium border-b-2 transition-colors ${
                activeTab === tab.id
                  ? 'border-green-400 text-green-400'
                  : 'border-transparent text-gray-400 hover:text-gray-200'
              }`}
            >
              <tab.icon className="w-4 h-4" />
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-4 py-6">
        {/* Overview Tab */}
        {activeTab === 'overview' && (
          <div className="space-y-6">
            {/* Stat Cards */}
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              <StatCard icon={Server} label="API Status" value={overview?.status || 'unknown'} color={overview?.status === 'healthy' ? 'green' : 'yellow'} />
              <StatCard icon={Database} label="Database" value={overview?.database || 'unavailable'} color={overview?.database === 'healthy' ? 'green' : 'red'} />
              <StatCard icon={Globe} label="Providers" value={`${overview?.providers_configured}/${overview?.providers_total}`} color="blue" />
              <StatCard icon={HardDrive} label="Cache Entries" value={overview?.cache?.entries || 0} color="purple" />
            </div>

            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              <StatCard icon={Zap} label="Cache Hit Rate" value={`${overview?.cache?.hit_rate_pct || 0}%`} color="cyan" />
              <StatCard icon={BarChart3} label="Total Queries" value={overview?.query_log_size || 0} color="orange" />
              <StatCard icon={Clock} label="Cache Hits" value={overview?.cache?.hits || 0} color="green" />
              <StatCard icon={AlertTriangle} label="Cache Misses" value={overview?.cache?.misses || 0} color="red" />
            </div>

            {/* Provider Quick View */}
            <div className="bg-gray-900 rounded-xl border border-gray-800 p-5">
              <h3 className="text-sm font-semibold text-gray-400 mb-4">Provider Status</h3>
              <div className="grid grid-cols-3 md:grid-cols-6 lg:grid-cols-9 gap-2">
                {overview?.providers?.map(p => (
                  <div
                    key={p.name}
                    className={`px-3 py-2 rounded-lg text-xs text-center border ${
                      p.configured
                        ? 'bg-green-500/10 border-green-500/30 text-green-400'
                        : 'bg-gray-800 border-gray-700 text-gray-500'
                    }`}
                  >
                    <div className="font-medium truncate">{p.name.replace(/_/g, ' ')}</div>
                    <div className="text-[10px] mt-0.5 opacity-60">{p.configured ? p.key_preview : 'no key'}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* Providers Tab */}
        {activeTab === 'providers' && (
          <div className="space-y-3">
            <div className="flex justify-between items-center mb-4">
              <h3 className="text-sm font-semibold text-gray-400">All Providers ({providers.length})</h3>
              <button
                onClick={() => providers.forEach(p => !p.configured || testProvider(p.name))}
                className="px-3 py-1.5 text-xs bg-gray-800 hover:bg-gray-700 rounded border border-gray-700"
              >
                Test All Configured
              </button>
            </div>
            {providers.map(p => (
              <div key={p.name} className="bg-gray-900 rounded-xl border border-gray-800 overflow-hidden">
                <div
                  className="flex items-center justify-between px-5 py-3 cursor-pointer hover:bg-gray-800/50"
                  onClick={() => setExpandedProvider(expandedProvider === p.name ? null : p.name)}
                >
                  <div className="flex items-center gap-3">
                    {p.configured ? <CheckCircle className="w-4 h-4 text-green-400" /> : <XCircle className="w-4 h-4 text-gray-600" />}
                    <span className="font-medium">{p.name.replace(/_/g, ' ')}</span>
                    <span className={`text-xs px-2 py-0.5 rounded ${
                      p.tier === 'free' ? 'bg-green-500/10 text-green-400' :
                      p.tier === 'trial' ? 'bg-yellow-500/10 text-yellow-400' :
                      p.tier === 'self-hosted' ? 'bg-purple-500/10 text-purple-400' :
                      'bg-gray-700 text-gray-400'
                    }`}>{p.tier}</span>
                    <span className="text-xs text-gray-500">Speed: {p.speed} | Quality: {p.quality}</span>
                  </div>
                  <div className="flex items-center gap-3">
                    {p.testStatus === 'ok' && <span className="text-xs text-green-400">{p.testLatency}s</span>}
                    {p.testStatus === 'testing' && <RefreshCw className="w-3 h-3 animate-spin text-yellow-400" />}
                    {p.testStatus === 'error' && <XCircle className="w-3 h-3 text-red-400" />}
                    <button
                      onClick={(e) => { e.stopPropagation(); testProvider(p.name); }}
                      disabled={!p.configured}
                      className="px-2 py-1 text-xs bg-gray-800 hover:bg-gray-700 rounded border border-gray-700 disabled:opacity-30"
                    >
                      Test
                    </button>
                    {expandedProvider === p.name ? <ChevronUp className="w-4 h-4 text-gray-500" /> : <ChevronDown className="w-4 h-4 text-gray-500" />}
                  </div>
                </div>
                {expandedProvider === p.name && (
                  <div className="px-5 pb-4 border-t border-gray-800 pt-3 space-y-2 text-sm">
                    <div className="text-gray-400">
                      <span className="text-gray-500">Env Var:</span> <code className="text-xs bg-gray-800 px-1.5 py-0.5 rounded">{p.env_var}</code>
                      <span className="ml-2">{p.configured ? '(configured)' : '(not set)'}</span>
                    </div>
                    <div className="text-gray-400">
                      <span className="text-gray-500">Models:</span> {p.models.join(', ')}
                    </div>
                    {p.testResult && (
                      <div className={`p-3 rounded-lg text-xs ${p.testStatus === 'ok' ? 'bg-green-500/10 text-green-300' : 'bg-red-500/10 text-red-300'}`}>
                        <span className="font-medium">{p.testStatus === 'ok' ? 'Response:' : 'Error:'}</span>
                        <br />{p.testResult}
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

        {/* Queries Tab */}
        {activeTab === 'queries' && (
          <div className="space-y-3">
            <div className="flex justify-between items-center mb-4">
              <h3 className="text-sm font-semibold text-gray-400">Recent Queries ({queries.length})</h3>
              <button onClick={fetchData} className="px-3 py-1.5 text-xs bg-gray-800 hover:bg-gray-700 rounded border border-gray-700">
                <RefreshCw className="w-3 h-3 inline mr-1" />Refresh
              </button>
            </div>
            {queries.length === 0 ? (
              <div className="text-center text-gray-500 py-12">No queries yet. Send some from the dashboard!</div>
            ) : (
              <div className="space-y-2">
                {queries.map(q => (
                  <div key={q.id} className="bg-gray-900 rounded-lg border border-gray-800 px-5 py-3">
                    <div className="flex items-start justify-between">
                      <div className="flex-1 min-w-0">
                        <p className="text-sm truncate">{q.query}</p>
                        <div className="flex items-center gap-3 mt-1 text-xs text-gray-500">
                          <span className="text-blue-400">{q.provider}</span>
                          <span>{q.model}</span>
                          <span>{q.latency}s</span>
                          <span>${q.cost.toFixed(4)}</span>
                          <span>{q.tokens} tok</span>
                          <span>Q: {(q.quality * 100).toFixed(0)}%</span>
                          {q.cached && <span className="text-purple-400">cached</span>}
                          {q.forced && <span className="text-yellow-400">forced</span>}
                        </div>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Cache Tab */}
        {activeTab === 'cache' && (
          <div className="space-y-6">
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              <StatCard icon={HardDrive} label="Entries" value={overview?.cache?.entries || 0} color="blue" />
              <StatCard icon={Zap} label="Hit Rate" value={`${overview?.cache?.hit_rate_pct || 0}%`} color="green" />
              <StatCard icon={CheckCircle} label="Hits" value={overview?.cache?.hits || 0} color="green" />
              <StatCard icon={XCircle} label="Misses" value={overview?.cache?.misses || 0} color="red" />
            </div>

            <div className="bg-gray-900 rounded-xl border border-gray-800 p-5">
              <div className="flex justify-between items-center mb-4">
                <h3 className="text-sm font-semibold text-gray-400">Cache Management</h3>
                <button
                  onClick={clearCache}
                  className="flex items-center gap-2 px-3 py-1.5 text-xs bg-red-500/10 hover:bg-red-500/20 text-red-400 rounded border border-red-500/30"
                >
                  <Trash2 className="w-3 h-3" />Clear Cache
                </button>
              </div>
              <div className="text-sm text-gray-400 space-y-1">
                <p>Max capacity: {overview?.cache?.max_size || 1000} entries</p>
                <p>TTL: 1 hour default, 30 min for free queries</p>
                <p>Strategy: LRU eviction when full</p>
              </div>
            </div>
          </div>
        )}

        {/* Discovery Tab */}
        {activeTab === 'discovery' && (
          <div className="space-y-4">
            <div className="flex justify-between items-center mb-4">
              <h3 className="text-sm font-semibold text-gray-400">Discovered Free Models ({discoveryModels.length})</h3>
              <button
                onClick={runDiscovery}
                disabled={discoveryScanning}
                className="flex items-center gap-2 px-3 py-1.5 text-xs bg-blue-500/10 hover:bg-blue-500/20 text-blue-400 rounded border border-blue-500/30 disabled:opacity-50"
              >
                {discoveryScanning ? <RefreshCw className="w-3 h-3 animate-spin" /> : <Cpu className="w-3 h-3" />}
                {discoveryScanning ? 'Scanning...' : 'Scan Free Models'}
              </button>
            </div>

            {discoveryModels.length === 0 ? (
              <div className="text-center text-gray-500 py-12">No models discovered yet. Click "Scan Free Models" to start.</div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                {discoveryModels.map((m: any, i: number) => (
                  <div key={i} className="bg-gray-900 rounded-lg border border-gray-800 p-4">
                    <div className="flex items-start justify-between">
                      <div>
                        <div className="text-sm font-medium">{m.name || m.model_id?.split('/').pop()}</div>
                        <div className="text-xs text-gray-500 mt-0.5">{m.provider} | {m.model_id}</div>
                      </div>
                      {m.is_validated ? (
                        <CheckCircle className="w-4 h-4 text-green-400 flex-shrink-0" />
                      ) : (
                        <AlertTriangle className="w-4 h-4 text-yellow-400 flex-shrink-0" />
                      )}
                    </div>
                    <div className="flex items-center gap-3 mt-3 text-xs text-gray-500">
                      <span>{m.latency_ms < 1000 ? `${m.latency_ms.toFixed(0)}ms` : `${(m.latency_ms / 1000).toFixed(1)}s`}</span>
                      <span>{m.tokens_per_sec?.toFixed(0)} tok/s</span>
                      <span>{m.context_length?.toLocaleString()} ctx</span>
                      <span className={`px-1.5 py-0.5 rounded ${
                        m.tier === 'free' ? 'bg-green-500/10 text-green-400' : 'bg-gray-700 text-gray-400'
                      }`}>{m.tier}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

function StatCard({ icon: Icon, label, value, color }: { icon: any; label: string; value: string | number; color: string }) {
  const colorMap: Record<string, string> = {
    green: 'text-green-400 bg-green-500/10 border-green-500/20',
    red: 'text-red-400 bg-red-500/10 border-red-500/20',
    blue: 'text-blue-400 bg-blue-500/10 border-blue-500/20',
    yellow: 'text-yellow-400 bg-yellow-500/10 border-yellow-500/20',
    purple: 'text-purple-400 bg-purple-500/10 border-purple-500/20',
    cyan: 'text-cyan-400 bg-cyan-500/10 border-cyan-500/20',
    orange: 'text-orange-400 bg-orange-500/10 border-orange-500/20',
  };
  return (
    <div className={`rounded-xl border p-4 ${colorMap[color] || colorMap.blue}`}>
      <div className="flex items-center gap-2 mb-2">
        <Icon className="w-4 h-4 opacity-70" />
        <span className="text-xs font-medium opacity-70">{label}</span>
      </div>
      <div className="text-2xl font-bold">{value}</div>
    </div>
  );
}
