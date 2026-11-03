import React, { useState, useEffect } from 'react';
import { useSpanStream } from './hooks/useSpanStream';
import { useSelectionStore } from './state/selectionStore';
import { useReplayStore, getVisibleSpans, isReplayedRun } from './state/replayStore';
import { useBreakpointStore, extractForkLineage } from './state/breakpointStore';
import { ConnectionStatus } from './components/ConnectionStatus';
import { UsageCounter } from './components/usage/UsageCounter';
import { ExportRunButton } from './components/export/ExportRunButton';
import { ImportRunButton } from './components/export/ImportRunButton';
import { PlaybackControls } from './components/replay/PlaybackControls';
import { TimelineView } from './components/timeline/TimelineView';
import { GraphView } from './components/graph/GraphView';
import { RunDiffView } from './components/diff/RunDiffView';
import { StateInspector } from './components/inspector/StateInspector';
import { ForkModal } from './components/fork/ForkModal';
import { SettingsModal } from './components/common/SettingsModal';
import { PlaygroundModal } from './components/playground/PlaygroundModal';
import { SearchBar } from './components/search/SearchBar';
import { SearchModal } from './components/search/SearchModal';
import { usePlaygroundStore } from './state/playgroundStore';
import { SessionBar } from './components/session/SessionBar';
import { useSessionStore } from './state/sessionStore';
import { useSettingsStore } from './state/settingsStore';
import { isStandaloneMode } from './lib/standaloneBundle';
import { Span } from './types/span';
import { Radio, Search, Layers, Clock, Table, Network, PanelRight, GitCompare, Shield, ShieldCheck } from 'lucide-react';

