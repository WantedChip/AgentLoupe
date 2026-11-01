import React from 'react';
import { TimelineRowItem, formatDuration } from './useTimelineLayout';
import { SpanBadge, getSpanCategory } from './SpanBadge';
import { ChevronDown, ChevronRight, AlertCircle, Layers, HelpCircle, Activity, CircleDot } from 'lucide-react';
import { useBreakpointStore, hasBreakpoint } from '../../state/breakpointStore';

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
  const eventCount = span.events?.length || 0;

  const breakpoints = useBreakpointStore((state) => state.breakpoints);
  const toggleBreakpoint = useBreakpointStore((state) => state.toggleBreakpoint);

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
    isOrphan ? 'Note: Missing parent span (rendered at root)' : null,
  ]
    .filter(Boolean)
    .join('\n');

  return (
    <div
      className={`timeline-row ${isSelected ? 'timeline-row-selected' : ''} ${isError ? 'timeline-row-error' : ''}`}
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
