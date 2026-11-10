import * as fs from 'fs';
import * as path from 'path';
import type * as vscode from 'vscode';

/** Lazy lookup of the vscode runtime module */
function getVscodeModule(): typeof vscode | null {
  try {
    return require('vscode');
  } catch {
    return null;
  }
}

/** Raw SVG strings for each loupe status icon */
export const SVG_ICONS = {
  success: `<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16" fill="none"><circle cx="6.5" cy="6.5" r="4.5" stroke="#10b981" stroke-width="1.5"/><path d="M10 10L14.5 14.5" stroke="#10b981" stroke-width="1.8" stroke-linecap="round"/><path d="M4.2 6.5L5.8 8.1L8.8 5.1" stroke="#10b981" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
  error: `<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16" fill="none"><circle cx="6.5" cy="6.5" r="4.5" stroke="#ef4444" stroke-width="1.5"/><path d="M10 10L14.5 14.5" stroke="#ef4444" stroke-width="1.8" stroke-linecap="round"/><path d="M4.6 4.6L8.4 8.4M8.4 4.6L4.6 8.4" stroke="#ef4444" stroke-width="1.3" stroke-linecap="round"/></svg>`,
  running: `<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16" fill="none"><circle cx="6.5" cy="6.5" r="4.5" stroke="#3b82f6" stroke-width="1.5"/><path d="M10 10L14.5 14.5" stroke="#3b82f6" stroke-width="1.8" stroke-linecap="round"/><circle cx="6.5" cy="6.5" r="2" fill="#3b82f6"/></svg>`,
} as const;

/** Convert an SVG string to a browser/vscode-safe data URI */
export function svgToDataUri(svg: string): string {
  const base64 = Buffer.from(svg).toString('base64');
  return `data:image/svg+xml;base64,${base64}`;
}

export const SVG_DATA_URIS = {
  success: svgToDataUri(SVG_ICONS.success),
  error: svgToDataUri(SVG_ICONS.error),
  running: svgToDataUri(SVG_ICONS.running),
} as const;

/**
 * Resolve an icon path or Uri for VS Code TextEditorDecorationType.
 * Prefers the actual file on disk if available, with automatic data URI fallback.
 */
export function getGutterIconPath(
  status: 'success' | 'error' | 'running',
  context?: vscode.ExtensionContext
): vscode.Uri | string {
  const vsc = getVscodeModule();
  const iconFilename = `loupe-${status}.svg`;

  if (context && vsc) {
    try {
      const diskPath = context.asAbsolutePath(path.join('icons', iconFilename));
      if (fs.existsSync(diskPath)) {
        return vsc.Uri.file(diskPath);
      }
    } catch {
      // Fall through to data URI
    }
  }

  // Fallback: data URI parsed as vscode.Uri if module available, else raw string
  const dataUri = SVG_DATA_URIS[status];
  if (vsc?.Uri?.parse) {
    try {
      return vsc.Uri.parse(dataUri);
    } catch {
      return dataUri;
    }
  }

  return dataUri;
}
