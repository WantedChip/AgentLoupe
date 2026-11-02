import React, { useState } from 'react';
import { Check, Copy, Terminal } from 'lucide-react';

export const TerminalSnippet: React.FC = () => {
  const [activeTab, setActiveTab] = useState<'pip' | 'uv' | 'poetry' | 'clone'>('pip');
  const [copied, setCopied] = useState(false);

  const commands = {
    pip: 'pip install agentloupe',
    uv: 'uv add agentloupe',
    poetry: 'poetry add agentloupe',
    clone: 'git clone https://github.com/agentloupe/agentloupe.git',
  };

  const currentCmd = commands[activeTab];

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(currentCmd);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // fallback
    }
  };

  return (
    <div className="w-full max-w-xl mx-auto rounded-xl bg-zinc-900/90 border border-white/10 shadow-2xl backdrop-blur-md overflow-hidden text-left">
      {/* Terminal Title Bar */}
      <div className="flex items-center justify-between px-4 py-2.5 bg-zinc-950/80 border-b border-white/5">
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full bg-rose-500/80" />
          <div className="w-3 h-3 rounded-full bg-amber-500/80" />
          <div className="w-3 h-3 rounded-full bg-emerald-500/80" />
          <span className="ml-2 text-xs font-mono text-zinc-400 flex items-center gap-1.5">
            <Terminal className="w-3.5 h-3.5 text-cyan-400" />
            quickstart
          </span>
        </div>

        {/* Package Manager Tabs */}
        <div className="flex items-center gap-1 bg-zinc-900 rounded-lg p-0.5 border border-white/5 text-[11px] font-mono">
          {(['pip', 'uv', 'poetry', 'clone'] as const).map((tab) => (
            <button
              key={tab}
              type="button"
              onClick={() => setActiveTab(tab)}
              className={`px-2.5 py-1 rounded-md transition-colors ${
                activeTab === tab
                  ? 'bg-zinc-800 text-cyan-400 font-semibold shadow-sm'
                  : 'text-zinc-400 hover:text-zinc-200'
              }`}
            >
              {tab}
            </button>
          ))}
        </div>
      </div>

      {/* Terminal Command Line */}
      <div className="flex items-center justify-between p-4 font-mono text-sm">
        <div className="flex items-center gap-2 overflow-x-auto text-zinc-200">
          <span className="text-emerald-400 select-none">$</span>
          <span className="text-zinc-100">{currentCmd}</span>
          <span className="w-2 h-4 bg-cyan-400 animate-pulse inline-block" />
        </div>

        <button
          type="button"
          onClick={handleCopy}
          aria-label="Copy install command"
          className="ml-4 flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-200 hover:text-white text-xs transition-colors shrink-0 border border-white/5"
        >
          {copied ? (
            <>
              <Check className="w-3.5 h-3.5 text-emerald-400" />
              <span className="text-emerald-400 font-medium">Copied!</span>
            </>
          ) : (
            <>
              <Copy className="w-3.5 h-3.5 text-zinc-400" />
              <span>Copy</span>
            </>
          )}
        </button>
      </div>
    </div>
  );
};
export default TerminalSnippet;
