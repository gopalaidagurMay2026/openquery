'use client';

import { useState } from 'react';
import { BookOpen, Check, Copy, X, Terminal, Code2, ShieldCheck, Layers, Plug } from 'lucide-react';

interface UsageGuideModalProps {
  open: boolean;
  onClose: () => void;
}

const SNIPPETS = {
  python: `from openquery import OpenQueryClient

client = OpenQueryClient(base_url="http://localhost:8000", workspace="general")
print(client.text("Summarize CDC rules", complexity="COMPLEX"))
res = client.ask("Ping health")
print(res["provider"], res["model"], res["tokens_used"])`,
  cli: `# Direct prompt
oq "Explain clock domain crossing in 3 bullets"

# Pipe logs cleanly into local/free AI
tail -n 100 /tmp/openquery_backend.log | oq "List errors" --json

# Analyze file on disk under specific complexity & workspace
oq --file README.md --complexity COMPLEX --workspace esun "Audit docs"`,
  openai: `export OPENAI_BASE_URL="http://localhost:8000/v1"
export OPENAI_API_KEY="openquery-local"

python3 -c '
from openai import OpenAI
c = OpenAI(base_url="http://localhost:8000/v1", api_key="openquery-local")
r = c.chat.completions.create(
    model="openquery-auto",  # or openquery-complex / openquery-fast
    messages=[{"role": "user", "content": "Write a pytest fixture"}]
)
print(r.model, r.choices[0].message.content)
'`,
};

export function UsageGuideModal({ open, onClose }: UsageGuideModalProps) {
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  if (!open) return null;

  const copyText = async (key: string, text: string) => {
    await navigator.clipboard?.writeText(text).catch(() => {});
    setCopiedKey(key);
    setTimeout(() => setCopiedKey(null), 1500);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 backdrop-blur-sm p-4">
      <div className="w-full max-w-4xl max-h-[90vh] overflow-y-auto rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl p-6 space-y-5 text-sm">
        <div className="flex items-center justify-between border-b border-slate-800 pb-3">
          <div className="flex items-center gap-2.5">
            <BookOpen className="h-5 w-5 text-cyan-400" />
            <div>
              <h2 className="text-base font-semibold text-white">
                OpenQuery Studio — Usage Guide &amp; Cheat Sheet
              </h2>
              <p className="text-xs text-slate-400">
                Zero-cost smart routing across Web UI, Python SDK, `oq` CLI, and OpenAI `/v1` tools
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg border border-slate-700 bg-slate-800 hover:bg-slate-700 p-1.5 text-slate-300"
            aria-label="Close Usage Guide"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* 1. Smart Routing & $0 Spend Lock */}
        <section className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-2">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-emerald-300 flex items-center gap-2">
            <ShieldCheck className="h-4 w-4" /> 1. Auto-Complexity Routing &amp; $0.00 Spend Lock
          </h3>
          <ul className="text-xs text-slate-300 space-y-1 list-disc list-inside">
            <li><strong>SIMPLE / FAST:</strong> Routes to Groq (<code>openai/gpt-oss-120b</code>) → Google AI Flash Lite → local RTX 5090 Ollama (<code>qwen2.5:14b</code>).</li>
            <li><strong>COMPLEX / CODING / ARCHITECTURE:</strong> Routes to Vertex ADC → Google AI Pro (<code>gemini-2.5-pro</code> auto-fallback) → NVIDIA NIM → OpenRouter Free → Groq → Ollama (<code>qwen2.5:32b</code>).</li>
            <li><strong>SQLite Memory First:</strong> High-confidence repeat queries (≥ 0.90) return cached FTS5 summaries in 0 tokens; related context (0.60–0.89) injects compact summaries.</li>
            <li><strong>Strict $0 Spend Lock:</strong> Providers returning HTTP <code>401/402/403/412</code> are auto-quarantined so paid charges never occur.</li>
          </ul>
        </section>

        {/* 2. Web Studio Tab-by-Tab Workflows */}
        <section className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-2">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-cyan-300 flex items-center gap-2">
            <Layers className="h-4 w-4" /> 2. Web Studio Tab Workflows
          </h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 text-xs text-slate-300">
            <div className="rounded border border-slate-800 p-2.5">
              <strong className="text-white">Tab 1 — Ask &amp; Memory:</strong> Pick a workspace (<code>esun</code>, <code>ai_query_router</code>, <code>general</code>), chat with auto-complexity, inspect cached hits, or search FTS5 summaries.
            </div>
            <div className="rounded border border-slate-800 p-2.5">
              <strong className="text-white">Tab 2 — Code Agent:</strong> Point at any repo folder; runs bounded <code>list_dir/read_file/write_file/search_files/run_command</code> with auto <code>doc_to_md.py</code>.
            </div>
            <div className="rounded border border-slate-800 p-2.5">
              <strong className="text-white">Tab 3 — Scripts &amp; Doc Tools:</strong> Convert PDF/DOCX/XLSX/HTML/images to Markdown, generate repo digests, manage Skill Forge scripts &amp; 50 GB LRU cap, or copy SDK snippets.
            </div>
            <div className="rounded border border-slate-800 p-2.5">
              <strong className="text-white">Tab 4 — Keys, Quota &amp; New Models:</strong> Monitor live remaining tokens/requests, paste/clear keys in 1 click, probe all 21 routes, scan new free models, and inspect 5m job checks.
            </div>
          </div>
        </section>

        {/* 3. Python SDK */}
        <section className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-purple-300 flex items-center gap-2">
              <Code2 className="h-4 w-4" /> 3. Python SDK (`OpenQueryClient`)
            </h3>
            <button
              onClick={() => copyText('py', SNIPPETS.python)}
              className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 hover:bg-slate-700 px-2 py-1 text-[11px] text-slate-200"
            >
              {copiedKey === 'py' ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
              {copiedKey === 'py' ? 'Copied' : 'Copy'}
            </button>
          </div>
          <pre className="rounded bg-slate-900 border border-slate-800 p-3 text-xs font-mono text-emerald-300 overflow-x-auto">{SNIPPETS.python}</pre>
        </section>

        {/* 4. oq Terminal CLI */}
        <section className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-amber-300 flex items-center gap-2">
              <Terminal className="h-4 w-4" /> 4. Terminal CLI (`oq`)
            </h3>
            <button
              onClick={() => copyText('cli', SNIPPETS.cli)}
              className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 hover:bg-slate-700 px-2 py-1 text-[11px] text-slate-200"
            >
              {copiedKey === 'cli' ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
              {copiedKey === 'cli' ? 'Copied' : 'Copy'}
            </button>
          </div>
          <pre className="rounded bg-slate-900 border border-slate-800 p-3 text-xs font-mono text-amber-200 overflow-x-auto">{SNIPPETS.cli}</pre>
        </section>

        {/* 5. OpenAI Compatible Drop-in */}
        <section className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-sky-300 flex items-center gap-2">
              <Plug className="h-4 w-4" /> 5. External Tools (`OPENAI_BASE_URL=http://localhost:8000/v1`)
            </h3>
            <button
              onClick={() => copyText('oai', SNIPPETS.openai)}
              className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 hover:bg-slate-700 px-2 py-1 text-[11px] text-slate-200"
            >
              {copiedKey === 'oai' ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
              {copiedKey === 'oai' ? 'Copied' : 'Copy'}
            </button>
          </div>
          <pre className="rounded bg-slate-900 border border-slate-800 p-3 text-xs font-mono text-sky-200 overflow-x-auto">{SNIPPETS.openai}</pre>
        </section>
      </div>
    </div>
  );
}
