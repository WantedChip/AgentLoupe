import React, { useState, useMemo, useEffect } from 'react';
import { Span } from '../../types/span';
import { resolveSelectedSpan } from '../../state/selectionStore';
import { useAnomalyStore } from '../../state/anomalyStore';
import { SpanHeader, formatSpanTimestamp } from './SpanHeader';
import { AttributeTree } from './AttributeTree';
import { formatDuration, toMs } from '../timeline/useTimelineLayout';
import {
  FileText,
  Layers,
  Server,
  Code,
  MousePointerClick,
  Copy,
  Check,
  AlertCircle,
  Activity,
  X,
} from 'lucide-react';

export type InspectorTab = 'attributes' | 'events' | 'resource' | 'raw';

export interface StateInspectorProps {
  spans: Span[];
  selectedSpanId: string | null;
  selectedNodeId: string | null;
  isOpen: boolean;
  onClose?: () => void;
  onFork?: (span: Span) => void;
  onOpenPlayground?: (span: Span) => void;
}

export const StateInspector: React.FC<StateInspectorProps> = ({
  spans,
  selectedSpanId,
  selectedNodeId,
  isOpen,
  onClose,
  onFork,
  onOpenPlayground,
}) => {
  const [activeTab, setActiveTab] = useState<InspectorTab>('attributes');
  const [copiedRaw, setCopiedRaw] = useState<boolean>(false);

  // Resolve the active span using the pure selection resolution helper
  const selectedSpan = useMemo(() => {
    return resolveSelectedSpan(spans, selectedSpanId, selectedNodeId);
  }, [spans, selectedSpanId, selectedNodeId]);

  const fetchSpanDetails = useAnomalyStore((state) => state.fetchSpanDetails);

  useEffect(() => {
    if (selectedSpan?.span_id) {
      fetchSpanDetails(selectedSpan.span_id);
    }
  }, [selectedSpan?.span_id, fetchSpanDetails]);

  const handleCopyRaw = async (jsonText: string) => {
    try {
      await navigator.clipboard.writeText(jsonText);
      setCopiedRaw(true);
      setTimeout(() => setCopiedRaw(false), 2000);
    } catch (err) {
      console.error('Failed to copy raw JSON:', err);
    }
  };

  if (!isOpen) {
    return null;
  }

  // Neutral empty state when no span is selected
  if (!selectedSpan) {
    return (
      <div className="state-inspector-panel empty-selection">
        <div className="inspector-top-bar">
          <span className="inspector-panel-title">State Inspector</span>
          {onClose && (
            <button
              type="button"
              className="inspector-close-btn"
              onClick={onClose}
              title="Close inspector"
              aria-label="Close Inspector"
            >
              <X size={15} />
            </button>
          )}
        </div>

        <div className="inspector-empty-state">
          <div className="empty-icon-wrapper" aria-hidden="true">
            <MousePointerClick size={36} className="text-muted" />
          </div>
          <h4 className="empty-heading">No Span Selected</h4>
          <p className="empty-description">
            Select a span in the Timeline Waterfall or a node in the Pipeline Graph to inspect its
            attributes, execution events, and runtime payloads.
          </p>
          <div className="empty-hint-card">
            <span className="hint-pill">Tip</span>
            <span className="hint-text">
              Clicking any row or node instantly populates this inspector drawer.
            </span>
          </div>
        </div>
      </div>
    );
  }

  const attributesCount = Object.keys(selectedSpan.attributes || {}).length;
  const eventsCount = selectedSpan.events?.length || 0;
  const resourceCount = Object.keys(selectedSpan.resource || {}).length;
  const rawJson = JSON.stringify(selectedSpan, null, 2);

  const startMs = toMs(selectedSpan.start_time);

  return (
    <div className="state-inspector-panel">
      {/* Top Span Header */}
      <SpanHeader
        span={selectedSpan}
        onClose={onClose}
        onFork={onFork}
        onOpenPlayground={onOpenPlayground}
      />

      {/* Tabs Switcher Navigation */}
      <div className="inspector-tabs-nav" role="tablist" aria-label="Inspector Sections">
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'attributes'}
          className={`inspector-tab-btn ${activeTab === 'attributes' ? 'active' : ''}`}
          onClick={() => setActiveTab('attributes')}
        >
          <FileText size={13} />
          <span>Attributes</span>
          <span className="tab-count-badge">{attributesCount}</span>
        </button>

        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'events'}
          className={`inspector-tab-btn ${activeTab === 'events' ? 'active' : ''}`}
          onClick={() => setActiveTab('events')}
        >
          <Layers size={13} />
          <span>Events</span>
          {eventsCount > 0 && <span className="tab-count-badge">{eventsCount}</span>}
        </button>

        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'resource'}
          className={`inspector-tab-btn ${activeTab === 'resource' ? 'active' : ''}`}
          onClick={() => setActiveTab('resource')}
        >
          <Server size={13} />
          <span>Resource</span>
          {resourceCount > 0 && <span className="tab-count-badge">{resourceCount}</span>}
        </button>

        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'raw'}
          className={`inspector-tab-btn ${activeTab === 'raw' ? 'active' : ''}`}
          onClick={() => setActiveTab('raw')}
        >
          <Code size={13} />
          <span>Raw JSON</span>
        </button>
      </div>

      {/* Tab Panels Content */}
      <div className="inspector-content-body">
        {/* Tab 1: Generic Attribute Tree */}
        {activeTab === 'attributes' && (
          <div className="inspector-tab-pane">
            {attributesCount === 0 ? (
              <div className="inspector-pane-empty">
                <span className="text-muted">No attributes recorded on this span</span>
              </div>
            ) : (
              <AttributeTree data={selectedSpan.attributes || {}} defaultExpandedDepth={1} />
            )}
          </div>
        )}

        {/* Tab 2: Chronological Events Stream */}
        {activeTab === 'events' && (
          <div className="inspector-tab-pane events-tab-pane">
            {eventsCount === 0 ? (
              <div className="inspector-pane-empty">
                <span className="text-muted">No events recorded for this span</span>
              </div>
            ) : (
              <div className="inspector-events-list">
                {selectedSpan.events?.map((ev, idx) => {
                  const evMs = toMs(ev.timestamp);
                  const offsetMs = Math.max(0, evMs - startMs);
                  const isException =
                    ev.name?.toLowerCase().includes('exception') ||
                    ev.attributes?.['exception.type'];

                  return (
                    <div
                      key={`${ev.name}-${idx}`}
                      className={`inspector-event-card ${isException ? 'event-exception' : ''}`}
                    >
                      <div className="event-card-header">
                        <div className="event-name-group">
                          {isException ? (
                            <AlertCircle size={13} className="text-error" />
                          ) : (
                            <Activity size={13} className="text-cyan" />
                          )}
                          <span className="event-name" title={ev.name}>
                            {ev.name}
                          </span>
                        </div>

                        <div className="event-time-group">
                          <span className="event-offset-tag mono" title="Offset from span start">
                            +{formatDuration(offsetMs)}
                          </span>
                          <span className="event-timestamp-tag mono" title={formatSpanTimestamp(ev.timestamp)}>
                            {formatSpanTimestamp(ev.timestamp)}
                          </span>
                        </div>
                      </div>

                      {ev.attributes && Object.keys(ev.attributes).length > 0 && (
                        <div className="event-attributes-container">
                          <AttributeTree data={ev.attributes} defaultExpandedDepth={1} />
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {/* Tab 3: Resource Metadata */}
        {activeTab === 'resource' && (
          <div className="inspector-tab-pane">
            {resourceCount === 0 ? (
              <div className="inspector-pane-empty">
                <span className="text-muted">No resource metadata available</span>
              </div>
            ) : (
              <AttributeTree data={selectedSpan.resource || {}} defaultExpandedDepth={1} />
            )}
          </div>
        )}

        {/* Tab 4: Raw JSON View */}
        {activeTab === 'raw' && (
          <div className="inspector-tab-pane raw-tab-pane">
            <div className="raw-json-toolbar">
              <span className="raw-json-stats mono">
                {(rawJson.length / 1024).toFixed(1)} KB formatted JSON
              </span>
              <button
                type="button"
                className={`raw-copy-btn ${copiedRaw ? 'copied' : ''}`}
                onClick={() => handleCopyRaw(rawJson)}
              >
                {copiedRaw ? (
                  <>
                    <Check size={12} className="text-emerald" />
                    <span className="text-emerald">Copied!</span>
                  </>
                ) : (
                  <>
                    <Copy size={12} />
                    <span>Copy JSON</span>
                  </>
                )}
              </button>
            </div>

            <pre className="inspector-raw-code mono">{rawJson}</pre>
          </div>
        )}
      </div>
    </div>
  );
};
