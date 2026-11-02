import React, { useState } from 'react';
import { RotateCcw, Play, Pause, FastForward, Rewind, Check } from 'lucide-react';

interface StepState {
  step: number;
  nodeName: string;
  timestamp: string;
  diffSummary: string;
  stateDelta: { key: string; value: string; type: 'added' | 'modified' | 'unchanged' }[];
}

const STEPS: StepState[] = [
  {
    step: 1,
    nodeName: '__start__',
    timestamp: '00:00.000',
    diffSummary: 'Initial input captured into channels',
    stateDelta: [
      { key: 'messages', value: '[UserMessage("Fix auth middleware")]', type: 'added' },
      { key: 'attempt', value: '1', type: 'added' },
    ],
  },
  {
    step: 2,
    nodeName: 'analyzer_agent',
    timestamp: '00:00.412',
    diffSummary: 'AST parsed. Vulnerability identified.',
    stateDelta: [
      { key: 'messages', value: '[UserMessage, AIMessage("Identified CVE-2026-11")]', type: 'modified' },
      { key: 'vulnerability_found', value: 'true', type: 'added' },
      { key: 'attempt', value: '1', type: 'unchanged' },
    ],
  },
  {
    step: 3,
    nodeName: 'decision_router',
    timestamp: '00:00.825',
    diffSummary: 'Selected remediation strategy',
    stateDelta: [
      { key: 'selected_tool', value: '"patch_auth_session"', type: 'added' },
      { key: 'confidence', value: '0.98', type: 'added' },
      { key: 'vulnerability_found', value: 'true', type: 'unchanged' },
    ],
  },
  {
    step: 4,
    nodeName: 'mcp_patch_tool',
    timestamp: '00:01.350',
    diffSummary: 'Patch applied to tests/auth.py',
    stateDelta: [
      { key: 'files_modified', value: '["src/auth.py", "tests/auth.py"]', type: 'added' },
      { key: 'tests_passed', value: 'true', type: 'added' },
    ],
  },
  {
    step: 5,
    nodeName: '__end__',
    timestamp: '00:01.710',
    diffSummary: 'Execution completed. Checkpoint saved.',
    stateDelta: [
      { key: 'status', value: '"SUCCESS_VERIFIED"', type: 'added' },
      { key: 'total_tokens', value: '1,420 tokens ($0.0035)', type: 'added' },
    ],
  },
];

export const ReplayScrubberCard: React.FC = () => {
  const [currentStepIdx, setCurrentStepIdx] = useState(2); // Step 3 active by default
  const [isPlaying, setIsPlaying] = useState(false);

  const step = STEPS[currentStepIdx];

  const handleNext = () => {
    setCurrentStepIdx((prev) => Math.min(prev + 1, STEPS.length - 1));
  };

  const handlePrev = () => {
    setCurrentStepIdx((prev) => Math.max(prev - 1, 0));
  };

  return (
    <div className="h-full flex flex-col justify-between p-6 rounded-2xl bg-zinc-900/60 border border-white/10 hover:border-cyan-500/30 transition-all duration-300 backdrop-blur-sm group">
      <div>
        {/* Header */}
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <div className="p-2 rounded-xl bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
              <RotateCcw className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-base font-semibold text-zinc-100 flex items-center gap-1.5">
                Zero-Infra Replay & Fork
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-cyan-500/20 text-cyan-300 border border-cyan-500/30">
                  Myers Diff
                </span>
              </h3>
              <p className="text-xs text-zinc-400">Scrub backward and inspect state at any step.</p>
            </div>
          </div>

          <div className="text-right font-mono text-xs text-zinc-400">
            Step <span className="text-cyan-400 font-bold">{step.step}</span> of {STEPS.length}
          </div>
        </div>

        {/* Step Slider / Scrubber */}
        <div className="mb-4">
          <div className="flex items-center justify-between mb-1.5 text-[11px] font-mono text-zinc-400">
            <span>Node: <strong className="text-zinc-200">{step.nodeName}</strong></span>
            <span>+{step.timestamp}</span>
          </div>

          <input
            type="range"
            min={0}
            max={STEPS.length - 1}
            value={currentStepIdx}
            onChange={(e) => setCurrentStepIdx(Number(e.target.value))}
            className="w-full accent-cyan-400 cursor-pointer bg-zinc-800 rounded-lg h-2"
          />

          <div className="flex justify-between mt-1 text-[10px] font-mono text-zinc-500">
            <span>Start</span>
            <span>Analyzer</span>
            <span>Router</span>
            <span>MCP Tool</span>
            <span>Finish</span>
          </div>
        </div>

        {/* State Delta Tree / Diff View */}
        <div className="p-3.5 rounded-xl bg-zinc-950/80 border border-white/5 font-mono text-xs space-y-2">
          <div className="flex items-center justify-between text-zinc-500 text-[10px] border-b border-white/5 pb-1">
            <span>State Channel Diff (Myers LCS)</span>
            <span className="text-cyan-400">{step.diffSummary}</span>
          </div>

          <div className="space-y-1 text-[11px] max-h-32 overflow-y-auto">
            {step.stateDelta.map((d, i) => (
              <div key={i} className="flex items-start gap-1.5">
                <span className={
                  d.type === 'added' ? 'text-emerald-400 font-bold' :
                  d.type === 'modified' ? 'text-cyan-400 font-bold' : 'text-zinc-600'
                }>
                  {d.type === 'added' ? '+' : d.type === 'modified' ? '~' : ' '}
                </span>
                <span className="text-zinc-400">{d.key}:</span>
                <span className={d.type === 'added' ? 'text-emerald-300' : d.type === 'modified' ? 'text-cyan-200' : 'text-zinc-500'}>
                  {d.value}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Scrubber Controls */}
      <div className="mt-4 pt-3 border-t border-white/5 flex items-center justify-between">
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={handlePrev}
            disabled={currentStepIdx === 0}
            className="p-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 disabled:opacity-40 text-zinc-300 transition-colors"
          >
            <Rewind className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            onClick={handleNext}
            disabled={currentStepIdx === STEPS.length - 1}
            className="p-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 disabled:opacity-40 text-zinc-300 transition-colors"
          >
            <FastForward className="w-3.5 h-3.5" />
          </button>
        </div>

        <span className="text-[11px] font-mono text-emerald-400 flex items-center gap-1">
          <Check className="w-3.5 h-3.5" />
          LangGraph interrupt() pause &amp; fork ready
        </span>
      </div>
    </div>
  );
};
export default ReplayScrubberCard;
