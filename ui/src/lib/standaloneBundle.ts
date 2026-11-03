import { Span } from '../types/span';
import { AnomalyFlag, DecisionRationale } from '../types/anomalies';
import { useSpanStore } from '../state/spanStore';
import { useReplayStore } from '../state/replayStore';
import { useAnomalyStore } from '../state/anomalyStore';
import { useSessionStore } from '../state/sessionStore';

export interface StandaloneRunBundle {
  export_schema_version?: string;
  format_version?: string;
  run_id: string;
  exported_at?: string;
  bundle_size_bytes?: number;
  run_metadata?: {
    run_id?: string;
    framework?: string;
    start_time?: number;
    end_time?: number;
    duration_ms?: number;
    total_spans?: number;
    total_checkpoints?: number;
    labels?: Record<string, any>;
    thread_id?: string;
    agentloupe_version?: string;
    [key: string]: any;
  };
  spans: Span[];
  checkpoints?: any[];
  rationales?: DecisionRationale[];
  anomalies?: AnomalyFlag[];
  mcp_calls?: any[];
}

/**
 * Checks if the current environment is running as a standalone, offline single-file HTML viewer.
 */
export function isStandaloneMode(): boolean {
  if (typeof window === 'undefined') return false;
  if ((window as any).__AGENTLOUPE_STANDALONE__) return true;
  if ((window as any).__AGENTLOUPE_BUNDLE__) return true;
  const scriptEl = document.getElementById('agentloupe-run-bundle');
  if (scriptEl && scriptEl.textContent) {
    const text = scriptEl.textContent.trim();
    if (text && text !== '__AGENTLOUPE_BUNDLE_JSON__' && (text.startsWith('{') || text.startsWith('['))) {
      return true;
    }
  }
  return false;
}

/**
 * Retrieves the standalone run bundle from window or script tag.
 */
export function getStandaloneBundle(): StandaloneRunBundle | null {
  if (typeof window === 'undefined') return null;
  if ((window as any).__AGENTLOUPE_BUNDLE__) {
    return (window as any).__AGENTLOUPE_BUNDLE__;
  }
  const scriptEl = document.getElementById('agentloupe-run-bundle');
  if (scriptEl && scriptEl.textContent) {
    const text = scriptEl.textContent.trim();
    if (text && text !== '__AGENTLOUPE_BUNDLE_JSON__' && (text.startsWith('{') || text.startsWith('['))) {
      try {
        const bundle = JSON.parse(text) as StandaloneRunBundle;
        (window as any).__AGENTLOUPE_BUNDLE__ = bundle;
        (window as any).__AGENTLOUPE_STANDALONE__ = true;
        return bundle;
      } catch (err) {
        console.warn('Failed to parse #agentloupe-run-bundle JSON:', err);
      }
    }
  }
  return null;
}

/**
 * Hydrates all client stores with the standalone offline run bundle.
 * Disables WebSocket and server polling, marks environment as standalone.
 */
export function hydrateStandaloneStore(bundleInput?: StandaloneRunBundle | null): boolean {
  const bundle = bundleInput || getStandaloneBundle();
  if (!bundle) return false;

  if (typeof window !== 'undefined') {
    (window as any).__AGENTLOUPE_STANDALONE__ = true;
    (window as any).__AGENTLOUPE_BUNDLE__ = bundle;
  }

  const runId = bundle.run_id || (bundle.spans && bundle.spans[0]?.run_id) || 'standalone_run';
  const spans = Array.isArray(bundle.spans) ? bundle.spans : [];

  // 1. Hydrate spans into spanStore
  const spanStore = useSpanStore.getState();
  if (spans.length > 0) {
    spanStore.addSpans(spans);
  }
  spanStore.setRunId(runId);
  spanStore.setStatus('closed');

  // 2. Hydrate replay store
  const replayStore = useReplayStore.getState();
  replayStore.setTotalSpans(spans.length);
  replayStore.jumpToEnd();

  // 3. Hydrate anomalies and rationales
  const anomalyStore = useAnomalyStore.getState();
  if (typeof (anomalyStore as any).hydrateFromBundle === 'function') {
    (anomalyStore as any).hydrateFromBundle(bundle.anomalies || [], bundle.rationales || []);
  }

  // 4. Hydrate session grouping if spans exist
  if (spans.length > 0) {
    useSessionStore.getState().syncFromSpans(spans);
  }

  return true;
}
