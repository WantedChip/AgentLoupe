import React, { useState } from 'react';
import { Code2, ExternalLink, Zap } from 'lucide-react';

export const VsCodeGutterCard: React.FC = () => {
  const [hoveredLine, setHoveredLine] = useState<number | null>(6);

  return (
    <div className="h-full flex flex-col justify-between p-6 rounded-2xl bg-zinc-900/60 border border-white/10 hover:border-cyan-500/30 transition-all duration-300 backdrop-blur-sm group">
      <div>
        {/* Header */}
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <div className="p-2 rounded-xl bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
              <Code2 className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-base font-semibold text-zinc-100 flex items-center gap-1.5">
                In-Editor Gutter Telemetry
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-cyan-500/20 text-cyan-300 border border-cyan-500/30">
                  VS Code & Cursor
                </span>
              </h3>
              <p className="text-xs text-zinc-400">Zero context switching. Inspect spans directly in code.</p>
            </div>
          </div>

          <span className="text-[11px] font-mono text-zinc-500 flex items-center gap-1">
            <span className="w-2 h-2 rounded-full bg-emerald-400 animate-ping" />
            Daemon Connected
          </span>
        </div>

        {/* Mock Editor Canvas with Interactive Gutter */}
        <div className="relative p-3.5 rounded-xl bg-zinc-950/90 border border-white/5 font-mono text-[11px] leading-relaxed overflow-hidden">
          {/* File Header */}
          <div className="text-[10px] text-zinc-500 border-b border-white/5 pb-1.5 mb-2 flex items-center justify-between">
            <span>agent_graph.py</span>
            <span className="text-zinc-600">LSP Symbol Provider Active</span>
          </div>

          {/* Code Lines with Gutter Badges */}
          <div className="space-y-0.5">
            <div className="flex items-center gap-3">
              <span className="text-zinc-600 w-4 text-right select-none">1</span>
              <span className="text-purple-400">from</span> <span className="text-zinc-200">langgraph.graph</span> <span className="text-purple-400">import</span> <span className="text-yellow-300">StateGraph</span>
            </div>
            <div className="flex items-center gap-3">
              <span className="text-zinc-600 w-4 text-right select-none">2</span>
              <span className="text-purple-400">from</span> <span className="text-zinc-200">agentloupe</span> <span className="text-purple-400">import</span> <span className="text-yellow-300">Loupe</span>
            </div>
            <div className="flex items-center gap-3">
              <span className="text-zinc-600 w-4 text-right select-none">3</span>
              <span className="text-zinc-500"># Gutter decorated via local WebSocket</span>
            </div>
            <div
              className="flex items-center gap-3 cursor-pointer hover:bg-zinc-900/80 rounded px-1 -mx-1"
              onMouseEnter={() => setHoveredLine(4)}
            >
              <span className="text-zinc-600 w-4 text-right select-none">4</span>
              <span className="w-2 h-2 rounded-full bg-emerald-400 shrink-0" title="Span executed: 142ms" />
              <span className="text-blue-400">@graph.node</span><span className="text-zinc-400">(</span><span className="text-emerald-300">"planner"</span><span className="text-zinc-400">)</span>
            </div>
            <div
              className="flex items-center gap-3 cursor-pointer hover:bg-zinc-900/80 rounded px-1 -mx-1"
              onMouseEnter={() => setHoveredLine(5)}
            >
              <span className="text-zinc-600 w-4 text-right select-none">5</span>
              <span className="w-2 h-2 rounded-full bg-purple-400 shrink-0" title="Router branch" />
              <span className="text-purple-400">def</span> <span className="text-yellow-300">router</span><span className="text-zinc-400">(state):</span>
            </div>
            <div
              className="flex items-center gap-3 cursor-pointer hover:bg-zinc-900/80 rounded px-1 -mx-1 bg-cyan-950/20"
              onMouseEnter={() => setHoveredLine(6)}
            >
              <span className="text-zinc-600 w-4 text-right select-none">6</span>
              <span className="w-2 h-2 rounded-full bg-cyan-400 shrink-0 animate-pulse" title="Active Inspection" />
              <span className="text-purple-400 ml-4">return</span> <span className="text-cyan-300">"mcp_code_tool"</span>
            </div>
          </div>

          {/* Hovered Gutter Tooltip */}
          {hoveredLine === 6 && (
            <div className="mt-3 p-2.5 rounded-lg bg-zinc-900/95 border border-cyan-500/40 shadow-xl text-[10px] space-y-1">
              <div className="flex items-center justify-between font-bold text-cyan-300">
                <span>[AgentLoupe Gutter Preview]</span>
                <span className="text-emerald-400">224ms &bull; $0.0018</span>
              </div>
              <div className="text-zinc-300">
                <strong>Edge Fired:</strong> <span className="text-purple-300">-&gt; mcp_code_tool</span> (conf: 0.94)
              </div>
              <div className="text-zinc-500">
                Click gutter icon to view interactive Myers diff in sidebar.
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Footer */}
      <div className="mt-4 pt-3 border-t border-white/5 flex items-center justify-between text-[11px] font-mono">
        <span className="text-zinc-400 flex items-center gap-1">
          <Zap className="w-3.5 h-3.5 text-cyan-400" />
          Works in VS Code, Cursor &amp; Windsurf
        </span>
        <span className="text-cyan-400 flex items-center gap-0.5 hover:underline cursor-pointer">
          Marketplace <ExternalLink className="w-3 h-3" />
        </span>
      </div>
    </div>
  );
};
export default VsCodeGutterCard;
