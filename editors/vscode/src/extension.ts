import * as vscode from 'vscode';
import { AgentLoupeClient } from './server/client';
import { ServerDiscovery } from './server/discovery';
import { getOutputChannel } from './server/outputChannel';
import { ConnectionStatus } from './types/trace';

export interface ExtensionApi {
  client: AgentLoupeClient;
  discovery: ServerDiscovery;
  outputChannel: ReturnType<typeof getOutputChannel>;
}

let activeClient: AgentLoupeClient | null = null;
let activeDiscovery: ServerDiscovery | null = null;

/**
 * Activates the AgentLoupe extension.
 * Initializes logging, discovers or spawns local daemon, establishes WebSocket streaming,
 * and sets up status bar indicator and commands.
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
  });

  client.onSpan((span) => {
    outputChannel.debug(`Live span received: ${span.name} [${span.span_id}] (run: ${span.run_id})`);
  });

  client.onSpans((spans) => {
    outputChannel.debug(`Live batch received: ${spans.length} spans`);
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
  };
}

/**
 * Deactivates the AgentLoupe extension.
 * Performs clean shutdown of WebSocket connections and spawned daemon processes.
 */
export function deactivate(): void {
  if (activeClient) {
    activeClient.dispose();
    activeClient = null;
  }
  if (activeDiscovery) {
    activeDiscovery.dispose();
    activeDiscovery = null;
  }
}
