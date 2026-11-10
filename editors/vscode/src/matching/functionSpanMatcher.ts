import * as path from 'path';
import type * as vscode from 'vscode';
import { ILogger } from '../server/outputChannel';
import {
  AGENTLOUPE_SEMCONV,
  CODE_SEMCONV,
  extractCodeLocation,
  GEN_AI_SEMCONV,
  Span,
} from '../types/trace';

/** Lazy lookup of the vscode runtime module */
function getVscodeModule(): typeof vscode | null {
  try {
    return require('vscode');
  } catch {
    return null;
  }
}

/** Execution status of a captured function span */
export type ExecutionStatus = 'success' | 'error' | 'running';

/** Summary of a function's trace execution for hover and gutter decoration */
export interface FunctionTraceSummary {
  span: Span;
  functionName: string;
  filePath?: string;
  lineNo?: number;
  status: ExecutionStatus;
  startTime: number;
  endTime: number | null;
  durationMs: number;
  runId: string;
  traceId: string;
  spanId: string;
  errorMessage?: string;
  decisionRationale?: {
    reason?: string;
    selectedEdge?: string;
    confidence?: number;
  };
  tokenUsage?: {
    input?: number;
    output?: number;
    total?: number;
    model?: string;
  };
}

/** Function decoration mapping in a document */
export interface MatchedFunctionDecoration {
  functionName: string;
  line: number; // 0-based line index
  range: vscode.Range;
  summary: FunctionTraceSummary;
}

/** Options for FunctionSpanMatcher */
export interface MatcherOptions {
  logger?: ILogger;
  vscModule?: typeof vscode | null;
}

/**
 * Normalizes a file path for cross-platform comparison.
 * Replaces backslashes with forward slashes, lowercases Windows drive letters,
 * strips file:// protocol if present, and removes redundant trailing slashes.
 */
export function normalizePath(p: string): string {
  if (!p) {
    return '';
  }
  let normalized = p.trim().replace(/\\/g, '/');

  // Strip file:// prefix if present
  if (normalized.startsWith('file:///')) {
    normalized = normalized.slice(8);
  } else if (normalized.startsWith('file://')) {
    normalized = normalized.slice(7);
  }

  // Normalize drive letter: 'c:/foo' vs 'C:/foo'
  normalized = normalized.replace(/^([a-zA-Z]):/, (_match, drive) => `${drive.toLowerCase()}:`);

  // Remove trailing slash unless root
  if (normalized.length > 1 && normalized.endsWith('/')) {
    normalized = normalized.slice(0, -1);
  }

  return normalized;
}

/**
 * Determines whether an active document path matches a span's recorded file path.
 * Handles absolute vs relative paths, drive letter casing, and directory separators.
 */
export function isPathMatch(docPath: string, spanFilePath: string): boolean {
  if (!docPath || !spanFilePath) {
    return false;
  }
  const normDoc = normalizePath(docPath);
  const normSpan = normalizePath(spanFilePath);

  if (normDoc === normSpan) {
    return true;
  }

  // Basenames must match
  const docBase = path.posix.basename(normDoc);
  const spanBase = path.posix.basename(normSpan);
  if (docBase.toLowerCase() !== spanBase.toLowerCase()) {
    return false;
  }

  // Check suffix match for relative paths
  if (normDoc.endsWith('/' + normSpan) || normSpan.endsWith('/' + normDoc)) {
    return true;
  }

  return false;
}

/**
 * Computes duration in milliseconds, safely handling nanoseconds, microseconds,
 * or milliseconds timestamps.
 */
export function computeDurationMs(startTime: number, endTime: number | null): number {
  if (!endTime || endTime <= startTime) {
    return 0;
  }
  const delta = endTime - startTime;
  // Determine scale based on the absolute magnitude of the epoch timestamp
  // Milliseconds ~1.7e12, Microseconds ~1.7e15, Nanoseconds ~1.7e18
  if (startTime > 1e17 || endTime > 1e17) {
    // Nanoseconds -> ms
    return Math.round(delta / 1e6);
  }
  if (startTime > 1e14 || endTime > 1e14) {
    // Microseconds -> ms
    return Math.round(delta / 1e3);
  }
  return Math.round(delta);
}

