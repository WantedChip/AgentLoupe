"""Static HTML Renderer for AgentLoupe (v0.6.6).

Renders a self-contained, single-file HTML document from a run bundle.
Opens offline directly via file:// in any web browser with ZERO external network
requests, zero CDNs, and zero relative asset references.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
import re
from typing import Any

from agentloupe.export.bundle import RunBundle

logger = logging.getLogger(__name__)

# File size guidance thresholds
SOFT_SIZE_TARGET_BYTES = 2 * 1024 * 1024  # 2 MB
HARD_SIZE_LIMIT_BYTES = 10 * 1024 * 1024  # 10 MB

FALLBACK_TEMPLATE_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>AgentLoupe — Standalone Run Export</title>
  <style>
    :root {
      --bg: #090d16;
      --card-bg: #111827;
      --border: #1f293d;
      --text: #f1f5f9;
      --text-muted: #94a3b8;
      --accent: #06b6d4;
      --emerald: #10b981;
      --red: #ef4444;
      --amber: #f59e0b;
      --purple: #8b5cf6;
      --font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      background: var(--bg);
      color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      line-height: 1.5;
      padding: 24px;
    }
    .header {
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 20px 24px;
      margin-bottom: 20px;
    }
    .header-top {
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 12px;
    }
    .title-group { display: flex; align-items: center; gap: 12px; }
    .logo {
      background: var(--accent);
      color: #000;
      font-weight: 700;
      border-radius: 6px;
      padding: 4px 8px;
      font-size: 13px;
    }
    h1 { font-size: 20px; font-weight: 600; }
    .badge-offline {
      background: rgba(6, 182, 212, 0.15);
      color: var(--accent);
      border: 1px solid rgba(6, 182, 212, 0.3);
      padding: 4px 10px;
      border-radius: 12px;
      font-size: 12px;
      font-weight: 500;
    }
    .meta-bar {
      display: flex;
      flex-wrap: wrap;
      gap: 16px;
      font-size: 13px;
      color: var(--text-muted);
    }
    .meta-item strong { color: var(--text); }
    .mono { font-family: var(--font-mono); }
    .tabs {
      display: flex;
      gap: 8px;
      margin-bottom: 16px;
      border-bottom: 1px solid var(--border);
      padding-bottom: 8px;
    }
    .tab-btn {
      background: transparent;
      border: 1px solid transparent;
      color: var(--text-muted);
      padding: 8px 16px;
      border-radius: 6px;
      font-size: 13px;
      font-weight: 500;
      cursor: pointer;
    }
    .tab-btn:hover { color: var(--text); background: rgba(255,255,255,0.03); }
    .tab-btn.active {
      color: var(--accent);
      background: rgba(6, 182, 212, 0.1);
      border-color: rgba(6, 182, 212, 0.3);
    }
    .tab-panel { display: none; }
    .tab-panel.active { display: block; }
    .item-card {
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 14px 18px;
      margin-bottom: 10px;
    }
    .item-card-header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 8px;
    }
    .item-title { font-weight: 600; font-size: 14px; display: flex; align-items: center; gap: 8px; }
    .status-pill {
      font-size: 11px;
      padding: 2px 8px;
      border-radius: 4px;
      font-weight: 600;
      text-transform: uppercase;
    }
    .status-ok { background: rgba(16, 185, 129, 0.15); color: var(--emerald); border: 1px solid rgba(16, 185, 129, 0.3); }
    .status-error { background: rgba(239, 68, 68, 0.15); color: var(--red); border: 1px solid rgba(239, 68, 68, 0.3); }
    .status-unset { background: rgba(148, 163, 184, 0.15); color: var(--text-muted); }
    .badge-category {
      font-size: 11px;
      padding: 2px 8px;
      border-radius: 4px;
      font-weight: 600;
      background: rgba(139, 92, 246, 0.15);
      color: var(--purple);
      border: 1px solid rgba(139, 92, 246, 0.3);
    }
    pre {
      background: #060911;
      border: 1px solid #1a2333;
      border-radius: 4px;
      padding: 10px;
      font-family: var(--font-mono);
      font-size: 12px;
      overflow-x: auto;
      color: #cbd5e1;
      margin-top: 8px;
    }
    .empty-state {
      padding: 36px;
      text-align: center;
      color: var(--text-muted);
      border: 1px dashed var(--border);
      border-radius: 6px;
      background: rgba(255,255,255,0.01);
    }
  </style>
</head>
<body>
  <div class="header">
    <div class="header-top">
      <div class="title-group">
        <span class="logo">AgentLoupe</span>
        <h1>Standalone Run Viewer</h1>
      </div>
      <span class="badge-offline">Offline Export (Zero-Infra)</span>
    </div>
    <div class="meta-bar">
      <div class="meta-item">Run ID: <strong class="mono" id="meta-run-id">—</strong></div>
      <div class="meta-item">Spans: <strong id="meta-total-spans">0</strong></div>
      <div class="meta-item">Framework: <strong id="meta-framework">—</strong></div>
      <div class="meta-item">Duration: <strong id="meta-duration">—</strong></div>
      <div class="meta-item">Export Schema: <strong class="mono" id="meta-schema-version">—</strong></div>
      <div class="meta-item">Exported At: <strong id="meta-exported-at">—</strong></div>
    </div>
  </div>

  <div class="tabs" role="tablist">
    <button type="button" class="tab-btn active" onclick="switchTab('spans')">Timeline / Spans (<span id="count-spans">0</span>)</button>
    <button type="button" class="tab-btn" onclick="switchTab('rationales')">Decision Rationales (<span id="count-rationales">0</span>)</button>
    <button type="button" class="tab-btn" onclick="switchTab('mcp')">Nested MCP Calls (<span id="count-mcp">0</span>)</button>
    <button type="button" class="tab-btn" onclick="switchTab('checkpoints')">Checkpoints (<span id="count-checkpoints">0</span>)</button>
    <button type="button" class="tab-btn" onclick="switchTab('anomalies')">Anomalies (<span id="count-anomalies">0</span>)</button>
  </div>

  <div id="panel-spans" class="tab-panel active"><div id="spans-list"></div></div>
  <div id="panel-rationales" class="tab-panel"><div id="rationales-list"></div></div>
  <div id="panel-mcp" class="tab-panel"><div id="mcp-list"></div></div>
  <div id="panel-checkpoints" class="tab-panel"><div id="checkpoints-list"></div></div>
  <div id="panel-anomalies" class="tab-panel"><div id="anomalies-list"></div></div>

  <script id="agentloupe-run-bundle" type="application/json">__AGENTLOUPE_BUNDLE_JSON__</script>

  <script>
    window.__AGENTLOUPE_STANDALONE__ = true;
    let bundle = null;
    try {
      const scriptEl = document.getElementById("agentloupe-run-bundle");
      if (scriptEl && scriptEl.textContent) {
        bundle = JSON.parse(scriptEl.textContent);
        window.__AGENTLOUPE_BUNDLE__ = bundle;
      }
    } catch (e) {
      console.error("Failed to parse agentloupe bundle", e);
    }

    function switchTab(name) {
      document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
      document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
      event.target.classList.add('active');
      const target = document.getElementById('panel-' + name);
      if (target) target.classList.add('active');
    }

    function render() {
      if (!bundle) return;
      document.getElementById('meta-run-id').textContent = bundle.run_id || '—';
      document.getElementById('meta-schema-version').textContent = bundle.export_schema_version || '1.0';
      document.getElementById('meta-exported-at').textContent = bundle.exported_at ? new Date(bundle.exported_at).toLocaleString() : '—';
      
      const meta = bundle.run_metadata || {};
      document.getElementById('meta-framework').textContent = meta.framework || 'unknown';
      document.getElementById('meta-duration').textContent = meta.duration_ms ? `${meta.duration_ms} ms` : '—';
      
      const spans = bundle.spans || [];
      document.getElementById('meta-total-spans').textContent = spans.length;
      document.getElementById('count-spans').textContent = spans.length;
      
      const rationales = bundle.rationales || [];
      document.getElementById('count-rationales').textContent = rationales.length;
      
      const mcpCalls = bundle.mcp_calls || [];
      document.getElementById('count-mcp').textContent = mcpCalls.length;
      
      const checkpoints = bundle.checkpoints || [];
      document.getElementById('count-checkpoints').textContent = checkpoints.length;
      
      const anomalies = bundle.anomalies || [];
      document.getElementById('count-anomalies').textContent = anomalies.length;

      // Render Spans
      const spansList = document.getElementById('spans-list');
      if (spans.length === 0) {
        spansList.innerHTML = '<div class="empty-state">No spans recorded in this run.</div>';
      } else {
        spansList.innerHTML = spans.map(s => {
          const status = (s.status || 'UNSET').toLowerCase();
          const statusClass = status === 'ok' ? 'status-ok' : (status === 'error' ? 'status-error' : 'status-unset');
          const durMs = (s.start_time && s.end_time) ? Math.round((s.end_time - s.start_time) / 1000000) : null;
          return `
            <div class="item-card">
              <div class="item-card-header">
                <div class="item-title">
                  <span class="badge-category">${escapeHtml(s.kind || 'INTERNAL')}</span>
                  <span>${escapeHtml(s.name)}</span>
                </div>
                <div style="display:flex;gap:8px;align-items:center;">
                  ${durMs !== null ? `<span class="mono" style="font-size:12px;color:var(--text-muted);">${durMs} ms</span>` : ''}
                  <span class="status-pill ${statusClass}">${escapeHtml(s.status || 'UNSET')}</span>
                </div>
              </div>
              <div class="meta-bar" style="margin-top:6px;font-size:11px;">
                <span>ID: <code class="mono">${escapeHtml(s.span_id)}</code></span>
                ${s.parent_span_id ? `<span>Parent: <code class="mono">${escapeHtml(s.parent_span_id)}</code></span>` : ''}
              </div>
              ${s.attributes && Object.keys(s.attributes).length > 0 ? `<pre>${escapeHtml(JSON.stringify(s.attributes, null, 2))}</pre>` : ''}
            </div>
          `;
        }).join('');
      }

      // Render Rationales
      const ratList = document.getElementById('rationales-list');
      if (rationales.length === 0) {
        ratList.innerHTML = '<div class="empty-state">No decision rationales recorded in this run.</div>';
      } else {
        ratList.innerHTML = rationales.map(r => `
          <div class="item-card">
            <div class="item-card-header">
              <div class="item-title">
                <span class="badge-category">ROUTER</span>
                <span>${escapeHtml(r.node_name || 'Decision Router')}</span>
                ${r.selected_edge ? `<span style="color:var(--accent);">-> ${escapeHtml(r.selected_edge)}</span>` : ''}
              </div>
              ${r.confidence !== null && r.confidence !== undefined ? `<span class="badge-offline mono">${Math.round(r.confidence * 100)}% confidence</span>` : ''}
            </div>
            <p style="margin-top:8px;font-size:13px;color:#e2e8f0;">${escapeHtml(r.reason || 'No rationale recorded')}</p>
            <div class="meta-bar" style="margin-top:8px;font-size:11px;">
              <span>Span ID: <code class="mono">${escapeHtml(r.span_id)}</code></span>
            </div>
          </div>
        `).join('');
      }

      // Render MCP Calls
      const mcpEl = document.getElementById('mcp-list');
      if (mcpCalls.length === 0) {
        mcpEl.innerHTML = '<div class="empty-state">No MCP tool calls recorded in this run.</div>';
      } else {
        mcpEl.innerHTML = mcpCalls.map(m => {
          const statusClass = (m.status || '').toLowerCase() === 'ok' ? 'status-ok' : 'status-error';
          return `
            <div class="item-card">
              <div class="item-card-header">
                <div class="item-title">
                  <span class="badge-category">MCP TOOL</span>
                  <span>${escapeHtml(m.server_name ? m.server_name + ' / ' : '')}${escapeHtml(m.tool_name)}</span>
                </div>
                <span class="status-pill ${statusClass}">${escapeHtml(m.status || 'UNSET')}</span>
              </div>
              ${m.arguments ? `<div><strong style="font-size:12px;color:var(--text-muted);">Arguments:</strong><pre>${escapeHtml(typeof m.arguments === 'string' ? m.arguments : JSON.stringify(m.arguments, null, 2))}</pre></div>` : ''}
              ${m.result !== undefined && m.result !== null ? `<div><strong style="font-size:12px;color:var(--text-muted);">Result:</strong><pre>${escapeHtml(typeof m.result === 'string' ? m.result : JSON.stringify(m.result, null, 2))}</pre></div>` : ''}
            </div>
          `;
        }).join('');
      }

      // Render Checkpoints
      const cpEl = document.getElementById('checkpoints-list');
      if (checkpoints.length === 0) {
        cpEl.innerHTML = '<div class="empty-state">No checkpoints recorded in this run.</div>';
      } else {
        cpEl.innerHTML = checkpoints.map(c => `
          <div class="item-card">
            <div class="item-card-header">
              <div class="item-title">
                <span class="badge-category">CHECKPOINT</span>
                <span class="mono">${escapeHtml(c.checkpoint_id)}</span>
              </div>
              <span class="mono" style="font-size:12px;color:var(--text-muted);">step ${c.superstep_index ?? 0}</span>
            </div>
            ${c.state_blob ? `<pre>${escapeHtml(c.state_blob)}</pre>` : ''}
          </div>
        `).join('');
      }

      // Render Anomalies
      const anomEl = document.getElementById('anomalies-list');
      if (anomalies.length === 0) {
        anomEl.innerHTML = '<div class="empty-state">No anomalies detected in this run.</div>';
      } else {
        anomEl.innerHTML = anomalies.map(a => `
          <div class="item-card">
            <div class="item-card-header">
              <div class="item-title">
                <span class="status-pill status-error">${escapeHtml(a.rule_name || 'ANOMALY')}</span>
                <span>${escapeHtml(a.message)}</span>
              </div>
            </div>
            <div class="meta-bar" style="margin-top:6px;font-size:11px;">
              <span>Span ID: <code class="mono">${escapeHtml(a.span_id || '—')}</code></span>
            </div>
          </div>
        `).join('');
      }
    }

    function escapeHtml(str) {
      if (str === null || str === undefined) return '';
      return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#039;');
    }

    render();
  </script>
</body>
</html>"""


