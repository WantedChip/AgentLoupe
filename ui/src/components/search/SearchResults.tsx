import React, { useEffect, useRef } from 'react';
import {
  SearchResult,
  formatCategoryLabel,
  getCategoryBadgeClass,
  parseSnippetParts,
} from '../../types/search';
import {
  MessageSquare,
  Compass,
  Wrench,
  Bot,
  Layers,
  ArrowRight,
  Hash,
} from 'lucide-react';

interface SearchResultsProps {
  results: SearchResult[];
  selectedIndex: number;
  onSelectResult: (result: SearchResult) => void;
  onHoverResult?: (index: number) => void;
}

const getCategoryIcon = (category: string) => {
  const norm = (category || '').toLowerCase();
  switch (norm) {
    case 'prompt':
      return <MessageSquare size={13} />;
    case 'rationale':
      return <Compass size={13} />;
    case 'tool':
      return <Wrench size={13} />;
    case 'completion':
      return <Bot size={13} />;
    case 'span':
      return <Layers size={13} />;
    default:
      return <Hash size={13} />;
  }
};

export const SearchResults: React.FC<SearchResultsProps> = ({
  results,
  selectedIndex,
  onSelectResult,
  onHoverResult,
}) => {
  const selectedItemRef = useRef<HTMLDivElement | null>(null);

  // Auto-scroll selected item into view when navigating via arrow keys
  useEffect(() => {
    if (selectedItemRef.current) {
      selectedItemRef.current.scrollIntoView({
        block: 'nearest',
        behavior: 'smooth',
      });
    }
  }, [selectedIndex]);

  if (results.length === 0) {
    return null;
  }

  return (
    <div className="search-results-list" role="listbox" aria-label="Search Results">
      {results.map((result, index) => {
        const isSelected = index === selectedIndex;
        const categoryLabel = formatCategoryLabel(result.category);
        const badgeClass = getCategoryBadgeClass(result.category);
        const snippetParts = parseSnippetParts(result.snippet);
        const shortRunId =
          result.run_id && result.run_id.length > 8
            ? `${result.run_id.substring(0, 8)}…`
            : result.run_id || 'unknown';

        return (
          <div
            key={`${result.run_id}-${result.span_id}-${result.category}-${index}`}
            ref={isSelected ? selectedItemRef : null}
            role="option"
            aria-selected={isSelected}
            className={`search-result-item ${isSelected ? 'selected' : ''}`}
            onClick={() => onSelectResult(result)}
            onMouseEnter={() => onHoverResult?.(index)}
          >
            {/* Top row: Category badge, Span Name, Run ID, Jump Action */}
            <div className="search-result-header">
              <div className="search-result-meta-left">
                <span className={`search-category-badge ${badgeClass}`}>
                  {getCategoryIcon(result.category)}
                  <span>{categoryLabel}</span>
                </span>
                <span className="search-span-name" title={result.name}>
                  {result.name}
                </span>
              </div>

              <div className="search-result-meta-right">
                <span className="search-run-id-pill" title={`Run ID: ${result.run_id}`}>
                  Run: {shortRunId}
                </span>
                <span className="search-jump-hint" aria-hidden="true">
                  <ArrowRight size={12} />
                  <span>Jump</span>
                </span>
              </div>
            </div>

            {/* Snippet Row: rendering matched <mark> tokens cleanly */}
            <div className="search-snippet-content">
              {snippetParts.map((part, pIdx) =>
                part.isMatch ? (
                  <mark key={pIdx} className="search-highlight">
                    {part.text}
                  </mark>
                ) : (
                  <span key={pIdx}>{part.text}</span>
                )
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
};
