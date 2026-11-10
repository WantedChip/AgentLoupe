import React, { useState, useMemo, useEffect } from 'react';
import { Span } from '../../types/span';
import { SpanBadge } from '../timeline/SpanBadge';
import { formatDuration, toMs } from '../timeline/useTimelineLayout';
import {
  Copy,
  Check,
  X,
  Activity,
  AlertCircle,
  Clock,
  Layers,
  Hash,
  CircleDot,
  GitFork,
  Compass,
  ArrowRight,
  AlertTriangle,
  Shield,
  Play,
  Scale,
} from 'lucide-react';
import { renderStringWithRedaction } from './AttributeTree';
import { useBreakpointStore, hasBreakpoint } from '../../state/breakpointStore';
import { useAnomalyStore } from '../../state/anomalyStore';
import { usePlaygroundStore } from '../../state/playgroundStore';
import { useJudgeStore } from '../../state/judgeStore';
import { useSpanStore } from '../../state/spanStore';
import { findEvaluationForSpan } from '../../types/judge';
import { isPlaygroundEligible } from '../../types/playground';
import { isStandaloneMode } from '../../lib/standaloneBundle';
import {
  AnomalyFlag,
  DecisionRationale,
  getAnomaliesForSpan,
  formatFlagTypeLabel,
  formatMetricDetail,
  extractRationaleFromSpan,
} from '../../types/anomalies';

export interface SpanHeaderProps {
  span: Span;
  rationale?: DecisionRationale | null;
  anomalies?: AnomalyFlag[];
  onClose?: () => void;
  onCopyRawJson?: () => void;
  onFork?: (span: Span) => void;
  onOpenPlayground?: (span: Span) => void;
}

/**
 * Formats nanosecond or millisecond timestamps into local ISO-like time strings (HH:mm:ss.SSS).
 */
export function formatSpanTimestamp(time: number | null | undefined): string {
  if (time === null || time === undefined) return '—';
  const ms = toMs(time);
  const date = new Date(ms);
  const pad = (n: number, z = 2) => ('00' + n).slice(-z);
  return `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}.${pad(date.getMilliseconds(), 3)}`;
}

/**
 * Formats full date string (YYYY-MM-DD HH:mm:ss).
 */
export function formatSpanFullDate(time: number | null | undefined): string {
  if (time === null || time === undefined) return '—';
  const ms = toMs(time);
  const date = new Date(ms);
  return date.toLocaleString();
}

