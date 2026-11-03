import React, { useState } from 'react';
import { usePlaygroundStore } from '../../state/playgroundStore';
import { MessageRole } from '../../types/playground';
import {
  Play,
  RotateCcw,
  Plus,
  Trash2,
  ChevronUp,
  ChevronDown,
  Copy,
  Check,
  Cpu,
  Clock,
  Zap,
  Sparkles,
  AlertCircle,
  HelpCircle,
  Sliders,
  ShieldAlert,
  Columns,
  Eye,
  EyeOff,
} from 'lucide-react';

export interface PlaygroundPanelProps {
  onClose?: () => void;
}

export const PlaygroundPanel: React.FC<PlaygroundPanelProps> = ({ onClose }) => {
  const {
    model,
    provider,
    temperature,
    maxTokens,
    topP,
    baseUrl,
    apiKey,
    messages,
    originalModel,
    originalCompletion,
    originalLatencyMs,
    originalUsage,
    isSubmitting,
    response,
    error,
    setModel,
    setProvider,
    setTemperature,
    setMaxTokens,
    setTopP,
    setBaseUrl,
    setApiKey,
    updateMessage,
    addMessage,
    removeMessage,
    moveMessage,
    resetToOriginal,
    refire,
    clearError,
  } = usePlaygroundStore();

  const [showAdvanced, setShowAdvanced] = useState<boolean>(false);
  const [showApiKey, setShowApiKey] = useState<boolean>(false);
  const [copiedOriginal, setCopiedOriginal] = useState<boolean>(false);
  const [copiedReplayed, setCopiedReplayed] = useState<boolean>(false);
  const [viewMode, setViewMode] = useState<'split' | 'tabs'>('split');
  const [activeCompareTab, setActiveCompareTab] = useState<'replayed' | 'original'>('replayed');

  const handleCopy = async (text: string, type: 'original' | 'replayed') => {
    try {
      await navigator.clipboard.writeText(text);
      if (type === 'original') {
        setCopiedOriginal(true);
        setTimeout(() => setCopiedOriginal(false), 2000);
      } else {
        setCopiedReplayed(true);
        setTimeout(() => setCopiedReplayed(false), 2000);
      }
    } catch (err) {
      console.error('Failed to copy to clipboard:', err);
    }
  };

  const calculateLatencyDelta = () => {
    if (!response || originalLatencyMs === null || originalLatencyMs === undefined) {
      return null;
    }
    const deltaMs = response.latency_ms - originalLatencyMs;
    const isFaster = deltaMs < 0;
    const percent = originalLatencyMs > 0 ? Math.round((Math.abs(deltaMs) / originalLatencyMs) * 100) : 0;
    return {
      deltaMs: Math.round(deltaMs),
      isFaster,
      percent,
    };
  };

  const latencyDelta = calculateLatencyDelta();

  return (
    <div className="playground-panel">
      {/* Parameter Control Bar */}
      <div className="playground-params-bar">
        <div className="playground-params-row">
          {/* Provider Selector */}
          <div className="param-item">
            <label htmlFor="pg-provider" className="param-label">
              Provider
            </label>
            <select
              id="pg-provider"
              className="param-select"
              value={provider}
              onChange={(e) => setProvider(e.target.value)}
              disabled={isSubmitting}
            >
              <option value="openai">OpenAI</option>
              <option value="anthropic">Anthropic</option>
              <option value="ollama">Ollama (Local)</option>
              <option value="openai_compatible">OpenAI Compatible (vLLM / Proxy)</option>
            </select>
          </div>

          {/* Model Name */}
          <div className="param-item param-item-model">
            <label htmlFor="pg-model" className="param-label">
              Model
            </label>
            <input
              id="pg-model"
              type="text"
              className="param-input mono"
              value={model}
              onChange={(e) => setModel(e.target.value)}
              placeholder="e.g. gpt-4o, claude-3-5-sonnet, llama3.2"
              disabled={isSubmitting}
            />
          </div>

          {/* Temperature */}
          <div className="param-item">
            <label htmlFor="pg-temperature" className="param-label">
              Temperature
            </label>
            <input
              id="pg-temperature"
              type="number"
              step="0.05"
              min="0"
              max="2"
              className="param-input mono"
              value={temperature ?? ''}
              onChange={(e) =>
                setTemperature(e.target.value === '' ? null : parseFloat(e.target.value))
              }
              placeholder="default"
              disabled={isSubmitting}
            />
          </div>

          {/* Max Output Tokens */}
          <div className="param-item">
            <label htmlFor="pg-max-tokens" className="param-label">
              Max Tokens
            </label>
            <input
              id="pg-max-tokens"
              type="number"
              step="64"
              min="1"
              max="128000"
              className="param-input mono"
              value={maxTokens ?? ''}
              onChange={(e) =>
                setMaxTokens(e.target.value === '' ? null : parseInt(e.target.value, 10))
              }
              placeholder="default"
              disabled={isSubmitting}
            />
          </div>

          {/* Top P */}
          <div className="param-item">
            <label htmlFor="pg-top-p" className="param-label">
              Top P
            </label>
            <input
              id="pg-top-p"
              type="number"
              step="0.05"
              min="0"
              max="1"
              className="param-input mono"
              value={topP ?? ''}
              onChange={(e) => setTopP(e.target.value === '' ? null : parseFloat(e.target.value))}
              placeholder="default"
              disabled={isSubmitting}
            />
          </div>

          {/* Advanced Toggle Button */}
          <div className="param-item param-item-toggle">
            <button
              type="button"
              className={`param-advanced-btn ${showAdvanced ? 'active' : ''}`}
              onClick={() => setShowAdvanced(!showAdvanced)}
              title="Configure Custom Base URL or Explicit API Key"
            >
              <Sliders size={13} />
              <span>Advanced</span>
            </button>
          </div>
        </div>

        {/* Collapsible Advanced Credentials & Base URL settings */}
        {showAdvanced && (
          <div className="playground-advanced-drawer">
            <div className="advanced-field">
              <label htmlFor="pg-base-url" className="param-label">
                Base URL (Optional)
              </label>
              <input
                id="pg-base-url"
                type="text"
                className="param-input mono"
                placeholder={
                  provider === 'ollama'
                    ? 'http://localhost:11434/v1'
                    : 'https://api.openai.com/v1 (or proxy endpoint)'
                }
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                disabled={isSubmitting}
              />
              <span className="param-hint">
                Overrides default provider endpoint. For Ollama, defaults to http://localhost:11434/v1.
              </span>
            </div>

            <div className="advanced-field">
              <label htmlFor="pg-api-key" className="param-label">
                API Key Override (Optional)
              </label>
              <div className="password-input-group">
                <input
                  id="pg-api-key"
                  type={showApiKey ? 'text' : 'password'}
                  className="param-input mono"
                  placeholder="Leave empty to use active env vars or OS keychain"
                  value={apiKey}
                  onChange={(e) => setApiKey(e.target.value)}
                  disabled={isSubmitting}
                />
                <button
                  type="button"
                  className="password-toggle-btn"
                  onClick={() => setShowApiKey(!showApiKey)}
                  title={showApiKey ? 'Hide API Key' : 'Reveal API Key'}
                  aria-label={showApiKey ? 'Hide API Key' : 'Reveal API Key'}
                >
                  {showApiKey ? <EyeOff size={13} /> : <Eye size={13} />}
                </button>
              </div>
              <span className="param-hint">
                If omitted, AgentLoupe automatically resolves keys via environment variables
                (OPENAI_API_KEY, ANTHROPIC_API_KEY) or OS keychain.
              </span>
            </div>
          </div>
        )}
      </div>

      {/* Error Banner */}
      {error && (
        <div className="playground-error-banner" role="alert">
          <AlertCircle size={15} className="error-icon" />
          <div className="error-text">
            <strong>Re-fire Failed:</strong> {error}
          </div>
          <button
            type="button"
            className="error-dismiss-btn"
            onClick={clearError}
            aria-label="Dismiss Error"
          >
            ×
          </button>
        </div>
      )}

      {/* Split Work Area: Left Messages Editor, Right Comparative Viewer */}
      <div className="playground-workspace">
        {/* Left Column: Editable Message List */}
        <section className="playground-messages-section" aria-label="Editable Prompt Messages">
          <div className="section-header">
            <div className="section-title-group">
              <span className="section-title">Prompt Messages</span>
              <span className="message-count-badge mono">{messages.length}</span>
            </div>

            <div className="section-actions">
              <button
                type="button"
                className="add-message-btn"
                onClick={() => addMessage('user', '')}
                disabled={isSubmitting}
                title="Add a new message to the prompt"
              >
                <Plus size={13} />
                <span>Add Message</span>
              </button>
            </div>
          </div>

          <div className="playground-messages-list">
            {messages.map((msg, idx) => (
              <div key={idx} className={`playground-message-card role-${msg.role}`}>
                <div className="message-card-header">
                  <div className="message-role-group">
                    <select
                      className={`message-role-select role-${msg.role}`}
                      value={msg.role}
                      onChange={(e) =>
                        updateMessage(idx, { role: e.target.value as MessageRole })
                      }
                      disabled={isSubmitting}
                      aria-label={`Message ${idx + 1} role`}
                    >
                      <option value="system">system</option>
                      <option value="user">user</option>
                      <option value="assistant">assistant</option>
                      <option value="tool">tool</option>
                    </select>
                    <span className="message-index mono">#{idx + 1}</span>
                  </div>

                  <div className="message-card-actions">
                    <button
                      type="button"
                      className="msg-action-btn"
                      onClick={() => moveMessage(idx, 'up')}
                      disabled={idx === 0 || isSubmitting}
                      title="Move message up"
                      aria-label="Move up"
                    >
                      <ChevronUp size={13} />
                    </button>
                    <button
                      type="button"
                      className="msg-action-btn"
                      onClick={() => moveMessage(idx, 'down')}
                      disabled={idx === messages.length - 1 || isSubmitting}
                      title="Move message down"
                      aria-label="Move down"
                    >
                      <ChevronDown size={13} />
                    </button>
                    <button
                      type="button"
                      className="msg-action-btn delete-btn"
                      onClick={() => removeMessage(idx)}
                      disabled={isSubmitting}
                      title="Delete message"
                      aria-label="Delete message"
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                </div>

                <div className="message-card-body">
                  <textarea
                    className="message-textarea mono"
                    value={msg.content}
                    onChange={(e) => updateMessage(idx, { content: e.target.value })}
                    placeholder={`Enter ${msg.role} content...`}
                    rows={Math.min(10, Math.max(3, msg.content.split('\n').length))}
                    disabled={isSubmitting}
                  />
                </div>
              </div>
            ))}
          </div>

          {/* Action Bar */}
          <div className="playground-action-bar">
            <button
              type="button"
              className={`refire-btn ${isSubmitting ? 'submitting' : ''}`}
              onClick={() => refire()}
              disabled={isSubmitting}
              title="Re-fire prompt against LLM provider (Ctrl/Cmd + Enter)"
            >
              {isSubmitting ? (
                <>
                  <RotateCcw size={14} className="animate-spin" />
                  <span>Re-firing Prompt…</span>
                </>
              ) : (
                <>
                  <Play size={14} fill="currentColor" />
                  <span>Re-fire Prompt</span>
                  <kbd className="kbd-shortcut">⌘↵</kbd>
                </>
              )}
            </button>

            <button
              type="button"
              className="reset-btn"
              onClick={resetToOriginal}
              disabled={isSubmitting}
              title="Reset prompt and parameters back to exact recorded values"
            >
              <RotateCcw size={13} />
              <span>Reset to Original</span>
            </button>

            {onClose && (
              <button
                type="button"
                className="close-panel-btn"
                onClick={onClose}
                disabled={isSubmitting}
              >
                Close
              </button>
            )}
          </div>
        </section>

        {/* Right Column: Comparative Response Viewer */}
        <section
          className="playground-comparison-section"
          aria-label="Original vs Replayed Comparison"
        >
          <div className="section-header">
            <div className="section-title-group">
              <span className="section-title">Response Comparison</span>
              {response && (
                <span className="status-pill status-ready">
                  <Sparkles size={11} style={{ marginRight: 3 }} />
                  Replayed
                </span>
              )}
            </div>

            <div className="view-mode-toggle">
              <button
                type="button"
                className={`mode-toggle-btn ${viewMode === 'split' ? 'active' : ''}`}
                onClick={() => setViewMode('split')}
                title="Side-by-side view"
              >
                <Columns size={12} />
                <span>Side by Side</span>
              </button>
              <button
                type="button"
                className={`mode-toggle-btn ${viewMode === 'tabs' ? 'active' : ''}`}
                onClick={() => setViewMode('tabs')}
                title="Tabbed view"
              >
                <span>Tabs</span>
              </button>
            </div>
          </div>

          {/* Tab buttons for narrow/tabbed view */}
          {viewMode === 'tabs' && (
            <div className="comparison-tabs-header">
              <button
                type="button"
                className={`compare-tab-btn ${activeCompareTab === 'replayed' ? 'active' : ''}`}
                onClick={() => setActiveCompareTab('replayed')}
              >
                <span>Replayed Response</span>
                {response && <span className="tab-dot" />}
              </button>
              <button
                type="button"
                className={`compare-tab-btn ${activeCompareTab === 'original' ? 'active' : ''}`}
                onClick={() => setActiveCompareTab('original')}
              >
                <span>Original Recorded</span>
              </button>
            </div>
          )}

          {/* Comparison Cards Grid */}
          <div className={`comparison-cards-grid view-${viewMode}`}>
            {/* Card 1: Original Recorded Response */}
            {(viewMode === 'split' || activeCompareTab === 'original') && (
              <div className="comparison-card original-card">
                <div className="comparison-card-header">
                  <div className="card-badge-row">
                    <span className="comparison-badge badge-original">
                      ORIGINAL (Captured)
                    </span>
                    {originalModel && (
                      <span className="badge-model mono">{originalModel}</span>
                    )}
                  </div>

                  <div className="card-metrics-row">
                    {originalLatencyMs !== null && originalLatencyMs !== undefined && (
                      <span className="metric-pill latency-pill mono" title="Recorded execution duration">
                        <Clock size={11} style={{ marginRight: 3 }} />
                        {Math.round(originalLatencyMs)} ms
                      </span>
                    )}

                    {originalUsage?.total_tokens !== null &&
                      originalUsage?.total_tokens !== undefined && (
                        <span className="metric-pill tokens-pill mono" title="Total tokens consumed">
                          <Zap size={11} style={{ marginRight: 3 }} />
                          {originalUsage.total_tokens} tokens
                        </span>
                      )}

                    {originalCompletion && (
                      <button
                        type="button"
                        className={`card-copy-btn ${copiedOriginal ? 'copied' : ''}`}
                        onClick={() => handleCopy(originalCompletion, 'original')}
                        title="Copy original response text"
                        aria-label="Copy original text"
                      >
                        {copiedOriginal ? <Check size={12} /> : <Copy size={12} />}
                      </button>
                    )}
                  </div>
                </div>

                <div className="comparison-card-body">
                  {originalCompletion ? (
                    <pre className="completion-content mono">{originalCompletion}</pre>
                  ) : (
                    <div className="empty-response-placeholder">
                      <HelpCircle size={24} className="text-muted" />
                      <p>No completion text was recorded on this span.</p>
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* Card 2: Replayed Response */}
            {(viewMode === 'split' || activeCompareTab === 'replayed') && (
              <div className="comparison-card replayed-card">
                <div className="comparison-card-header">
                  <div className="card-badge-row">
                    <span className="comparison-badge badge-replayed">
                      REPLAYED (New)
                    </span>
                    {response && (
                      <span className="badge-model mono">{response.model}</span>
                    )}
                  </div>

                  <div className="card-metrics-row">
                    {response && (
                      <>
                        <span className="metric-pill latency-pill mono" title="New round-trip latency">
                          <Clock size={11} style={{ marginRight: 3 }} />
                          {Math.round(response.latency_ms)} ms
                        </span>

                        {latencyDelta && (
                          <span
                            className={`metric-pill delta-pill mono ${
                              latencyDelta.isFaster ? 'faster' : 'slower'
                            }`}
                            title={`Latency delta vs original: ${
                              latencyDelta.isFaster ? 'faster' : 'slower'
                            }`}
                          >
                            {latencyDelta.deltaMs > 0
                              ? `+${latencyDelta.deltaMs} ms`
                              : `${latencyDelta.deltaMs} ms`}
                            {latencyDelta.percent > 0 ? ` (${latencyDelta.percent}%)` : ''}
                          </span>
                        )}

                        {response.usage?.total_tokens !== null &&
                          response.usage?.total_tokens !== undefined && (
                            <span
                              className="metric-pill tokens-pill mono"
                              title={`Tokens: In ${response.usage.input_tokens ?? 0} | Out ${
                                response.usage.output_tokens ?? 0
                              } | Total ${response.usage.total_tokens}`}
                            >
                              <Zap size={11} style={{ marginRight: 3 }} />
                              {response.usage.total_tokens} tokens
                            </span>
                          )}

                        {response.completion?.finish_reason && (
                          <span className="finish-reason-pill mono">
                            {response.completion.finish_reason}
                          </span>
                        )}

                        <button
                          type="button"
                          className={`card-copy-btn ${copiedReplayed ? 'copied' : ''}`}
                          onClick={() => handleCopy(response.completion.content, 'replayed')}
                          title="Copy replayed response text"
                          aria-label="Copy replayed text"
                        >
                          {copiedReplayed ? <Check size={12} /> : <Copy size={12} />}
                        </button>
                      </>
                    )}
                  </div>
                </div>

                <div className="comparison-card-body">
                  {isSubmitting ? (
                    <div className="replaying-loader">
                      <RotateCcw size={28} className="animate-spin text-cyan" />
                      <p className="loading-title">Re-firing prompt against {provider}…</p>
                      <p className="loading-desc">
                        Dispatching {messages.length} messages to model <code>{model}</code>
                      </p>
                    </div>
                  ) : response ? (
                    <div className="replayed-content-wrapper">
                      <pre className="completion-content mono">
                        {response.completion.content}
                      </pre>

                      {/* Token Breakdown Footer */}
                      <div className="token-breakdown-bar mono">
                        <span className="token-part">
                          Prompt:{' '}
                          <strong>{response.usage.input_tokens ?? '—'}</strong>
                        </span>
                        <span className="token-divider">/</span>
                        <span className="token-part">
                          Completion:{' '}
                          <strong>{response.usage.output_tokens ?? '—'}</strong>
                        </span>
                        <span className="token-divider">/</span>
                        <span className="token-part">
                          Total:{' '}
                          <strong>{response.usage.total_tokens ?? '—'}</strong>
                        </span>
                      </div>
                    </div>
                  ) : (
                    <div className="empty-response-placeholder">
                      <Cpu size={28} className="text-muted" />
                      <p className="placeholder-title">No replayed response yet</p>
                      <p className="placeholder-desc">
                        Edit messages or parameters above and click <strong>"Re-fire Prompt"</strong>{' '}
                        to test this prompt against the LLM provider.
                      </p>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>

          {/* Trace Immutability Notice */}
          <div className="trace-safety-footer">
            <ShieldAlert size={12} className="safety-icon" />
            <span className="safety-text">
              <strong>Trace is immutable:</strong> Re-firing executes an isolated prompt in the
              Playground. Original trace spans and pipeline states are strictly preserved.
            </span>
          </div>
        </section>
      </div>
    </div>
  );
};
