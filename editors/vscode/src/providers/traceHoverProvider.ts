import type * as vscode from 'vscode';
import { FunctionSpanMatcher, FunctionTraceSummary } from '../matching/functionSpanMatcher';

/** Lazy lookup of the vscode runtime module */
function getVscodeModule(): typeof vscode | null {
  try {
    return require('vscode');
  } catch {
    return null;
  }
}

export interface HoverProviderOptions {
  host?: string;
  port?: number;
  vscModule?: typeof vscode | null;
}

/**
 * Formats a timestamp into a clean, human-readable UTC string.
 */
export function formatTraceTimestamp(ts: number): string {
  if (!ts || ts <= 0) {
    return 'Unknown';
  }
  let ms = ts;
  if (ts > 1e17) {
    ms = ts / 1e6; // nanoseconds -> ms
  } else if (ts > 1e14) {
    ms = ts / 1e3; // microseconds -> ms
  }

  try {
    const d = new Date(ms);
    if (isNaN(d.getTime())) {
      return 'Unknown';
    }
    return d.toISOString().replace('T', ' ').slice(0, 19) + ' UTC';
  } catch {
    return 'Unknown';
  }
}

/**
 * Builds the rich Markdown content for a function's trace hover.
 * Exported as a pure function for easy verification in automated unit tests.
 */
export function formatHoverMarkdown(
  summary: FunctionTraceSummary,
  options?: { host?: string; port?: number }
): string {
  const host = options?.host ?? '127.0.0.1';
  const port = options?.port ?? 8000;

  // Status icon & title
  let statusBadge = '🟢 Success';
  if (summary.status === 'error') {
    statusBadge = '🔴 Error';
  } else if (summary.status === 'running') {
    statusBadge = '🔵 Running...';
  }

  const lines: string[] = [];

  lines.push(`### ${statusBadge} &nbsp; AgentLoupe Trace: \`${summary.functionName}\``);
  lines.push('');

  // Core metadata
  const durationText =
    summary.status === 'running'
      ? '*In progress...*'
      : `\`${summary.durationMs}ms\``;

  lines.push(`- **Status:** \`${summary.status.toUpperCase()}\``);
  lines.push(`- **Duration:** ${durationText}`);
  lines.push(`- **Started:** \`${formatTraceTimestamp(summary.startTime)}\``);
  lines.push(`- **Run ID:** \`${summary.runId}\``);
  lines.push(`- **Span ID:** \`${summary.spanId}\``);

  // Error Section
  if (summary.status === 'error' && summary.errorMessage) {
    lines.push('');
    lines.push('---');
    lines.push(`> ⚠️ **Error:** \`${summary.errorMessage.trim()}\``);
  }

  // Decision Rationale Section
  if (summary.decisionRationale) {
    const { reason, selectedEdge, confidence } = summary.decisionRationale;
    if (reason || selectedEdge || confidence !== undefined) {
      lines.push('');
      lines.push('---');
      lines.push('#### 🧠 Decision Rationale');
      if (selectedEdge) {
        lines.push(`- **Selected Route:** \`-> ${selectedEdge}\``);
      }
      if (reason) {
        lines.push(`- **Reason:** ${reason}`);
      }
      if (confidence !== undefined) {
        const confPercent =
          confidence <= 1.0 ? Math.round(confidence * 100) : Math.round(confidence);
        lines.push(`- **Confidence:** \`${confPercent}%\``);
      }
    }
  }

  // LLM / GenAI Metrics Section
  if (summary.tokenUsage) {
    const { input, output, total, model } = summary.tokenUsage;
    if (input !== undefined || output !== undefined || total !== undefined || model) {
      lines.push('');
      lines.push('---');
      lines.push('#### ⚡ LLM Metrics');
      if (model) {
        lines.push(`- **Model:** \`${model}\``);
      }
      const tokenParts: string[] = [];
      if (input !== undefined) tokenParts.push(`${input} in`);
      if (output !== undefined) tokenParts.push(`${output} out`);
      const tokenDetail = tokenParts.length > 0 ? ` (${tokenParts.join(' / ')})` : '';
      if (total !== undefined) {
        lines.push(`- **Tokens:** \`${total} total\`${tokenDetail}`);
      } else if (tokenParts.length > 0) {
        lines.push(`- **Tokens:** \`${tokenParts.join(' / ')}\``);
      }
    }
  }

  // Action links
  const openArgs = encodeURIComponent(
    JSON.stringify([{ runId: summary.runId, spanId: summary.spanId, host, port }])
  );
  const copyArgs = encodeURIComponent(JSON.stringify([summary.runId]));

  lines.push('');
  lines.push('---');
  lines.push(
    `[🔍 View Full Trace](command:agentloupe.openTrace?${openArgs} "Open execution trace in AgentLoupe Web UI") &nbsp;|&nbsp; [📋 Copy Run ID](command:agentloupe.copyRunId?${copyArgs} "Copy run ID to clipboard")`
  );

  return lines.join('\n');
}

/**
 * VS Code HoverProvider supplying rich Markdown summaries of captured
 * executions when hovering over decorated function definitions.
 */
export class TraceHoverProvider implements vscode.HoverProvider {
  private readonly matcher: FunctionSpanMatcher;
  private readonly host: string;
  private readonly port: number;
  private readonly vsc: typeof vscode | null;

  constructor(matcher: FunctionSpanMatcher, options?: HoverProviderOptions) {
    this.matcher = matcher;
    this.host = options?.host ?? '127.0.0.1';
    this.port = options?.port ?? 8000;
    this.vsc = options?.vscModule !== undefined ? options.vscModule : getVscodeModule();
  }

  /**
   * Provides hover content when user hovers over a line in a supported document.
   */
  public async provideHover(
    document: vscode.TextDocument,
    position: vscode.Position,
    _token: vscode.CancellationToken
  ): Promise<vscode.Hover | null | undefined> {
    if (!document || !position) {
      return null;
    }

    // Match document against captured spans
    const decorations = await this.matcher.matchDocument(document);
    if (!decorations || decorations.length === 0) {
      return null;
    }

    // Check if the current hover position is on a decorated function definition line
    const matchedDec = decorations.find((d) => d.line === position.line);
    if (!matchedDec) {
      return null;
    }

    const markdownText = formatHoverMarkdown(matchedDec.summary, {
      host: this.host,
      port: this.port,
    });

    if (this.vsc?.MarkdownString && this.vsc?.Hover) {
      const md = new this.vsc.MarkdownString(markdownText, true);
      md.isTrusted = true;
      md.supportHtml = true;
      return new this.vsc.Hover(md, matchedDec.range);
    }

    return null;
  }
}
