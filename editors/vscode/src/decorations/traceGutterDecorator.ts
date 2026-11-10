import type * as vscode from 'vscode';
import { FunctionSpanMatcher, MatchedFunctionDecoration } from '../matching/functionSpanMatcher';
import { ILogger } from '../server/outputChannel';
import { getGutterIconPath } from './icons';

/** Lazy lookup of the vscode runtime module */
function getVscodeModule(): typeof vscode | null {
  try {
    return require('vscode');
  } catch {
    return null;
  }
}

export interface DecoratorOptions {
  logger?: ILogger;
  debounceMs?: number;
  vscModule?: typeof vscode | null;
}

/**
 * Manages gutter decorations for functions in active editors based on captured traces.
 *
 * Applies theme-adaptive green (success), red (error/anomaly), and blue (active) loupe icons
 * to function definition lines, with ~300ms debounced recomputation on document edits.
 */
export class TraceGutterDecorator implements vscode.Disposable {
  private readonly matcher: FunctionSpanMatcher;
  private readonly context?: vscode.ExtensionContext;
  private readonly logger?: ILogger;
  private readonly debounceMs: number;
  private readonly vsc: typeof vscode | null;

  public successDecorationType: vscode.TextEditorDecorationType | null = null;
  public errorDecorationType: vscode.TextEditorDecorationType | null = null;
  public runningDecorationType: vscode.TextEditorDecorationType | null = null;

  private pendingDebounceTimers: Map<string, NodeJS.Timeout> = new Map();
  private isDisposed = false;

  constructor(
    matcher: FunctionSpanMatcher,
    context?: vscode.ExtensionContext,
    options?: DecoratorOptions
  ) {
    this.matcher = matcher;
    this.context = context;
    this.logger = options?.logger;
    this.debounceMs = options?.debounceMs ?? 300;
    this.vsc = options?.vscModule !== undefined ? options.vscModule : getVscodeModule();

    this.initDecorationTypes();
  }

  /**
   * Initializes the three TextEditorDecorationType instances for success, error, and running.
   */
  private initDecorationTypes(): void {
    if (!this.vsc?.window?.createTextEditorDecorationType) {
      return;
    }

    const successIcon = getGutterIconPath('success', this.context);
    const errorIcon = getGutterIconPath('error', this.context);
    const runningIcon = getGutterIconPath('running', this.context);

    this.successDecorationType = this.vsc.window.createTextEditorDecorationType({
      gutterIconPath: successIcon,
      gutterIconSize: 'contain',
      isWholeLine: false,
    });

    this.errorDecorationType = this.vsc.window.createTextEditorDecorationType({
      gutterIconPath: errorIcon,
      gutterIconSize: 'contain',
      isWholeLine: false,
    });

    this.runningDecorationType = this.vsc.window.createTextEditorDecorationType({
      gutterIconPath: runningIcon,
      gutterIconSize: 'contain',
      isWholeLine: false,
    });
  }

  /**
   * Recomputes and applies gutter decorations to a specific text editor.
   */
  public async updateEditor(editor: vscode.TextEditor | undefined): Promise<void> {
    if (this.isDisposed || !editor || !editor.document) {
      return;
    }

    try {
      const decorations = await this.matcher.matchDocument(editor.document);
      this.applyDecorations(editor, decorations);
    } catch (err) {
      this.logger?.debug(`Failed to update decorations for ${editor.document.fileName}: ${String(err)}`);
    }
  }

  /**
   * Applies the partitioned decoration ranges to the text editor.
   */
  public applyDecorations(
    editor: vscode.TextEditor,
    decorations: MatchedFunctionDecoration[]
  ): void {
    if (this.isDisposed) {
      return;
    }

    const successOptions: vscode.DecorationOptions[] = [];
    const errorOptions: vscode.DecorationOptions[] = [];
    const runningOptions: vscode.DecorationOptions[] = [];

    for (const dec of decorations) {
      const option: vscode.DecorationOptions = {
        range: dec.range,
      };

      switch (dec.summary.status) {
        case 'success':
          successOptions.push(option);
          break;
        case 'error':
          errorOptions.push(option);
          break;
        case 'running':
          runningOptions.push(option);
          break;
      }
    }

    if (this.successDecorationType) {
      editor.setDecorations(this.successDecorationType, successOptions);
    }
    if (this.errorDecorationType) {
      editor.setDecorations(this.errorDecorationType, errorOptions);
    }
    if (this.runningDecorationType) {
      editor.setDecorations(this.runningDecorationType, runningOptions);
    }
  }

  /**
   * Handles document change events, debouncing recomputation to prevent typing lag.
   */
  public onDocumentChanged(document: vscode.TextDocument): void {
    if (this.isDisposed || !document) {
      return;
    }

    const key = document.uri?.toString() || document.fileName;
    if (!key) {
      return;
    }

    // Cancel existing debounce timer for this document
    const existing = this.pendingDebounceTimers.get(key);
    if (existing) {
      clearTimeout(existing);
    }

    const timer = setTimeout(async () => {
      this.pendingDebounceTimers.delete(key);
      if (this.isDisposed) {
        return;
      }

      const visibleEditors = this.vsc?.window?.visibleTextEditors || [];
      for (const editor of visibleEditors) {
        const editorKey = editor.document.uri?.toString() || editor.document.fileName;
        if (editorKey === key) {
          await this.updateEditor(editor);
        }
      }
    }, this.debounceMs);

    this.pendingDebounceTimers.set(key, timer);
  }

  /**
   * Refreshes decorations across all currently visible editors.
   * Typically called when new live spans or backlogs arrive from WebSocket.
   */
  public async updateVisibleEditors(): Promise<void> {
    if (this.isDisposed) {
      return;
    }

    const visibleEditors = this.vsc?.window?.visibleTextEditors || [];
    for (const editor of visibleEditors) {
      await this.updateEditor(editor);
    }
  }

  /**
   * Requests a refresh for visible editors.
   */
  public requestUpdate(): void {
    if (this.isDisposed) {
      return;
    }
    this.updateVisibleEditors().catch((err) => {
      this.logger?.debug(`Error updating visible editors: ${String(err)}`);
    });
  }

  /**
   * Cleanly disposes decoration types and clears pending timers.
   */
  public dispose(): void {
    if (this.isDisposed) {
      return;
    }
    this.isDisposed = true;

    for (const timer of this.pendingDebounceTimers.values()) {
      clearTimeout(timer);
    }
    this.pendingDebounceTimers.clear();

    if (this.successDecorationType) {
      this.successDecorationType.dispose();
      this.successDecorationType = null;
    }
    if (this.errorDecorationType) {
      this.errorDecorationType.dispose();
      this.errorDecorationType = null;
    }
    if (this.runningDecorationType) {
      this.runningDecorationType.dispose();
      this.runningDecorationType = null;
    }
  }
}
