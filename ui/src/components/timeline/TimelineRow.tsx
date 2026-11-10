import React, { useMemo } from 'react';
import { TimelineRowItem, formatDuration } from './useTimelineLayout';
import { SpanBadge, getSpanCategory } from './SpanBadge';
import {
  ChevronDown,
  ChevronRight,
  AlertCircle,
  Layers,
  HelpCircle,
  Activity,
  CircleDot,
  AlertTriangle,
  GitBranch,
  Server,
  Scale,
} from 'lucide-react';
import { useBreakpointStore, hasBreakpoint } from '../../state/breakpointStore';
import { useAnomalyStore } from '../../state/anomalyStore';
import { useSpanStore } from '../../state/spanStore';
import { findEvaluationForSpan } from '../../types/judge';
import {
  getAnomaliesForSpan,
  getHighestSeverity,
  formatFlagTypeLabel,
  extractRationaleFromSpan,
} from '../../types/anomalies';

interface TimelineRowProps {
  item: TimelineRowItem;
  isSelected?: boolean;
  onSelect?: (spanId: string) => void;
  onToggleExpand?: (spanId: string) => void;
}

export const TimelineRow: React.FC<TimelineRowProps> = ({
  item,
  isSelected = false,
  onSelect,
  onToggleExpand,
}) => {
  const { span, depth, hasChildren, isExpanded, childCount, isOrphan, isInFlight, durationMs, startOffsetMs, leftPercent, widthPercent } = item;
  const categoryInfo = getSpanCategory(span);
  const isError = span.status?.toUpperCase() === 'ERROR';
  const model = span.attributes?.['gen_ai.request.model'];
  const mcpServer = span.attributes?.['agentloupe.mcp.server'] as string | undefined;
  const mcpTool = (span.attributes?.['agentloupe.mcp.tool_name'] || span.attributes?.['gen_ai.tool.name']) as string | undefined;
  const eventCount = span.events?.length || 0;

  const breakpoints = useBreakpointStore((state) => state.breakpoints);
  const toggleBreakpoint = useBreakpointStore((state) => state.toggleBreakpoint);

  const anomaliesList = useAnomalyStore((state) => state.anomalies);
  const rationalesList = useAnomalyStore((state) => state.rationales);

  const spanAnomalies = useMemo(() => {
    return getAnomaliesForSpan(span, anomaliesList);
  }, [span, anomaliesList]);

  const spanRationale = useMemo(() => {
    const fromStore = rationalesList.find((r) => r.span_id === span.span_id);
    return fromStore || extractRationaleFromSpan(span);
  }, [span, rationalesList]);

  const allSpans = useSpanStore((state) => state.spans);
  const spanEval = useMemo(() => findEvaluationForSpan(span, allSpans), [span, allSpans]);

  const hasAnomaly = spanAnomalies.length > 0;
  const highestSeverity = getHighestSeverity(spanAnomalies);

  const nodeName =
    (span.attributes?.['agentloupe.node.name'] as string) ||
    (span.attributes?.['gen_ai.operation.name'] === 'node' ? span.name : null);

  const isBp = hasBreakpoint(breakpoints, nodeName);

  const handleBreakpointClick = (e: React.MouseEvent) => {
    e.stopPropagation();
    if (nodeName) {
      toggleBreakpoint(nodeName);
    }
  };

  const handleRowClick = () => {
    onSelect?.(span.span_id);
  };

  const handleChevronClick = (e: React.MouseEvent) => {
    e.stopPropagation();
    onToggleExpand?.(span.span_id);
  };

  const formattedDuration = isInFlight ? 'running...' : formatDuration(durationMs);
  const formattedOffset = `+${formatDuration(startOffsetMs)}`;

  const tooltipText = [
    `Span: ${span.name}`,
    `ID: ${span.span_id}`,
    `Kind: ${categoryInfo.label}`,
    `Start Offset: ${formattedOffset}`,
    `Duration: ${formattedDuration}`,
    `Status: ${span.status || 'UNSET'}`,
    model ? `Model: ${model}` : null,
    mcpServer ? `MCP Server: ${mcpServer}` : null,
    mcpTool ? `MCP Tool: ${mcpTool}` : null,
    isOrphan ? 'Note: Missing parent span (rendered at root)' : null,
    spanRationale ? `Rationale: ${spanRationale.reason}${spanRationale.selected_edge ? ` -> ${spanRationale.selected_edge}` : ''}` : null,
    hasAnomaly ? `Anomaly (${highestSeverity?.toUpperCase()}): ${spanAnomalies.map((a) => a.detail_text).join('; ')}` : null,
  ]
    .filter(Boolean)
    .join('\n');

  const rowClasses = [
    'timeline-row',
    isSelected ? 'timeline-row-selected' : '',
    isError ? 'timeline-row-error' : '',
    hasAnomaly ? (highestSeverity === 'critical' ? 'timeline-row-critical' : 'timeline-row-warning') : '',
  ]
    .filter(Boolean)
    .join(' ');

  return (
    <div
      id={`timeline-row-${span.span_id}`}
      data-span-id={span.span_id}
      className={rowClasses}
      onClick={handleRowClick}
      title={tooltipText}
    >
      {/* Left Column: Tree Hierarchy, Badges, and Span Info */}
      <div className="timeline-info-cell">
        <div
          className="timeline-indent-wrapper"
          style={{ paddingLeft: `${depth * 18}px` }}
        >
          {/* Chevron expand/collapse or alignment placeholder */}
          {hasChildren ? (
            <button
              type="button"
              className="timeline-chevron-btn"
              onClick={handleChevronClick}
              aria-label={isExpanded ? 'Collapse sub-tree' : 'Expand sub-tree'}
            >
              {isExpanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
            </button>
          ) : (
            <span className="timeline-chevron-spacer" />
          )}

          {/* Span Semantic Badge */}
          <SpanBadge span={span} />

          {/* Breakpoint toggle button for nodes */}
          {nodeName && (
            <button
              type="button"
              className={`timeline-bp-toggle ${isBp ? 'bp-active' : ''}`}
              onClick={handleBreakpointClick}
              title={isBp ? `Remove breakpoint before '${nodeName}'` : `Set breakpoint before '${nodeName}'`}
              aria-label={isBp ? `Remove breakpoint before '${nodeName}'` : `Set breakpoint before '${nodeName}'`}
            >
              <CircleDot size={12} />
            </button>
          )}

          {/* Span Name */}
          <span className="timeline-span-name" title={span.name}>
            {span.name}
          </span>

          {/* Model Tag if present */}
          {model && (
            <span className="badge-model timeline-model-tag" title={`Model: ${model}`}>
              {model}
            </span>
          )}

          {/* MCP Server/Tool Tag if present */}
          {(mcpServer || mcpTool) && (
            <span
              className="timeline-mcp-tag"
              title={`MCP: ${mcpServer ? `server=${mcpServer}` : ''}${mcpServer && mcpTool ? ', ' : ''}${mcpTool ? `tool=${mcpTool}` : ''}`}
            >
              <Server size={10} style={{ marginRight: 3 }} />
              {mcpServer ? `${mcpServer}:${mcpTool || 'tool'}` : mcpTool}
            </span>
          )}

          {/* Orphan indicator */}
          {isOrphan && (
            <span className="timeline-orphan-tag" title="Missing parent span (rendered at root)">
              <HelpCircle size={10} style={{ marginRight: 2 }} />
              orphan
            </span>
          )}

          {/* Event count tag if any events recorded */}
          {eventCount > 0 && (
            <span className="timeline-events-tag" title={`${eventCount} span events recorded`}>
              <Layers size={11} style={{ marginRight: 2 }} />
              {eventCount}
            </span>
          )}

          {/* Decision Rationale Indicator */}
          {spanRationale && (
            <span
              className="timeline-rationale-tag"
              title={`Decision Rationale: ${spanRationale.reason}${spanRationale.selected_edge ? ` (-> ${spanRationale.selected_edge})` : ''}`}
            >
              <GitBranch size={11} style={{ marginRight: 2 }} />
              route
            </span>
          )}

          {/* LLM Judge Evaluation Indicator */}
          {spanEval && span.name !== 'gen_ai.evaluation' && (
            <span
              className={`timeline-eval-tag ${spanEval.score >= 0.7 ? 'eval-pass' : 'eval-fail'}`}
              title={`LLM Judge: ${spanEval.score.toFixed(2)} (${spanEval.label.toUpperCase()})\n${spanEval.rationale}`}
            >
              <Scale size={10} style={{ marginRight: 2 }} />
              {spanEval.score.toFixed(2)}
            </span>
          )}

          {/* Anomaly Badge */}
          {hasAnomaly && (
            <span
              className={`timeline-anomaly-tag anomaly-${highestSeverity || 'warning'}`}
              title={spanAnomalies.map((a) => `[${a.severity.toUpperCase()}] ${formatFlagTypeLabel(a.flag_type)}: ${a.detail_text}`).join('\n')}
            >
              <AlertTriangle size={11} style={{ marginRight: 2 }} />
              <span>{spanAnomalies[0].flag_type === 'runaway_loop' ? 'LOOP' : 'SPIKE'}</span>
              {spanAnomalies.length > 1 && (
                <span className="anomaly-counter-sub">+{spanAnomalies.length - 1}</span>
              )}
            </span>
          )}

          {/* Collapsed descendants count pill */}
          {!isExpanded && hasChildren && (
            <span
              className="timeline-collapsed-tag"
              onClick={handleChevronClick}
              title={`Click to expand ${childCount} nested ${childCount === 1 ? 'span' : 'spans'}`}
            >
              +{childCount}
            </span>
          )}

          {/* Error Tag */}
          {isError && (
            <span className="timeline-error-tag" title={`Error: ${span.status_message || 'Span failed'}`}>
              <AlertCircle size={11} style={{ marginRight: 2 }} />
              ERROR
            </span>
          )}

          {/* In-Flight Live Indicator */}
          {isInFlight && (
            <span className="timeline-inflight-tag" title="In flight (executing live)">
              <Activity size={11} className="animate-pulse" style={{ marginRight: 2 }} />
              live
            </span>
          )}

          {/* Duration text */}
          <span
            className={`timeline-duration-label mono ${isInFlight ? 'text-cyan animate-pulse' : 'text-muted'}`}
          >
            {formattedDuration}
          </span>
        </div>
      </div>

      {/* Right Column: Waterfall Bar Track */}
      <div className="timeline-bar-cell">
        <div className="timeline-bar-track">
          <div
            className={`timeline-bar ${categoryInfo.barBgClass} ${
              isInFlight ? 'bar-in-flight' : ''
            } ${isError ? 'bar-error' : ''}`}
            style={{
              left: `${leftPercent}%`,
              width: `${widthPercent}%`,
            }}
          >
            {/* Show duration inside or right next to bar */}
            {widthPercent > 12 && (
              <span className="timeline-bar-inner-text mono">
                {formattedDuration}
              </span>
            )}
          </div>
          {widthPercent <= 12 && (
            <span
              className="timeline-bar-outside-text mono"
              style={{
                left: `calc(${leftPercent + widthPercent}% + 6px)`,
              }}
            >
              {formattedDuration}
            </span>
          )}
        </div>
      </div>
    </div>
  );
};
