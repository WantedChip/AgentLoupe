import { PlaygroundRequest, PlaygroundResponse } from '../../types/playground';

/**
 * Re-fire a captured chat completion span with optional message / parameter overrides.
 *
 * @param runId The active run ID
 * @param spanId The ID of the chat completion span to re-fire
 * @param request Optional overrides for model, messages, temperature, max_tokens, etc.
 * @returns PlaygroundResponse containing the new completion alongside original metrics
 */
export async function refirePlayground(
  runId: string,
  spanId: string,
  request: PlaygroundRequest = {}
): Promise<PlaygroundResponse> {
  const url = `/api/runs/${encodeURIComponent(runId)}/spans/${encodeURIComponent(spanId)}/playground`;

  const response = await fetch(url, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(request),
  });

  if (!response.ok) {
    let errorMessage = `HTTP ${response.status}: ${response.statusText}`;
    try {
      const errorJson = await response.json();
      if (errorJson && errorJson.detail) {
        errorMessage =
          typeof errorJson.detail === 'string'
            ? errorJson.detail
            : JSON.stringify(errorJson.detail);
      }
    } catch {
      try {
        const text = await response.text();
        if (text) errorMessage = text;
      } catch {
        // Fallback to HTTP status text
      }
    }
    throw new Error(errorMessage);
  }

  return (await response.json()) as PlaygroundResponse;
}
