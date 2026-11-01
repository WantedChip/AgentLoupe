import React, { useState, useEffect } from 'react';
import { ForkResult, ForkRunRequest } from '../../types/fork';
import { useSpanStore } from '../../state/spanStore';
import {
  GitFork,
  X,
  AlertCircle,
  CheckCircle2,
  RefreshCw,
  Sparkles,
  RotateCcw,
} from 'lucide-react';

export interface ForkModalProps {
  isOpen: boolean;
  onClose: () => void;
  runId: string;
  checkpointId: string;
  nodeName?: string;
  initialState?: Record<string, any> | null;
  onForkSuccess?: (result: ForkResult) => void;
}

export const ForkModal: React.FC<ForkModalProps> = ({
  isOpen,
  onClose,
  runId,
  checkpointId,
  nodeName,
  initialState = {},
  onForkSuccess,
}) => {
  const setRunId = useSpanStore((state) => state.setRunId);

  const initialJson = React.useMemo(() => {
    try {
      return JSON.stringify(initialState || {}, null, 2);
    } catch {
      return '{}';
    }
  }, [initialState]);

  const [stateJson, setStateJson] = useState<string>(initialJson);
  const [customRunId, setCustomRunId] = useState<string>('');
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // Sync initial state when modal opens
  useEffect(() => {
    if (isOpen) {
      setStateJson(initialJson);
      setCustomRunId('');
      setErrorMessage(null);
      setIsSubmitting(false);
    }
  }, [isOpen, initialJson]);

  // Real-time JSON validation
  const validation = React.useMemo<{ isValid: boolean; parsed: any; error: string | null }>(() => {
    const trimmed = stateJson.trim();
    if (!trimmed) {
      return { isValid: true, parsed: {}, error: null };
    }
    try {
      const parsed = JSON.parse(trimmed);
      return { isValid: true, parsed, error: null };
    } catch (err: any) {
      return { isValid: false, parsed: null, error: err?.message || 'Invalid JSON syntax' };
    }
  }, [stateJson]);

  // Detect whether state was modified from initial
  const isModified = React.useMemo(() => {
    if (!validation.isValid) return false;
    try {
      const currentNorm = JSON.stringify(validation.parsed);
      const initNorm = JSON.stringify(initialState || {});
      return currentNorm !== initNorm;
    } catch {
      return false;
    }
  }, [validation, initialState]);

  const handleFormat = () => {
    if (validation.isValid) {
      setStateJson(JSON.stringify(validation.parsed, null, 2));
    }
  };

  const handleReset = () => {
    setStateJson(initialJson);
    setErrorMessage(null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!validation.isValid || isSubmitting) return;

    setIsSubmitting(true);
    setErrorMessage(null);

    try {
      const payload: ForkRunRequest = {
        checkpoint_id: checkpointId,
        modified_state: isModified ? validation.parsed : null,
        new_run_id: customRunId.trim() || null,
      };

      const resp = await fetch(`/api/runs/${encodeURIComponent(runId)}/fork`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      if (!resp.ok) {
        let errDetail = `HTTP ${resp.status} ${resp.statusText}`;
        try {
          const errData = await resp.json();
          if (errData.detail) {
            errDetail = typeof errData.detail === 'string' ? errData.detail : JSON.stringify(errData.detail);
          }
        } catch {
          // Fallback to status text
        }
        throw new Error(errDetail);
      }

      const result: ForkResult = await resp.json();

      // Switch active run in span store
      if (result.new_run_id) {
        setRunId(result.new_run_id);
      }

      onForkSuccess?.(result);
      onClose();
    } catch (err: any) {
      setErrorMessage(err?.message || 'Failed to fork run');
    } finally {
      setIsSubmitting(false);
    }
  };

  if (!isOpen) return null;

  return (
    <div className="fork-modal-backdrop" onClick={onClose} role="dialog" aria-modal="true">
      <div className="fork-modal-container" onClick={(e) => e.stopPropagation()}>
        {/* Header */}
        <div className="fork-modal-header">
          <div className="fork-modal-title-group">
            <div className="fork-icon-badge" aria-hidden="true">
              <GitFork size={18} />
            </div>
            <div>
              <h3 className="fork-modal-title">Fork Run from Checkpoint</h3>
              <p className="fork-modal-subtitle">
                Create an independent execution branch preserving prior history
              </p>
            </div>
          </div>
          <button
            type="button"
            className="fork-modal-close"
            onClick={onClose}
            aria-label="Close modal"
          >
            <X size={16} />
          </button>
        </div>

        {/* Content Body */}
        <form onSubmit={handleSubmit} className="fork-modal-form">
          {/* Metadata Card */}
          <div className="fork-meta-card">
            <div className="fork-meta-row">
              <span className="fork-meta-label">Parent Run:</span>
              <span className="fork-meta-value mono">{runId}</span>
            </div>
            <div className="fork-meta-row">
              <span className="fork-meta-label">Checkpoint:</span>
              <span className="fork-meta-value mono">{checkpointId}</span>
            </div>
            {nodeName && (
              <div className="fork-meta-row">
                <span className="fork-meta-label">Target Node:</span>
                <span className="fork-meta-value node-pill">{nodeName}</span>
              </div>
            )}
          </div>

          {/* State Editor Section */}
          <div className="fork-state-section">
            <div className="fork-section-header">
              <label htmlFor="fork-state-editor" className="fork-section-title">
                Checkpoint State
                {isModified && <span className="fork-modified-tag">Modified</span>}
              </label>

              <div className="fork-editor-actions">
                <button
                  type="button"
                  className="fork-editor-btn"
                  onClick={handleFormat}
                  disabled={!validation.isValid}
                  title="Format JSON"
                >
                  <Sparkles size={12} />
                  <span>Format</span>
                </button>
                <button
                  type="button"
                  className="fork-editor-btn"
                  onClick={handleReset}
                  title="Reset to original state"
                >
                  <RotateCcw size={12} />
                  <span>Reset</span>
                </button>
              </div>
            </div>

            <textarea
              id="fork-state-editor"
              className={`fork-state-textarea ${!validation.isValid ? 'has-error' : ''}`}
              value={stateJson}
              onChange={(e) => setStateJson(e.target.value)}
              rows={9}
              spellCheck={false}
              placeholder="{}"
            />

            {/* Validation Indicator */}
            <div className="fork-validation-bar">
              {validation.isValid ? (
                <div className="fork-validation-ok">
                  <CheckCircle2 size={12} />
                  <span>Valid JSON</span>
                </div>
              ) : (
                <div className="fork-validation-error">
                  <AlertCircle size={12} />
                  <span>{validation.error}</span>
                </div>
              )}
            </div>
          </div>

          {/* Optional Child Run ID Input */}
          <div className="fork-input-group">
            <label htmlFor="fork-new-run-id" className="fork-input-label">
              New Run ID <span className="text-muted font-normal">(optional)</span>
            </label>
            <input
              id="fork-new-run-id"
              type="text"
              className="fork-text-input mono"
              value={customRunId}
              onChange={(e) => setCustomRunId(e.target.value)}
              placeholder={`fork_${checkpointId.substring(0, 8)}... (auto-generated if empty)`}
            />
          </div>

          {/* Error Banner */}
          {errorMessage && (
            <div className="fork-error-banner">
              <AlertCircle size={14} />
              <span>{errorMessage}</span>
            </div>
          )}

          {/* Footer Actions */}
          <div className="fork-modal-footer">
            <button
              type="button"
              className="fork-cancel-btn"
              onClick={onClose}
              disabled={isSubmitting}
            >
              Cancel
            </button>
            <button
              type="submit"
              className="fork-submit-btn"
              disabled={!validation.isValid || isSubmitting}
            >
              {isSubmitting ? (
                <>
                  <RefreshCw size={14} className="animate-spin" />
                  <span>Forking...</span>
                </>
              ) : (
                <>
                  <GitFork size={14} />
                  <span>Fork Run</span>
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
