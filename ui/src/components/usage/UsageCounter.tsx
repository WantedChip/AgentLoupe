import React, { useState, useRef, useEffect } from 'react';
import { useUsageStore } from '../../state/usageStore';
import { useSpanStore } from '../../state/spanStore';
import { formatTokens, formatCost } from '../../lib/pricing';
import { Coins, ChevronDown, X, Info, Layers, Filter } from 'lucide-react';

export const UsageCounter: React.FC = () => {
  const [isOpen, setIsOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  const {
    totalInputTokens,
    totalOutputTokens,
    totalTokens,
    totalCostUsd,
    hasUnknownCost,
    totalCalls,
    perModelUsage,
    scopedRunId,
    setScopedRunId,
  } = useUsageStore();

  const spans = useSpanStore((state) => state.spans);
  const activeRunId = useSpanStore((state) => state.runId);

  // Extract unique runs from spans
  const availableRuns = React.useMemo(() => {
    const runSet = new Set<string>();
    for (const span of spans) {
      if (span.run_id) {
        runSet.add(span.run_id);
      }
    }
    return Array.from(runSet);
  }, [spans]);

  // Click outside to dismiss popover
  useEffect(() => {
    if (!isOpen) return;

    const handleClickOutside = (e: MouseEvent) => {
      if (
        containerRef.current &&
        !containerRef.current.contains(e.target as Node)
      ) {
        setIsOpen(false);
      }
    };

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setIsOpen(false);
      }
    };

    document.addEventListener('mousedown', handleClickOutside);
    document.addEventListener('keydown', handleKeyDown);

    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [isOpen]);

  const modelsList = Object.values(perModelUsage);

  const getProviderBadgeClass = (provider: string): string => {
    switch (provider) {
      case 'openai':
        return 'provider-badge-openai';
      case 'anthropic':
        return 'provider-badge-anthropic';
      case 'google':
        return 'provider-badge-google';
      case 'deepseek':
        return 'provider-badge-deepseek';
      case 'meta':
        return 'provider-badge-meta';
      case 'mistral':
        return 'provider-badge-mistral';
      case 'qwen':
        return 'provider-badge-qwen';
      case 'xai':
        return 'provider-badge-xai';
      case 'amazon':
        return 'provider-badge-amazon';
      case 'microsoft':
        return 'provider-badge-microsoft';
      case 'cohere':
        return 'provider-badge-cohere';
      case 'perplexity':
        return 'provider-badge-perplexity';
      case 'xiaomi':
        return 'provider-badge-xiaomi';
      case 'minimax':
        return 'provider-badge-minimax';
      case 'nvidia':
        return 'provider-badge-nvidia';
      case 'zhipu':
        return 'provider-badge-zhipu';
      case 'moonshot':
        return 'provider-badge-moonshot';
      case 'nous':
        return 'provider-badge-nous';
      case 'ai21':
        return 'provider-badge-ai21';
      default:
        return 'provider-badge-other';
    }
  };

  return (
    <div className="usage-hud-container" ref={containerRef}>
      {/* Compact Always-Visible Header HUD Button */}
      <button
        type="button"
        className={`usage-hud-button ${isOpen ? 'active' : ''}`}
        onClick={() => setIsOpen(!isOpen)}
        aria-expanded={isOpen}
        aria-haspopup="dialog"
        title="Token and cost telemetry summary (click for breakdown)"
      >
        <div className="usage-hud-item tokens-badge">
          <Coins size={14} className="usage-hud-icon" />
          <span className="usage-hud-val">{formatTokens(totalTokens)}</span>
          <span className="usage-hud-lbl">tokens</span>
        </div>

        <span className="usage-hud-divider" />

        <div className="usage-hud-item cost-badge">
          <span className="usage-est-prefix">~est.</span>
          <span className="usage-hud-val">{formatCost(totalCostUsd)}</span>
          {hasUnknownCost && (
            <span
              className="usage-unknown-flag"
              title="Includes unpriced model tokens (+?)"
            >
              (+?)
            </span>
          )}
        </div>

        <ChevronDown
          size={13}
          className={`usage-hud-chevron ${isOpen ? 'open' : ''}`}
        />
      </button>

      {/* Breakdown Popover Card */}
      {isOpen && (
        <div
          className="usage-popover"
          role="dialog"
          aria-label="Token & Cost Breakdown"
        >
          {/* Popover Header */}
          <div className="usage-popover-header">
            <div className="usage-popover-title-row">
              <div className="usage-popover-icon-box">
                <Coins size={16} />
              </div>
              <div>
                <h3 className="usage-popover-title">Token & Cost Breakdown</h3>
                <p className="usage-popover-subtitle">
                  Aggregated telemetry across model invocations
                </p>
              </div>
            </div>

            <button
              type="button"
              className="usage-popover-close-btn"
              onClick={() => setIsOpen(false)}
              aria-label="Close usage breakdown"
            >
              <X size={15} />
            </button>
          </div>

          {/* Run Filter Controls (if multiple runs exist) */}
          {availableRuns.length > 1 && (
            <div className="usage-run-scope-bar">
              <div className="usage-run-scope-label">
                <Filter size={12} />
                <span>Run Scope:</span>
              </div>
              <div className="usage-run-scope-chips">
                <button
                  type="button"
                  className={`run-scope-chip ${!scopedRunId || scopedRunId === 'all' ? 'active' : ''}`}
                  onClick={() => setScopedRunId(null)}
                >
                  All Runs ({availableRuns.length})
                </button>
                {availableRuns.map((r) => (
                  <button
                    key={r}
                    type="button"
                    className={`run-scope-chip ${scopedRunId === r ? 'active' : ''}`}
                    onClick={() => setScopedRunId(r)}
                    title={r}
                  >
                    {r === activeRunId ? 'Current (' : ''}
                    {r.length > 8 ? `${r.substring(0, 8)}…` : r}
                    {r === activeRunId ? ')' : ''}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Quick Stats Grid */}
          <div className="usage-stats-grid">
            <div className="usage-stat-card">
              <div className="usage-stat-label">Total Invocations</div>
              <div className="usage-stat-number">{totalCalls}</div>
              <div className="usage-stat-sub">
                across {modelsList.length} model{modelsList.length === 1 ? '' : 's'}
              </div>
            </div>

            <div className="usage-stat-card">
              <div className="usage-stat-label">Input Tokens</div>
              <div className="usage-stat-number">{formatTokens(totalInputTokens)}</div>
              <div className="usage-stat-sub mono">
                {totalInputTokens.toLocaleString()}
              </div>
            </div>

            <div className="usage-stat-card">
              <div className="usage-stat-label">Output Tokens</div>
              <div className="usage-stat-number">{formatTokens(totalOutputTokens)}</div>
              <div className="usage-stat-sub mono">
                {totalOutputTokens.toLocaleString()}
              </div>
            </div>

            <div className="usage-stat-card highlight">
              <div className="usage-stat-label">Estimated Cost</div>
              <div className="usage-stat-number">
                {formatCost(totalCostUsd)}
                {hasUnknownCost && <span className="usage-unknown-tag">+?</span>}
              </div>
              <div className="usage-stat-sub">
                {hasUnknownCost ? 'Partial unpriced models' : 'Standard list rates'}
              </div>
            </div>
          </div>

          {/* Model Breakdown Table */}
          <div className="usage-table-wrapper">
            {modelsList.length === 0 ? (
              <div className="usage-empty-state">
                <Layers size={28} className="usage-empty-icon" />
                <div className="usage-empty-text">No LLM token usage recorded</div>
                <p className="usage-empty-sub">
                  Captured spans with token usage or chat operations will appear here.
                </p>
              </div>
            ) : (
              <table className="usage-breakdown-table">
                <thead>
                  <tr>
                    <th>Model / Provider</th>
                    <th className="align-right">Calls</th>
                    <th className="align-right">Input</th>
                    <th className="align-right">Output</th>
                    <th className="align-right">Total Tokens</th>
                    <th className="align-right">Est. Cost</th>
                  </tr>
                </thead>
                <tbody>
                  {modelsList.map((m) => (
                    <tr key={m.normalizedModel}>
                      <td>
                        <div className="model-cell">
                          <span className={`provider-badge ${getProviderBadgeClass(m.provider)}`}>
                            {m.provider}
                          </span>
                          <span className="model-name" title={`Raw model: ${m.model}`}>
                            {m.displayName}
                          </span>
                        </div>
                      </td>
                      <td className="mono align-right">{m.calls}</td>
                      <td className="mono align-right" title={`${m.inputTokens.toLocaleString()} input tokens`}>
                        {formatTokens(m.inputTokens)}
                      </td>
                      <td className="mono align-right" title={`${m.outputTokens.toLocaleString()} output tokens`}>
                        {formatTokens(m.outputTokens)}
                      </td>
                      <td className="mono align-right font-medium" title={`${m.totalTokens.toLocaleString()} total tokens`}>
                        {formatTokens(m.totalTokens)}
                      </td>
                      <td className="mono align-right">
                        {m.isKnown && m.costUsd !== null ? (
                          <span className="cost-known">{formatCost(m.costUsd)}</span>
                        ) : (
                          <span
                            className="cost-unknown-badge"
                            title="Pricing not in static lookup table for this model"
                          >
                            Unknown (+?)
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
                <tfoot>
                  <tr>
                    <td className="font-semibold">Totals</td>
                    <td className="mono align-right font-semibold">{totalCalls}</td>
                    <td className="mono align-right font-semibold">{formatTokens(totalInputTokens)}</td>
                    <td className="mono align-right font-semibold">{formatTokens(totalOutputTokens)}</td>
                    <td className="mono align-right font-semibold">{formatTokens(totalTokens)}</td>
                    <td className="mono align-right font-semibold">
                      <span className="cost-total">
                        {formatCost(totalCostUsd)}
                        {hasUnknownCost && ' (+?)'}
                      </span>
                    </td>
                  </tr>
                </tfoot>
              </table>
            )}
          </div>

          {/* Footer Disclaimer */}
          <div className="usage-popover-footer">
            <Info size={13} className="disclaimer-icon" />
            <span className="disclaimer-text">
              Estimates based on standard list pricing; prompt caching, batching, and volume discounts may apply.
            </span>
          </div>
        </div>
      )}
    </div>
  );
};
