import React, { useState, useRef } from 'react';
import { Upload, Check, AlertCircle, Loader2 } from 'lucide-react';
import { useSpanStore } from '../../state/spanStore';
import { useReplayStore } from '../../state/replayStore';

interface ImportRunButtonProps {
  onImportSuccess?: (runId: string) => void;
}

export const ImportRunButton: React.FC<ImportRunButtonProps> = ({
  onImportSuccess,
}) => {
  const [status, setStatus] = useState<'idle' | 'importing' | 'success' | 'error'>('idle');
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleClick = () => {
    if (status === 'importing') return;
    fileInputRef.current?.click();
  };

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setStatus('importing');
    setErrorMessage(null);

    const formData = new FormData();
    formData.append('file', file);

    try {
      const res = await fetch('/api/runs/import', {
        method: 'POST',
        body: formData,
      });

      if (!res.ok) {
        const errorData = await res.json().catch(() => ({}));
        throw new Error(errorData.detail || `Import failed: ${res.status} ${res.statusText}`);
      }

      const data = await res.json();

      if (data.success && data.run_id) {
        // Switch active run and populate store with imported replayed spans
        if (data.spans && data.spans.length > 0) {
          useSpanStore.getState().addSpans(data.spans);
        }
        useSpanStore.getState().setRunId(data.run_id);

        if (data.spans && data.spans.length > 0) {
          useReplayStore.getState().setTotalSpans(data.spans.length);
          useReplayStore.getState().jumpToEnd();
        }

        onImportSuccess?.(data.run_id);
        setStatus('success');
        setTimeout(() => setStatus('idle'), 2200);
      } else {
        throw new Error('Import completed with unexpected response structure');
      }
    } catch (err: any) {
      console.error('Failed to import run bundle:', err);
      setErrorMessage(err.message || 'Import failed');
      setStatus('error');
      setTimeout(() => {
        setStatus('idle');
        setErrorMessage(null);
      }, 3500);
    } finally {
      // Clear input value so the same file can be re-imported
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
    }
  };

  return (
    <div className="import-run-container">
      <input
        type="file"
        ref={fileInputRef}
        onChange={handleFileChange}
        accept=".json,.gz,.loupe.json,.loupe.json.gz"
        style={{ display: 'none' }}
        aria-label="Upload run file (.loupe.json or .loupe.json.gz)"
      />

      <button
        type="button"
        onClick={handleClick}
        disabled={status === 'importing'}
        className={`import-run-btn ${status === 'success' ? 'import-btn-success' : ''} ${status === 'error' ? 'import-btn-error' : ''}`}
        title={
          status === 'error' && errorMessage
            ? `Error: ${errorMessage}`
            : 'Load a saved run bundle (.loupe.json or .loupe.json.gz)'
        }
        aria-label="Load Run from bundle file"
      >
        {status === 'success' ? (
          <>
            <Check size={13} className="import-status-icon text-emerald" />
            <span>Loaded!</span>
          </>
        ) : status === 'error' ? (
          <>
            <AlertCircle size={13} className="import-status-icon text-red" />
            <span>Load Failed</span>
          </>
        ) : status === 'importing' ? (
          <>
            <Loader2 size={13} className="import-status-icon animate-spin text-cyan" />
            <span>Loading…</span>
          </>
        ) : (
          <>
            <Upload size={13} className="import-icon" />
            <span>Load Run</span>
          </>
        )}
      </button>
    </div>
  );
};