export const App: React.FC = () => {
  const { spans, status, runId, receivedCount, serverVersion, clearSpans } =
    useSpanStream();

  const cursorIndex = useReplayStore((state) => state.cursorIndex);
  const visibleSpans = getVisibleSpans(spans, cursorIndex);
  const isReplayed = isReplayedRun(spans, runId);
  const forkedFromRunId = extractForkLineage(spans);
  const isOffline = isStandaloneMode();

  const fetchBreakpoints = useBreakpointStore((state) => state.fetchBreakpoints);
  useEffect(() => {
    if (isOffline) return;
    fetchBreakpoints();
  }, [fetchBreakpoints, isOffline]);

  const syncSessionsFromSpans = useSessionStore((state) => state.syncFromSpans);
  const selectedTurnRunId = useSessionStore((state) => state.selectedTurnRunId);
  useEffect(() => {
    if (spans.length > 0) {
      syncSessionsFromSpans(spans);
    }
  }, [spans, syncSessionsFromSpans]);


  const {
    selectedSpanId,
    selectedNodeId,
    isInspectorOpen,
    selectSpan,
    selectNode,
    toggleInspector,
    setInspectorOpen,
  } = useSelectionStore();

  const [activeTab, setActiveTab] = useState<'timeline' | 'graph' | 'table' | 'diff'>('timeline');
  const [diffRunA, setDiffRunA] = useState<string | null>(null);
  const [diffRunB, setDiffRunB] = useState<string | null>(null);

  const [isSettingsOpen, setIsSettingsOpen] = useState<boolean>(false);
  const redactionEnabled = useSettingsStore((state) => state.redactionEnabled);
  const fetchSettings = useSettingsStore((state) => state.fetchSettings);

  useEffect(() => {
    if (isOffline) return;
    fetchSettings();
  }, [fetchSettings, isOffline]);

  const [isForkModalOpen, setIsForkModalOpen] = useState<boolean>(false);
  const [forkTarget, setForkTarget] = useState<{
    runId: string;
    checkpointId: string;
    nodeName?: string;
    initialState?: Record<string, any>;
  } | null>(null);

  const handleCompareWithParent = (parentRunId: string, currentRunId: string) => {
    setDiffRunA(parentRunId);
    setDiffRunB(currentRunId);
    setActiveTab('diff');
  };

  const handleOpenFork = (span: Span) => {
    const chkId =
      (span.attributes?.['agentloupe.checkpoint_id'] as string) ||
      (span.attributes?.['agentloupe.step'] !== undefined
        ? `step_${span.attributes['agentloupe.step']}`
        : span.span_id);

    const node =
      (span.attributes?.['agentloupe.node.name'] as string) ||
      (span.attributes?.['gen_ai.operation.name'] === 'node' ? span.name : span.name);

    let st: Record<string, any> = {};
    if (span.attributes?.['agentloupe.output']) {
      const out = span.attributes['agentloupe.output'];
      try {
        st = typeof out === 'string' ? JSON.parse(out) : out;
      } catch {
        st = { value: out };
      }
    }

    setForkTarget({
      runId: span.run_id || runId || '',
      checkpointId: chkId,
      nodeName: node,
      initialState: st,
    });
    setIsForkModalOpen(true);
  };

  const formatDuration = (startNano: number, endNano: number | null): string => {
    if (!endNano) return 'running...';
    const durationMs = (endNano - startNano) / 1_000_000;
    if (durationMs < 1) return '< 1 ms';
    if (durationMs < 1000) return `${Math.round(durationMs)} ms`;
    return `${(durationMs / 1000).toFixed(2)} s`;
  };

  const formatTimestamp = (startNano: number): string => {
    const ms = Math.floor(startNano / 1_000_000);
    const date = new Date(ms);
    const pad = (n: number, z = 2) => ('00' + n).slice(-z);
    return `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}.${pad(date.getMilliseconds(), 3)}`;
  };

  const getStatusTagClass = (statusStr: string): string => {
    const s = (statusStr || '').toUpperCase();
    if (s === 'OK') return 'span-status-ok';
    if (s === 'ERROR') return 'span-status-error';
    return 'span-status-unset';
  };

  return (
    <div className="app-container">
      {/* App Header */}
      <header className="app-header">
        <div className="brand-section">
          <div className="brand-logo" aria-hidden="true">
            <Search size={20} strokeWidth={2.5} />
          </div>
          <div>
            <h1 className="brand-title">AgentLoupe</h1>
            <p className="brand-tagline">
              Zero-infra local debugger for multi-agent LLM pipelines
            </p>
          </div>
        </div>

        <div className="header-actions">
          <SearchBar />
          <UsageCounter />
          {!isOffline && <ImportRunButton />}
          <ExportRunButton
            runId={runId || (spans.length > 0 ? spans[0].run_id : null)}
            disabled={spans.length === 0}
            isStandalone={isOffline}
          />
          <button
            type="button"
            className={`settings-trigger-btn ${redactionEnabled ? 'redaction-active' : ''}`}
            onClick={() => setIsSettingsOpen(true)}
            title={
              redactionEnabled
                ? 'Privacy Settings: PII Redaction is ACTIVE'
                : 'Privacy Settings: PII Redaction is disabled'
            }
            aria-label="Open Privacy and Settings"
          >
            {redactionEnabled ? (
              <ShieldCheck size={14} className="text-emerald" />
            ) : (
              <Shield size={14} />
            )}
            <span>Privacy</span>
            {redactionEnabled && <span className="settings-active-dot" />}
          </button>
          <ConnectionStatus
            status={status}
            receivedCount={receivedCount}
            spanCount={spans.length}
            runId={runId}
            serverVersion={serverVersion}
            isReplayed={isReplayed}
            isStandalone={isOffline}
            forkedFromRunId={forkedFromRunId}
            onCompareWithParent={handleCompareWithParent}
            onClear={clearSpans}
          />
        </div>
      </header>

      {/* Workspace: Main Telemetry View & Collapsible Right Inspector */}
      <div className="app-workspace-layout">
        <main className={`stream-panel ${isInspectorOpen ? 'with-inspector' : ''}`}>
          <SessionBar />
          <div className="panel-header">
            <div>
              <h2 className="panel-title">Execution Telemetry</h2>
              <p className="panel-subtitle">
                Live OpenTelemetry span stream over WebSocket
              </p>
            </div>

            <div className="panel-header-controls">
              {/* View Mode Switcher */}
              <div className="view-tabs" role="tablist" aria-label="Telemetry View Modes">
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeTab === 'timeline'}
                  className={`view-tab-btn ${activeTab === 'timeline' ? 'view-tab-active' : ''}`}
                  onClick={() => setActiveTab('timeline')}
                >
                  <Clock size={14} />
                  <span>Timeline Waterfall</span>
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeTab === 'graph'}
                  className={`view-tab-btn ${activeTab === 'graph' ? 'view-tab-active' : ''}`}
                  onClick={() => setActiveTab('graph')}
                >
                  <Network size={14} />
                  <span>Pipeline Graph</span>
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeTab === 'table'}
                  className={`view-tab-btn ${activeTab === 'table' ? 'view-tab-active' : ''}`}
                  onClick={() => setActiveTab('table')}
                >
                  <Table size={14} />
                  <span>Raw Stream</span>
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeTab === 'diff'}
                  className={`view-tab-btn ${activeTab === 'diff' ? 'view-tab-active' : ''}`}
                  onClick={() => setActiveTab('diff')}
                >
                  <GitCompare size={14} />
                  <span>Run Diff</span>
                </button>
              </div>

              {/* Inspector Drawer Toggle Button */}
              <button
                type="button"
                className={`inspector-toggle-btn ${isInspectorOpen ? 'active' : ''}`}
                onClick={toggleInspector}
                title={isInspectorOpen ? 'Collapse Inspector Drawer' : 'Open State Inspector'}
                aria-label={isInspectorOpen ? 'Collapse Inspector' : 'Open Inspector'}
              >
                <PanelRight size={14} />
                <span>Inspector</span>
              </button>
            </div>
          </div>

          {/* Video-player style replay & playback scrub controls */}
          {spans.length > 0 && activeTab !== 'diff' && (
            <PlaybackControls
              spans={spans}
              activeRunId={runId || (spans.length > 0 ? spans[0].run_id : null)}
            />
          )}

          {activeTab === 'timeline' ? (
            <TimelineView
              spans={visibleSpans}
              selectedSpanId={selectedSpanId}
              selectedRunId={selectedTurnRunId}
              onSelectSpan={selectSpan}
            />
          ) : activeTab === 'graph' ? (
            <GraphView
              spans={visibleSpans}
              selectedNodeId={selectedNodeId}
              selectedSpanId={selectedSpanId}
              onSelectNode={selectNode}
              onSelectSpan={selectSpan}
            />
          ) : activeTab === 'diff' ? (
            <RunDiffView
              spans={spans}
              activeRunId={runId || (spans.length > 0 ? spans[0].run_id : null)}
              initialRunA={diffRunA}
              initialRunB={diffRunB}
            />
          ) : (
            /* Fallback / Detailed Raw Table View */
            visibleSpans.length === 0 ? (
              <div className="empty-state">
                <Radio size={48} className="empty-icon animate-pulse" />
                <div className="empty-title">Waiting for agent telemetry...</div>
                <p className="empty-desc">
                  Connect your LangGraph or PydanticAI application to AgentLoupe.
                  Captured spans and execution events will stream here live.
                </p>
              </div>
            ) : (
              <div className="spans-table-container">
                <table className="spans-table">
                  <thead>
                    <tr>
                      <th>Time</th>
                      <th>Span Name</th>
                      <th>Kind</th>
                      <th>Model / Target</th>
                      <th>Duration</th>
                      <th>Status</th>
                      <th>Span ID</th>
                    </tr>
                  </thead>
                  <tbody>
                    {visibleSpans.map((span) => {
                      const model =
                        span.attributes?.['gen_ai.request.model'] ||
                        span.attributes?.['gen_ai.system'] ||
                        null;

                      return (
                        <tr
                          key={span.span_id}
                          className={span.span_id === selectedSpanId ? 'timeline-row-selected' : ''}
                          onClick={() => selectSpan(span.span_id)}
                          style={{ cursor: 'pointer' }}
                        >
                          <td className="mono">{formatTimestamp(span.start_time)}</td>
                          <td>
                            <span className="span-name">{span.name}</span>
                            {span.events && span.events.length > 0 && (
                              <span
                                className="stat-sub"
                                style={{ marginLeft: '0.5rem' }}
                                title={`${span.events.length} events recorded`}
                              >
                                <Layers
                                  size={11}
                                  style={{ display: 'inline', verticalAlign: 'middle', marginRight: 2 }}
                                />
                                {span.events.length}
                              </span>
                            )}
                          </td>
                          <td>{span.kind}</td>
                          <td>
                            {model ? (
                              <span className="badge-model">{model}</span>
                            ) : (
                              <span className="stat-muted">—</span>
                            )}
                          </td>
                          <td className="mono">
                            {formatDuration(span.start_time, span.end_time)}
                          </td>
                          <td>
                            <span
                              className={`span-status-tag ${getStatusTagClass(
                                span.status
                              )}`}
                            >
                              {span.status || 'UNSET'}
                            </span>
                          </td>
                          <td className="mono stat-sub" title={span.span_id}>
                            {span.span_id.substring(0, 8)}…
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )
          )}
        </main>

        {/* Persistent Collapsible State Inspector Drawer */}
        {isInspectorOpen && (
          <aside className="state-inspector-drawer" aria-label="State Inspector Drawer">
            <StateInspector
              spans={spans}
              selectedSpanId={selectedSpanId}
              selectedNodeId={selectedNodeId}
              isOpen={isInspectorOpen}
              onClose={() => setInspectorOpen(false)}
              onFork={handleOpenFork}
              onOpenPlayground={(span) =>
                usePlaygroundStore.getState().openPlayground(span, span.run_id || runId || '')
              }
            />
          </aside>
        )}
      </div>

      {/* Interactive Fork Dialog / Modal */}
      {forkTarget && (
        <ForkModal
          isOpen={isForkModalOpen}
          onClose={() => setIsForkModalOpen(false)}
          runId={forkTarget.runId}
          checkpointId={forkTarget.checkpointId}
          nodeName={forkTarget.nodeName}
          initialState={forkTarget.initialState}
        />
      )}

      {/* Settings & Privacy Modal */}
      <SettingsModal
        isOpen={isSettingsOpen}
        onClose={() => setIsSettingsOpen(false)}
      />

      {/* Interactive LLM Playground Re-fire Modal */}
      <PlaygroundModal />

      {/* Global Full-Text Search Palette Modal */}
      <SearchModal />
    </div>
  );
};

export default App;
