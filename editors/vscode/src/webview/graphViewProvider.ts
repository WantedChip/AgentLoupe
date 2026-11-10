import * as crypto from 'crypto';
import * as fs from 'fs';
import * as path from 'path';
import type * as vscode from 'vscode';
import { normalizePath } from '../matching/functionSpanMatcher';
import { ILogger } from '../server/outputChannel';
import { Span } from '../types/trace';
import { buildGraphFromSpans } from './graphBuilder';
import {
  createSetGraphDataMessage,
  createSetThemeMessage,
  createUpdateSpansMessage,
  GraphDataPayload,
  isWebviewToExtensionMessage,
  JumpToLocationPayload,
  WebviewToExtensionMessage,
} from './messageBridge';

/** Lazy lookup of the vscode runtime module */
function getVscodeModule(): typeof vscode | null {
  try {
    return require('vscode');
  } catch {
    return null;
  }
}

export interface GraphViewProviderOptions {
  logger?: ILogger;
  vscModule?: typeof vscode | null;
  host?: string;
  port?: number;
  maxBufferSpans?: number;
}

/**
 * Provides the Execution Graph sidebar webview in the Activity Bar.
 *
 * Implements vscode.WebviewViewProvider to render a real-time, interactive
 * execution DAG that automatically reflects live traces captured from the WebSocket stream.
 * Clicking nodes navigates directly to code definitions in ViewColumn.One.
 */
export class GraphViewProvider implements vscode.WebviewViewProvider, vscode.Disposable {
  public static readonly viewType = 'agentloupe.graphView';

  private readonly extensionUri: vscode.Uri;
  private readonly logger?: ILogger;
  private readonly vsc: typeof vscode | null;
  private readonly host: string;
  private readonly port: number;
  private readonly maxBufferSpans: number;

  private view: vscode.WebviewView | null = null;
  private isReady = false;
  private isDisposed = false;
  private spansBuffer: Span[] = [];
  private selectedRunId: string | undefined;
  private disposables: vscode.Disposable[] = [];

  constructor(extensionUri: vscode.Uri, options?: GraphViewProviderOptions) {
    this.extensionUri = extensionUri;
    this.logger = options?.logger;
    this.vsc = options?.vscModule !== undefined ? options.vscModule : getVscodeModule();
    this.host = options?.host || '127.0.0.1';
    this.port = options?.port || 8000;
    this.maxBufferSpans = options?.maxBufferSpans || 5000;

    // Listen for theme changes if runtime vscode is present
    if (this.vsc && this.vsc.window && typeof this.vsc.window.onDidChangeActiveColorTheme === 'function') {
      const themeSub = this.vsc.window.onDidChangeActiveColorTheme((theme) => {
        this.notifyThemeChanged(theme);
      });
      this.disposables.push(themeSub);
    }
  }

  public get serverHost(): string {
    return this.host;
  }

  public get serverPort(): number {
    return this.port;
  }

  /**
   * Called by VS Code when the sidebar webview view is resolved.
   */
  public resolveWebviewView(
    webviewView: vscode.WebviewView,
    _context: vscode.WebviewViewResolveContext,
    _token: vscode.CancellationToken
  ): void {
    this.view = webviewView;
    this.isReady = false;

    // Set webview options with local resource roots
    webviewView.webview.options = {
      enableScripts: true,
      localResourceRoots: [
        this.joinUri(this.extensionUri, 'media'),
        this.joinUri(this.extensionUri, 'icons'),
      ],
    };

    // Set initial HTML content with strict CSP
    webviewView.webview.html = this.getHtmlForWebview(webviewView.webview);

    // Handle messages sent from the Webview
    const msgSub = webviewView.webview.onDidReceiveMessage(async (message: unknown) => {
      await this.handleWebviewMessage(message);
    });
    this.disposables.push(msgSub);

    // Handle visibility changes
    if (typeof webviewView.onDidChangeVisibility === 'function') {
      const visSub = webviewView.onDidChangeVisibility(() => {
        if (webviewView.visible && this.isReady) {
          this.postCurrentGraphData();
        }
      });
      this.disposables.push(visSub);
    }

    // Clean up when view is disposed
    if (typeof webviewView.onDidDispose === 'function') {
      webviewView.onDidDispose(() => {
        this.view = null;
        this.isReady = false;
      });
    }

    this.logger?.debug('GraphViewProvider: webview view resolved');
  }

  /**
   * Safe URI join helper handling mock / runtime URIs.
   */
  private joinUri(base: vscode.Uri, ...segments: string[]): vscode.Uri {
    if (this.vsc?.Uri?.joinPath) {
      return this.vsc.Uri.joinPath(base, ...segments);
    }
    const joined = path.posix.join(base.path || '', ...segments);
    return {
      ...base,
      path: joined,
      fsPath: joined,
      toString: () => joined,
    } as unknown as vscode.Uri;
  }

