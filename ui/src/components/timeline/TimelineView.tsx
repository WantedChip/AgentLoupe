import React, { useState, useRef, useEffect, useCallback } from 'react';
import { Span } from '../../types/span';
import { useTimelineLayout, formatDuration } from './useTimelineLayout';
import { TimelineRow } from './TimelineRow';
import {
  ChevronsDownUp,
  ChevronsUpDown,
  Clock,
  Radio,
  ArrowDown,
  Layers,
  Filter,
} from 'lucide-react';

interface TimelineViewProps {
  spans: Span[];
  selectedSpanId?: string | null;
  selectedRunId?: string | null;
  onSelectSpan?: (spanId: string) => void;
  onSelectRun?: (runId: string) => void;
}

export const TimelineView: React.FC<TimelineViewProps> = ({
  spans,
  selectedSpanId: externalSelectedId,
  selectedRunId: externalSelectedRunId,
  onSelectSpan,
  onSelectRun,
}) => {
  const [internalSelectedId, setInternalSelectedId] = useState<string | null>(null);
  const activeSelectedId = externalSelectedId !== undefined ? externalSelectedId : internalSelectedId;

  const [internalSelectedRunId, setInternalSelectedRunId] = useState<string>('all');
  const activeRunId =
    externalSelectedRunId !== undefined && externalSelectedRunId !== null
      ? externalSelectedRunId
      : internalSelectedRunId;

  const scrollContainerRef = useRef<HTMLDivElement>(null);

  // Smart sticky-tail states
  const [isAtBottom, setIsAtBottom] = useState<boolean>(true);
  const [newSpansBelowCount, setNewSpansBelowCount] = useState<number>(0);
  const prevRowCountRef = useRef<number>(0);

  const {
    rows,
    totalDurationMs,
    timeTicks,
    runs,
    toggleExpand,
    expandAll,
    collapseAll,
  } = useTimelineLayout(spans, activeRunId);


  // Auto-scroll logic: scroll down if at bottom, pause and count new spans if user scrolled up
  useEffect(() => {
    const el = scrollContainerRef.current;
    if (!el) return;

    if (isAtBottom) {
      el.scrollTop = el.scrollHeight;
    } else {
      const diff = rows.length - prevRowCountRef.current;
      if (diff > 0) {
        setNewSpansBelowCount((prev) => prev + diff);
      }
    }
    prevRowCountRef.current = rows.length;
  }, [rows.length, isAtBottom]);

  // Handle user scroll events to detect sticky-tail state
  const handleScroll = useCallback(() => {
    const el = scrollContainerRef.current;
    if (!el) return;

    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    // 35px threshold accounts for minor pixel rounding / subpixel rendering
    const atBottom = distanceFromBottom <= 35;

    setIsAtBottom(atBottom);
    if (atBottom) {
      setNewSpansBelowCount(0);
    }
  }, []);

  const scrollToBottom = useCallback(() => {
    const el = scrollContainerRef.current;
    if (el) {
      el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' });
    }
    setIsAtBottom(true);
    setNewSpansBelowCount(0);
  }, []);

  const handleSelect = (spanId: string) => {
    setInternalSelectedId(spanId);
    onSelectSpan?.(spanId);
  };

  return (
    <div className="timeline-container">
      {/* Timeline Controls & Filter Toolbar */}
      <div className="timeline-toolbar">
        <div className="timeline-toolbar-left">
          {/* Run Selection Dropdown */}
          {runs.length > 0 && (
            <div className="run-selector-wrapper">
              <Filter size={13} className="run-selector-icon" />
              <select
                className="run-selector-select"
                value={activeRunId}
                onChange={(e) => {
                  setInternalSelectedRunId(e.target.value);
                  onSelectRun?.(e.target.value);
                }}
                aria-label="Filter timeline by execution run"
              >
                <option value="all">All Runs ({runs.length})</option>
                {runs.map((r) => {
                  const isRunReplayed = spans.some(
                    (s) => s.run_id === r && s.attributes?.['agentloupe.source'] === 'replayed'
                  );
                  return (
                    <option key={r} value={r}>
                      Run: {r.substring(0, 12)}…{isRunReplayed ? ' [REPLAY]' : ''}
                    </option>
                  );
                })}
              </select>
            </div>
          )}

          {/* Tree Expansion Controls */}
          <div className="tree-controls">
            <button
              type="button"
              className="timeline-btn"
              onClick={expandAll}
              title="Expand all nested spans"
            >
              <ChevronsUpDown size={13} style={{ marginRight: 4 }} />
              Expand All
            </button>
            <button
              type="button"
              className="timeline-btn"
              onClick={collapseAll}
              title="Collapse all parent spans"
            >
              <ChevronsDownUp size={13} style={{ marginRight: 4 }} />
              Collapse All
            </button>
          </div>
        </div>

        <div className="timeline-toolbar-right">
          <div className="timeline-stat-pill">
            <Layers size={13} className="stat-label" />
            <span className="stat-value">{rows.length}</span>
            <span className="stat-label">spans</span>
          </div>

          <div className="timeline-stat-pill">
            <Clock size={13} className="stat-label" />
            <span className="stat-value">{formatDuration(totalDurationMs)}</span>
            <span className="stat-label">total duration</span>
          </div>
        </div>
      </div>

      {/* Main Waterfall Panel */}
      <div className="timeline-waterfall-panel">
        {/* Waterfall Header: Left Hierarchy label + Right Time Axis Ruler */}
        <div className="timeline-header-row">
          <div className="timeline-info-header">
            <span>Trace Hierarchy &amp; Spans</span>
          </div>

          <div className="timeline-ruler-header">
            <div className="timeline-ruler-track">
              {timeTicks.map((tick) => (
                <div
                  key={tick.percent}
                  className="timeline-ruler-tick"
                  style={{ left: `${tick.percent}%` }}
                >
                  <span className="timeline-ruler-label mono">{tick.label}</span>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Scrollable Tree-Table Body */}
        <div
          ref={scrollContainerRef}
          className="timeline-scroll-container"
          onScroll={handleScroll}
        >
          {rows.length === 0 ? (
            <div className="timeline-empty-state">
              <Radio size={40} className="empty-icon animate-pulse" />
              <div className="empty-title">No spans in current view</div>
              <p className="empty-desc">
                {spans.length === 0
                  ? 'Waiting for agent telemetry to stream...'
                  : 'No spans match the selected run filter.'}
              </p>
            </div>
          ) : (
            <div className="timeline-rows-container">
              {/* Background vertical grid guide lines aligning with 25%, 50%, 75%, 100% ticks */}
              <div className="timeline-grid-overlay" aria-hidden="true">
                {timeTicks.map((tick) => (
                  <div
                    key={tick.percent}
                    className="timeline-grid-line"
                    style={{ left: `${tick.percent}%` }}
                  />
                ))}
              </div>

              {/* Render hierarchical rows in treeOrder */}
              {rows.map((item) => (
                <TimelineRow
                  key={item.span.span_id}
                  item={item}
                  isSelected={item.span.span_id === activeSelectedId}
                  onSelect={handleSelect}
                  onToggleExpand={toggleExpand}
                />
              ))}
            </div>
          )}

          {/* Smart Sticky-Tail Resume Pill */}
          {!isAtBottom && newSpansBelowCount > 0 && (
            <div className="sticky-tail-container">
              <button
                type="button"
                className="sticky-tail-pill"
                onClick={scrollToBottom}
                aria-label="Scroll to bottom and resume live tracking"
              >
                <ArrowDown size={14} className="animate-bounce" />
                <span>
                  {newSpansBelowCount} new {newSpansBelowCount === 1 ? 'span' : 'spans'} below
                </span>
                <span className="sticky-tail-resume-hint">Click to resume</span>
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
