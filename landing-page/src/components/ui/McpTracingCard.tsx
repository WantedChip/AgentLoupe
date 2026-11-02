import React, { useState } from 'react';
import { Cpu, ShieldCheck, Key, Eye, EyeOff } from 'lucide-react';

export const McpTracingCard: React.FC = () => {
  const [showRedacted, setShowRedacted] = useState(false);

  return (
    <div className="h-full flex flex-col justify-between p-6 rounded-2xl bg-zinc-900/60 border border-white/10 hover:border-emerald-500/30 transition-all duration-300 backdrop-blur-sm group">
      <div>
        {/* Header */}
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <div className="p-2 rounded-xl bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
              <Cpu className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-base font-semibold text-zinc-100 flex items-center gap-1.5">
                MCP Tool Trace Propagation
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                  SEP-414
                </span>
              </h3>
              <p className="text-xs text-zinc-400">Nested Model Context Protocol JSON-RPC spans.</p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => setShowRedacted(!showRedacted)}
            className="flex items-center gap-1 text-[11px] font-mono text-zinc-400 hover:text-zinc-200 px-2 py-1 rounded bg-zinc-800/80 border border-white/5 transition-colors"
          >
            {showRedacted ? <EyeOff className="w-3 h-3 text-cyan-400" /> : <Eye className="w-3 h-3 text-zinc-400" />}
            <span>{showRedacted ? 'Mask Keys' : 'Inspect Redaction'}</span>
          </button>
        </div>

        {/* JSON-RPC W3C Metadata Display */}
        <div className="space-y-2.5 font-mono text-xs">
          <div className="p-3 rounded-xl bg-zinc-950/80 border border-white/5 overflow-x-auto">
            <div className="flex items-center justify-between text-zinc-500 text-[10px] mb-1">
              <span>W3C Traceparent Header (Injected)</span>
              <span className="text-emerald-400 font-semibold">span.kind = client</span>
            </div>
            <code className="text-[11px] text-cyan-300">
              traceparent: 00-4bf92f3577b34da6a3ce-00f067aa0ba902b7-01
            </code>
          </div>

          <div className="p-3 rounded-xl bg-zinc-950/80 border border-white/5 space-y-1.5 text-[11px]">
            <div className="flex items-center justify-between">
              <span className="text-zinc-400 font-bold">Method: tools/call</span>
              <span className="px-1.5 py-0.5 rounded bg-emerald-500/10 text-emerald-300 text-[10px]">
                github_fetch_pr
              </span>
            </div>

            <div className="text-zinc-300">
              <span className="text-zinc-500">params: </span>
              {`{ "repo": "agentloupe", "auth": `}
              <span className={showRedacted ? "text-rose-400 font-bold" : "text-emerald-400"}>
                {showRedacted ? '"ghp_8Fk9201948x..."' : '"[REDACTED_API_KEY]"'}
              </span>
              {`, "pr": 42 }`}
            </div>
          </div>
        </div>
      </div>

      {/* Footer Features */}
      <div className="mt-4 pt-3 border-t border-white/5 flex items-center justify-between text-[11px] font-mono">
        <span className="flex items-center gap-1.5 text-zinc-400">
          <Key className="w-3.5 h-3.5 text-cyan-400" />
          Irreversible regex pre-storage redaction
        </span>
        <span className="flex items-center gap-1 text-emerald-400">
          <ShieldCheck className="w-3.5 h-3.5" />
          Safe for Team Diffs
        </span>
      </div>
    </div>
  );
};
export default McpTracingCard;
