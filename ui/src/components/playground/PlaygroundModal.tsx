import React, { useEffect } from 'react';
import { usePlaygroundStore } from '../../state/playgroundStore';
import { PlaygroundPanel } from './PlaygroundPanel';
import { Terminal, X, Hash } from 'lucide-react';

export interface PlaygroundModalProps {
  isOpen?: boolean;
  onClose?: () => void;
}

export const PlaygroundModal: React.FC<PlaygroundModalProps> = ({
  isOpen: propIsOpen,
  onClose: propOnClose,
}) => {
  const storeIsOpen = usePlaygroundStore((state) => state.isOpen);
  const storeClose = usePlaygroundStore((state) => state.closePlayground);
  const selectedSpan = usePlaygroundStore((state) => state.selectedSpan);
  const refire = usePlaygroundStore((state) => state.refire);
  const isSubmitting = usePlaygroundStore((state) => state.isSubmitting);

  const isOpen = propIsOpen !== undefined ? propIsOpen : storeIsOpen;
  const handleClose = propOnClose || storeClose;

  // Keyboard shortcut listener: Escape to close, Cmd/Ctrl + Enter to re-fire
  useEffect(() => {
    if (!isOpen) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        handleClose();
      } else if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
        e.preventDefault();
        if (!isSubmitting) {
          refire();
        }
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, handleClose, refire, isSubmitting]);

  if (!isOpen) return null;

  const spanName = selectedSpan?.name || 'LLM Completion';
  const spanId = selectedSpan?.span_id || '';

  return (
    <div
      className="playground-modal-backdrop"
      onClick={(e) => {
        if (e.target === e.currentTarget) {
          handleClose();
        }
      }}
      role="dialog"
      aria-modal="true"
      aria-labelledby="pg-modal-title"
    >
      <div className="playground-modal-container">
        {/* Modal Header */}
        <div className="playground-modal-header">
          <div className="modal-title-group">
            <div className="modal-icon-badge" aria-hidden="true">
              <Terminal size={18} />
            </div>
            <div>
              <div className="modal-title-row">
                <h2 id="pg-modal-title" className="modal-title">
                  LLM Playground — Re-fire Prompt
                </h2>
                <span className="span-name-pill" title={`Span: ${spanName}`}>
                  {spanName}
                </span>
                {spanId && (
                  <span className="span-id-pill mono" title={`Span ID: ${spanId}`}>
                    <Hash size={11} style={{ marginRight: 2 }} />
                    {spanId.substring(0, 8)}…
                  </span>
                )}
              </div>
              <p className="modal-subtitle">
                Inspect and edit prompt messages or model parameters, re-fire against LLM
                providers, and compare new outputs side-by-side with original recorded traces.
              </p>
            </div>
          </div>

          <button
            type="button"
            className="modal-close-btn"
            onClick={handleClose}
            title="Close Playground (Esc)"
            aria-label="Close Playground"
          >
            <X size={18} />
          </button>
        </div>

        {/* Modal Body / Panel */}
        <div className="playground-modal-body">
          <PlaygroundPanel onClose={handleClose} />
        </div>
      </div>
    </div>
  );
};
