export interface SessionRun {
  run_id: string;
  start_time: number;
  end_time: number | null;
  duration_ms: number;
  status: string;
  span_count: number;
  created_at: number;
}

export interface Session {
  session_id: string;
  label: string | null;
  created_at: number;
  updated_at: number;
  turn_count: number;
  runs?: SessionRun[];
}
