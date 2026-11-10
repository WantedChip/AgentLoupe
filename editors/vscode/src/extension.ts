import * as vscode from 'vscode';
import { TraceGutterDecorator } from './decorations/traceGutterDecorator';
import { FunctionSpanMatcher } from './matching/functionSpanMatcher';
import { TraceHoverProvider } from './providers/traceHoverProvider';
import { AgentLoupeClient } from './server/client';
import { ServerDiscovery } from './server/discovery';
import { getOutputChannel } from './server/outputChannel';
import { ConnectionStatus } from './types/trace';
import { GraphViewProvider } from './webview/graphViewProvider';

export interface ExtensionApi {
  client: AgentLoupeClient;
  discovery: ServerDiscovery;
  outputChannel: ReturnType<typeof getOutputChannel>;
  matcher: FunctionSpanMatcher;
  decorator: TraceGutterDecorator;
  hoverProvider: TraceHoverProvider;
  graphProvider: GraphViewProvider;
}

let activeClient: AgentLoupeClient | null = null;
let activeDiscovery: ServerDiscovery | null = null;
let activeDecorator: TraceGutterDecorator | null = null;
let activeGraphProvider: GraphViewProvider | null = null;

/**
 * Activates the AgentLoupe extension.
 * Initializes logging, discovers or spawns local daemon, establishes WebSocket streaming,
 * sets up gutter decorations & hover providers for executed functions, and registers commands.
 */
