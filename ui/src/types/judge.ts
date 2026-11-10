import { Span } from './span';

export interface JudgeResultDto {
  score: number;
  label: string;
  rationale: string;
  rubric: string;
  model: string;
  metadata: Record<string, any>;
}

export interface JudgeConfigDto {
  enabled: boolean;
  available_judges: string[];
  default_judge: string | null;
  configured_judges: string[];
}

export interface EvaluationData {
  score: number;
  label: string;
  rationale: string;
  rubric?: string;
  model?: string;
  judge_name?: string;
  child_span_id: string;
}

/**
 * Resolve evaluation data for a target span by checking if it is an evaluation span
 * or if a child 'gen_ai.evaluation' span exists linked to it.
 */
export function findEvaluationForSpan(span: Span | null | undefined, allSpans: Span[]): EvaluationData | null {
  if (!span) return null;

  // Case 1: The span itself is a gen_ai.evaluation span
  if (span.name === 'gen_ai.evaluation' && span.attributes) {
    const rawScore = span.attributes['gen_ai.evaluation.score'];
    const score = Number(rawScore);
    if (!isNaN(score)) {
      return {
        score,
        label: String(span.attributes['gen_ai.evaluation.label'] || (score >= 0.7 ? 'pass' : 'fail')),
        rationale: String(span.attributes['gen_ai.evaluation.rationale'] || ''),
        rubric: span.attributes['gen_ai.evaluation.rubric'],
        model: span.attributes['gen_ai.evaluation.model'],
        judge_name: span.attributes['agentloupe.judge.name'],
        child_span_id: span.span_id,
      };
    }
  }

  // Case 2: A child span with parent_span_id === span.span_id and name === 'gen_ai.evaluation' exists
  const evalSpan = allSpans.find(
    (s) => s.parent_span_id === span.span_id && s.name === 'gen_ai.evaluation'
  );
  if (evalSpan && evalSpan.attributes) {
    const rawScore = evalSpan.attributes['gen_ai.evaluation.score'];
    const score = Number(rawScore);
    if (!isNaN(score)) {
      return {
        score,
        label: String(evalSpan.attributes['gen_ai.evaluation.label'] || (score >= 0.7 ? 'pass' : 'fail')),
        rationale: String(evalSpan.attributes['gen_ai.evaluation.rationale'] || ''),
        rubric: evalSpan.attributes['gen_ai.evaluation.rubric'],
        model: evalSpan.attributes['gen_ai.evaluation.model'],
        judge_name: evalSpan.attributes['agentloupe.judge.name'],
        child_span_id: evalSpan.span_id,
      };
    }
  }

  return null;
}
