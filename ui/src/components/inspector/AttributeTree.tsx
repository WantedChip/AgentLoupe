import React, { useState, useMemo, useCallback } from 'react';
import {
  ChevronDown,
  ChevronRight,
  Search,
  X,
  Copy,
  Check,
  ChevronsDownUp,
  ChevronsUpDown,
  Code2,
} from 'lucide-react';
import { parseRedactedSegments } from '../../state/settingsStore';

export type ValueType =
  | 'string'
  | 'number'
  | 'boolean'
  | 'null'
  | 'undefined'
  | 'array'
  | 'object';

/**
 * Determines the precise JSON value type for syntax coloring and recursive handling.
 */
export function getValueType(value: any): ValueType {
  if (value === null) return 'null';
  if (value === undefined) return 'undefined';
  if (Array.isArray(value)) return 'array';
  const t = typeof value;
  if (t === 'string') return 'string';
  if (t === 'number') return 'number';
  if (t === 'boolean') return 'boolean';
  if (t === 'object') return 'object';
  return 'string';
}

/**
 * Checks if a key-value node or any of its descendants match the filter query.
 */
export function nodeMatchesFilter(key: string, value: any, query: string): boolean {
  if (!query) return true;
  const q = query.toLowerCase();

  // 1. Key name matches
  if (key.toLowerCase().includes(q)) return true;

  const vType = getValueType(value);

  // 2. Primitives match
  if (vType === 'string') {
    return String(value).toLowerCase().includes(q);
  }
  if (vType === 'number' || vType === 'boolean') {
    return String(value).toLowerCase().includes(q);
  }

  // 3. Recursive check for objects and arrays
  if (vType === 'array') {
    return (value as any[]).some((item, index) =>
      nodeMatchesFilter(String(index), item, query)
    );
  }
  if (vType === 'object') {
    return Object.entries(value as Record<string, any>).some(([k, v]) =>
      nodeMatchesFilter(k, v, query)
    );
  }

  return false;
}

/**
 * Attempts to parse a JSON string into an object/array. Returns null if not valid JSON.
 */
export function tryParseJson(str: string): any | null {
  if (typeof str !== 'string') return null;
  const trimmed = str.trim();
  if (
    (trimmed.startsWith('{') && trimmed.endsWith('}')) ||
    (trimmed.startsWith('[') && trimmed.endsWith(']'))
  ) {
    try {
      return JSON.parse(trimmed);
    } catch {
      return null;
    }
  }
  return null;
}

/**
 * Highlights [REDACTED:<category>] tokens with .redacted-pill badges.
 */
export function renderStringWithRedaction(raw: string): React.ReactNode {
  const segments = parseRedactedSegments(raw);
  if (segments.length === 0) return raw;
  if (segments.length === 1 && !segments[0].isRedacted) return raw;

  return (
    <>
      {segments.map((seg, idx) =>
        seg.isRedacted ? (
          <span
            key={idx}
            className="redacted-pill"
            title={`Sensitive ${seg.category || 'PII'} stripped before disk persistence`}
          >
            {seg.text}
          </span>
        ) : (
          <React.Fragment key={idx}>{seg.text}</React.Fragment>
        )
      )}
    </>
  );
}

interface TreeNodeProps {
  keyName: string;
  value: any;
  depth: number;
  filterQuery: string;
  defaultExpandedDepth?: number;
  forceExpandAll?: boolean | null;
}

