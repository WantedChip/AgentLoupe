/**
 * Type definitions for AgentLoupe Run Diff (v0.3.5).
 *
 * Matches the backend Pydantic V2 models defined in `src/agentloupe/diff/schema.py`.
 */

export interface ValueDiff {
  old?: any;
  new?: any;
}

export interface StateDiff {
  keys_added: string[];
  keys_removed: string[];
  keys_modified: Record<string, ValueDiff>;
}

export type AlignedStepStatus = 'identical' | 'modified' | 'only_a' | 'only_b' | string;

export interface AlignedStep {
  step_index: number;
  step_a: number | null;
  step_b: number | null;
  node_name: string;
  subgraph_scope: string;
  status: AlignedStepStatus;
  state_diff: StateDiff | null;
  duration_a_ms: number | null;
  duration_b_ms: number | null;
  duration_diff_ms: number | null;
  span_id_a: string | null;
  span_id_b: string | null;
  checkpoint_id_a: string | null;
  checkpoint_id_b: string | null;
}

export interface DivergingEdge {
  source_node: string;
  target_node_a: string | null;
  target_node_b: string | null;
  step_index_a: number | null;
  step_index_b: number | null;
  description: string;
}

export interface DiffSummary {
  total_steps_a: number;
  total_steps_b: number;
  aligned_steps_count: number;
  identical_steps_count: number;
  modified_steps_count: number;
  only_a_steps_count: number;
  only_b_steps_count: number;
  has_state_divergence: boolean;
  has_structural_divergence: boolean;
}

export interface RunDiff {
  run_a_id: string;
  run_b_id: string;
  is_identical: boolean;
  aligned_steps: AlignedStep[];
  first_diverging_edge: DivergingEdge | null;
  summary: DiffSummary;
}