  /**
   * Generates cryptographically random 32-character nonce for CSP script authorization.
   */
  public generateNonce(): string {
    return crypto.randomBytes(16).toString('hex');
  }

  /**
   * Constructs strict Content Security Policy header content.
   */
  public generateCsp(cspSource: string, nonce: string): string {
    return [
      "default-src 'none'",
      `script-src 'nonce-${nonce}' ${cspSource}`,
      `style-src ${cspSource} 'unsafe-inline'`,
      `img-src ${cspSource} https: data:`,
      `font-src ${cspSource}`,
    ].join('; ');
  }

  /**
   * Renders the complete HTML shell with strict CSP meta tag and bundled webview assets.
   */
  public getHtmlForWebview(webview: vscode.Webview): string {
    const nonce = this.generateNonce();
    const csp = this.generateCsp(webview.cspSource, nonce);

    const scriptUri = webview.asWebviewUri(
      this.joinUri(this.extensionUri, 'media', 'graph-webview', 'graphView.js')
    );
    const styleUri = webview.asWebviewUri(
      this.joinUri(this.extensionUri, 'media', 'graph-webview', 'graphView.css')
    );

    return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta http-equiv="Content-Security-Policy" content="${csp}">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>AgentLoupe Execution Graph</title>
  <link rel="stylesheet" href="${styleUri}">
</head>
<body class="agentloupe-graph-body">
  <!-- Header Bar -->
  <div class="graph-header">
    <div class="header-row">
      <div class="run-selector-container">
        <select id="run-select" class="run-select" title="Select Run">
          <option value="">No Active Run</option>
        </select>
        <button id="copy-run-btn" class="copy-run-btn" title="Copy Run ID">📋</button>
      </div>
      <div class="graph-toolbar">
        <button id="zoom-in-btn" class="tool-btn" title="Zoom In">➕</button>
        <button id="zoom-out-btn" class="tool-btn" title="Zoom Out">➖</button>
        <button id="zoom-fit-btn" class="tool-btn" title="Fit to View">⤢</button>
        <button id="open-external-toolbar-btn" class="tool-btn" title="Open in Browser Web UI">🌐</button>
      </div>
    </div>
    <div class="header-row">
      <span id="status-pill" class="status-pill success">Idle</span>
      <span id="stats-summary" class="stats-summary">0 nodes · 0 spans · 0ms</span>
    </div>
  </div>

  <!-- Graph Viewport Canvas -->
  <div id="graph-viewport-container" class="graph-viewport-container">
    <svg id="graph-svg" class="graph-svg">
      <defs>
        <marker id="arrow-marker" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M 0 1 L 10 5 L 0 9 z" fill="#64748b" />
        </marker>
        <marker id="arrow-marker-active" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M 0 1 L 10 5 L 0 9 z" fill="#38bdf8" />
        </marker>
      </defs>
      <g id="viewport-group" class="viewport-group">
        <g id="edges-group" class="edges-group"></g>
        <g id="nodes-group" class="nodes-group"></g>
      </g>
    </svg>

    <!-- Empty State -->
    <div id="empty-state" class="empty-state">
      <svg class="empty-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
        <circle cx="11" cy="11" r="7" />
        <path d="M21 21l-4.35-4.35" />
      </svg>
      <div class="empty-title">No Execution Traces Recorded</div>
      <div class="empty-desc">Run your multi-agent LLM pipeline to view the live execution graph in real time.</div>
    </div>
  </div>

  <!-- Bottom Detail Inspector Panel -->
  <div id="inspector-panel" class="inspector-panel hidden">
    <div class="inspector-header">
      <span id="inspector-title" class="inspector-title">Node Details</span>
      <button id="close-inspector-btn" class="close-inspector-btn" title="Close Inspector">×</button>
    </div>
    <div class="inspector-meta">
      <span class="inspector-label">Status:</span>
      <span id="inspector-status" class="inspector-value">SUCCESS</span>
      <span class="inspector-label">Category:</span>
      <span id="inspector-category" class="inspector-value">CHAIN</span>
      <span class="inspector-label">Duration:</span>
      <span id="inspector-duration" class="inspector-value">0 ms</span>
      <span class="inspector-label">Calls:</span>
      <span id="inspector-calls" class="inspector-value">1</span>
      <span class="inspector-label">Model:</span>
      <span id="inspector-model" class="inspector-value">None</span>
      <div id="inspector-location-row" style="display: contents;">
        <span class="inspector-label">Code:</span>
        <span id="inspector-location-link" class="inspector-value inspector-location-link"></span>
      </div>
    </div>
    <div class="inspector-actions">
      <button id="jump-code-btn" class="primary-btn">↗ Jump to Definition</button>
      <button id="open-web-btn" class="secondary-btn">🔍 View in Browser</button>
    </div>
  </div>

  <script nonce="${nonce}" src="${scriptUri}"></script>
</body>
</html>`;
  }

  /**
   * Dispatches and processes inbound messages received from the webview.
   */
  public async handleWebviewMessage(rawMessage: unknown): Promise<void> {
    if (!isWebviewToExtensionMessage(rawMessage)) {
      this.logger?.warn(`GraphViewProvider: received invalid or unrecognized webview message: ${JSON.stringify(rawMessage)}`);
      return;
    }

    const message = rawMessage as WebviewToExtensionMessage;
    switch (message.type) {
      case 'READY':
        this.isReady = true;
        this.logger?.debug('GraphViewProvider: webview reported READY');
        this.postCurrentGraphData();
        break;

      case 'JUMP_TO_LOCATION':
        await this.handleJumpToLocation(message.payload);
        break;

      case 'OPEN_EXTERNAL':
      case 'OPEN_IN_BROWSER':
        await this.handleOpenExternal(message.payload.url);
        break;

      case 'SELECT_SPAN':
        this.logger?.debug(`GraphViewProvider: span selected: ${message.payload.spanId}`);
        break;
    }
  }

  /**
   * Resolves a file path and navigates the editor to that location in ViewColumn.One.
   */
  public async handleJumpToLocation(payload: JumpToLocationPayload): Promise<boolean> {
    if (!this.vsc) {
      this.logger?.warn('GraphViewProvider: cannot jump to location outside extension host');
      return false;
    }

    const { filePath, line, column, functionName } = payload;
    if (!filePath && !functionName) {
      this.logger?.warn('GraphViewProvider: jump to location called without filePath or functionName');
      return false;
    }

    let targetUri: vscode.Uri | null = null;
    if (filePath) {
      targetUri = this.resolveFileUri(filePath);
      if (!targetUri) {
        targetUri = await this.searchWorkspaceForFile(filePath);
      }
    }

    if (!targetUri) {
      this.logger?.warn(`GraphViewProvider: could not resolve file path: ${filePath}`);
      return false;
    }

    try {
      const doc = await this.vsc.workspace.openTextDocument(targetUri);
      let targetLine = line && line > 0 ? line - 1 : 0;
      const targetCol = column && column > 0 ? column - 1 : 0;

      // If line is not specified or 0, locate function in document text
      if ((line === undefined || line <= 0) && functionName) {
        const found = this.findFunctionLineInDoc(doc, functionName);
        if (found !== null) {
          targetLine = found;
        }
      }

      const pos = new this.vsc.Position(targetLine, targetCol);
      const range = new this.vsc.Range(pos, pos);

      const editor = await this.vsc.window.showTextDocument(doc, {
        viewColumn: this.vsc.ViewColumn.One,
        selection: range,
        preserveFocus: false,
      });

      if (editor && typeof editor.revealRange === 'function') {
        editor.revealRange(range, this.vsc.TextEditorRevealType.InCenter);
      }

      this.logger?.info(`Jumped to location: ${targetUri.fsPath}:${targetLine + 1}`);
      return true;
    } catch (err) {
      this.logger?.error(`GraphViewProvider: failed to open text document at ${filePath}:${line}`, err);
      return false;
    }
  }

  /**
   * Resolves an absolute or relative file path against workspace folders.
   */
  public resolveFileUri(filePath: string): vscode.Uri | null {
    if (!this.vsc) return null;
    const norm = normalizePath(filePath);
    if (!norm) return null;

    // Check if already an absolute path
    if (path.isAbsolute(norm) || /^[a-zA-Z]:/.test(norm)) {
      return this.vsc.Uri.file(norm);
    }

    // Check workspace folders
    const folders = this.vsc.workspace.workspaceFolders;
    if (folders && folders.length > 0) {
      for (const folder of folders) {
        const candidate = this.joinUri(folder.uri, norm);
        if (fs.existsSync(candidate.fsPath)) {
          return candidate;
        }
      }
      return this.joinUri(folders[0].uri, norm);
    }

    return this.vsc.Uri.file(norm);
  }

  /**
   * Searches workspace for a filename if relative directory structure differs.
   */
  public async searchWorkspaceForFile(filePath: string): Promise<vscode.Uri | null> {
    if (!this.vsc || !this.vsc.workspace.findFiles) return null;
    const basename = path.posix.basename(normalizePath(filePath));
    if (!basename) return null;

    try {
      const results = await this.vsc.workspace.findFiles(`**/${basename}`, '**/node_modules/**', 1);
      if (results && results.length > 0) {
        return results[0];
      }
    } catch {
      // Ignore search failures
    }
    return null;
  }

  /**
   * Regex-scans document lines to find the declaration line of a function.
   */
  public findFunctionLineInDoc(doc: vscode.TextDocument, functionName: string): number | null {
    const text = doc.getText();
    const lines = text.split(/\r?\n/);
    const regex = new RegExp(
      `(?:def|async\\s+def|function|const|let|var)\\s+${functionName}\\b|${functionName}\\s*=\\s*(?:async\\s*)?\\(`
    );

    for (let i = 0; i < lines.length; i++) {
      if (regex.test(lines[i])) {
        return i;
      }
    }
    return null;
  }

  /**
   * Opens an external URL in the default browser.
   */
  public async handleOpenExternal(url: string): Promise<void> {
    if (!url) return;
    try {
      if (this.vsc?.env?.openExternal) {
        await this.vsc.env.openExternal(this.vsc.Uri.parse(url));
      }
    } catch (err) {
      this.logger?.error(`GraphViewProvider: failed to open URL ${url}`, err);
    }
  }

  /**
   * Ingests a single live span into the buffer and pushes graph update.
   */
  public addSpan(span: Span): void {
    this.spansBuffer.push(span);
    if (this.spansBuffer.length > this.maxBufferSpans) {
      this.spansBuffer.splice(0, this.spansBuffer.length - this.maxBufferSpans);
    }

    if (this.isReady && this.view?.visible) {
      const graphData = this.computeCurrentGraphData();
      this.postMessage(createUpdateSpansMessage({ ...graphData, spans: [span] }));
    }
  }

  /**
   * Ingests a batch of live or backlog spans into the buffer and pushes graph update.
   */
  public addSpans(spans: Span[]): void {
    if (!spans || spans.length === 0) return;
    this.spansBuffer.push(...spans);
    if (this.spansBuffer.length > this.maxBufferSpans) {
      this.spansBuffer.splice(0, this.spansBuffer.length - this.maxBufferSpans);
    }

    if (this.isReady && this.view?.visible) {
      this.postCurrentGraphData();
    }
  }

  /**
   * Replaces the current span buffer entirely.
   */
  public setSpans(spans: Span[]): void {
    this.spansBuffer = [...spans];
    this.postCurrentGraphData();
  }

  /**
   * Selects a specific Run ID to display.
   */
  public selectRun(runId: string): void {
    this.selectedRunId = runId;
    this.postCurrentGraphData();
  }

  /**
   * Triggers a full re-computation and refresh of the graph view.
   */
  public refresh(): void {
    this.postCurrentGraphData();
  }

  /**
   * Computes the current GraphDataPayload from buffered spans.
   */
  public computeCurrentGraphData(): GraphDataPayload {
    return buildGraphFromSpans(this.spansBuffer, { runId: this.selectedRunId });
  }

  /**
   * Posts current full graph data to the webview.
   */
  private postCurrentGraphData(): void {
    if (!this.view || !this.isReady) return;
    const data = this.computeCurrentGraphData();
    this.postMessage(createSetGraphDataMessage(data));
  }

  /**
   * Sends theme update notification to webview.
   */
  private notifyThemeChanged(theme: vscode.ColorTheme): void {
    if (!this.view || !this.isReady) return;
    const kind = theme.kind;
    let themeStr: 'dark' | 'light' | 'high-contrast' = 'dark';
    if (this.vsc) {
      if (kind === this.vsc.ColorThemeKind.Light) themeStr = 'light';
      else if (kind === this.vsc.ColorThemeKind.HighContrast || kind === this.vsc.ColorThemeKind.HighContrastLight) {
        themeStr = 'high-contrast';
      }
    }
    this.postMessage(createSetThemeMessage(themeStr));
  }

  /**
   * Posts typed message to the webview view.
   */
  public postMessage(message: unknown): Thenable<boolean> | undefined {
    if (this.view && this.view.webview) {
      return this.view.webview.postMessage(message);
    }
    return undefined;
  }

  /**
   * Cleans up resources, listeners, and references upon disposal.
   */
  public dispose(): void {
    if (this.isDisposed) return;
    this.isDisposed = true;
    for (const d of this.disposables) {
      try {
        d.dispose();
      } catch {
        // Ignore disposal errors
      }
    }
    this.disposables = [];
    this.spansBuffer = [];
    this.view = null;
    this.isReady = false;
  }
}