/**
 * Determines the execution status ('success' | 'error' | 'running') of a span.
 */
export function determineSpanStatus(span: Span): ExecutionStatus {
  // If span is still open (no end time or explicitly marked running)
  if (
    span.end_time === null ||
    span.end_time === undefined ||
    span.end_time === 0 ||
    span.attributes?.['agentloupe.status'] === 'running'
  ) {
    return 'running';
  }

  // Check error indicators
  const statusStr = (span.status || '').toUpperCase();
  if (statusStr === 'ERROR') {
    return 'error';
  }

  if (span.status_message && span.status_message.length > 0) {
    return 'error';
  }

  if (span.attributes) {
    const attrStatus = String(span.attributes['agentloupe.status'] || '').toLowerCase();
    if (attrStatus === 'error') {
      return 'error';
    }
    if (span.attributes['error'] === true) {
      return 'error';
    }
  }

  if (span.events && span.events.some((e) => e.name === 'exception' || e.name === 'error')) {
    return 'error';
  }

  return 'success';
}

/**
 * Extracts error message from span attributes or exception events.
 */
export function extractErrorMessage(span: Span): string | undefined {
  if (span.status_message) {
    return span.status_message;
  }

  const exEvent = span.events?.find((e) => e.name === 'exception' || e.name === 'error');
  if (exEvent?.attributes) {
    const msg =
      exEvent.attributes['exception.message'] ??
      exEvent.attributes['message'] ??
      exEvent.attributes['error.message'];
    if (typeof msg === 'string') {
      return msg;
    }
  }

  if (span.attributes) {
    const attrMsg = span.attributes['error.message'] ?? span.attributes['exception.message'];
    if (typeof attrMsg === 'string') {
      return attrMsg;
    }
  }

  return undefined;
}

/**
 * Extracts decision rationale from span attributes.
 */
export function extractDecisionRationale(
  span: Span
): FunctionTraceSummary['decisionRationale'] | undefined {
  const attrs = span.attributes;
  if (!attrs) {
    return undefined;
  }

  const reason = (attrs[AGENTLOUPE_SEMCONV.DECISION_REASON] ??
    attrs['agentloupe.decision.reason']) as string | undefined;
  const selectedEdge = (attrs[AGENTLOUPE_SEMCONV.DECISION_SELECTED_EDGE] ??
    attrs['agentloupe.decision.selected_edge']) as string | undefined;
  const rawConfidence =
    attrs[AGENTLOUPE_SEMCONV.DECISION_CONFIDENCE] ?? attrs['agentloupe.decision.confidence'];

  let confidence: number | undefined;
  if (typeof rawConfidence === 'number') {
    confidence = rawConfidence;
  } else if (typeof rawConfidence === 'string') {
    const parsed = parseFloat(rawConfidence);
    if (!isNaN(parsed)) {
      confidence = parsed;
    }
  }

  if (reason || selectedEdge || confidence !== undefined) {
    return { reason, selectedEdge, confidence };
  }

  return undefined;
}

/**
 * Extracts token usage and model info from span attributes.
 */
export function extractTokenUsage(span: Span): FunctionTraceSummary['tokenUsage'] | undefined {
  const attrs = span.attributes;
  if (!attrs) {
    return undefined;
  }

  const input =
    (attrs[GEN_AI_SEMCONV.USAGE_INPUT_TOKENS] as number | undefined) ??
    (attrs['gen_ai.usage.input_tokens'] as number | undefined);
  const output =
    (attrs[GEN_AI_SEMCONV.USAGE_OUTPUT_TOKENS] as number | undefined) ??
    (attrs['gen_ai.usage.output_tokens'] as number | undefined);
  const total =
    (attrs[GEN_AI_SEMCONV.USAGE_TOTAL_TOKENS] as number | undefined) ??
    (attrs['gen_ai.usage.total_tokens'] as number | undefined);
  const model =
    (attrs[GEN_AI_SEMCONV.RESPONSE_MODEL] as string | undefined) ??
    (attrs[GEN_AI_SEMCONV.REQUEST_MODEL] as string | undefined) ??
    (attrs['gen_ai.response.model'] as string | undefined) ??
    (attrs['gen_ai.request.model'] as string | undefined);

  if (input !== undefined || output !== undefined || total !== undefined || model !== undefined) {
    return { input, output, total, model };
  }

  return undefined;
}