def _get_precompiled_template() -> str | None:
    """Retrieve precompiled single-file export template if built and available."""
    # 1. Try importlib.resources (packaging / wheel distribution)
    try:
        import importlib.resources as pkg_resources

        templates_pkg = pkg_resources.files("agentloupe.export").joinpath(
            "templates", "export_template.html"
        )
        if templates_pkg.is_file():
            content = templates_pkg.read_text(encoding="utf-8")
            if content and content.strip():
                return content
    except Exception:
        pass

    # 2. Try direct filesystem path relative to this file
    try:
        direct_path = (
            Path(__file__).resolve().parent / "templates" / "export_template.html"
        )
        if direct_path.is_file():
            content = direct_path.read_text(encoding="utf-8")
            if content and content.strip():
                return content
    except Exception:
        pass

    return None


def render_standalone_html(
    bundle: RunBundle | dict[str, Any] | str | Path,
    output_path: str | Path | None = None,
) -> str:
    """Render a self-contained, single-file HTML document from a run bundle.

    Injects the run bundle JSON into the precompiled React single-file viewer
    (or resilient built-in fallback template if precompiled asset is missing).
    Measures and logs exact UTF-8 byte size.

    Args:
        bundle: RunBundle instance, bundle dictionary, JSON string, or path to JSON file.
        output_path: Optional file path to write the standalone HTML document to.

    Returns:
        The rendered self-contained HTML document string.
    """
    if isinstance(bundle, RunBundle):
        bundle_dict = bundle.to_dict(deterministic=True)
        run_id = bundle.run_id
    elif isinstance(bundle, dict):
        bundle_dict = bundle
        run_id = str(bundle.get("run_id") or "unknown_run")
    elif isinstance(bundle, (str, Path)) and Path(str(bundle)).is_file():
        text = Path(str(bundle)).read_text(encoding="utf-8")
        bundle_dict = json.loads(text)
        run_id = str(bundle_dict.get("run_id") or "unknown_run")
    elif isinstance(bundle, str):
        bundle_dict = json.loads(bundle)
        run_id = str(bundle_dict.get("run_id") or "unknown_run")
    else:
        raise TypeError(f"Unsupported bundle input type: {type(bundle)}")

    # Deterministic compact JSON serialization
    bundle_json_str = json.dumps(
        bundle_dict, indent=None, sort_keys=True, separators=(",", ":")
    )

    # Escape </script> sequences to prevent breaking inline HTML script tags
    safe_bundle_json = bundle_json_str.replace("</script>", "<\\/script>")

    template_html = _get_precompiled_template()
    if template_html is None:
        logger.info(
            "Precompiled export template not found; using resilient built-in fallback template for run %s",
            run_id,
        )
        template_html = FALLBACK_TEMPLATE_HTML

    # Inject bundle data
    if "__AGENTLOUPE_BUNDLE_JSON__" in template_html:
        rendered_html = template_html.replace(
            "__AGENTLOUPE_BUNDLE_JSON__", safe_bundle_json
        )
    elif 'id="agentloupe-run-bundle"' in template_html:
        rendered_html = re.sub(
            r'(<script id="agentloupe-run-bundle"[^>]*>)(.*?)(</script>)',
            rf"\1{safe_bundle_json}\3",
            template_html,
            flags=re.DOTALL,
        )
    else:
        script_injection = (
            f'<script id="agentloupe-run-bundle" type="application/json">{safe_bundle_json}</script>\n'
            f'<script>window.__AGENTLOUPE_STANDALONE__=true;try{{window.__AGENTLOUPE_BUNDLE__=JSON.parse(document.getElementById("agentloupe-run-bundle").textContent);}}catch(e){{}}</script>'
        )
        if "</body>" in template_html:
            rendered_html = template_html.replace("</body>", f"{script_injection}\n</body>")
        else:
            rendered_html = f"{template_html}\n{script_injection}"

    # Measure byte size
    size_bytes = len(rendered_html.encode("utf-8"))
    size_mb = size_bytes / (1024 * 1024)
    logger.info(
        "Rendered standalone HTML export for run %s (%d bytes, %.2f MB)",
        run_id,
        size_bytes,
        size_mb,
    )

    if size_bytes > HARD_SIZE_LIMIT_BYTES:
        logger.warning(
            "Export HTML file size for run %s exceeds 10 MB ceiling (%d bytes / %.2f MB)",
            run_id,
            size_bytes,
            size_mb,
        )

    # Write to disk if output_path specified
    if output_path is not None:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(rendered_html, encoding="utf-8")
        logger.info("Saved standalone HTML export to %s", out)

    return rendered_html


def export_run_to_html(
    run_id: str,
    output_path: str | Path | None = None,
    db_path: str | Path | None = None,
) -> str:
    """Build a complete run bundle from storage and render as standalone HTML.

    Args:
        run_id: Identifier of the run to export.
        output_path: Optional file path to write the standalone HTML document to.
        db_path: Optional custom path to SQLite database.

    Returns:
        The rendered self-contained HTML document string.
    """
    from agentloupe.export.bundle import build_export_bundle

    bundle = build_export_bundle(run_id, db_path=db_path)
    return render_standalone_html(bundle, output_path=output_path)
