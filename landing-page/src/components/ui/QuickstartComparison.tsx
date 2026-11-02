import React, { useState } from 'react';
import { Check, Copy, Zap, Server, ShieldAlert } from 'lucide-react';

export const QuickstartComparison: React.FC = () => {
  const [copied, setCopied] = useState(false);

  const agentLoupeCode = `# main.py
from agentloupe import Loupe
from agentloupe.integrations.langgraph import AgentLoupeCallbackHandler

# 1. Zero configuration, zero Docker, zero sign-up
loupe = Loupe().start()

# 2. Attach to any LangGraph, PydanticAI, or CrewAI run
app = workflow.compile()
result = await app.ainvoke(
    {"messages": [("user", "Analyze codebase")]},
    config={"callbacks": [AgentLoupeCallbackHandler()]}
)
# Open browser at http://localhost:5173 - Done!`;

  const heavyObservabilityCode = `# docker-compose.yml (120+ lines)
version: '3.8'
services:
  otel-collector:
    image: otel/opentelemetry-collector-contrib:0.95.0
    command: ["--config=/etc/otel-collector-config.yaml"]
    volumes:
      - ./otel-config.yaml:/etc/otel-collector-config.yaml
    ports:
      - "4317:4317" # gRPC
      - "4318:4318" # HTTP
    depends_on:
      - clickhouse
      - redis
  clickhouse:
    image: clickhouse/clickhouse-server:24.1
    environment:
      - CLICKHOUSE_DB=traces
      - CLICKHOUSE_USER=admin
      - CLICKHOUSE_PASSWORD=\${VAULT_SECRET}
  tempo:
    image: grafana/tempo:latest
  grafana:
    image: grafana/grafana:10.3.3
    ports:
      - "3000:3000"
# Requires cloud account, API tokens, 1.4 GB RAM, 4 containers`;

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(agentLoupeCode);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // fallback
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 w-full max-w-6xl mx-auto">
      {/* Left: AgentLoupe Clean Experience */}
      <div className="rounded-2xl bg-zinc-900/80 border border-emerald-500/30 p-6 flex flex-col justify-between shadow-2xl relative overflow-hidden group">
        <div className="absolute top-0 right-0 w-48 h-48 bg-emerald-500/10 rounded-full blur-3xl pointer-events-none" />

        <div>
          {/* Header */}
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2.5">
              <div className="p-2 rounded-xl bg-emerald-500/20 text-emerald-400 border border-emerald-500/30">
                <Zap className="w-5 h-5" />
              </div>
              <div>
                <h4 className="text-base font-semibold text-white flex items-center gap-2">
                  AgentLoupe
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 font-bold">
                    Zero-Infra
                  </span>
                </h4>
                <p className="text-xs text-zinc-400">2 lines of Python. Instant local SQLite WAL storage.</p>
              </div>
            </div>

            <button
              type="button"
              onClick={handleCopy}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-200 text-xs font-mono border border-white/5 transition-all"
            >
              {copied ? (
                <>
                  <Check className="w-3.5 h-3.5 text-emerald-400" />
                  <span className="text-emerald-400">Copied</span>
                </>
              ) : (
                <>
                  <Copy className="w-3.5 h-3.5 text-zinc-400" />
                  <span>Copy</span>
                </>
              )}
            </button>
          </div>

          {/* Code block */}
          <pre className="p-4 rounded-xl bg-zinc-950 border border-white/5 font-mono text-xs text-zinc-300 overflow-x-auto leading-relaxed">
            <code>{agentLoupeCode}</code>
          </pre>
        </div>

        {/* Metrics Bar */}
        <div className="mt-4 pt-3 border-t border-white/10 grid grid-cols-3 gap-2 text-center font-mono text-xs">
          <div className="p-2 rounded-lg bg-zinc-950/50">
            <span className="text-zinc-500 text-[10px] block">Setup Time</span>
            <span className="text-emerald-400 font-bold">&lt; 30 seconds</span>
          </div>
          <div className="p-2 rounded-lg bg-zinc-950/50">
            <span className="text-zinc-500 text-[10px] block">Infra Dependencies</span>
            <span className="text-emerald-400 font-bold">Zero (Pure Python)</span>
          </div>
          <div className="p-2 rounded-lg bg-zinc-950/50">
            <span className="text-zinc-500 text-[10px] block">RAM Usage</span>
            <span className="text-emerald-400 font-bold">~14 MB</span>
          </div>
        </div>
      </div>

      {/* Right: Traditional Heavy Observability */}
      <div className="rounded-2xl bg-zinc-900/40 border border-white/5 p-6 flex flex-col justify-between shadow-xl relative overflow-hidden opacity-90">
        <div>
          {/* Header */}
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2.5">
              <div className="p-2 rounded-xl bg-zinc-800 text-zinc-400 border border-white/5">
                <Server className="w-5 h-5" />
              </div>
              <div>
                <h4 className="text-base font-semibold text-zinc-300 flex items-center gap-2">
                  Traditional APM / Heavy Observability
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-rose-500/10 text-rose-400 border border-rose-500/20">
                    High Overhead
                  </span>
                </h4>
                <p className="text-xs text-zinc-500">Docker compose, cloud secrets, multi-container orchestration.</p>
              </div>
            </div>

            <div className="text-[11px] font-mono text-rose-400 flex items-center gap-1">
              <ShieldAlert className="w-3.5 h-3.5" />
              Heavy Friction
            </div>
          </div>

          {/* Code block */}
          <pre className="p-4 rounded-xl bg-zinc-950/60 border border-white/5 font-mono text-xs text-zinc-500 overflow-x-auto leading-relaxed">
            <code>{heavyObservabilityCode}</code>
          </pre>
        </div>

        {/* Metrics Bar */}
        <div className="mt-4 pt-3 border-t border-white/5 grid grid-cols-3 gap-2 text-center font-mono text-xs">
          <div className="p-2 rounded-lg bg-zinc-950/30">
            <span className="text-zinc-600 text-[10px] block">Setup Time</span>
            <span className="text-rose-400 font-bold">30–60 minutes</span>
          </div>
          <div className="p-2 rounded-lg bg-zinc-950/30">
            <span className="text-zinc-600 text-[10px] block">Infra Dependencies</span>
            <span className="text-rose-400 font-bold">Docker + DBs</span>
          </div>
          <div className="p-2 rounded-lg bg-zinc-950/30">
            <span className="text-zinc-600 text-[10px] block">RAM Usage</span>
            <span className="text-rose-400 font-bold">&gt; 1.4 GB</span>
          </div>
        </div>
      </div>
    </div>
  );
};
export default QuickstartComparison;