/**
 * Converts a Span into a FunctionTraceSummary.
 */
export function spanToSummary(span: Span, fallbackFunctionName?: string): FunctionTraceSummary {
  const loc = extractCodeLocation(span);
  const functionName =
    loc?.functionName ??
    (span.attributes?.[CODE_SEMCONV.FUNCTION] as string | undefined) ??
    fallbackFunctionName ??
    span.name;

  const status = determineSpanStatus(span);
  const durationMs = computeDurationMs(span.start_time, span.end_time);

  return {
    span,
    functionName,
    filePath: loc?.filePath ?? (span.attributes?.[CODE_SEMCONV.FILEPATH] as string | undefined),
    lineNo: loc?.lineNo ?? (span.attributes?.[CODE_SEMCONV.LINENO] as number | undefined),
    status,
    startTime: span.start_time,
    endTime: span.end_time,
    durationMs,
    runId: span.run_id,
    traceId: span.trace_id,
    spanId: span.span_id,
    errorMessage: extractErrorMessage(span),
    decisionRationale: extractDecisionRationale(span),
    tokenUsage: extractTokenUsage(span),
  };
}

/**
 * Lightweight regex-based function symbol extractor for documents
 * when LSP symbol provider is unavailable or in test environments.
 */
export function extractSymbolsFromText(
  text: string,
  _languageId?: string
): { name: string; line: number }[] {
  const lines = text.split(/\r?\n/);
  const symbols: { name: string; line: number }[] = [];

  // Patterns for function declarations:
  // Python: def foo(...) or async def foo(...)
  const pyPattern = /^\s*(?:async\s+)?def\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*\(/;
  // JS/TS: function foo(...) or async function foo(...)
  const jsFuncPattern = /^\s*(?:export\s+)?(?:async\s+)?function\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\(/;
  // JS/TS: const foo = (...) => or const foo = async (...) =>
  const jsArrowPattern =
    /^\s*(?:export\s+)?(?:const|let|var)\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*=\s*(?:async\s*)?(?:\([^)]*\)|[a-zA-Z_][a-zA-Z0-9_]*)\s*=>/;
  // Method pattern: foo(...) { or async foo(...) {
  const methodPattern = /^\s*(?:public|private|protected|async|\s)*([a-zA-Z_][a-zA-Z0-9_]*)\s*\([^)]*\)\s*(?::\s*[^\{]+)?\s*\{/;

  for (let i = 0; i < lines.length; i++) {
    const lineText = lines[i];

    let match = pyPattern.exec(lineText);
    if (match) {
      symbols.push({ name: match[1], line: i });
      continue;
    }

    match = jsFuncPattern.exec(lineText);
    if (match) {
      symbols.push({ name: match[1], line: i });
      continue;
    }

    match = jsArrowPattern.exec(lineText);
    if (match) {
      symbols.push({ name: match[1], line: i });
      continue;
    }

    match = methodPattern.exec(lineText);
    if (match) {
      const name = match[1];
      // Skip common control flow keywords
      if (
        name !== 'if' &&
        name !== 'for' &&
        name !== 'while' &&
        name !== 'switch' &&
        name !== 'catch'
      ) {
        symbols.push({ name, line: i });
      }
    }
  }

  return symbols;
}

/**
 * Maintains an in-memory index of captured spans by file path, function name,
 * and line number from the live WebSocket trace stream.
 *
 * Matches spans against active editor documents, resolving symbols dynamically
 * via VS Code's `vscode.executeDocumentSymbolProvider` LSP API with resilient
 * regex fallback, and identifies the most recent execution for each function.
 */
export class FunctionSpanMatcher {
  private spans: Span[] = [];
  private spansByBasename: Map<string, Span[]> = new Map();
  private logger?: ILogger;
  private vsc: typeof vscode | null;

  constructor(options?: MatcherOptions) {
    this.logger = options?.logger;
    this.vsc = options?.vscModule !== undefined ? options.vscModule : getVscodeModule();
  }

  /**
   * Clear all indexed spans.
   */
  public clear(): void {
    this.spans = [];
    this.spansByBasename.clear();
  }

  /**
   * Add a single span to the in-memory index.
   */
  public addSpan(span: Span): void {
    this.spans.push(span);

    const loc = extractCodeLocation(span);
    const filePath = loc?.filePath ?? (span.attributes?.[CODE_SEMCONV.FILEPATH] as string | undefined);
    if (filePath) {
      const base = path.posix.basename(normalizePath(filePath)).toLowerCase();
      const existing = this.spansByBasename.get(base) || [];
      existing.push(span);
      this.spansByBasename.set(base, existing);
    }
  }

  /**
   * Add multiple spans to the in-memory index.
   */
  public addSpans(spans: Span[]): void {
    for (const span of spans) {
      this.addSpan(span);
    }
  }

  /**
   * Total number of captured spans currently indexed.
   */
  public get totalSpans(): number {
    return this.spans.length;
  }

  /**
   * Retrieve all spans matching a document path.
   */
  public getSpansForDocument(docPath: string): Span[] {
    const base = path.posix.basename(normalizePath(docPath)).toLowerCase();
    const candidateSpans = this.spansByBasename.get(base) || [];

    // Filter to ensure true path match
    return candidateSpans.filter((span) => {
      const loc = extractCodeLocation(span);
      const spanPath = loc?.filePath ?? (span.attributes?.[CODE_SEMCONV.FILEPATH] as string | undefined);
      return spanPath ? isPathMatch(docPath, spanPath) : false;
    });
  }

  /**
   * Retrieve the most recent execution summary for a specific function in a file.
   */
  public getMostRecentExecution(docPath: string, functionName: string): FunctionTraceSummary | undefined {
    const matchingSpans = this.getSpansForDocument(docPath);
    if (matchingSpans.length === 0) {
      return undefined;
    }

    const fnSpans = matchingSpans.filter((s) => {
      const loc = extractCodeLocation(s);
      const fn =
        loc?.functionName ??
        (s.attributes?.[CODE_SEMCONV.FUNCTION] as string | undefined) ??
        s.name;
      return fn === functionName;
    });

    if (fnSpans.length === 0) {
      return undefined;
    }

    // Sort by: running executions first, then latest start_time
    fnSpans.sort((a, b) => {
      const aRunning = a.end_time === null || a.end_time === 0;
      const bRunning = b.end_time === null || b.end_time === 0;
      if (aRunning && !bRunning) return -1;
      if (!aRunning && bRunning) return 1;
      return b.start_time - a.start_time;
    });

    return spanToSummary(fnSpans[0], functionName);
  }

  /**
   * Matches an open document against indexed spans, resolving function definition lines
   * using LSP document symbols or regex fallback, and returning gutter decoration mappings.
   */
  public async matchDocument(
    document: vscode.TextDocument
  ): Promise<MatchedFunctionDecoration[]> {
    const docPath = document.uri?.fsPath || document.fileName || '';
    if (!docPath) {
      return [];
    }

    const docSpans = this.getSpansForDocument(docPath);
    if (docSpans.length === 0) {
      return [];
    }

    // Group spans by function name and determine the most recent execution for each
    const spansByFn = new Map<string, Span[]>();
    for (const span of docSpans) {
      const loc = extractCodeLocation(span);
      const fnName =
        loc?.functionName ??
        (span.attributes?.[CODE_SEMCONV.FUNCTION] as string | undefined) ??
        span.name;
      if (fnName) {
        const list = spansByFn.get(fnName) || [];
        list.push(span);
        spansByFn.set(fnName, list);
      }
    }

    const latestSummaries = new Map<string, FunctionTraceSummary>();
    for (const [fnName, fSpans] of spansByFn.entries()) {
      fSpans.sort((a, b) => {
        const aRunning = a.end_time === null || a.end_time === 0;
        const bRunning = b.end_time === null || b.end_time === 0;
        if (aRunning && !bRunning) return -1;
        if (!aRunning && bRunning) return 1;
        return b.start_time - a.start_time;
      });
      latestSummaries.set(fnName, spanToSummary(fSpans[0], fnName));
    }

    // 1. Attempt to resolve symbols via VS Code LSP
    let detectedSymbols: { name: string; line: number }[] = [];
    if (this.vsc?.commands?.executeCommand && document.uri) {
      try {
        const lspSymbols = await this.vsc.commands.executeCommand<vscode.DocumentSymbol[]>(
          'vscode.executeDocumentSymbolProvider',
          document.uri
        );
        if (Array.isArray(lspSymbols) && lspSymbols.length > 0) {
          detectedSymbols = this.flattenDocumentSymbols(lspSymbols);
        }
      } catch (err) {
        this.logger?.debug(`LSP symbol lookup failed, falling back to regex: ${String(err)}`);
      }
    }

    // 2. Fallback to regex line scanning if LSP returned no symbols
    if (detectedSymbols.length === 0) {
      const text = document.getText();
      detectedSymbols = extractSymbolsFromText(text, document.languageId);
    }

    // Build decoration map, matching symbol names with function executions
    const decorations: MatchedFunctionDecoration[] = [];
    const decoratedLines = new Set<number>();
    const matchedFunctions = new Set<string>();

    for (const sym of detectedSymbols) {
      const summary = latestSummaries.get(sym.name);
      if (summary && !decoratedLines.has(sym.line)) {
        decoratedLines.add(sym.line);
        matchedFunctions.add(sym.name);
        const range = this.createLineRange(sym.line);
        decorations.push({
          functionName: sym.name,
          line: sym.line,
          range,
          summary,
        });
      }
    }

    // 3. Line number fallback: if any function span has code.lineno that wasn't matched above
    for (const [fnName, summary] of latestSummaries.entries()) {
      if (!matchedFunctions.has(fnName) && typeof summary.lineNo === 'number' && summary.lineNo > 0) {
        const targetLine = summary.lineNo - 1; // 1-based to 0-based
        if (targetLine < document.lineCount && !decoratedLines.has(targetLine)) {
          decoratedLines.add(targetLine);
          matchedFunctions.add(fnName);
          const range = this.createLineRange(targetLine);
          decorations.push({
            functionName: fnName,
            line: targetLine,
            range,
            summary,
          });
        }
      }
    }

    return decorations;
  }

  /**
   * Helper to construct a vscode.Range or fallback Range object.
   */
  private createLineRange(line: number): vscode.Range {
    if (this.vsc?.Range) {
      return new this.vsc.Range(line, 0, line, 0);
    }
    // Fallback range object matching vscode.Range interface
    return {
      start: { line, character: 0 },
      end: { line, character: 0 },
      isEmpty: true,
      isSingleLine: true,
      contains: () => false,
      intersection: () => undefined,
      union: () => undefined as any,
      with: () => undefined as any,
    } as unknown as vscode.Range;
  }

  /**
   * Recursively flattens hierarchical VS Code DocumentSymbols,
   * extracting functions, methods, and constructors.
   */
  private flattenDocumentSymbols(
    symbols: vscode.DocumentSymbol[]
  ): { name: string; line: number }[] {
    const result: { name: string; line: number }[] = [];
    const vsc = this.vsc;

    const functionKinds = new Set<number>([
      vsc?.SymbolKind?.Function ?? 11,
      vsc?.SymbolKind?.Method ?? 5,
      vsc?.SymbolKind?.Constructor ?? 8,
    ]);

    const walk = (items: vscode.DocumentSymbol[]) => {
      for (const item of items) {
        if (functionKinds.has(item.kind)) {
          const line = item.selectionRange?.start?.line ?? item.range?.start?.line ?? 0;
          result.push({ name: item.name, line });
        }
        if (item.children && Array.isArray(item.children)) {
          walk(item.children);
        }
      }
    };

    walk(symbols);
    return result;
  }
}
