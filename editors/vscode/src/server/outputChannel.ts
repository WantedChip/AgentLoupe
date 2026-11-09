import type * as vscode from 'vscode';

/** Lazy lookup of the vscode runtime module, which is only present inside the Extension Host */
function getVscodeModule(): typeof vscode | null {
  try {
    return require('vscode');
  } catch {
    return null;
  }
}

/** Log level enumeration for formatted output messages */
export type LogLevel = 'DEBUG' | 'INFO' | 'WARN' | 'ERROR';

export interface ILogger {
  info(message: string): void;
  warn(message: string): void;
  error(message: string, error?: unknown): void;
  debug(message: string): void;
  show(preserveFocus?: boolean): void;
  dispose(): void;
}

/**
 * Wraps a VS Code OutputChannel for the AgentLoupe extension.
 * Provides timestamped logging, log-level tags, error serialization,
 * and clean resource disposal.
 */
export class AgentLoupeOutputChannel implements ILogger, vscode.Disposable {
  private channel: vscode.OutputChannel | null = null;
  private readonly channelName: string;
  private isDisposed = false;

  constructor(channelName = 'AgentLoupe', existingChannel?: vscode.OutputChannel) {
    this.channelName = channelName;
    if (existingChannel) {
      this.channel = existingChannel;
    } else {
      const vsc = getVscodeModule();
      if (vsc) {
        try {
          this.channel = vsc.window.createOutputChannel(this.channelName);
        } catch {
          this.channel = null;
        }
      }
    }
  }

  private formatMessage(level: LogLevel, message: string): string {
    const timestamp = new Date().toISOString();
    return `[${timestamp}] [${level}] ${message}`;
  }

  public log(level: LogLevel, message: string): void {
    if (this.isDisposed) {
      return;
    }
    const formatted = this.formatMessage(level, message);
    if (this.channel) {
      this.channel.appendLine(formatted);
    }
  }

  public info(message: string): void {
    this.log('INFO', message);
  }

  public warn(message: string): void {
    this.log('WARN', message);
  }

  public error(message: string, error?: unknown): void {
    let details = message;
    if (error !== undefined) {
      if (error instanceof Error) {
        details += ` - ${error.name}: ${error.message}`;
        if (error.stack) {
          details += `\n${error.stack}`;
        }
      } else if (typeof error === 'object' && error !== null) {
        try {
          details += ` - ${JSON.stringify(error)}`;
        } catch {
          details += ` - ${String(error)}`;
        }
      } else {
        details += ` - ${String(error)}`;
      }
    }
    this.log('ERROR', details);
  }

  public debug(message: string): void {
    this.log('DEBUG', message);
  }

  public appendLine(line: string): void {
    if (this.isDisposed) {
      return;
    }
    if (this.channel) {
      this.channel.appendLine(line);
    }
  }

  public show(preserveFocus = true): void {
    if (this.channel && !this.isDisposed) {
      this.channel.show(preserveFocus);
    }
  }

  public clear(): void {
    if (this.channel && !this.isDisposed) {
      this.channel.clear();
    }
  }

  public getChannel(): vscode.OutputChannel | null {
    return this.channel;
  }

  public dispose(): void {
    if (this.isDisposed) {
      return;
    }
    this.isDisposed = true;
    if (this.channel) {
      this.channel.dispose();
      this.channel = null;
    }
  }
}

/** Singleton instance for extension-wide logging */
let defaultOutputChannel: AgentLoupeOutputChannel | null = null;

/**
 * Get or create the shared AgentLoupe output channel.
 */
export function getOutputChannel(): AgentLoupeOutputChannel {
  if (!defaultOutputChannel) {
    defaultOutputChannel = new AgentLoupeOutputChannel();
  }
  return defaultOutputChannel;
}

/**
 * Reset default output channel instance (primarily for testing).
 */
export function resetOutputChannel(): void {
  if (defaultOutputChannel) {
    defaultOutputChannel.dispose();
    defaultOutputChannel = null;
  }
}