export const SpanHeader: React.FC<SpanHeaderProps> = ({
  span,
  rationale,
  anomalies,
  onClose,
  onCopyRawJson,
  onFork,
  onOpenPlayground,
}) => {
  const [copied, setCopied] = useState(false);
  const [copiedId, setCopiedId] = useState<'span' | 'trace' | null>(null);

  const anomaliesList = useAnomalyStore((state) => state.anomalies);
  const rationalesList = useAnomalyStore((state) => state.rationales);

  const judgeConfig = useJudgeStore((state) => state.config);
  const evaluatingSpanId = useJudgeStore((state) => state.evaluatingSpanId);
  const judgeError = useJudgeStore((state) => state.error);
  const allSpans = useSpanStore((state) => state.spans);

  useEffect(() => {
    if (!judgeConfig && !isStandaloneMode()) {
      useJudgeStore.getState().fetchConfig();
    }
  }, [judgeConfig]);

  const evalData = useMemo(() => findEvaluationForSpan(span, allSpans), [span, allSpans]);
  const isEvaluating = evaluatingSpanId === span.span_id;

  const activeRationale = useMemo(() => {
    if (rationale !== undefined) return rationale;
    const fromStore = rationalesList.find((r) => r.span_id === span.span_id);
    return fromStore || extractRationaleFromSpan(span);
  }, [span, rationale, rationalesList]);

  const activeAnomalies = useMemo(() => {
    if (anomalies !== undefined) return anomalies;
    return getAnomaliesForSpan(span, anomaliesList);
  }, [span, anomaliesList, anomalies]);

  const nodeName =
    (span.attributes?.['agentloupe.node.name'] as string) ||
    (span.attributes?.['gen_ai.operation.name'] === 'node' ? span.name : null);

  const checkpointId =
    (span.attributes?.['agentloupe.checkpoint_id'] as string) ||
    (span.attributes?.['agentloupe.step'] !== undefined ? `step_${span.attributes['agentloupe.step']}` : null);

  const breakpoints = useBreakpointStore((state) => state.breakpoints);
  const toggleBreakpoint = useBreakpointStore((state) => state.toggleBreakpoint);
  const isBp = hasBreakpoint(breakpoints, nodeName);

  const isInFlight = !span.end_time;
  const isError = span.status?.toUpperCase() === 'ERROR';
  const isOk = span.status?.toUpperCase() === 'OK';

  const startMs = toMs(span.start_time);
  const endMs = span.end_time ? toMs(span.end_time) : Date.now();
  const durationMs = Math.max(0, endMs - startMs);

  const model =
    (span.attributes?.['gen_ai.request.model'] as string) ||
    (span.attributes?.['gen_ai.system'] as string) ||
    null;

  const hasRedaction = useMemo(() => {
    try {
      const str = JSON.stringify(span.attributes || {});
      return str.includes('[REDACTED:');
    } catch {
      return false;
    }
  }, [span.attributes]);

  const eventCount = span.events?.length || 0;

  const handleCopy = async () => {
    try {
      const json = JSON.stringify(span, null, 2);
      await navigator.clipboard.writeText(json);
      setCopied(true);
      onCopyRawJson?.();
      setTimeout(() => setCopied(false), 2000);
    } catch (err) {
      console.error('Failed to copy span JSON to clipboard:', err);
    }
  };

  const handleCopyId = async (type: 'span' | 'trace', text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(type);
      setTimeout(() => setCopiedId(null), 1500);
    } catch (err) {
      console.error(`Failed to copy ${type} ID:`, err);
    }
  };

  return (
    <div className="inspector-header">
      {/* Top Action Row: Name, Status & Close Button */}
      <div className="inspector-header-top">
        <div className="inspector-title-group">
          <SpanBadge span={span} />
          <h3 className="inspector-span-name" title={span.name}>
            {span.name}
          </h3>
          {hasRedaction && (
            <span
              className="inspector-redacted-badge"
              title="PII Redacted: sensitive values were stripped pre-storage"
            >
              <Shield size={11} className="text-rose" />
              <span>Redacted</span>
            </span>
          )}
        </div>

        <div className="inspector-header-actions">
          {/* Breakpoint toggle button for nodes */}
          {nodeName && (
            <button
              type="button"
              className={`inspector-header-action-btn bp-btn ${isBp ? 'bp-active' : ''}`}
              onClick={() => toggleBreakpoint(nodeName)}
              title={isBp ? `Remove breakpoint before '${nodeName}'` : `Set breakpoint before '${nodeName}'`}
              aria-label={isBp ? `Remove breakpoint before '${nodeName}'` : `Set breakpoint before '${nodeName}'`}
            >
              <CircleDot size={13} />
              <span>{isBp ? 'Breakpoint Set' : 'Breakpoint'}</span>
            </button>
          )}

          {/* Fork button */}
          {(checkpointId || nodeName) && onFork && !isStandaloneMode() && (
            <button
              type="button"
              className="inspector-header-action-btn fork-btn"
              onClick={() => onFork(span)}
              title="Fork a new run from this checkpoint"
              aria-label="Fork Run from Checkpoint"
            >
              <GitFork size={13} />
              <span>Fork</span>
            </button>
          )}

          {/* Playground button: strictly visible ONLY on qualifying chat spans in live mode */}
          {isPlaygroundEligible(span) && !isStandaloneMode() && (
            <button
              type="button"
              className="inspector-header-action-btn playground-btn"
              onClick={() => {
                if (onOpenPlayground) {
                  onOpenPlayground(span);
                } else {
                  usePlaygroundStore.getState().openPlayground(span, span.run_id);
                }
              }}
              title="Open prompt in Playground to edit and re-fire"
              aria-label="Open in Playground"
            >
              <Play size={13} fill="currentColor" />
              <span>Playground</span>
            </button>
          )}

          {/* LLM-as-Judge Trigger Button */}
          {judgeConfig?.enabled && !isStandaloneMode() && span.name !== 'gen_ai.evaluation' && (
            <button
              type="button"
              className={`inspector-header-action-btn judge-btn ${isEvaluating ? 'judge-evaluating' : ''}`}
              onClick={() => useJudgeStore.getState().evaluateSpan(span.trace_id, span.span_id)}
              disabled={isEvaluating}
              title={isEvaluating ? 'Evaluating span with LLM Judge...' : 'Evaluate with LLM Judge'}
              aria-label="Evaluate with LLM Judge"
            >
              <Scale size={13} className={isEvaluating ? 'animate-spin' : ''} />
              <span>{isEvaluating ? 'Evaluating...' : 'Judge'}</span>
            </button>
          )}

          {/* One-click Copy Raw JSON Button */}
          <button
            type="button"
            className={`inspector-copy-btn ${copied ? 'copied' : ''}`}
            onClick={handleCopy}
            title="Copy full span data as formatted JSON"
            aria-label="Copy raw JSON"
          >
            {copied ? (
              <>
                <Check size={13} className="text-emerald" />
                <span className="text-emerald">Copied!</span>
              </>
            ) : (
              <>
                <Copy size={13} />
                <span>Copy JSON</span>
              </>
            )}
          </button>

          {/* Close Drawer Button */}
          {onClose && (
            <button
              type="button"
              className="inspector-close-btn"
              onClick={onClose}
              title="Close inspector drawer"
              aria-label="Close Inspector"
            >
              <X size={16} />
            </button>
          )}
        </div>
      </div>

      {/* Status & Category Pills Row */}
      <div className="inspector-status-bar">
        {/* Status Tag */}
        {isInFlight ? (
          <span className="span-status-tag span-status-inflight" title="Span is executing live">
            <Activity size={12} className="animate-pulse" style={{ marginRight: 4 }} />
            IN-FLIGHT
          </span>
        ) : isError ? (
          <span className="span-status-tag span-status-error" title="Span failed with error">
            <AlertCircle size={12} style={{ marginRight: 4 }} />
            ERROR
          </span>
        ) : isOk ? (
          <span className="span-status-tag span-status-ok" title="Span completed successfully">
            <Check size={12} style={{ marginRight: 4 }} />
            OK
          </span>
        ) : (
          <span className="span-status-tag span-status-unset">
            {span.status || 'UNSET'}
          </span>
        )}

        {/* Model Tag */}
        {model && (
          <span className="badge-model inspector-model-badge" title={`Model: ${model}`}>
            {model}
          </span>
        )}

        {/* Duration Label */}
        <span
          className={`inspector-duration-tag mono ${
            isInFlight ? 'text-cyan animate-pulse' : ''
          }`}
          title={isInFlight ? 'Live elapsed duration' : `Duration: ${formatDuration(durationMs)}`}
        >
          <Clock size={12} style={{ marginRight: 4 }} />
          {isInFlight ? `${formatDuration(durationMs)} (running)` : formatDuration(durationMs)}
        </span>

        {/* Events Count */}
        {eventCount > 0 && (
          <span className="inspector-event-badge" title={`${eventCount} span events recorded`}>
            <Layers size={11} style={{ marginRight: 3 }} />
            {eventCount} {eventCount === 1 ? 'event' : 'events'}
          </span>
        )}

        {/* LLM Judge Evaluation Badge if evaluated */}
        {evalData && (
          <span
            className={`span-status-tag span-status-eval ${evalData.score >= 0.7 ? 'eval-pass' : 'eval-fail'}`}
            title={`LLM Judge: ${evalData.score.toFixed(2)} (${evalData.label.toUpperCase()})\n${evalData.rationale}`}
          >
            <Scale size={11} style={{ marginRight: 4 }} />
            {evalData.score.toFixed(2)} {evalData.label.toUpperCase()}
          </span>
        )}
      </div>

      {/* Judge Error Alert (if present) */}
      {judgeError && (
        <div className="inspector-judge-error-alert">
          <AlertCircle size={13} className="judge-error-icon" />
          <div className="judge-error-text">{judgeError}</div>
          <button
            type="button"
            className="judge-error-dismiss"
            onClick={() => useJudgeStore.getState().clearError()}
            title="Dismiss error"
          >
            ×
          </button>
        </div>
      )}

      {/* Error Message Alert (if present) */}
      {isError && span.status_message && (
        <div className="inspector-error-alert">
          <AlertCircle size={14} className="inspector-error-icon" />
          <div className="inspector-error-text">{span.status_message}</div>
        </div>
      )}

      {/* Decision Rationale Section (Progressive disclosure: rendered only when present) */}
      {activeRationale && activeRationale.reason && (
        <div className="inspector-rationale-section">
          <div className="inspector-rationale-header">
            <div className="rationale-header-title">
              <Compass size={14} className="rationale-compass-icon" />
              <span className="rationale-title-text">Decision Rationale</span>
            </div>
            <div className="rationale-header-pills">
              {activeRationale.selected_edge && (
                <span
                  className="rationale-edge-badge"
                  title={`Selected Edge Route: -> ${activeRationale.selected_edge}`}
                >
                  <ArrowRight size={11} style={{ marginRight: 3 }} />
                  <span>{activeRationale.selected_edge}</span>
                </span>
              )}
              {activeRationale.confidence !== null && activeRationale.confidence !== undefined && (
                <span
                  className="rationale-confidence-pill mono"
                  title={`Decision Confidence: ${(activeRationale.confidence * 100).toFixed(0)}%`}
                >
                  {activeRationale.confidence <= 1.0
                    ? `${(activeRationale.confidence * 100).toFixed(0)}% conf`
                    : `${activeRationale.confidence} conf`}
                </span>
              )}
            </div>
          </div>
          <div className="inspector-rationale-body">
            <p className="rationale-text">{renderStringWithRedaction(activeRationale.reason)}</p>
          </div>
        </div>
      )}

      {/* LLM-as-Judge Evaluation Section (Progressive disclosure: rendered only when evaluation exists) */}
      {evalData && (
        <div className="inspector-eval-section">
          <div className="inspector-eval-header">
            <div className="eval-header-title">
              <Scale size={14} className="eval-scale-icon" />
              <span className="eval-title-text">LLM Judge Evaluation</span>
            </div>
            <div className="eval-header-pills">
              <span
                className={`eval-score-pill mono ${evalData.score >= 0.7 ? 'score-pass' : 'score-fail'}`}
                title={`Evaluation Score: ${(evalData.score * 100).toFixed(0)}%`}
              >
                Score: {evalData.score.toFixed(2)}
              </span>
              <span
                className={`eval-label-pill ${evalData.score >= 0.7 ? 'label-pass' : 'label-fail'}`}
                title={`Verdict: ${evalData.label.toUpperCase()}`}
              >
                {evalData.label.toUpperCase()}
              </span>
              {evalData.model && (
                <span className="eval-model-pill mono" title={`Evaluator model: ${evalData.model}`}>
                  {evalData.model}
                </span>
              )}
              {evalData.judge_name && (
                <span className="eval-judge-name-pill" title={`Judge provider: ${evalData.judge_name}`}>
                  {evalData.judge_name}
                </span>
              )}
            </div>
          </div>
          <div className="inspector-eval-body">
            <p className="eval-rationale-text">{renderStringWithRedaction(evalData.rationale)}</p>
          </div>
        </div>
      )}

      {/* Anomaly Flags Section (Progressive disclosure: rendered only when anomalies exist) */}
      {activeAnomalies.length > 0 && (
        <div className="inspector-anomalies-section">
          <div className="inspector-anomalies-header">
            <div className="anomalies-header-title">
              <AlertTriangle size={14} className="anomalies-alert-icon" />
              <span>Anomaly Flags ({activeAnomalies.length})</span>
            </div>
          </div>
          <div className="inspector-anomalies-list">
            {activeAnomalies.map((flag) => {
              const isCritical = flag.severity === 'critical';
              return (
                <div
                  key={flag.id}
                  className={`anomaly-flag-card ${
                    isCritical ? 'anomaly-card-critical' : 'anomaly-card-warning'
                  }`}
                >
                  <div className="anomaly-card-top">
                    <span className={`anomaly-severity-badge severity-${flag.severity}`}>
                      {flag.severity.toUpperCase()}
                    </span>
                    <span className="anomaly-type-badge">
                      {formatFlagTypeLabel(flag.flag_type)}
                    </span>
                    {flag.node_id && (
                      <span className="anomaly-node-pill mono" title={`Node: ${flag.node_id}`}>
                        {flag.node_id}
                      </span>
                    )}
                  </div>
                  <div className="anomaly-detail-text">
                    {flag.detail_text || formatMetricDetail(flag)}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Key Metadata Grid */}
      <div className="inspector-meta-grid">
        {/* Start Time */}
        <div className="meta-item">
          <span className="meta-label">Start Time</span>
          <span className="meta-value mono" title={formatSpanFullDate(span.start_time)}>
            {formatSpanTimestamp(span.start_time)}
          </span>
        </div>

        {/* End Time */}
        <div className="meta-item">
          <span className="meta-label">End Time</span>
          <span className="meta-value mono" title={formatSpanFullDate(span.end_time)}>
            {span.end_time ? formatSpanTimestamp(span.end_time) : <span className="stat-muted">running...</span>}
          </span>
        </div>

        {/* Span ID */}
        <div className="meta-item">
          <span className="meta-label">Span ID</span>
          <span
            className="meta-value mono clickable-id"
            onClick={() => handleCopyId('span', span.span_id)}
            title="Click to copy Span ID"
          >
            <Hash size={10} style={{ marginRight: 2 }} />
            {span.span_id}
            {copiedId === 'span' && <span className="id-copied-pill">copied</span>}
          </span>
        </div>

        {/* Trace ID */}
        <div className="meta-item">
          <span className="meta-label">Trace ID</span>
          <span
            className="meta-value mono clickable-id"
            onClick={() => handleCopyId('trace', span.trace_id)}
            title="Click to copy Trace ID"
          >
            <Hash size={10} style={{ marginRight: 2 }} />
            {span.trace_id.substring(0, 16)}…
            {copiedId === 'trace' && <span className="id-copied-pill">copied</span>}
          </span>
        </div>

        {/* Parent Span ID */}
        {span.parent_span_id && (
          <div className="meta-item">
            <span className="meta-label">Parent Span ID</span>
            <span className="meta-value mono" title={span.parent_span_id}>
              {span.parent_span_id}
            </span>
          </div>
        )}
      </div>
    </div>
  );
};
