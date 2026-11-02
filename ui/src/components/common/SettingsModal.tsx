import React, { useEffect } from 'react';
import {
  X,
  Shield,
  ShieldAlert,
  ShieldCheck,
  Mail,
  Phone,
  CreditCard,
  Key,
  Globe,
  Loader2,
  CheckCircle2,
} from 'lucide-react';
import { useSettingsStore, RedactionCategories } from '../../state/settingsStore';

interface SettingsModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export const SettingsModal: React.FC<SettingsModalProps> = ({ isOpen, onClose }) => {
  const {
    redactionEnabled,
    categories,
    isLoading,
    isSaving,
    error,
    fetchSettings,
    toggleRedaction,
    toggleCategory,
  } = useSettingsStore();

  useEffect(() => {
    if (isOpen) {
      fetchSettings();
    }
  }, [isOpen, fetchSettings]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && isOpen) {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const categoryList: Array<{
    key: keyof RedactionCategories;
    label: string;
    description: string;
    icon: React.ReactNode;
  }> = [
    {
      key: 'api_key',
      label: 'API Keys & Secrets',
      description: 'OpenAI (sk-...), GitHub tokens, AWS keys, Bearer headers, generic secrets',
      icon: <Key size={16} className="text-amber" />,
    },
    {
      key: 'credit_card',
      label: 'Credit Cards',
      description: '13-19 digit card numbers (Visa, MasterCard, Amex, Discover)',
      icon: <CreditCard size={16} className="text-rose" />,
    },
    {
      key: 'email',
      label: 'Email Addresses',
      description: 'Standard & RFC format email addresses (user@domain.com)',
      icon: <Mail size={16} className="text-sky" />,
    },
    {
      key: 'phone',
      label: 'Phone Numbers',
      description: 'North American and international formats (+1 555-123-4567, extensions)',
      icon: <Phone size={16} className="text-emerald" />,
    },
    {
      key: 'ip_address',
      label: 'IPv4 Addresses',
      description: 'IPv4 network addresses (192.168.1.1, 10.0.0.1)',
      icon: <Globe size={16} className="text-indigo" />,
    },
  ];

  return (
    <div className="modal-backdrop" onClick={onClose} role="dialog" aria-modal="true">
      <div
        className="modal-container settings-modal"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="modal-header">
          <div className="modal-title-group">
            <div className="modal-icon-badge">
              <Shield size={18} />
            </div>
            <div>
              <h2 className="modal-title">Privacy & Settings</h2>
              <p className="modal-subtitle">
                Pre-storage data protection and ingestion controls
              </p>
            </div>
          </div>
          <button
            type="button"
            className="modal-close-btn"
            onClick={onClose}
            aria-label="Close settings modal"
          >
            <X size={16} />
          </button>
        </div>

        {/* Content Body */}
        <div className="modal-body settings-body">
          {error && (
            <div className="settings-error-banner">
              <ShieldAlert size={16} />
              <span>{error}</span>
            </div>
          )}

          {/* Master Toggle Card */}
          <div className={`settings-card ${redactionEnabled ? 'active' : ''}`}>
            <div className="settings-card-header">
              <div className="settings-card-icon">
                {redactionEnabled ? (
                  <ShieldCheck size={22} className="text-emerald" />
                ) : (
                  <Shield size={22} className="text-muted" />
                )}
              </div>
              <div className="settings-card-info">
                <div className="settings-card-title-row">
                  <h3 className="settings-card-title">PII Redaction Pipeline</h3>
                  <span
                    className={`settings-status-badge ${
                      redactionEnabled ? 'status-active' : 'status-inactive'
                    }`}
                  >
                    {redactionEnabled ? 'ENABLED' : 'DISABLED'}
                  </span>
                </div>
                <p className="settings-card-desc">
                  Strips sensitive identifiers <strong>before</strong> traces and spans are
                  persisted to SQLite or broadcast. Raw PII never touches disk when enabled.
                </p>
              </div>

              {/* Toggle Switch */}
              <label className="toggle-switch" aria-label="Toggle PII Redaction">
                <input
                  type="checkbox"
                  checked={redactionEnabled}
                  onChange={toggleRedaction}
                  disabled={isLoading || isSaving}
                />
                <span className="toggle-slider" />
              </label>
            </div>
          </div>

          {/* Category Configuration Section */}
          <div className="settings-section">
            <div className="settings-section-header">
              <h4 className="settings-section-title">Detection Categories</h4>
              <span className="settings-section-hint">
                {redactionEnabled
                  ? 'Selected categories are masked with [REDACTED:<category>]'
                  : 'Enable PII Redaction above to activate category detectors'}
              </span>
            </div>

            <div
              className={`category-list ${!redactionEnabled ? 'category-list-disabled' : ''}`}
            >
              {categoryList.map((cat) => {
                const isChecked = categories[cat.key];
                return (
                  <label
                    key={cat.key}
                    className={`category-item ${isChecked && redactionEnabled ? 'checked' : ''}`}
                  >
                    <div className="category-item-left">
                      <div className="category-item-icon">{cat.icon}</div>
                      <div>
                        <div className="category-item-label">{cat.label}</div>
                        <div className="category-item-desc">{cat.description}</div>
                      </div>
                    </div>

                    <input
                      type="checkbox"
                      checked={isChecked}
                      disabled={!redactionEnabled || isSaving}
                      onChange={() => toggleCategory(cat.key)}
                      className="category-checkbox"
                      aria-label={`Toggle ${cat.label} detection`}
                    />
                  </label>
                );
              })}
            </div>
          </div>
        </div>

        {/* Footer */}
        <div className="modal-footer settings-footer">
          <div className="settings-footer-status">
            {isSaving ? (
              <span className="footer-status-saving">
                <Loader2 size={13} className="animate-spin" />
                <span>Saving settings to SQLite...</span>
              </span>
            ) : (
              <span className="footer-status-synced">
                <CheckCircle2 size={13} className="text-emerald" />
                <span>Synchronized with SQLite</span>
              </span>
            )}
          </div>
          <button type="button" className="btn btn-secondary" onClick={onClose}>
            Done
          </button>
        </div>
      </div>
    </div>
  );
};
