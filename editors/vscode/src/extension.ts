import * as vscode from 'vscode';

/**
 * Activates the AgentLoupe extension.
 * Registers the initial commands and sets up extension subscriptions.
 */
export function activate(context: vscode.ExtensionContext): void {
  const helloWorldDisposable = vscode.commands.registerCommand(
    'agentloupe.helloWorld',
    () => {
      vscode.window.showInformationMessage('Hello from AgentLoupe!');
    }
  );

  context.subscriptions.push(helloWorldDisposable);
}

/**
 * Deactivates the AgentLoupe extension.
 * Performs cleanup when the extension is deactivated.
 */
export function deactivate(): void {
  // Cleanup resources when extension is deactivated
}
