import React, { useEffect, useRef } from 'react';
import { useSearchStore } from '../../state/searchStore';
import { useSpanStore } from '../../state/spanStore';
import { SearchResults } from './SearchResults';
import { SEARCH_CATEGORIES } from '../../types/search';
import {
  Search,
  X,
  Loader2,
  Filter,
  Layers,
  CornerDownLeft,
  ArrowUpDown,
  AlertCircle,
  Sparkles,
} from 'lucide-react';

export const SearchModal: React.FC = () => {
  const {
    isOpen,
    query,
    activeCategory,
    scopeToCurrentRun,
    results,
    total,
    selectedIndex,
    isLoading,
    error,
    closeSearch,
    setQuery,
    setCategory,
    toggleScopeToCurrentRun,
    setSelectedIndex,
    selectNextResult,
    selectPreviousResult,
    selectResult,
    executeSearch,
    clearSearch,
  } = useSearchStore();

  const currentRunId = useSpanStore((state) => state.runId);
  const inputRef = useRef<HTMLInputElement | null>(null);

  // Auto-focus input when modal opens
  useEffect(() => {
    if (isOpen) {
      setTimeout(() => {
        if (inputRef.current) {
          inputRef.current.focus();
          inputRef.current.select();
        }
      }, 50);
    }
  }, [isOpen]);

  // Handle modal-scoped keyboard shortcuts
  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') {
      e.preventDefault();
      closeSearch();
      return;
    }

    if (e.key === 'ArrowDown') {
      e.preventDefault();
      selectNextResult();
      return;
    }

    if (e.key === 'ArrowUp') {
      e.preventDefault();
      selectPreviousResult();
      return;
    }

    if (e.key === 'Enter') {
      e.preventDefault();
      if (results.length > 0 && selectedIndex >= 0 && selectedIndex < results.length) {
        selectResult(results[selectedIndex]);
      } else if (query.trim()) {
        executeSearch(true);
      }
    }
  };

  if (!isOpen) {
    return null;
  }

  const shortRunId = currentRunId && currentRunId.length > 8 ? `${currentRunId.substring(0, 8)}…` : currentRunId;

  return (
    <div
      className="search-modal-backdrop"
      onClick={(e) => {
        if (e.target === e.currentTarget) {
          closeSearch();
        }
      }}
      role="presentation"
    >
      <div
        className="search-modal-container"
        role="dialog"
        aria-modal="true"
        aria-label="Search Execution Traces"
        onKeyDown={handleKeyDown}
      >
        {/* Search Input Row */}
        <div className="search-input-row">
          <Search size={18} className="search-input-icon" />
          <input
            ref={inputRef}
            type="text"
            className="search-modal-input"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search spans, prompts, tool calls, rationales..."
            aria-label="Search query"
            autoComplete="off"
            spellCheck={false}
          />

          {isLoading && (
            <Loader2 size={16} className="search-loading-spinner animate-spin" />
          )}

          {query.trim() && !isLoading && (
            <button
              type="button"
              className="search-clear-btn"
              onClick={clearSearch}
              title="Clear query"
              aria-label="Clear query"
            >
              <X size={15} />
            </button>
          )}

          <kbd className="search-esc-badge" onClick={closeSearch} title="Close search">
            ESC
          </kbd>
        </div>

        {/* Filter Controls Toolbar */}
        <div className="search-filter-toolbar">
          <div className="search-category-pills" role="tablist" aria-label="Category Filters">
            {SEARCH_CATEGORIES.map((cat) => {
              const isActive =
                cat.id === 'all'
                  ? activeCategory === null
                  : activeCategory === cat.id;

              return (
                <button
                  key={cat.id}
                  type="button"
                  role="tab"
                  aria-selected={isActive}
                  className={`search-filter-pill ${isActive ? 'active' : ''}`}
                  onClick={() => setCategory(cat.id === 'all' ? null : cat.id)}
                  title={cat.description}
                >
                  {cat.label}
                </button>
              );
            })}
          </div>

          {currentRunId && (
            <button
              type="button"
              className={`search-scope-run-btn ${scopeToCurrentRun ? 'active' : ''}`}
              onClick={toggleScopeToCurrentRun}
              title={
                scopeToCurrentRun
                  ? 'Searching only within current execution run'
                  : 'Search across all recorded runs'
              }
            >
              <Filter size={12} />
              <span>Current Run</span>
              {shortRunId && <span className="search-scope-run-tag">{shortRunId}</span>}
            </button>
          )}
        </div>

        {/* Modal Body / Results Content */}
        <div className="search-modal-body">
          {error ? (
            <div className="search-error-state">
              <AlertCircle size={24} className="text-error" />
              <div className="search-error-title">Search Error</div>
              <p className="search-error-desc">{error}</p>
              <button
                type="button"
                className="search-retry-btn"
                onClick={() => executeSearch(true)}
              >
                Retry
              </button>
            </div>
          ) : !query.trim() ? (
            <div className="search-empty-state">
              <Sparkles size={32} className="search-empty-icon" />
              <div className="search-empty-title">Search Execution Telemetry</div>
              <p className="search-empty-desc">
                Type a query to search across input prompts, tool arguments & outputs,
                model completions, and decision rationales.
              </p>
              <div className="search-hints-grid">
                <div className="search-hint-card">
                  <span className="search-hint-key">"keyword"</span>
                  <span className="search-hint-label">Exact phrase match</span>
                </div>
                <div className="search-hint-card">
                  <span className="search-hint-key">Category</span>
                  <span className="search-hint-label">Filter by prompts or tools</span>
                </div>
                <div className="search-hint-card">
                  <span className="search-hint-key">Current Run</span>
                  <span className="search-hint-label">Scope search to active trace</span>
                </div>
              </div>
            </div>
          ) : results.length === 0 && !isLoading ? (
            <div className="search-empty-state">
              <Layers size={32} className="search-empty-icon opacity-50" />
              <div className="search-empty-title">No matching traces found</div>
              <p className="search-empty-desc">
                No results matched <strong>"{query}"</strong>
                {activeCategory ? ` in category "${activeCategory}"` : ''}
                {scopeToCurrentRun ? ' within current run' : ''}.
              </p>
              <p className="search-empty-subdesc">
                Try searching for broader keywords, or toggle category filters.
              </p>
            </div>
          ) : (
            <SearchResults
              results={results}
              selectedIndex={selectedIndex}
              onSelectResult={selectResult}
              onHoverResult={setSelectedIndex}
            />
          )}
        </div>

        {/* Modal Footer / Navigation Guide */}
        <div className="search-modal-footer">
          <div className="search-footer-shortcuts">
            <span className="search-footer-hint">
              <ArrowUpDown size={12} />
              <span>Navigate</span>
            </span>
            <span className="search-footer-hint">
              <CornerDownLeft size={12} />
              <span>Jump to span</span>
            </span>
            <span className="search-footer-hint">
              <kbd>ESC</kbd>
              <span>Close</span>
            </span>
          </div>

          <div className="search-footer-counts">
            {total > 0 && (
              <span>
                Showing {results.length} of {total} {total === 1 ? 'match' : 'matches'}
              </span>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
