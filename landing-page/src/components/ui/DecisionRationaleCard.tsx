import React, { useState } from 'react';
import { GitBranch, Sparkles, CheckCircle2, AlertTriangle, ArrowRight } from 'lucide-react';

interface Scenario {
  title: string;
  query: string;
  route: string;
  confidence: number;
  rationale: string;
  edgeKey: string;
  latencyMs: number;
  anomaly: boolean;
}

const SCENARIOS: Scenario[] = [
  {
    title: 'SQL Analytics',
    query: 'Show me total ARR grouped by customer tier for Q3 2026',
    route: '-> sql_expert_agent',
    confidence: 0.96,
    rationale: 'Identified aggregation query targeting relational database. Transferred state to Postgres specialist.',
    edgeKey: 'intent: database_query',
    latencyMs: 142,
    anomaly: false,
  },
  {
    title: 'Web Search',
    query: 'What was the latest release of LangGraph v1.2?',
    route: '-> mcp_tavily_search',
    confidence: 0.89,
    rationale: 'Temporal marker "latest" requires fresh real-time retrieval outside model training weights.',
    edgeKey: 'intent: search_retrieval',
    latencyMs: 298,
    anomaly: false,
  },
  {
    title: 'Code Refactor',
    query: 'Refactor this FastAPI router to use async SQLAlchemy sessions',
    route: '-> code_sandbox_exec',
    confidence: 0.92,
    rationale: 'Detected code payload with syntax modification intent; routed directly to validated sandbox container.',
    edgeKey: 'intent: code_generation',
    latencyMs: 1240,
    anomaly: true, // latency spike detected vs baseline
  },
];

export const DecisionRationaleCard: React.FC = () => {
  const [selectedIdx, setSelectedIdx] = useState(0);
  const current = SCENARIOS[selectedIdx];

  return (
    <div className="h-full flex flex-col justify-between p-6 rounded-2xl bg-zinc-900/60 border border-white/10 hover:border-cyan-500/30 transition-all duration-300 backdrop-blur-sm group">
      <div>
        {/* Card Header */}
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <div className="p-2 rounded-xl bg-purple-500/10 text-purple-400 border border-purple-500/20">
              <GitBranch className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-base font-semibold text-zinc-100 flex items-center gap-1.5">
                Decision Rationale Capture
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-purple-500/20 text-purple-300 border border-purple-500/30">
                  OTel Native
                </span>
              </h3>
              <p className="text-xs text-zinc-400">Zero synthetic LLM calls. Pure trace extraction.</p>
            </div>
          </div>

          <div className="text-right font-mono text-xs text-zinc-400">
            Confidence: <span className="text-emerald-400 font-bold">{(current.confidence * 100).toFixed(0)}%</span>
          </div>
        </div>

        {/* Scenario Switcher Tabs */}
        <div className="flex items-center gap-1.5 mb-4 p-1 rounded-xl bg-zinc-950/70 border border-white/5 text-xs font-mono">
          {SCENARIOS.map((s, idx) => (
            <button
              key={s.title}
              type="button"
              onClick={() => setSelectedIdx(idx)}
              className={`flex-1 py-1 px-2 rounded-lg text-center transition-all ${
                selectedIdx === idx
                  ? 'bg-zinc-800 text-purple-300 font-semibold shadow-inner'
                  : 'text-zinc-400 hover:text-zinc-200'
              }`}
            >
              {s.title}
            </button>
          ))}
        </div>

        {/* Input & Output Rationale Box */}
        <div className="space-y-3 font-mono text-xs">
          <div className="p-3 rounded-xl bg-zinc-950/80 border border-white/5">
            <span className="text-zinc-500 block mb-1">User Input:</span>
            <span className="text-zinc-200">"{current.query}"</span>
          </div>

          <div className="p-3.5 rounded-xl bg-purple-950/20 border border-purple-500/30">
            <div className="flex items-center justify-between mb-2">
              <span className="text-purple-400 font-semibold flex items-center gap-1">
                <Sparkles className="w-3.5 h-3.5" />
                Selected Edge:
              </span>
              <span className="px-2 py-0.5 rounded bg-purple-500/20 text-purple-300 font-bold flex items-center gap-1">
                {current.route}
                <ArrowRight className="w-3 h-3 text-purple-400" />
              </span>
            </div>

            <div className="text-zinc-300 leading-relaxed text-[11px]">
              <strong className="text-zinc-400">Rationale: </strong>
              {current.rationale}
            </div>
          </div>
        </div>
      </div>

      {/* Footer Baseline & Anomaly Guard */}
      <div className="mt-4 pt-3 border-t border-white/5 flex items-center justify-between text-[11px] font-mono">
        <span className="text-zinc-500">Latency: {current.latencyMs}ms</span>
        {current.anomaly ? (
          <span className="flex items-center gap-1 text-rose-400 font-medium">
            <AlertTriangle className="w-3.5 h-3.5" />
            Distribution Spike (+3.2&sigma;)
          </span>
        ) : (
          <span className="flex items-center gap-1 text-emerald-400">
            <CheckCircle2 className="w-3.5 h-3.5" />
            Baseline Validated
          </span>
        )}
      </div>
    </div>
  );
};
export default DecisionRationaleCard;
