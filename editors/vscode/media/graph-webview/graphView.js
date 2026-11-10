// AgentLoupe Sidebar Execution Graph View Client
(function () {
  // Safe acquisition of the VS Code API
  const vscode =
    typeof acquireVsCodeApi === 'function'
      ? acquireVsCodeApi()
      : {
          postMessage: function (msg) {
            console.log('[Webview postMessage]', msg);
          },
        };

  // State
  let currentPayload = null;
  let selectedNodeId = null;
  let panX = 20;
  let panY = 20;
  let scale = 1.0;
  let isPanning = false;
  let startX = 0;
  let startY = 0;

  const NODE_WIDTH = 200;
  const NODE_HEIGHT = 64;

  // DOM Elements
  const runSelect = document.getElementById('run-select');
  const copyRunBtn = document.getElementById('copy-run-btn');
  const statusPill = document.getElementById('status-pill');
  const statsSummary = document.getElementById('stats-summary');
  const emptyState = document.getElementById('empty-state');
  const viewportContainer = document.getElementById('graph-viewport-container');
  const svg = document.getElementById('graph-svg');
  const viewportGroup = document.getElementById('viewport-group');
  const edgesGroup = document.getElementById('edges-group');
  const nodesGroup = document.getElementById('nodes-group');

  // Inspector Elements
  const inspectorPanel = document.getElementById('inspector-panel');
  const inspectorTitle = document.getElementById('inspector-title');
  const inspectorStatus = document.getElementById('inspector-status');
  const inspectorCategory = document.getElementById('inspector-category');
  const inspectorDuration = document.getElementById('inspector-duration');
  const inspectorCalls = document.getElementById('inspector-calls');
  const inspectorModel = document.getElementById('inspector-model');
  const inspectorLocationRow = document.getElementById('inspector-location-row');
  const inspectorLocationLink = document.getElementById('inspector-location-link');
  const jumpCodeBtn = document.getElementById('jump-code-btn');
  const openWebBtn = document.getElementById('open-web-btn');
  const closeInspectorBtn = document.getElementById('close-inspector-btn');

  // Toolbar Buttons
  const zoomInBtn = document.getElementById('zoom-in-btn');
  const zoomOutBtn = document.getElementById('zoom-out-btn');
  const zoomFitBtn = document.getElementById('zoom-fit-btn');
  const openExternalToolbarBtn = document.getElementById('open-external-toolbar-btn');

  function updateTransform() {
    viewportGroup.setAttribute(
      'transform',
      'translate(' + panX + ',' + panY + ') scale(' + scale + ')'
    );
  }

  function setScale(newScale, centerX, centerY) {
    const clamped = Math.max(0.2, Math.min(3.0, newScale));
    if (centerX !== undefined && centerY !== undefined) {
      const factor = clamped / scale;
      panX = centerX - (centerX - panX) * factor;
      panY = centerY - (centerY - panY) * factor;
    }
    scale = clamped;
    updateTransform();
  }

  function zoomFit() {
    if (!currentPayload || !currentPayload.nodes || currentPayload.nodes.length === 0) {
      panX = 20;
      panY = 20;
      scale = 1.0;
      updateTransform();
      return;
    }

    let minX = Infinity;
    let minY = Infinity;
    let maxX = -Infinity;
    let maxY = -Infinity;

    for (const node of currentPayload.nodes) {
      const x = node.position ? node.position.x : 0;
      const y = node.position ? node.position.y : 0;
      minX = Math.min(minX, x);
      minY = Math.min(minY, y);
      maxX = Math.max(maxX, x + NODE_WIDTH);
      maxY = Math.max(maxY, y + NODE_HEIGHT);
    }

    const graphWidth = maxX - minX + 40;
    const graphHeight = maxY - minY + 40;
    const containerWidth = viewportContainer.clientWidth || 300;
    const containerHeight = viewportContainer.clientHeight || 400;

    const scaleX = containerWidth / graphWidth;
    const scaleY = containerHeight / graphHeight;
    const bestScale = Math.max(0.3, Math.min(1.2, Math.min(scaleX, scaleY)));

    scale = bestScale;
    panX = (containerWidth - (maxX - minX) * scale) / 2 - minX * scale;
    panY = 24 - minY * scale;
    updateTransform();
  }

  // Pan interaction
  viewportContainer.addEventListener('mousedown', function (e) {
    // Only drag when clicking canvas background or svg, not node cards
    if (e.target.closest('.graph-node')) return;
    isPanning = true;
    startX = e.clientX - panX;
    startY = e.clientY - panY;
    viewportContainer.classList.add('panning');
  });

  window.addEventListener('mousemove', function (e) {
    if (!isPanning) return;
    panX = e.clientX - startX;
    panY = e.clientY - startY;
    updateTransform();
  });

  window.addEventListener('mouseup', function () {
    if (isPanning) {
      isPanning = false;
      viewportContainer.classList.remove('panning');
    }
  });

  // Wheel zoom interaction
  viewportContainer.addEventListener(
    'wheel',
    function (e) {
      e.preventDefault();
      const rect = viewportContainer.getBoundingClientRect();
      const cursorX = e.clientX - rect.left;
      const cursorY = e.clientY - rect.top;
      const delta = e.deltaY < 0 ? 1.15 : 0.85;
      setScale(scale * delta, cursorX, cursorY);
    },
    { passive: false }
  );

  // Toolbar events
  if (zoomInBtn) {
    zoomInBtn.addEventListener('click', function () {
      const cx = (viewportContainer.clientWidth || 300) / 2;
      const cy = (viewportContainer.clientHeight || 400) / 2;
      setScale(scale * 1.25, cx, cy);
    });
  }

  if (zoomOutBtn) {
    zoomOutBtn.addEventListener('click', function () {
      const cx = (viewportContainer.clientWidth || 300) / 2;
      const cy = (viewportContainer.clientHeight || 400) / 2;
      setScale(scale * 0.8, cx, cy);
    });
  }

  if (zoomFitBtn) {
    zoomFitBtn.addEventListener('click', zoomFit);
  }

  if (openExternalToolbarBtn) {
    openExternalToolbarBtn.addEventListener('click', function () {
      const rid = currentPayload ? currentPayload.runId : '';
      vscode.postMessage({
        type: 'OPEN_IN_BROWSER',
        payload: {
          url: 'http://127.0.0.1:8000/' + (rid ? '?run_id=' + encodeURIComponent(rid) : ''),
        },
      });
    });
  }

  if (copyRunBtn) {
    copyRunBtn.addEventListener('click', function () {
      if (currentPayload && currentPayload.runId) {
        if (navigator.clipboard) {
          navigator.clipboard.writeText(currentPayload.runId);
        }
      }
    });
  }

  if (closeInspectorBtn) {
    closeInspectorBtn.addEventListener('click', function () {
      selectedNodeId = null;
      inspectorPanel.classList.add('hidden');
      updateNodeSelection();
    });
  }

  function updateNodeSelection() {
    const nodeEls = nodesGroup.querySelectorAll('.graph-node');
    nodeEls.forEach(function (el) {
      if (el.getAttribute('data-node-id') === selectedNodeId) {
        el.classList.add('selected');
      } else {
        el.classList.remove('selected');
      }
    });
  }

  function showNodeInInspector(node) {
    selectedNodeId = node.id;
    updateNodeSelection();

    inspectorPanel.classList.remove('hidden');
    inspectorTitle.textContent = node.label || node.id;
    inspectorStatus.textContent = (node.status || 'success').toUpperCase();
    inspectorCategory.textContent = (node.category || 'chain').toUpperCase();
    inspectorDuration.textContent = (node.totalDurationMs || 0) + ' ms';
    inspectorCalls.textContent = String(node.callCount || 1);
    inspectorModel.textContent = node.model || 'None';

    if (node.codeLocation && node.codeLocation.filePath) {
      inspectorLocationRow.style.display = 'grid';
      const locStr =
        node.codeLocation.filePath +
        (node.codeLocation.lineNo ? ':' + node.codeLocation.lineNo : '');
      inspectorLocationLink.textContent = locStr;
      inspectorLocationLink.onclick = function () {
        jumpToNodeCode(node);
      };
      jumpCodeBtn.style.display = 'inline-flex';
      jumpCodeBtn.onclick = function () {
        jumpToNodeCode(node);
      };
    } else {
      inspectorLocationRow.style.display = 'none';
      jumpCodeBtn.style.display = 'none';
    }

    if (openWebBtn) {
      openWebBtn.onclick = function () {
        const rid = currentPayload ? currentPayload.runId : '';
        const sid = node.latestSpanId || '';
        let url = 'http://127.0.0.1:8000/';
        const params = [];
        if (rid) params.push('run_id=' + encodeURIComponent(rid));
        if (sid) params.push('span_id=' + encodeURIComponent(sid));
        if (params.length > 0) url += '?' + params.join('&');

        vscode.postMessage({
          type: 'OPEN_IN_BROWSER',
          payload: { url: url },
        });
      };
    }
  }

  function jumpToNodeCode(node) {
    if (!node.codeLocation || !node.codeLocation.filePath) return;
    vscode.postMessage({
      type: 'JUMP_TO_LOCATION',
      payload: {
        filePath: node.codeLocation.filePath,
        line: node.codeLocation.lineNo,
        functionName: node.codeLocation.function,
      },
    });
  }

  function renderGraph(payload) {
    currentPayload = payload;
    const hasData = payload && payload.nodes && payload.nodes.length > 0;

    // 1. Update Header
    if (runSelect && payload.runIds && payload.runIds.length > 0) {
      runSelect.innerHTML = '';
      payload.runIds.forEach(function (rid) {
        const opt = document.createElement('option');
        opt.value = rid;
        opt.textContent = rid.length > 22 ? rid.slice(0, 10) + '...' + rid.slice(-8) : rid;
        if (rid === payload.runId) opt.selected = true;
        runSelect.appendChild(opt);
      });
    }

    let status = 'success';
    if (payload.stats) {
      if (payload.stats.activeCount > 0) status = 'running';
      else if (payload.stats.errorCount > 0) status = 'error';
    }

    if (statusPill) {
      statusPill.className = 'status-pill ' + status;
      statusPill.textContent = status;
    }

    if (statsSummary && payload.stats) {
      statsSummary.textContent =
        payload.stats.totalNodes +
        ' nodes · ' +
        payload.stats.totalSpans +
        ' spans · ' +
        payload.stats.totalDurationMs +
        'ms';
    }

    // 2. Empty state vs Graph Viewport
    if (!hasData) {
      emptyState.classList.remove('hidden');
      svg.style.display = 'none';
      inspectorPanel.classList.add('hidden');
      return;
    }

    emptyState.classList.add('hidden');
    svg.style.display = 'block';

    // 3. Clear Groups
    edgesGroup.innerHTML = '';
    nodesGroup.innerHTML = '';

    const nodeLookup = new Map();
    for (const node of payload.nodes) {
      nodeLookup.set(node.id, node);
    }

    // 4. Render Directed Edges
    if (payload.edges) {
      for (const edge of payload.edges) {
        const sourceNode = nodeLookup.get(edge.source);
        const targetNode = nodeLookup.get(edge.target);
        if (!sourceNode || !targetNode) continue;

        const x1 = (sourceNode.position ? sourceNode.position.x : 0) + NODE_WIDTH / 2;
        const y1 = (sourceNode.position ? sourceNode.position.y : 0) + NODE_HEIGHT;
        const x2 = (targetNode.position ? targetNode.position.x : 0) + NODE_WIDTH / 2;
        const y2 = targetNode.position ? targetNode.position.y : 0;

        const dy = Math.max(20, y2 - y1);
        const d =
          'M ' +
          x1 +
          ' ' +
          y1 +
          ' C ' +
          x1 +
          ' ' +
          (y1 + dy / 2) +
          ', ' +
          x2 +
          ' ' +
          (y2 - dy / 2) +
          ', ' +
          x2 +
          ' ' +
          y2;

        const pathEl = document.createElementNS('http://www.w3.org/2000/svg', 'path');
        pathEl.setAttribute('d', d);
        pathEl.setAttribute('class', 'graph-edge' + (edge.isActive ? ' active' : ''));
        pathEl.setAttribute('marker-end', edge.isActive ? 'url(#arrow-marker-active)' : 'url(#arrow-marker)');
        edgesGroup.appendChild(pathEl);

        // Edge call count badge
        if (edge.callCount > 1) {
          const midX = (x1 + x2) / 2;
          const midY = (y1 + y2) / 2;

          const bgRect = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
          bgRect.setAttribute('x', String(midX - 12));
          bgRect.setAttribute('y', String(midY - 8));
          bgRect.setAttribute('width', '24');
          bgRect.setAttribute('height', '16');
          bgRect.setAttribute('class', 'edge-count-bg');
          edgesGroup.appendChild(bgRect);

          const textEl = document.createElementNS('http://www.w3.org/2000/svg', 'text');
          textEl.setAttribute('x', String(midX));
          textEl.setAttribute('y', String(midY + 4));
          textEl.setAttribute('text-anchor', 'middle');
          textEl.setAttribute('class', 'edge-count-badge');
          textEl.textContent = 'x' + edge.callCount;
          edgesGroup.appendChild(textEl);
        }
      }
    }

    // 5. Render Node Cards
    for (const node of payload.nodes) {
      const x = node.position ? node.position.x : 0;
      const y = node.position ? node.position.y : 0;

      const g = document.createElementNS('http://www.w3.org/2000/svg', 'g');
      g.setAttribute(
        'class',
        'graph-node ' + (node.status || 'success') + (node.id === selectedNodeId ? ' selected' : '')
      );
      g.setAttribute('transform', 'translate(' + x + ',' + y + ')');
      g.setAttribute('data-node-id', node.id);

      // Card Background
      const bg = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
      bg.setAttribute('width', String(NODE_WIDTH));
      bg.setAttribute('height', String(NODE_HEIGHT));
      bg.setAttribute('class', 'node-card-bg');
      g.appendChild(bg);

      // Status Accent Bar (Left side)
      const accent = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
      accent.setAttribute('x', '0');
      accent.setAttribute('y', '0');
      accent.setAttribute('width', '5');
      accent.setAttribute('height', String(NODE_HEIGHT));
      accent.setAttribute('class', 'node-accent-bar ' + (node.status || 'success'));
      g.appendChild(accent);

      // Category Pill
      const catPill = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
      catPill.setAttribute('x', '12');
      catPill.setAttribute('y', '8');
      catPill.setAttribute('width', '38');
      catPill.setAttribute('height', '14');
      catPill.setAttribute('class', 'node-category-pill ' + (node.category || 'chain'));
      g.appendChild(catPill);

      const catText = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      catText.setAttribute('x', '31');
      catText.setAttribute('y', '19');
      catText.setAttribute('class', 'node-category-text');
      catText.textContent = (node.category || 'chain').toUpperCase().slice(0, 5);
      g.appendChild(catText);

      // Execution Count if > 1
      if (node.callCount > 1) {
        const countText = document.createElementNS('http://www.w3.org/2000/svg', 'text');
        countText.setAttribute('x', String(NODE_WIDTH - 12));
        countText.setAttribute('y', '16');
        countText.setAttribute('text-anchor', 'end');
        countText.setAttribute('class', 'node-count-badge');
        countText.textContent = 'x' + node.callCount;
        g.appendChild(countText);
      }

      // Node Label (Title)
      const label = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      label.setAttribute('x', '12');
      label.setAttribute('y', '36');
      label.setAttribute('class', 'node-label');
      const cleanLabel = node.label || node.id;
      label.textContent = cleanLabel.length > 20 ? cleanLabel.slice(0, 18) + '...' : cleanLabel;
      g.appendChild(label);

      // Subtitle (Model or Duration + Location)
      const subtext = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      subtext.setAttribute('x', '12');
      subtext.setAttribute('y', '52');
      subtext.setAttribute('class', 'node-subtext');
      const subInfo = node.model
        ? node.model
        : (node.avgDurationMs ? node.avgDurationMs + 'ms' : '') +
          (node.codeLocation && node.codeLocation.filePath
            ? ' · ' + node.codeLocation.filePath.split('/').pop()
            : '');
      subtext.textContent = subInfo.length > 28 ? subInfo.slice(0, 26) + '...' : subInfo;
      g.appendChild(subtext);

      // Node click handler
      g.addEventListener('click', function (e) {
        e.stopPropagation();
        showNodeInInspector(node);
        vscode.postMessage({
          type: 'SELECT_NODE',
          payload: { nodeId: node.id, spanId: node.latestSpanId },
        });
        if (node.codeLocation && node.codeLocation.filePath) {
          jumpToNodeCode(node);
        }
      });

      nodesGroup.appendChild(g);
    }

    updateTransform();
  }

  // Handle messages from VS Code Extension Host
  window.addEventListener('message', function (event) {
    const msg = event.data;
    if (!msg || typeof msg !== 'object') return;

    switch (msg.type) {
      case 'SET_GRAPH_DATA':
      case 'SET_RUN':
        renderGraph(msg.payload);
        zoomFit();
        break;
      case 'UPDATE_SPANS':
        if (msg.payload && msg.payload.nodes) {
          renderGraph(msg.payload);
        }
        break;
      case 'SELECT_NODE':
        if (msg.payload && msg.payload.nodeId) {
          selectedNodeId = msg.payload.nodeId;
          updateNodeSelection();
          if (currentPayload && currentPayload.nodes) {
            const found = currentPayload.nodes.find(function (n) {
              return n.id === msg.payload.nodeId;
            });
            if (found) showNodeInInspector(found);
          }
        }
        break;
      case 'SET_THEME':
        // Theme changes automatically picked up via VS Code CSS variables
        break;
    }
  });

  // Notify extension that webview is ready
  vscode.postMessage({ type: 'READY' });
})();
