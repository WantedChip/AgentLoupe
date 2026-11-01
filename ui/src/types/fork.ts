/**
 * Breakpoint and Fork Mode type definitions (Phase v0.3.6).
 */

export interface ForkResult {
  parent_run_id: string;
  new_run_id: string;
  checkpoint_id: string;
  spans_copied: number;
  checkpoints_copied: number;
  has_state_modification: boolean;
  forked_at: string;
  new_thread_id?: string | null;
}

export interface ForkRunRequest {
  checkpoint_id: string;
  modified_state?: Record<string, any> | null;
  new_run_id?: string | null;
}

export interface BreakpointRequest {
  node_name?: string;
  action?: 'set' | 'remove' | 'clear';
  enabled?: boolean;
}
