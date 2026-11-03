import React, { useState, useRef, useEffect } from 'react';
import { Download, Check, AlertCircle, ChevronDown, Archive, FileCode } from 'lucide-react';

export type ExportFormat = 'json' | 'gz' | 'html';

interface ExportRunButtonProps {
  runId: string | null;
  disabled?: boolean;
  isStandalone?: boolean;
}

export const ExportRunButton: React.FC<ExportRunButtonProps> = ({
  runId,
  disabled = false,
  isStandalone = false,
}) => {
  const [status, setStatus] = useState<'idle' | 'exporting' | 'success' | 'error'>('idle');
  const [showOptions, setShowOptions] = useState<boolean>(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  // Close dropdown on outside click
  useEffect(() => {
    if (!showOptions) return;

    const handleClickOutside = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setShowOptions(false);
      }
    };

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setShowOptions(false);
      }
    };

    document.addEventListener('mousedown', handleClickOutside);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [showOptions]);

  const handleExport = async (format: ExportFormat = 'html') => {
    if (!runId || disabled || isStandalone || status === 'exporting') return;

    setStatus('exporting');
    setShowOptions(false);

    try {
      let url = `/api/runs/${encodeURIComponent(runId)}/export`;
      let ext = '.loupe.json';

      if (format === 'html') {
        url = `/api/runs/${encodeURIComponent(runId)}/export/html`;
        ext = '.html';
      } else if (format === 'gz') {
        url = `/api/runs/${encodeURIComponent(runId)}/export?compress=true`;
        ext = '.loupe.json.gz';
      }

      const res = await fetch(url);
      if (!res.ok) {
        throw new Error(`Export failed: ${res.status} ${res.statusText}`);
      }

      const blob = await res.blob();
      const filename = `${runId}${ext}`;

      const downloadUrl = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = downloadUrl;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      window.URL.revokeObjectURL(downloadUrl);

      setStatus('success');
      setTimeout(() => setStatus('idle'), 2200);
    } catch (err) {
      console.error('Failed to export run bundle:', err);
      setStatus('error');
      setTimeout(() => setStatus('idle'), 3000);
    }
  };

  const isDisabled = disabled || !runId || isStandalone;

  return (
    <div className="export-run-container" ref={dropdownRef}>
      <div className="export-btn-group">
        <button
          type="button"
          onClick={() => handleExport('html')}
          disabled={isDisabled}
          className={`export-run-btn ${status === 'success' ? 'export-btn-success' : ''} ${status === 'error' ? 'export-btn-error' : ''}`}
          title={
            isStandalone
              ? 'Offline Standalone Viewer (read-only)'
              : isDisabled
              ? 'No active run to export'
              : `Export run ${runId} as standalone offline HTML`
          }
          aria-label={
            isStandalone
              ? 'Offline Standalone Viewer'
              : isDisabled
              ? 'Export Run (disabled)'
              : `Export Run ${runId}`
          }
        >
          {status === 'success' ? (
            <>
              <Check size={13} className="export-status-icon text-emerald" />
              <span>Saved!</span>
            </>
          ) : status === 'error' ? (
            <>
              <AlertCircle size={13} className="export-status-icon text-red" />
              <span>Export Failed</span>
            </>
          ) : status === 'exporting' ? (
            <>
              <Download size={13} className="export-status-icon animate-bounce text-cyan" />
              <span>Exporting…</span>
            </>
          ) : (
            <>
              <Download size={13} className="export-icon" />
              <span>Export Run</span>
            </>
          )}
        </button>

        {!isDisabled && (
          <button
            type="button"
            className={`export-dropdown-toggle ${showOptions ? 'active' : ''}`}
            onClick={() => setShowOptions(!showOptions)}
            title="Export formats (.html, .loupe.json, or .loupe.json.gz)"
            aria-label="Export options"
          >
            <ChevronDown size={12} />
          </button>
        )}
      </div>

      {showOptions && !isDisabled && (
        <div className="export-dropdown-menu" role="menu">
          <button
            type="button"
            className="export-menu-item"
            role="menuitem"
            onClick={() => handleExport('html')}
          >
            <FileCode size={13} className="export-menu-icon text-cyan" />
            <div className="export-menu-text">
              <span className="export-menu-title">Standalone HTML (.html)</span>
              <span className="export-menu-desc">Self-contained zero-network offline viewer</span>
            </div>
          </button>
          <button
            type="button"
            className="export-menu-item"
            role="menuitem"
            onClick={() => handleExport('json')}
          >
            <Download size={13} className="export-menu-icon" />
            <div className="export-menu-text">
              <span className="export-menu-title">Save Run (.loupe.json)</span>
              <span className="export-menu-desc">Deterministic uncompressed JSON</span>
            </div>
          </button>
          <button
            type="button"
            className="export-menu-item"
            role="menuitem"
            onClick={() => handleExport('gz')}
          >
            <Archive size={13} className="export-menu-icon" />
            <div className="export-menu-text">
              <span className="export-menu-title">Compressed (.loupe.json.gz)</span>
              <span className="export-menu-desc">Deterministic gzipped bundle</span>
            </div>
          </button>
        </div>
      )}
    </div>
  );
};
