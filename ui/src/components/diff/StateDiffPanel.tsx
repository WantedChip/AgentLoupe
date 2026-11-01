import React from 'react';
import { StateDiff } from '../../types/diff';
import { formatStateValue, hasStateChanges } from './diffHelpers';
import { PlusCircle, MinusCircle, RefreshCw, CheckCircle2 } from 'lucide-react';

interface StateDiffPanelProps {
  stateDiff: StateDiff | null | undefined;
  nodeName: string;
}

export const StateDiffPanel: React.FC<StateDiffPanelProps> = ({ stateDiff, nodeName }) => {
  if (!stateDiff || !hasStateChanges(stateDiff)) {
    return (
      <div className="state-diff-empty">
        <CheckCircle2 size={15} className="state-diff-check-icon" />
        <span>State is identical at step <code>{nodeName}</code> (no mutated keys).</span>
      </div>
    );
  }

  const { keys_added = [], keys_removed = [], keys_modified = {} } = stateDiff;
  const modifiedKeys = Object.keys(keys_modified);

  return (
    <div className="state-diff-panel">
      <div className="state-diff-header">
        <span className="state-diff-title">State Mutations</span>
        <div className="state-diff-counts">
          {keys_added.length > 0 && (
            <span className="count-badge count-added">
              +{keys_added.length} added
            </span>
          )}
          {keys_removed.length > 0 && (
            <span className="count-badge count-removed">
              -{keys_removed.length} removed
            </span>
          )}
          {modifiedKeys.length > 0 && (
            <span className="count-badge count-modified">
              ~{modifiedKeys.length} modified
            </span>
          )}
        </div>
      </div>

      <div className="state-diff-entries">
        {/* Keys Added (only in Run B) */}
        {keys_added.map((key) => (
          <div key={`added-${key}`} className="state-diff-row diff-entry-added">
            <div className="diff-marker">
              <PlusCircle size={14} />
            </div>
            <div className="diff-key-col">
              <span className="key-name mono">{key}</span>
              <span className="key-action tag-added">added in Run B</span>
            </div>
          </div>
        ))}

        {/* Keys Removed (present in Run A, absent in Run B) */}
        {keys_removed.map((key) => (
          <div key={`removed-${key}`} className="state-diff-row diff-entry-removed">
            <div className="diff-marker">
              <MinusCircle size={14} />
            </div>
            <div className="diff-key-col">
              <span className="key-name mono">{key}</span>
              <span className="key-action tag-removed">removed in Run B</span>
            </div>
          </div>
        ))}

        {/* Keys Modified (different values between Run A and Run B) */}
        {modifiedKeys.map((key) => {
          const valDiff = keys_modified[key];
          const oldFormatted = formatStateValue(valDiff?.old);
          const newFormatted = formatStateValue(valDiff?.new);

          return (
            <div key={`modified-${key}`} className="state-diff-row diff-entry-modified">
              <div className="diff-marker">
                <RefreshCw size={14} />
              </div>
              <div className="diff-details-col">
                <div className="diff-key-header">
                  <span className="key-name mono">{key}</span>
                  <span className="key-action tag-modified">value changed</span>
                </div>

                <div className="diff-values-comparison">
                  <div className="value-box value-old">
                    <div className="value-header">Run A (old):</div>
                    <pre className="value-content mono">{oldFormatted}</pre>
                  </div>
                  <div className="value-box value-new">
                    <div className="value-header">Run B (new):</div>
                    <pre className="value-content mono">{newFormatted}</pre>
                  </div>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
