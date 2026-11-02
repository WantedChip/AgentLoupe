import React, { useEffect } from 'react';
import {
  MessageSquare,
  X,
  RefreshCw,
  Clock,
  CheckCircle2,
  AlertCircle,
} from 'lucide-react';
import {
  useSessionStore,
  formatSessionLabel,
  formatTurnDuration,
} from '../../state/sessionStore';
import { useSpanStore } from '../../state/spanStore';

export const SessionBar: React.FC = () => {
  const {
    sessions,
    activeSessionId,
    activeSession,
    selectedTurnRunId,
    isLoading,
    fetchSessions,
    selectSession,
    selectTurn,
    clearSession,
  } = useSessionStore();

  const setRunId = useSpanStore((state) => state.setRunId);

  // Initial fetch on mount
  useEffect(() => {
    fetchSessions();
  }, [fetchSessions]);

  const handleSessionChange = (e: React.ChangeEvent<HTMLSelectElement>) => {
    const val = e.target.value;
    if (!val || val === 'none') {
      clearSession();
    } else {
      selectSession(val);
    }
  };

  const handleTurnClick = (runId: string) => {
    selectTurn(runId);
    setRunId(runId);
  };

  // If there are no sessions and none active, show minimal quiet control
  if (sessions.length === 0 && !activeSessionId) {
    return null;
  }

  const memberRuns = activeSession?.runs || [];

  return (
    <div className="session-bar-container" role="region" aria-label="Conversation Sessions Bar">
      <div className="session-bar-left">
        <div className="session-selector-wrapper">
          <MessageSquare size={14} className="session-icon" />
          <span className="session-label">Session:</span>
          <select
            className="session-select"
            value={activeSessionId || 'none'}
            onChange={handleSessionChange}
            aria-label="Filter traces by conversation session"
          >
            <option value="none">Ungrouped / All Runs</option>
            {sessions.map((s) => (
              <option key={s.session_id} value={s.session_id}>
                {formatSessionLabel(s)} ({s.turn_count} {s.turn_count === 1 ? 'turn' : 'turns'})
              </option>
            ))}
          </select>
          <button
            type="button"
            className="session-refresh-btn"
            onClick={() => fetchSessions()}
            title="Refresh sessions"
            aria-label="Refresh sessions"
            disabled={isLoading}
          >
            <RefreshCw size={12} className={isLoading ? 'animate-spin' : ''} />
          </button>
        </div>

        {activeSession && (
          <div className="session-turns-strip" role="tablist" aria-label="Session Turns">
            <span className="turns-heading">
              Turns ({memberRuns.length}):
            </span>
            <div className="turns-list">
              {memberRuns.map((r, idx) => {
                const isSelected = selectedTurnRunId === r.run_id;
                const isError = r.status === 'ERROR';

                return (
                  <button
                    key={r.run_id}
                    type="button"
                    role="tab"
                    aria-selected={isSelected}
                    className={`turn-pill ${isSelected ? 'turn-pill-active' : ''} ${
                      isError ? 'turn-pill-error' : ''
                    }`}
                    onClick={() => handleTurnClick(r.run_id)}
                    title={`Turn ${idx + 1} (${r.run_id}) - ${r.span_count} spans, ${formatTurnDuration(
                      r.duration_ms
                    )}`}
                  >
                    <span className="turn-number">Turn {idx + 1}</span>
                    <span className="turn-run-id">{r.run_id.substring(0, 7)}</span>
                    <span className="turn-duration">
                      <Clock size={10} style={{ marginRight: 2 }} />
                      {formatTurnDuration(r.duration_ms)}
                    </span>
                    {isError ? (
                      <AlertCircle size={11} className="turn-status-icon error" />
                    ) : (
                      <CheckCircle2 size={11} className="turn-status-icon ok" />
                    )}
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </div>

      {activeSessionId && (
        <div className="session-bar-right">
          <button
            type="button"
            className="session-clear-btn"
            onClick={clearSession}
            title="Clear session filter (show all traces)"
            aria-label="Clear session filter"
          >
            <X size={13} style={{ marginRight: 4 }} />
            <span>Clear Session</span>
          </button>
        </div>
      )}
    </div>
  );
};