const TreeNode: React.FC<TreeNodeProps> = ({
  keyName,
  value,
  depth,
  filterQuery,
  defaultExpandedDepth = 1,
  forceExpandAll = null,
}) => {
  const vType = getValueType(value);
  const isContainer = vType === 'object' || vType === 'array';

  // State for user expansion
  const [isExpanded, setIsExpanded] = useState<boolean>(() => {
    if (filterQuery) return true;
    return depth < defaultExpandedDepth;
  });

  // State for long string expansion
  const [isStringExpanded, setIsStringExpanded] = useState<boolean>(false);
  // State for parsed JSON view toggle (if string happens to be serialized JSON)
  const [parsedJsonView, setParsedJsonView] = useState<boolean>(false);
  const [copiedValue, setCopiedValue] = useState<boolean>(false);

  // Sync forced expand/collapse from parent toolbar
  React.useEffect(() => {
    if (forceExpandAll !== null) {
      setIsExpanded(forceExpandAll);
    }
  }, [forceExpandAll]);

  // If query is non-empty, auto-expand to reveal matches
  React.useEffect(() => {
    if (filterQuery) {
      setIsExpanded(true);
    }
  }, [filterQuery]);

  // Check if current node matches the filter query
  const matches = useMemo(
    () => nodeMatchesFilter(keyName, value, filterQuery),
    [keyName, value, filterQuery]
  );

  if (!matches) {
    return null;
  }

  const handleCopyValue = async (valToCopy: any) => {
    try {
      const text =
        typeof valToCopy === 'string'
          ? valToCopy
          : JSON.stringify(valToCopy, null, 2);
      await navigator.clipboard.writeText(text);
      setCopiedValue(true);
      setTimeout(() => setCopiedValue(false), 1500);
    } catch (err) {
      console.error('Failed to copy value:', err);
    }
  };

  // Render container: Object or Array
  if (isContainer) {
    const isArray = vType === 'array';
    const entries = isArray
      ? (value as any[]).map((v, i) => [String(i), v] as [string, any])
      : Object.entries(value as Record<string, any>);

    const childCount = entries.length;
    const summaryText = isArray
      ? `Array(${childCount})`
      : `{ ${childCount} ${childCount === 1 ? 'property' : 'properties'} }`;

    return (
      <div className="tree-node container-node">
        <div
          className="tree-node-row"
          onClick={() => setIsExpanded(!isExpanded)}
          style={{ paddingLeft: `${depth * 14}px` }}
        >
          <button
            type="button"
            className="tree-chevron-btn"
            onClick={(e) => {
              e.stopPropagation();
              setIsExpanded(!isExpanded);
            }}
            aria-label={isExpanded ? 'Collapse' : 'Expand'}
          >
            {isExpanded ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
          </button>

          <span className="tree-key">{keyName}:</span>
          <span className="tree-summary-pill">{summaryText}</span>

          <button
            type="button"
            className="tree-copy-btn"
            onClick={(e) => {
              e.stopPropagation();
              handleCopyValue(value);
            }}
            title="Copy branch JSON"
            aria-label="Copy JSON"
          >
            {copiedValue ? <Check size={11} className="text-emerald" /> : <Copy size={11} />}
          </button>
        </div>

        {isExpanded && (
          <div className="tree-children-container">
            {childCount === 0 ? (
              <div
                className="tree-empty-pill"
                style={{ paddingLeft: `${(depth + 1) * 14}px` }}
              >
                {isArray ? '[] (empty array)' : '{} (empty object)'}
              </div>
            ) : (
              entries.map(([childKey, childVal]) => (
                <TreeNode
                  key={childKey}
                  keyName={childKey}
                  value={childVal}
                  depth={depth + 1}
                  filterQuery={filterQuery}
                  defaultExpandedDepth={defaultExpandedDepth}
                  forceExpandAll={forceExpandAll}
                />
              ))
            )}
          </div>
        )}
      </div>
    );
  }

  // Check if string contains parseable JSON
  const parsedJson = vType === 'string' ? tryParseJson(value) : null;

  // Render Primitive values
  const stringVal = String(value);
  const isLongString = vType === 'string' && (stringVal.length > 80 || stringVal.includes('\n'));

  return (
    <div
      className="tree-node leaf-node"
      style={{ paddingLeft: `${depth * 14 + 18}px` }}
    >
      <div className="tree-leaf-row">
        <span className="tree-key">{keyName}:</span>

        {/* If JSON string and parsed view is enabled */}
        {parsedJson && parsedJsonView ? (
          <div className="tree-parsed-json-wrapper">
            <button
              type="button"
              className="tree-view-toggle-btn active"
              onClick={() => setParsedJsonView(false)}
              title="Show as raw string"
            >
              <Code2 size={11} style={{ marginRight: 3 }} />
              Raw String
            </button>
            <TreeNode
              keyName="parsed"
              value={parsedJson}
              depth={depth + 1}
              filterQuery={filterQuery}
              defaultExpandedDepth={defaultExpandedDepth}
              forceExpandAll={forceExpandAll}
            />
          </div>
        ) : (
          <div className="tree-value-wrapper">
            {vType === 'string' && (
              <span className="tree-val-string">
                &quot;
                {renderStringWithRedaction(
                  isLongString && !isStringExpanded
                    ? `${stringVal.substring(0, 80)}…`
                    : stringVal
                )}
                &quot;
              </span>
            )}

            {vType === 'number' && (
              <span className="tree-val-number mono">{value}</span>
            )}

            {vType === 'boolean' && (
              <span className="tree-val-boolean mono">{value ? 'true' : 'false'}</span>
            )}

            {vType === 'null' && (
              <span className="tree-val-null mono">null</span>
            )}

            {vType === 'undefined' && (
              <span className="tree-val-undefined mono">undefined</span>
            )}

            {/* Long string Show more/less toggle */}
            {isLongString && (
              <button
                type="button"
                className="tree-show-more-btn"
                onClick={() => setIsStringExpanded(!isStringExpanded)}
              >
                {isStringExpanded ? 'Show less' : `+${stringVal.length - 80} more`}
              </button>
            )}

            {/* Parse JSON toggle if valid JSON string */}
            {parsedJson && !parsedJsonView && (
              <button
                type="button"
                className="tree-view-toggle-btn"
                onClick={() => setParsedJsonView(true)}
                title="Format and inspect as nested JSON"
              >
                <Code2 size={11} style={{ marginRight: 3 }} />
                Parse JSON
              </button>
            )}

            {/* Copy value button */}
            <button
              type="button"
              className="tree-copy-btn"
              onClick={() => handleCopyValue(value)}
              title="Copy value"
              aria-label="Copy value"
            >
              {copiedValue ? <Check size={11} className="text-emerald" /> : <Copy size={11} />}
            </button>
          </div>
        )}
      </div>
    </div>
  );
};

export interface AttributeTreeProps {
  data: Record<string, any> | any[];
  title?: string;
  defaultExpandedDepth?: number;
}

export const AttributeTree: React.FC<AttributeTreeProps> = ({
  data,
  title,
  defaultExpandedDepth = 1,
}) => {
  const [filterQuery, setFilterQuery] = useState<string>('');
  const [forceExpandAll, setForceExpandAll] = useState<boolean | null>(null);

  const entries = useMemo(() => {
    if (!data) return [];
    if (Array.isArray(data)) {
      return data.map((v, i) => [String(i), v] as [string, any]);
    }
    return Object.entries(data);
  }, [data]);

  // Compute matched items count
  const matchCount = useMemo(() => {
    if (!filterQuery) return entries.length;
    return entries.filter(([k, v]) => nodeMatchesFilter(k, v, filterQuery)).length;
  }, [entries, filterQuery]);

  const handleExpandAll = useCallback(() => {
    setForceExpandAll(true);
  }, []);

  const handleCollapseAll = useCallback(() => {
    setForceExpandAll(false);
  }, []);

  if (!data || entries.length === 0) {
    return (
      <div className="attribute-tree-empty">
        <span className="text-muted">No attributes or data available</span>
      </div>
    );
  }

  return (
    <div className="attribute-tree-container">
      {/* Search & Tree Toolbar */}
      <div className="attribute-tree-toolbar">
        {title && <span className="attribute-tree-title">{title}</span>}
        <div className="attribute-search-box">
          <Search size={13} className="search-icon" />
          <input
            type="text"
            className="attribute-search-input"
            placeholder="Filter keys and values..."
            value={filterQuery}
            onChange={(e) => setFilterQuery(e.target.value)}
          />
          {filterQuery && (
            <button
              type="button"
              className="clear-search-btn"
              onClick={() => setFilterQuery('')}
              title="Clear filter"
              aria-label="Clear filter"
            >
              <X size={12} />
            </button>
          )}
        </div>

        <div className="attribute-toolbar-actions">
          {filterQuery && (
            <span className="match-counter" title={`${matchCount} top-level matching entries`}>
              {matchCount} {matchCount === 1 ? 'match' : 'matches'}
            </span>
          )}

          <button
            type="button"
            className="tree-tool-btn"
            onClick={handleExpandAll}
            title="Expand all nodes"
            aria-label="Expand all"
          >
            <ChevronsUpDown size={13} />
          </button>
          <button
            type="button"
            className="tree-tool-btn"
            onClick={handleCollapseAll}
            title="Collapse all nodes"
            aria-label="Collapse all"
          >
            <ChevronsDownUp size={13} />
          </button>
        </div>
      </div>

      {/* Render Tree Nodes */}
      <div className="attribute-tree-body">
        {matchCount === 0 && filterQuery ? (
          <div className="attribute-tree-no-matches">
            <span className="text-muted">No keys or values matching &quot;{filterQuery}&quot;</span>
          </div>
        ) : (
          entries.map(([key, val]) => (
            <TreeNode
              key={key}
              keyName={key}
              value={val}
              depth={0}
              filterQuery={filterQuery}
              defaultExpandedDepth={defaultExpandedDepth}
              forceExpandAll={forceExpandAll}
            />
          ))
        )}
      </div>
    </div>
  );
};
