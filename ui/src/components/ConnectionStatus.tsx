import React from 'react';
import { ConnectionStatusType } from '../types/span';
import { Activity, AlertCircle, CheckCircle2, RefreshCw, Trash2, GitFork, GitCompare } from 'lucide-react';

interface ConnectionStatusProps {
  status: ConnectionStatusType;
  receivedCount: number;
  spanCount: number;
  runId: string | null;
  serverVersion: string | null;
  isReplayed?: boolean;
  isStandalone?: boolean;
  forkedFromRunId?: string | null;
  onCompareWithParent?: (parentRunId: string, currentRunId: string) => void;
  onClear?: () => void;
}

export const ConnectionStatus: React.FC<ConnectionStatusProps> = ({
  status,
  receivedCount,
  spanCount,
  runId,
  serverVersion,
  isReplayed = false,
  isStandalone = false,
  forkedFromRunId,
  onCompareWithParent,
  onClear,
}) => {
  const getStatusBadge = () => {
    if (isStandalone) {
      return {
        label: 'Standalone (Offline)',
        colorClass: 'status-connected',
        icon: <CheckCircle2 size={14} className="status-icon" />,
      };
    }
    switch (status) {
      case 'open':
        return {
          label: 'Connected',
          colorClass: 'status-connected',
          icon: <CheckCircle2 size={14} className="status-icon" />,
        };
      case 'reconnecting':
        return {
          label: 'Reconnecting',
          colorClass: 'status-reconnecting',
          icon: <RefreshCw size={14} className="status-icon animate-spin" />,
        };
      case 'connecting':
        return {
          label: 'Connecting',
          colorClass: 'status-reconnecting',
          icon: <Activity size={14} className="status-icon animate-pulse" />,
        };
      case 'closed':
      default:
        return {
          label: 'Disconnected',
          colorClass: 'status-disconnected',
          icon: <AlertCircle size={14} className="status-icon" />,
        };
    }
  };

  const badge = getStatusBadge();

  return (
    <div className="connection-status-container">
      <div className={`status-pill ${badge.colorClass}`}>
        <span className="status-dot" />
        {badge.icon}
        <span className="status-label">{badge.label}</span>
      </div>

      <div className="status-stat-pill">
        <span className="stat-label">Spans:</span>
        <span className="stat-value">{spanCount}</span>
        {receivedCount !== spanCount && (
          <span className="stat-sub">({receivedCount} events)</span>
        )}
      </div>

      {runId && (
        <div className="status-stat-pill run-pill" title={`Active Run ID: ${runId}`}>
          <span className="stat-label">Run:</span>
          <span className="stat-value mono">
            {runId.length > 16 ? `${runId.substring(0, 14)}…` : runId}
          </span>
          {isReplayed && (
            <span className="badge-replay" title="Replayed run from recording">
              REPLAY
            </span>
          )}
        </div>
      )}

      {forkedFromRunId && (
        <div className="status-stat-pill fork-pill" title={`Forked from parent run: ${forkedFromRunId}`}>
          <GitFork size={12} className="text-amber-400" />
          <span className="stat-label">Forked:</span>
          <span className="stat-value mono">{forkedFromRunId.substring(0, 8)}</span>
          {onCompareWithParent && runId && (
            <button
              type="button"
              className="fork-compare-btn"
              onClick={() => onCompareWithParent(forkedFromRunId, runId)}
              title={`Compare ${runId} with parent ${forkedFromRunId} in Run Diff`}
            >
              <GitCompare size={11} />
              <span>Compare</span>
            </button>
          )}
        </div>
      )}

      {serverVersion && (
        <div className="status-stat-pill version-pill" title="Server Version">
          <span className="stat-label">v</span>
          <span className="stat-value">{serverVersion}</span>
        </div>
      )}

      {onClear && spanCount > 0 && !isStandalone && (
        <button
          onClick={onClear}
          className="clear-button"
          title="Clear local spans timeline"
          aria-label="Clear local spans"
        >
          <Trash2 size={13} />
          <span>Clear</span>
        </button>
      )}
    </div>
  );
};