export async function activate(context: vscode.ExtensionContext): Promise<ExtensionApi> {
  const outputChannel = getOutputChannel();
  outputChannel.info('AgentLoupe extension activating...');
  context.subscriptions.push(outputChannel);

  // Read extension settings
  const config = vscode.workspace.getConfiguration('agentloupe');
  const host = config.get<string>('serverHost', '127.0.0.1');
  const port = config.get<number>('serverPort', 8000);
  const autoSpawn = config.get<boolean>('autoSpawnServer', true);
  const spawnCommand = config.get<string>('spawnCommand', 'uv run agentloupe server');
  const wsPath = config.get<string>('wsPath', '/ws/stream');
  const workspaceRoot = vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;

  // Status Bar Indicator
  const statusBarItem = vscode.window.createStatusBarItem(
    vscode.StatusBarAlignment.Right,
    100
  );
  statusBarItem.command = 'agentloupe.showOutputChannel';
  context.subscriptions.push(statusBarItem);

  const updateStatusBar = (status: ConnectionStatus, version?: string | null) => {
    switch (status) {
      case 'connecting':
        statusBarItem.text = '$(sync~spin) AgentLoupe: Connecting';
        statusBarItem.tooltip = `Connecting to AgentLoupe server at ${host}:${port}... Click to view output.`;
        break;
      case 'connected':
        statusBarItem.text = `$(eye) AgentLoupe${version ? ' v' + version : ''}`;
        statusBarItem.tooltip = `Connected to AgentLoupe daemon at ${host}:${port}. Click to view output.`;
        break;
      case 'reconnecting':
        statusBarItem.text = '$(sync~spin) AgentLoupe: Reconnecting';
        statusBarItem.tooltip = `Connection lost. Attempting to reconnect to ${host}:${port}... Click to view output.`;
        break;
      case 'disconnected':
      default:
        statusBarItem.text = '$(eye-closed) AgentLoupe: Offline';
        statusBarItem.tooltip = `AgentLoupe server is offline (${host}:${port}). Click to view output.`;
        break;
    }
    statusBarItem.show();
  };

  updateStatusBar('connecting');

  // Initialize In-Memory Trace Matcher
  const matcher = new FunctionSpanMatcher({ logger: outputChannel });

  // Initialize Gutter Decorator (300ms debounced updates)
  const decorator = new TraceGutterDecorator(matcher, context, {
    logger: outputChannel,
    debounceMs: 300,
  });
  activeDecorator = decorator;
  context.subscriptions.push(decorator);

  // Initialize Hover Provider
  const hoverProvider = new TraceHoverProvider(matcher, { host, port });
  context.subscriptions.push(
    vscode.languages.registerHoverProvider({ scheme: 'file' }, hoverProvider)
  );

  // Hook into Editor Events for Gutter Decorations
  context.subscriptions.push(
    vscode.window.onDidChangeActiveTextEditor((editor) => {
      decorator.updateEditor(editor);
    }),
    vscode.workspace.onDidChangeTextDocument((event) => {
      decorator.onDocumentChanged(event.document);
    }),
    vscode.window.onDidChangeVisibleTextEditors((_editors) => {
      decorator.updateVisibleEditors();
    })
  );

  // Initial decoration of active editor
  if (vscode.window.activeTextEditor) {
    decorator.updateEditor(vscode.window.activeTextEditor);
  }

  // Initialize Sidebar Execution Graph View Provider (Webview)
  const graphProvider = new GraphViewProvider(context.extensionUri, {
    logger: outputChannel,
    host,
    port,
  });
  activeGraphProvider = graphProvider;
  context.subscriptions.push(graphProvider);

  context.subscriptions.push(
    vscode.window.registerWebviewViewProvider(
      GraphViewProvider.viewType,
      graphProvider,
      {
        webviewOptions: {
          retainContextWhenHidden: true,
        },
      }
    )
  );

  // Initialize Server Discovery and Daemon Lifecycle Manager
  const discovery = new ServerDiscovery({
    host,
    port,
    autoSpawn,
    spawnCommand,
    cwd: workspaceRoot,
    logger: outputChannel,
  });
  activeDiscovery = discovery;
  context.subscriptions.push(discovery);

  // Initialize WebSocket Client
  const client = new AgentLoupeClient({
    host,
    port,
    path: wsPath,
    logger: outputChannel,
  });
  activeClient = client;
  context.subscriptions.push(client);

  // Wire client event handlers
  client.onStatusChange((status) => {
    updateStatusBar(status, client.version);
  });

  client.onHello((version) => {
    updateStatusBar('connected', version);
  });

  client.onBacklog((spans) => {
    outputChannel.debug(`Trace stream ready: ${spans.length} historical spans in backlog`);
    matcher.addSpans(spans);
    decorator.requestUpdate();
    graphProvider.addSpans(spans);
  });

  client.onSpan((span) => {
    outputChannel.debug(`Live span received: ${span.name} [${span.span_id}] (run: ${span.run_id})`);
    matcher.addSpan(span);
    decorator.requestUpdate();
    graphProvider.addSpan(span);
  });

  client.onSpans((spans) => {
    outputChannel.debug(`Live batch received: ${spans.length} spans`);
    matcher.addSpans(spans);
    decorator.requestUpdate();
    graphProvider.addSpans(spans);
  });

  // Connection management routine
  const startConnection = async () => {
    try {
      const health = await discovery.ensureServer();
      if (health.running) {
        client.connect();
      } else {
        updateStatusBar('disconnected');
      }
    } catch (err: unknown) {
      outputChannel.error('Discovery or daemon auto-spawn failed', err);
      updateStatusBar('disconnected');
    }
  };

  // Register commands
  context.subscriptions.push(
    vscode.commands.registerCommand('agentloupe.helloWorld', () => {
      vscode.window.showInformationMessage('Hello from AgentLoupe!');
    }),
    vscode.commands.registerCommand('agentloupe.showOutputChannel', () => {
      outputChannel.show(false);
    }),
    vscode.commands.registerCommand('agentloupe.reconnect', async () => {
      outputChannel.info('Manual reconnect requested by user.');
      client.disconnect();
      await startConnection();
    }),
    vscode.commands.registerCommand('agentloupe.refreshGraph', () => {
      outputChannel.info('Manual graph refresh requested');
      graphProvider.refresh();
    }),
    vscode.commands.registerCommand('agentloupe.focusGraphView', async () => {
      await vscode.commands.executeCommand('agentloupe.graphView.focus');
    }),
    vscode.commands.registerCommand(
      'agentloupe.openTrace',
      async (args?: { runId?: string; spanId?: string; host?: string; port?: number } | string) => {
        let targetRunId = '';
        let targetSpanId = '';
        let targetHost = host;
        let targetPort = port;

        if (typeof args === 'string') {
          targetRunId = args;
        } else if (args && typeof args === 'object') {
          targetRunId = args.runId || '';
          targetSpanId = args.spanId || '';
          if (args.host) targetHost = args.host;
          if (args.port) targetPort = args.port;
        }

        let url = `http://${targetHost}:${targetPort}/`;
        const params: string[] = [];
        if (targetRunId) params.push(`run_id=${encodeURIComponent(targetRunId)}`);
        if (targetSpanId) params.push(`span_id=${encodeURIComponent(targetSpanId)}`);
        if (params.length > 0) {
          url += '?' + params.join('&');
        }

        outputChannel.info(`Opening trace in browser: ${url}`);
        await vscode.env.openExternal(vscode.Uri.parse(url));
      }
    ),
    vscode.commands.registerCommand('agentloupe.copyRunId', async (runId?: string) => {
      if (runId) {
        await vscode.env.clipboard.writeText(runId);
        vscode.window.showInformationMessage(`AgentLoupe: Run ID copied to clipboard (${runId})`);
      }
    })
  );

  // Start discovery and connection in background
  startConnection().catch((err) => {
    outputChannel.error('Initial connection failed', err);
  });

  outputChannel.info('AgentLoupe extension activated successfully.');

  return {
    client,
    discovery,
    outputChannel,
    matcher,
    decorator,
    hoverProvider,
    graphProvider,
  };
}

/**
 * Deactivates the AgentLoupe extension.
 * Performs clean shutdown of WebSocket connections, spawned daemon processes, and decorations.
 */
export function deactivate(): void {
  if (activeGraphProvider) {
    activeGraphProvider.dispose();
    activeGraphProvider = null;
  }
  if (activeDecorator) {
    activeDecorator.dispose();
    activeDecorator = null;
  }
  if (activeClient) {
    activeClient.dispose();
    activeClient = null;
  }
  if (activeDiscovery) {
    activeDiscovery.dispose();
    activeDiscovery = null;
  }
}
